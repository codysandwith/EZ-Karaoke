"""From the raw lyrics to timed ones, laid out in screens."""
import difflib, json, re, statistics, subprocess

from . import lyricfile as lf
from .work import part, run

MAX_LINES = 4       # per screen


def pack(edge):
    """Best way to cut a run of lines into screens. edge[i]: how good a cut before line i would be."""
    n = len(edge)
    size = {1: 5.0, 2: 3.5, 3: 3.0, 4: 2.5}             # cost of a screen: fuller is better
    best = [(0.0, 0)] + [None] * n
    for i in range(1, n + 1):
        # the last screen takes k lines: the best before it, plus how good the cut in front is, less the screen's cost; a must-cut inside rules it out
        best[i] = max((best[i - k][0] + (edge[i - k] if i > k else 0) - size[k]
                       - sum(e >= 1000 for e in edge[i - k + 1:i]) * 5000, i - k)
                      for k in range(1, MAX_LINES + 1) if k <= i)
    cuts, i = [], n
    while i:
        cuts.append((best[i][1], i)); i = best[i][1]
    return cuts[::-1]


def repeated_sections(text, shortest=3):
    """Choruses: runs of 3+ lines sung more than once, longest first. Returns [(length, [start lines])]."""
    n = len(text)
    same = [[difflib.SequenceMatcher(None, a, b).ratio() >= 0.8 for b in text] for a in text]
    free, found = [True] * n, []
    for size in range(n // 2, shortest - 1, -1):
        for i in range(n - size + 1):
            if not all(free[i:i + size]):
                continue
            copies, j = [i], i + size
            while j <= n - size:
                if all(free[j:j + size]) and all(same[i + k][j + k] for k in range(size)):
                    copies.append(j); j += size
                else:
                    j += 1
            if len(copies) > 1:
                found.append((size, copies))
                for c in copies:
                    free[c:c + size] = [False] * size
    return found


def split_screens(lines, blanks):
    """Group lines into screens. A chorus never shares a screen with a verse, and is cut the same way each time."""
    text = [re.sub(r"[^a-z0-9 ]", "", " ".join(w["text"] for w in l).lower()) for l in lines]
    wait = [0.0] + [b[0]["start"] - a[-1]["start"] for a, b in zip(lines, lines[1:])]
    # how good a cut before each line is: half the wait (6 s at most), 3 more after a blank line in the lyrics; a wait of over 9 s has to be cut
    edge = [1000 if w > 9 else min(w, 6) / 2 + (3 if i in blanks else 0) for i, w in enumerate(wait)]
    screens, i, inside = [], 0, {}
    for size, copies in repeated_sections(text):
        cuts = pack([statistics.median_low(edge[c + k] for c in copies) for k in range(size)])   # one odd copy cannot outvote the rest
        for c in copies:
            inside[c] = size
            screens += [(c + x, c + y) for x, y in cuts]
    while i < len(lines):                               # everything between the choruses
        if i in inside:
            i += inside[i]
            continue
        j = i + 1
        while j < len(lines) and j not in inside and j not in blanks:
            j += 1
        screens += [(i + x, i + y) for x, y in pack(edge[i:j])]
        i = j
    return [lines[x:y] for x, y in sorted(screens)]


def rows(result):
    """What the speech model found -> rows, without cards."""
    clean = lambda t: lf.bare(t.lstrip("#[")).replace("|", "/")         # characters that mean something in the files
    words = [{**w, "text": clean(w["text"]) or "-"} for w in result["words"]]
    ids = sorted({w["line"] for w in words})
    lines = [[w for w in words if w["line"] == i] for i in ids]
    blanks = {k for k in range(1, len(ids)) if any(not ws for _, ws in result["lines"][ids[k - 1] + 1:ids[k]])}
    out, last = [], 0
    for screen in split_screens(lines, blanks):
        out.append(("blank",))
        for l in screen:
            row = []
            for w in l:
                last = max(last, round(w["start"] * 100)); row.append([[w["text"], last]])
            out.append(("line", row))
    return out[1:]


def time_words(vocals, raw, out):
    """Run the speech model on the split vocals."""
    run(*part("align_words"), vocals, raw, out)
    return json.loads(out.read_text(encoding="utf-8"))


def score(vocals, raw, stop=None):
    """How well these words match the singing, 0 to 100. stop: an Event that ends it early."""
    r = run(*part("align_words"), vocals, raw, "--score", stdout=subprocess.PIPE, text=True, encoding="utf-8", quiet=True, stop=stop)
    return float(re.search(r"SCORE (\S+)", r.stdout.read())[1])


def find_beats(audio, out):
    """Run beats.py on the audio. It writes when every beat is, in seconds, to the file out: the project's beats.json."""
    run(*part("beats"), audio, out)
