"""What is known about a song: the tags in its file, and if asked, musicbrainz.org. Only the title, artist, album and length are sent there."""
import json, re, threading, time, urllib.error, urllib.parse, urllib.request

from .paths import AGENT

TAGS = {"title": ("title",), "artist": ("artist", "album_artist"), "writers": ("composer", "lyricist", "writer", "songwriter"), "label": ("label", "publisher", "organization", "copyright"),
        "album": ("album",), "released": ("originaldate", "date", "year")}
MORE = [("writers", "Writers"), ("label", "Label"), ("album", "Album"), ("released", "Released")]
PATIENCE = 60               # seconds, for everything together. The server is often too busy to answer at once
_last = 0.0


def from_tags(tags):
    """What the song file itself says."""
    return {k: re.sub(r"\s*;\s*", ", ", next((str(tags[n]).strip() for n in names if tags.get(n)), "")) for k, names in TAGS.items()}


class Busy(Exception):
    """musicbrainz.org cannot be reached, won't answer the question, or stayed too busy for too long. The message is for the user."""


def get(what, end, stop, **query):
    """One question. The server allows one a second, and says 503 when it's busy."""
    global _last
    url = f"https://musicbrainz.org/ws/2/{what}?" + urllib.parse.urlencode({**query, "fmt": "json"})
    while True:
        if stop.wait(max(0, _last + 1.1 - time.monotonic())): raise KeyboardInterrupt
        if time.monotonic() > end: raise Busy("musicbrainz.org is too busy.")
        _last = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=15) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 503: raise Busy(f"musicbrainz.org cannot be asked: {e}")
        except (OSError, ValueError) as e: raise Busy(f"musicbrainz.org cannot be reached: {e}")


def plain(text):
    """For comparing names: without (feat. ...), signs and capitals."""
    return re.sub(r"\W", "", re.sub(r"\(.*?\)|\[.*?\]", "", text or "").casefold()) or (text or "").casefold()


def best(recordings, title, artist, album, length):
    """(recording, release) that looks most like the song: the album it first came out on, not a live version or a collection."""
    out = []
    for r in recordings:
        names = [plain(c.get("name", "")) for c in r.get("artist-credit", []) if isinstance(c, dict)]
        if plain(r["title"]) != plain(title) or not any(n and (n in plain(artist) or plain(artist) in n) for n in names): continue
        off = abs(r["length"] / 1000 - length) if r.get("length") and length else 10
        for x in r.get("releases", []):
            group = x.get("release-group", {}); kind = group.get("primary-type")
            # lower is better: near in length, official, not a collection, live album or the like, and an album before an EP before a single
            cost = min(off, 40) / 3 + 8 * (x.get("status") != "Official") + 6 * bool(group.get("secondary-types")) + {"Album": 0, "EP": 1, "Single": 2}.get(kind, 4)
            cost += 10 * bool(album and plain(x["title"]) != plain(album)) + 6 * bool(re.search(r"\b(live|demo|remix|karaoke)\b", r.get("disambiguation") or "", re.IGNORECASE))
            # the least wins: by cost, then the earliest date (no date comes last); the count keeps a tie from going on to compare the dicts, which fails
            out.append((round(cost), x.get("date") or "9999", len(out), r, x))
    return min(out)[3:] if out else None


def look_up(title, artist, album="", length=0, stop=None, tell=lambda found: None):
    """{"writers", "label", "album", "released"}: only what is known; {} if the song isn't there. tell: gets what there is so far."""
    stop = stop or threading.Event(); end = time.monotonic() + PATIENCE
    q = lambda t: '"' + re.sub(r'(["\\])', r"\\\1", t) + '"'
    bare = re.sub(r" *[(\[](feat|ft|with|remaster).*", "", title, flags=re.IGNORECASE); song = f"recording:{q(bare)} AND artist:{q(artist)}"
    near = f" AND dur:[{max(0, int(length * 1000) - 8000)} TO {int(length * 1000) + 8000}]" if length else ""
    # the searches from the narrowest to the widest, and the first that finds the song is used; those that don't apply are left out
    for more in dict.fromkeys(filter(None, (album and f" AND release:{q(album)}", f" AND status:official AND primarytype:album{near}", near, " "))):
        found = best(get("recording", end, stop, query=(song + more).strip(), limit=100).get("recordings", []), title, artist, album, length)
        if found: break
    else: return {}
    recording, release = found; group = release["release-group"]; out = {}
    def add(**new): out.update({k: v for k, v in new.items() if v}); tell(dict(out))
    add(album=group.get("title") or release["title"], released=release.get("date"))
    r = get("recording/" + recording["id"], end, stop, inc="artist-rels+work-rels+work-level-rels")
    all_of = lambda rels, *kinds: [x["artist"]["name"] for x in rels if x["type"] in kinds and x.get("artist")]
    works = [x["work"].get("relations", []) for x in r.get("relations", []) if x.get("work")]
    list_of = lambda names: ", ".join(dict.fromkeys(names))
    add(writers=list_of(all_of([x for w in works for x in w], "writer", "composer", "lyricist")))
    prints = get("release", end, stop, **{"release-group": group["id"]}, inc="labels+release-groups", limit=100).get("releases", [])
    prints.sort(key=lambda x: (x.get("status") != "Official", x.get("date") or "9999"))
    labels = next((l for x in prints if (l := [i["label"]["name"] for i in x.get("label-info", []) if i.get("label") and i["label"]["name"] != "[no label]"])), [])
    group = next((x["release-group"] for x in prints if x.get("release-group")), group)
    add(label=list_of(labels), released=group.get("first-release-date"))
    return out
