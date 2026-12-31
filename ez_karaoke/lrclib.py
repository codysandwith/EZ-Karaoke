"""The lyrics database, lrclib.net. Only the title and artist are sent, and only when asked."""
import json, re, urllib.error, urllib.parse, urllib.request
from difflib import SequenceMatcher

from .paths import AGENT
from .work import Stopped


def get(**what):
    """One search of lrclib.net. what: what to search by, such as track_name and artist_name, or q for any text.
    Returns the entries as the site gives them. Stopped if it cannot be reached."""
    r = urllib.request.Request("https://lrclib.net/api/search?" + urllib.parse.urlencode(what), headers={"User-Agent": AGENT})
    try:
        return json.load(urllib.request.urlopen(r, timeout=30))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise Stopped(f"The lyrics database cannot be reached: {e}")


def search(title, artist, length, album=""):
    """Matches, the closest first: [{"id", "title", "artist", "album", "length", "timed", "text"}]
    The same lyrics are often there several times, under different albums. They are given once: from this album if it is among them."""
    found = get(track_name=title, artist_name=artist) or get(q=f"{artist} {title}".strip())
    plain = lambda t: re.sub(r"[^\w ]", "", re.sub(r"\(.*?\)|\[.*?\]", "", (t or "").casefold())).strip()
    alike = lambda a, b: SequenceMatcher(None, plain(a), plain(b)).ratio()
    out, seen, name = [], set(), lambda t: (t or "").strip().casefold()
    for e in sorted(found, key=lambda e: not album or name(e.get("albumName")) != name(album)):      # those from the album first, and otherwise in the order they came
        text = (e.get("syncedLyrics") or e.get("plainLyrics") or "").replace("\r\n", "\n").replace("\r", "\n")       # the same line ends as the copy the project keeps, so the two can be told to be the same
        if not text or text in seen: continue
        seen.add(text)
        out.append({"id": e["id"], "title": e.get("trackName") or "", "artist": e.get("artistName") or "", "album": e.get("albumName") or "", "length": e.get("duration") or 0,
                    "timed": bool(e.get("syncedLyrics")), "text": text})
    far = lambda e: abs(e["length"] - length)
    # the least is closest: up to 1 each for title and artist that differ, 0.05 a second that the length is off (60 at most), 0.2 for no line times
    out.sort(key=lambda e: 2 - alike(e["title"], title) - alike(e["artist"], artist) + min(far(e), 60) / 20 + (not e["timed"]) * 0.2)
    return out
