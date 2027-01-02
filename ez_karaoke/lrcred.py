"""The lyrics database lrc.red, which has the time of every word for many songs. Only the title and artist are sent, and only when asked.
It wants to know who asks, with a link and an address, and a link to it wherever its lyrics are shown: see ASKS and LINK."""
import json, re, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

from .lyricfile import clock
from .paths import AGENT
from .work import Stopped

LINK = "https://lrc.red"
ASKS = AGENT[:-1] + "; 375812355+codysandwith@users.noreply.github.com)"        # the address GitHub puts on the commits: it says whose app this is, and takes no mail
MOST = 8                    # so many matches are looked at, the closest ones: each is a request of its own


def get(address):
    """What the site has at this address, or None if it has nothing there. Stopped if it cannot be reached."""
    try:
        with urllib.request.urlopen(urllib.request.Request(LINK + address, headers={"User-Agent": ASKS}), timeout=30) as r: return r.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if getattr(e, "code", None) == 404: return None
        raise Stopped(f"The lyrics database cannot be reached: {e}")


def hits(text):
    """What the site finds for this text: [{"isrc", "title", "artist", "album", "duration", ...}]"""
    try: return json.loads(get("/search.json?" + urllib.parse.urlencode({"q": text})) or "{}").get("hits") or []
    except ValueError as e: raise Stopped(f"The lyrics database cannot be reached: {e}")


low = lambda t: re.sub(r"[^\w ]", "", (t or "").casefold()).strip()
plain = lambda t: low(re.sub(r"\(.*?\)|\[.*?\]", "", t or "")) or low(t)
alike = lambda a, b: SequenceMatcher(None, plain(a), plain(b)).ratio()


def same_song(e, title, artist):
    """Could this be the song? The site also gives songs that only have some of the words."""
    return alike(e.get("title"), title) >= .6 and (not plain(artist) or alike(e.get("artist"), artist) >= .5 or f" {plain(artist)} " in f" {plain(e.get('artist'))} ")


def find(title, artist):
    """The matches for a song. The site is picky about how a name is written, so it is asked up to three times:
    as it is, without punctuation, and with only the first word of the artist ("Florence and The Machine" is "Florence + the Machine" there)."""
    first = next((w for w in low(artist).split() if w not in ("the", "a")), "")
    for text in dict.fromkeys(" ".join(t.split()) for t in (f"{title} {artist}", f"{low(title)} {low(artist)}", f"{low(title)} {first}")):
        if text and (found := [e for e in hits(text) if e.get("isrc") and same_song(e, title, artist)]): return found
    return []


def far(e, title, artist, length, album):
    """How far a match is from the song: the least is the closest.
    Up to 1 each for title and artist that differ, 0.3 for what the title has in brackets, such as (Live), 0.05 a second that the length is off (60 at most), and 0.1 for another album."""
    return (2 - alike(e.get("title"), title) - alike(e.get("artist"), artist) + .3 * (1 - SequenceMatcher(None, low(e.get("title")), low(title)).ratio())
            + min(abs((e.get("duration") or 0) - length), 60) / 20 + .1 * (low(e.get("album")) != low(album)))


def search(title, artist, length, album=""):
    """Matches, the closest first, as lrclib.search() gives them, and with one thing more: [{"id", "title", "artist", "album", "length", "timed", "text", "words"}]
    words: what timing.rows() needs if every word has a time, or else None. The same lyrics are given once."""
    close = sorted(find(title, artist), key=lambda e: far(e, title, artist, length, album))[:MOST]
    with ThreadPoolExecutor(4) as hands: files = list(hands.map(lambda e: get(f"/s/{urllib.parse.quote(e['isrc'])}.ttml"), close))
    out, seen = [], set()
    for e, file in zip(close, files):
        timed, text, words = read(file) if file else (False, "", None)
        if not text or text in seen: continue
        seen.add(text)
        out.append({"id": e["isrc"], "title": e.get("title") or "", "artist": e.get("artist") or "", "album": e.get("album") or "", "length": e.get("duration") or 0, "timed": timed, "text": text, "words": words})
    return out


# ---------------------------------------------------------------- its files

def seconds(text):
    """1:02.351 or 62.351s -> 62.351"""
    out = 0.0
    for part in text.rstrip("s").split(":"): out = out * 60 + float(part)
    return out


name = lambda e: e.tag.rpartition("}")[2]                                       # of a tag or a setting, without the address in front that says whose it is
setting = lambda e, what: next((v for k, v in e.attrib.items() if k.rpartition("}")[2] == what), None)


def sung(line):
    """The words of one line that have times: [[text, start, end]]. A word in syllables, which has no space between them, is made whole.
    What the backing vocals sing gets round brackets, like in other lyrics, if it has none yet."""
    out, whole = [], False
    def walk(e):
        nonlocal whole
        back = setting(e, "role") == "x-bg"; began = len(out)
        if back: whole = False
        for s in e:
            if name(s) != "span": continue
            if len(s): walk(s)
            elif setting(s, "begin") and (text := s.text or "").strip():
                if whole and not text[0].isspace(): out[-1][0] += text.strip(); out[-1][2] = seconds(setting(s, "end") or setting(s, "begin"))
                else: out.append([text.strip(), seconds(setting(s, "begin")), seconds(setting(s, "end") or setting(s, "begin"))])
                whole = not text[-1].isspace()
            if (s.tail or "")[:1].isspace(): whole = False
        if back:
            if out[began:] and "(" not in out[began][0]: out[began][0] = "(" + out[began][0]; out[-1][0] += ")"
            whole = False
    walk(line); return out


def read(file):
    """One of its TTML files -> (has it line times, the lyrics as text, the words with their times or None).
    The text is like a .lrc file, with a time in front of each line if there are any, so the Auto-timer can use it too. An empty line is the end of a verse or chorus.
    The words are as the speech model gives them, and like there, what is in (round brackets) is left out."""
    try: root = ET.fromstring(file)
    except ET.ParseError as e: raise Stopped(f"The lyrics database gave lyrics that cannot be read: {e}")
    parts = [[l for l in part.iter() if name(l) == "p"] for part in root.iter() if name(part) == "div"]
    timed = setting(root, "timing") in ("Word", "Line"); exact = setting(root, "timing") == "Word"
    stamp = lambda s: f"[{clock(round(s * 100))}]" if timed else ""
    text, lines, words, last = [], [], [], None
    for part in parts:
        if not part: continue
        if last is not None:
            at = min(last, seconds(setting(part[0], "begin"))) if timed else 0; text.append(stamp(at)); lines.append([at, []])
        for line in part:
            began, ended = (seconds(setting(line, k) or "0") for k in ("begin", "end")); there = sung(line) if exact else []
            said = " ".join(w for w, _, _ in there) or " ".join("".join(line.itertext()).split())
            if not said: continue
            if exact and not there:                     # a line without times for its words, among lines that have them: they share its time
                all_of_it = said.split(); each = max(0, ended - began) / len(all_of_it); there = [[w, began + n * each, began + (n + 1) * each] for n, w in enumerate(all_of_it)]
            text.append(stamp(began) + said); inside = False
            for w, a, b in there:
                inside = inside or "(" in w
                if not inside: words.append({"line": len(lines), "text": w, "start": a, "end": b})
                if ")" in w: inside = False
            lines.append([began, said.split()]); last = ended
    return timed, "\n".join(text), {"words": words, "lines": lines} if words else None
