"""Album art: musicbrainz.org knows the albums, and coverartarchive.org has their covers. Only the artist and the album that were typed are sent."""
import http.client, re, threading, time, urllib.error, urllib.parse, urllib.request
from dataclasses import dataclass

from . import songinfo
from .paths import AGENT
from .songinfo import Busy

MOST = 50 * 2 ** 20         # bytes. No cover is this big
KINDS = {"image/png": ".png", "image/gif": ".gif"}      # anything else is a .jpg


@dataclass
class Album:
    """One album that was found. id: what musicbrainz.org calls it. note: what tells it apart from others with the same title.
    what: "release-group" is an album, "release" one edition of it, such as a deluxe one, with a cover of its own.
    others: the ids of the same edition as it came out elsewhere, in case this one has no cover."""
    id: str
    title: str
    artist: str
    note: str
    what: str = "release-group"
    others: tuple = ()


def search(artist, album, stop=None):
    """The albums by this artist with this title, the likeliest first. Either may be empty. Without a title, the artist's own albums come before
    live albums, collections, EPs and singles, the oldest first. With a title, the editions that have it in their name come after the albums, or before
    the albums they are of if no album has this title. If there are none either, the albums with only some of the words in their titles. Raises Busy if the website doesn't answer."""
    stop = stop or threading.Event(); end = time.monotonic() + songinfo.PATIENCE
    quoted = lambda t: '"' + re.sub(r'(["\\])', r"\\\1", t) + '"'
    words = lambda field, text, between: between.join(f"{field}:{quoted(w)}" for w in text.split())
    ask = lambda what, *parts: songinfo.get(what, end, stop, query=" AND ".join(filter(None, parts)), limit=100).get(what + "s", [])
    by_artist = f"artist:{quoted(artist.strip())}" if artist.strip() else ""; any_order = words("artist", artist, " AND "); editions, direct = [], False
    bare = lambda t: re.sub(r"\W", "", t.casefold()) or t
    if not album.strip():       # an artist can have hundreds of bootlegs, and only 100 come back
        found = ask("release-group", by_artist, "primarytype:album", "status:official") or ask("release-group", by_artist) or (ask("release-group", any_order) if any_order != by_artist else [])
    else:
        found = ask("release-group", by_artist, f"releasegroup:{quoted(album.strip())}")
        if found: end = min(end, time.monotonic() + 10)       # nice to have, so not worth a long wait
        try: editions = ask("release", by_artist, f"release:{quoted(album.strip())}")
        except Busy:
            if not found: raise                         # otherwise the albums will do
        if direct := bool(found):                       # most editions are called what the album is called, and add nothing
            names = {bare(g["title"]) for g in found}
            editions = [e for e in editions if bare(e["title"]) not in names]
        else:
            found = list({g["id"]: {"artist-credit": e.get("artist-credit", []), **g} for e in editions if (g := e.get("release-group"))}.values())
        if not found and not editions and (len(album.split()) > 1 or any_order != by_artist):       # those with the most of the words come first
            found = ask("release-group", any_order, f"({words('releasegroup', album, ' OR ')})")[:20]
    kind = lambda g: [k for k in (g.get("primary-type"), *(g.get("secondary-types") or [])) if k]
    found.sort(key=lambda g: (-int(g.get("score", 0)) if album.strip() else 0, kind(g) != ["Album"], g.get("first-release-date") or "9999"))
    by = lambda g: "".join(c.get("name", "") + c.get("joinphrase", "") for c in g.get("artist-credit", []))
    about = lambda g: ", ".join(filter(None, (by(g), (g.get("first-release-date") or "")[:4], *(k for k in kind(g) if k != "Album"))))
    of = lambda e: ", ".join(filter(None, (by(e), (e.get("date") or "")[:4], e.get("disambiguation"))))
    alike = {}                                          # the same edition comes out in many countries: that is one row
    for e in editions: alike.setdefault((bare(e["title"]), e.get("disambiguation") or ""), []).append(e)
    editions = [Album(e["id"], e["title"], by(e), of(e), "release", tuple(x["id"] for x in more[:4])) for e, *more in alike.values()]; albums = [Album(g["id"], g["title"], by(g), about(g)) for g in found]
    return albums + editions if direct else editions + albums


def cover(album, stop=None):
    """(the front cover as it was uploaded, the ending for its file), or None if there is no cover. Raises Busy if the website doesn't answer."""
    return next(filter(None, (download(album.what, i, stop or threading.Event()) for i in (album.id, *album.others))), None)


def download(what, id, stop):
    """See cover(). what and id: as in Album."""
    url = f"https://coverartarchive.org/{what}/{urllib.parse.quote(id, safe='')}/front"; data = b""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
            while piece := r.read(1 << 16):
                if stop.is_set(): raise KeyboardInterrupt
                data += piece
                if len(data) > MOST: raise Busy("This cover is too big.")
            return data, KINDS.get(r.headers.get("Content-Type"), ".jpg")
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise Busy(f"coverartarchive.org cannot be asked: {e}")
    except (OSError, http.client.HTTPException) as e: raise Busy(f"coverartarchive.org cannot be reached: {e}")
