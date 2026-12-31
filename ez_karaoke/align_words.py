"""Lyrics + split vocals -> a start time for every word.

align_words.py VOCALS RAW.txt OUT.json      RAW.txt: with line times ([1:23.45] in front of each line), or without
align_words.py VOCALS RAW.txt --score       only prints how well the words and line times match the singing, 0 to 100
"""
import json, math, re, sys, time
from pathlib import Path
import numpy as np, torch, torchaudio, soundfile as sf

BEFORE, AFTER = 0.5, 0.5   # how far a word may stray outside its line's slot, seconds
# Costs are in the speech model's own units (natural log). 0 switches a rule off.
SPLIT_WORD = 12.0    # a silence in the middle of a word
SPLIT_PHRASE = 4.0   # a silence between two words with no punctuation or line end there
IGNORED = 0.0        # singing restarts after a silence but no word starts with it (4.0 made no difference on the test song)
KEEP_ECHOES = False  # keep bracketed backing echoes


def parse(lrc):
    """Lyrics with line times -> [(seconds, [words])], the earliest first. A line with several times in front is there once for each.
    Lines without a time are left out, and times inside a line are taken out of it."""
    lines = []
    for row in lrc.splitlines():
        m = re.match(r"\[(\d+):(\d+\.?\d*)\](.*)", row)
        if m:
            times = [(int(a) * 60 + float(b)) for a, b in re.findall(r"\[(\d+):(\d+\.?\d*)\]", row)]      # a chorus may be written once, with all its times
            lines += [(t, re.sub(r"<[^>]*>|\[\d+:\d+\.?\d*\]", "", m[3]).split()) for t in times]
    return sorted(lines, key=lambda l: l[0])   # empty lines are kept: they mark where the previous line stops


def untimed(text):
    """Lyrics copied from a website: no times. Blank lines are kept; headers and page junk are not."""
    lines = []
    for row in text.splitlines():
        row = row.strip().replace("\u2005", " ").replace("\u200b", "")
        if re.fullmatch(r"You might also like|See .* Live|Get tickets.*|\d* ?Contributors?.*|.* Lyrics|\d*Embed", row, re.IGNORECASE):
            continue
        row = "" if re.fullmatch(r"\[.*\]", row) else re.sub(r"\d*Embed$", "", row)       # [Chorus] starts a new part
        if row or (lines and lines[-1][1]):
            lines.append((None, row.split()))
    return lines


def drop_echoes(words):
    """Remove (bracketed) words. A bracket never closed on its own line only affects that line."""
    out, inside = [], False
    for w in words:
        inside = inside or "(" in w
        if not inside:
            out.append(w)
        if ")" in w:
            inside = False
    return out


def silences(path, dt, floor=-30.0, shortest=0.3, sung=0.15):
    """(start, end) frames of the gaps in the singing. floor is dB below the loud parts of the vocals."""
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    hop = round(sr * dt); n = len(x) // hop
    db = 10 * np.log10((x[:n * hop].mean(1).reshape(n, hop) ** 2).mean(1) + 1e-10)
    loud = db > np.percentile(db, 90) + floor
    # the frames where loud switches on or off; the False at both ends gives every loud run both a start and an end
    edges = np.flatnonzero(np.diff(np.r_[False, loud, False].astype(int))).reshape(-1, 2)
    runs = [(a, b) for a, b in edges if (b - a) * dt >= sung]      # ignore clicks and short breaths
    return [(a, b) for (_, a), (b, _) in zip(runs, runs[1:]) if (b - a) * dt >= shortest]


def emissions(path, bundle, dev):
    """What the speech model hears: for every frame of the audio, how likely each letter is, as logs.
    Done 20 seconds at a time, each with 4 seconds more on both sides so nothing is lost at the joins.
    Returns (that table, the seconds in a frame)."""
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = torchaudio.functional.resample(torch.from_numpy(x.mean(1)), sr, bundle.sample_rate)
    kw = {"with_star": False} if bundle is torchaudio.pipelines.MMS_FA else {}
    model = bundle.get_model(**kw).to(dev).eval()
    sr, hop, win, pad = bundle.sample_rate, 320, 20, 4
    out = []
    with torch.inference_mode():
        for s in range(0, len(x), win * sr):
            a = max(0, s - pad * sr)
            chunk = x[a:s + (win + pad) * sr]
            if len(chunk) < sr // 2:
                chunk = torch.nn.functional.pad(chunk, (0, sr // 2 - len(chunk)))
            if bundle is not torchaudio.pipelines.MMS_FA:
                chunk = torch.nn.functional.layer_norm(chunk, chunk.shape)
            e = torch.log_softmax(model(chunk[None].to(dev))[0][0].float(), -1).cpu().numpy()
            i = (s - a) // hop
            out.append(e[i:i + min(win * sr, len(x) - s) // hop])
    return np.concatenate(out), hop / sr


def align(E, dt, tokens, lo=None, hi=None, first_letter=None, pause_ok=None, gaps=(), exempt=()):
    """CTC Viterbi. lo/hi: allowed frame range per token. Returns first and last frame per token, score.

    first_letter / pause_ok: per token, does it start a word / may a pause come just before it.
    gaps: silences. exempt: frame ranges where singing may go unexplained (dropped echoes).
    Two layers: layer 1 means singing has restarted after a silence and no word has started yet."""
    n = len(tokens); S = 2 * n + 1
    lab = np.zeros(S, int); lab[1::2] = tokens
    T = len(E); D = np.full((2, S), -np.inf); back = np.zeros((T, 2, S), np.int8)
    a, b = np.zeros(S), np.full(S, T)
    if lo is not None:
        a[1::2], b[1::2] = lo, hi
    # the blank between two letters may be skipped, unless they are the same letter: those need it to be told apart
    skip = np.zeros(S, bool); skip[3::2] = lab[3::2] != lab[1:-2:2]
    starts = np.zeros(S, bool)
    split, owe, settle = {}, set(), set()
    if first_letter is not None:
        starts[1::2] = first_letter
        cost = np.full(S, SPLIT_WORD)
        # what a silence costs in the blank before a letter: nothing where a pause may be, less between words than inside one, nothing after the last word
        cost[0:-1:2] = np.where(pause_ok, 0, np.where(first_letter, SPLIT_PHRASE, SPLIT_WORD)); cost[-1] = 0
        for g, h in gaps:
            split[(g + h) // 2] = cost
            if not any(x <= h < y for x, y in exempt):
                owe.add(h - 5); settle.add(h + 30)          # 0.1 s before to 0.6 s after
    D[0, 0], D[0, 1] = E[0, 0], E[0, lab[1]] if a[1] <= 0 else -np.inf
    ninf = np.full((2, 1), -np.inf)
    for t in range(1, T):
        # moves: 0 stay, 1 next, 2 skip the blank; +3 = came from the other layer
        c = np.stack([D, np.c_[ninf, D[:, :-1]], np.where(skip, np.c_[ninf, ninf, D[:, :-2]], -np.inf)])
        paid = np.where(starts, c[:, 1], -np.inf); paid[0] = -np.inf    # a word starts: layer 1 -> 0
        c[1:, 1] = np.where(starts, -np.inf, c[1:, 1])
        into0 = np.concatenate([c[:, 0], paid]); into1 = np.concatenate([c[:, 1], np.full((3, S), -np.inf)])
        if t in settle:                                     # time is up: pay for ignoring the singing
            into0[3] = D[1] - IGNORED; into1[:] = -np.inf
        if t in owe:                                        # singing restarts: everyone owes a word
            into1[3] = D[0]; into0[0] = -np.inf
            into0[1:3] = np.where(starts, into0[1:3], -np.inf)
            into1[4:6] = np.where(starts, -np.inf, c[1:, 0])
        k0, k1 = into0.argmax(0), into1.argmax(0)
        back[t, 0], back[t, 1] = k0, k1
        r = np.arange(S)
        D = np.stack([into0[k0, r], into1[k1, r]]) + E[t, lab]
        if t in split:
            D -= split[t]
        D[:, (t < a) | (t >= b)] = -np.inf
    y, s = max(((y, s) for y in (0, 1) for s in (S - 1, S - 2)), key=lambda p: D[p])
    score = D[y, s]; first = np.zeros(n, int); last = np.zeros(n, int)
    for t in range(T - 1, -1, -1):
        if s % 2:
            first[s // 2] = t
            last[s // 2] = max(last[s // 2], t)
        k = int(back[t, y, s])
        if k >= 3:
            y = 1 - y
        s -= k % 3
    return first, last, score


def listen(vocals, bundle, dev):
    """The speech model's view of the vocals. Kept next to them: it is most of the work, and the same for all lyrics."""
    kept = Path(vocals).with_suffix(".heard.npz"); info = Path(vocals).stat(); stamp = [info.st_size, info.st_mtime_ns]
    try:
        with np.load(kept) as f:
            if list(f["stamp"]) == stamp: return f["E"], float(f["dt"])
    except (OSError, KeyError, ValueError):
        pass
    E, dt = emissions(vocals, bundle, dev)
    np.savez(kept, E=E, dt=dt, stamp=np.array(stamp))
    return E, dt


def main():
    """The whole job, as the top of this file says. Lyrics with line times go through twice:
    first the words alone, to find how far the line times are off, then with every word held near its own line.
    Line times that cannot fit are not used. Writes OUT.json, or only prints the score."""
    vocals, raw, out = sys.argv[1:4]
    bundle = torchaudio.pipelines.MMS_FA
    t0 = time.time()
    E, dt = listen(vocals, bundle, "cuda" if torch.cuda.is_available() else "cpu")
    idx = {c: i for i, c in enumerate(bundle.get_labels())}
    spell = lambda w: [idx[c] for c in re.sub(r"[^a-z']", "", w.lower().replace("’", "'")) if c in idx]
    length = sf.info(vocals).duration
    text = open(raw, encoding="utf-8-sig").read()
    lines = parse(text); timed = sum(bool(ws) for _, ws in lines) >= 3
    if not timed: lines = untimed(text)
    echoed = []
    if not KEEP_ECHOES:
        kept = [(t, drop_echoes(ws)) for t, ws in lines]
        echoed = [i for i, (x, y) in enumerate(zip(lines, kept)) if len(x[1]) != len(y[1])]
        lines = kept
    words = [(li, w, spell(w)) for li, (_, ws) in enumerate(lines) for w in ws]
    words = [w for w in words if w[2]]
    if not words:
        sys.exit("There are no words in these lyrics that the speech model can read.")
    tok = [c for w in words for c in w[2]]
    if len(tok) * 2 > len(E):
        sys.exit("There are far more words in these lyrics than fit in the song.")
    starts = np.cumsum([0] + [len(w[2]) for w in words])[:-1]
    gaps = silences(vocals, dt)
    begins = np.zeros(len(tok), bool); begins[starts] = True
    pause = np.zeros(len(tok), bool)
    for i, s in enumerate(starts):
        # a pause is fine before the first word, at a new line, and after punctuation, looking past closing quotes and brackets
        pause[s] = i == 0 or words[i - 1][0] != words[i][0] or words[i - 1][1].rstrip("\"'”’)")[-1:] in set(",.;:!?-–—…")
    shift = 0.0
    if timed:
        f = align(E, dt, tok)[0][starts] * dt           # pass 1: no times, just the words, to find the shift
        firsts = [i for i, w in enumerate(words) if i == 0 or words[i - 1][0] != w[0]]
        shift = float(np.median([f[i] - lines[words[i][0]][0] for i in firsts]))
        nxt = lambda i: lines[i + 1][0] if i + 1 < len(lines) else length
        lo, hi = [], []
        for li, w, sp in words:                         # pass 2: each word held near its own line
            lo += [(lines[li][0] + shift - BEFORE) / dt] * len(sp)
            hi += [(nxt(li) + shift + AFTER) / dt] * len(sp)
        exempt = [((lines[i][0] + shift - BEFORE) / dt, (nxt(i) + shift + AFTER) / dt) for i in echoed]
        first, last, score = align(E, dt, tok, np.array(lo), np.array(hi), begins, pause, gaps, exempt)
    if not timed or not np.isfinite(score):             # no line times to lean on, or impossible ones: the words and pauses do all the work
        if timed and out != "--score": print("   the line times don't fit this recording, so they aren't used")
        first, last, score = align(E, dt, tok, None, None, begins, pause, gaps)
    if not np.isfinite(score):
        sys.exit("These lyrics don't fit this recording.")
    if out == "--score":                                # with the line times: entries often have the same words, at other times
        print("SCORE", 100 * math.exp(score / len(E)))
        return
    edges = [0] + [x for g in gaps for x in g] + [len(E)]
    result = dict(shift=shift, score=float(score / len(E)), lines=[[t, ws] for t, ws in lines],
        words=[dict(line=li, text=w, start=float(first[s] * dt), end=float((last[s + len(sp) - 1] + 1) * dt),
                    confidence=float(np.mean([E[first[k], tok[k]] for k in range(s, s + len(sp))])))
               for (li, w, sp), s in zip(words, starts)],
        sung=[(a * dt, b * dt) for a, b in zip(edges[::2], edges[1::2])])
    json.dump(result, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"   {len(words)} words timed in {time.time() - t0:.0f} s" + (f", with the line times moved {shift:+.2f} s" if timed else ", without line times"))


main()
