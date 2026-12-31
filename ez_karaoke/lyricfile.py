"""The lyrics: read them, write them, change them. Times are whole centiseconds.

On disk:
    words.txt        every word and its times, and the cards. Line ends mean nothing in it.
    screens/*.txt    the same words without times, laid out as they appear on screen.
join() puts the two together and split() takes them apart. Together, a song is a list of rows:
    ("line", words)      word = [[text, time], ...]   more than one part when split into syllables with |
                         _ or ^ in front of a line's first word: the whole line is smaller or bigger
    ("interlude", text, time, settings)            a card: what shows when nobody sings:
                         [Intro@0:10.00 | mp4 wide.png | mp3g small.png | until 0:20.00]
                         No text and no picture: what's before it stays up. \\n in the text is a new line.
                         "title" or "outro" among the settings marks the Title and Outro Card.
                         pitch G#3, on the Title Card: the note that the Pitch Pipe plays at the very start
                         gap 1.00, with it: the note ends that many seconds before the first word instead, or before the first click of a count-in with a sound
                         volume 60, with it: how loud the note is, 0 to 100, instead of what the App Settings say
    ("blank",)           starts a new screen
    ("screen", settings) [screen | name Chorus | appears 0:20.00 | count 4 beats | sound click] above a screen: its name, when it comes up, if not
                         left to the script, the count-in to its first word, if it has one, and what that sounds like
                         [screen | pin Chorus1 +1:02.50 | before ...] its words and times are those of the screen called Chorus1, that much
                         later (or earlier, with -). before: what it had itself, to go back to. pinned() brings the words over
    ("note", text)       # anything
A setting this version doesn't know, on a card or a screen, is ignored and written back as it was: a newer version may have put it there.
"""
import difflib, re

LONG_GAP = 1500             # a wait this long gets an "Interlude" to begin with
COUNT_GAP = 900             # a wait this long gets a count-in, with the lyrics left up
CARD_AFTER = 400            # they start this long after the last word
MARKS = "_^"                # in front of a line: a step smaller, a step bigger
STEP = 1.1
SOUNDS = ["none", "click", "stick", "rimshot"]
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_RANGE = range(24, 109)  # C1 to C8, as MIDI numbers
KINDS = {"": "Card", "title": "Title Card", "outro": "Outro Card"}
WORDS_HEAD = ["# word@time: when the word lights up. se@1:00.00|ven@1:00.30 is one word in two syllables. Line ends mean nothing here.",
              "# [Text@time | settings] is a card: what shows when nobody sings."]
SCREENS_HEAD = ["# The same words as in words.txt, laid out as they appear on screen. A blank line starts a new screen.",
                "# [screen | settings] belongs to the screen below it. _ in front of a line makes it smaller, ^ bigger.",
                "# Write notes in words.txt. They aren't kept here."]
# one syllable: text@min:sec; an end time after a dash, as in la@0:10.00-0:10.50, is accepted and not used
PART = re.compile(r"(.+?)@(\d+):(\d+(?:\.\d+)?)(?:-\d+:\d+(?:\.\d+)?)?")
# a card: [text@min:sec | settings]; a backslash and the character after it count as text, so \@ and \| don't end it
INTERLUDE = re.compile(r"\[((?:\\.|[^@|\\])*)@(\d+):(\d+(?:\.\d+)?)((?:\s*\|[^|\]]*)*)\]")
SCREEN = re.compile(r"\[screen((?:\s*\|[^|\]]*)*)\]")


def cs(minutes, seconds):
    """Minutes and seconds as they are written -> hundredths of a second: 1 and 23.45 -> 8345."""
    return round((int(minutes) * 60 + float(seconds)) * 100)


def clock(c):
    """Hundredths of a second -> how a time is written: 8345 -> 1:23.45. A time before 0 is written as 0:00.00."""
    c = max(0, int(c))
    return f"{c // 6000}:{c // 100 % 60:02}.{c % 100:02}"


def note_name(note):
    """A MIDI number -> the note as it is written: 56 -> G#3."""
    return f"{NOTES[note % 12]}{note // 12 - 1}"


def read_note(name):
    """The other way around. None if it isn't a note in NOTE_RANGE."""
    m = re.fullmatch(r"([A-G]#?)(\d)", name); note = NOTES.index(m[1]) + 12 * int(m[2]) + 12 if m and m[1] in NOTES else None
    return note if note in NOTE_RANGE else None


def capital(text):
    """The text with a capital first letter, for the start of a sentence. The rest stays as it is, so a screen's name keeps its own capitals."""
    return text[:1].upper() + text[1:]


def tidy(text):
    """Blank lines at the start and the end stay: they move the words down or up. Nothing but blank lines is no text."""
    return "\n".join(l.strip() for l in text.split("\n")) if text.strip() else ""


def ends(text):
    """(how many blank lines it starts with, the rest, how many it ends with)"""
    lines = text.split("\n"); full = [i for i, l in enumerate(lines) if l.strip()]
    return (full[0], "\n".join(lines[full[0]:full[-1] + 1]), len(lines) - 1 - full[-1]) if full else (0, "", 0)


def show_ends(text):
    """For on screen: those blank lines cannot be seen otherwise."""
    before, rest, after = ends(text)
    return "\n".join(["<Blank Line>"] * before + [rest] + ["<Blank Line>"] * after)


def escape(text):
    """Card text as it goes in the file, on one line:
    a backslash in front of every backslash, @ and |, which mean something there, and a line end written as backslash n."""
    return re.sub(r"[\\@|]", r"\\\g<0>", text).replace("\n", "\\n")


def unescape(text):
    """The other way around: card text as it is in the file -> what it says, with real line ends. Tidied as well, see tidy()."""
    return tidy(re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], text))


PLAIN = {"name": "", "appears": None, "count": 0, "unit": "beats", "sound": "none", "pin": "", "offset": 0, "before": "", "other": ()}      # a screen nobody changed
CARD = {"mp4": "none", "mp3g": "none", "until": None, "pitch": None, "gap": None, "volume": None, "kind": "", "other": ()}            # a picture is the name of a graphic. other: the settings this version doesn't know, as they are written. pitch, gap and volume: see pitch(), gap() and volume(). kind: see place_kinds()


HIDDEN = {"%": "%25", "|": "%7C", "[": "%5B", "]": "%5D", "\n": "%0A"}      # these would end the setting or the line


def hide(lines):
    """Lines of words with their times -> text that fits in a setting."""
    return re.sub(r"[%|\[\]\n]", lambda m: HIDDEN[m[0]], dump([("line", l) for l in lines]).rstrip("\n"))


def unhide(text):
    """The other way around: the text from a setting -> lines of words with their times."""
    return [x[1] for x in parse(re.sub(r"%[0-9A-F]{2}", lambda m: chr(int(m[0][1:], 16)), text))[0] if x[0] == "line"]


def interlude(text, time, **settings):
    """A card row: ('interlude', text, time, settings). time: when it comes up, in hundredths of a second.
    Settings that aren't given are those of a card with no pictures that stays up until the next thing."""
    return ("interlude", text, time, {**CARD, **settings})


def read_settings(base, written):
    """The settings of a card or a screen, from what is written after its first |. base: CARD or PLAIN. What isn't understood goes in "other"."""
    out, other = dict(base), []
    for bit in filter(None, (b.strip() for b in written.split("|"))):
        key, _, value = bit.partition(" ")
        value = value.strip()
        count = re.fullmatch(r"(\d+) (beats|seconds)|none", value) if key == "count" else None
        until = re.fullmatch(r"(\d+):(\d+(?:\.\d+)?)", value) if key in ("until", "appears") else None
        if bit in ("title", "outro"):
            pass                                        # from before the place decided that
        elif key not in base:
            other.append(bit)
        elif count:
            out["count"], out["unit"] = (int(count[1]), count[2]) if count[1] else (0, "beats")
        elif until:
            out[key] = cs(until[1], until[2])
        elif key in ("mp4", "mp3g") and value:
            out[key] = value
        elif key == "pitch" and read_note(value) is not None:
            out["pitch"] = read_note(value)
        elif key == "gap" and re.fullmatch(r"\d+(\.\d+)?", value):
            out["gap"] = round(float(value) * 100)
        elif key == "volume" and re.fullmatch(r"\d+(\.\d+)?", value) and float(value) <= 100:
            out["volume"] = float(value)
        elif key == "name" and value:
            out["name"] = value
        elif key == "sound" and value == "beep":        # older files: the stick took its place
            out["sound"] = "stick"
        elif key == "sound" and value in SOUNDS:
            out["sound"] = value
        elif key == "pin" and (m := re.fullmatch(r"(.+) ([+-])(\d+):(\d+(?:\.\d+)?)", value)):
            out["pin"], out["offset"] = m[1], cs(m[3], m[4]) * (-1 if m[2] == "-" else 1)
        elif key == "before" and value:
            out["before"] = value
        else:
            other.append(bit)
    return {**out, "other": tuple(other)}


def write_interlude(row):
    """A card row as it is written in words.txt: [Text@time | mp4 picture | mp3g picture | until time | pitch note | gap seconds | volume percent]. Only what is set is written, and no gap or volume without a note.
    Whether it is the Title or Outro Card isn't: its place decides that."""
    _, text, time, s = row
    out = [f"{escape(text)}@{clock(time)}"]
    out += [f"{k} {s[k]}" for k in ("mp4", "mp3g") if s[k] != "none"]
    if s["until"] is not None:
        out.append(f"until {clock(s['until'])}")
    if s["pitch"] is not None:
        out.append(f"pitch {note_name(s['pitch'])}")
        if s["gap"] is not None: out.append(f"gap {s['gap'] / 100:.2f}")
        if s["volume"] is not None: out.append(f"volume {s['volume']:g}")
    return "[" + " | ".join([*out, *s["other"]]) + "]"


def silent(row):
    """An interlude with nothing to show: whatever is before it stays on screen."""
    return not row[1] and row[3]["mp4"] == row[3]["mp3g"] == "none"


def parse(text):
    """Returns (rows, problems): words without a time, which get None, and words that are earlier than the one before."""
    rows, problems, before = [], [], 0
    for n, row in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        row = row.strip()
        card = INTERLUDE.fullmatch(row)
        if row.startswith("#"):
            rows.append(("note", row))
        elif not row:
            rows.append(("blank",))
        elif m := SCREEN.fullmatch(row):
            rows.append(("screen", read_settings(PLAIN, m[1])))
        elif card:
            rows.append(("interlude", unescape(card[1]), cs(card[2], card[3]), read_settings(CARD, card[4])))
        else:
            words = []
            for token in row.split():
                word = []
                for part in token.split("|"):
                    m = PART.fullmatch(part)
                    t = cs(m[2], m[3]) if m else None
                    if t is None:
                        problems.append(f"line {n}: no time on '{part}'")
                    elif t < before:
                        problems.append(f"line {n}: '{m[1]}' at {clock(t)} is earlier than the word before it")
                    before = t if t is not None else before
                    word.append([m[1] if m else part, t])
                words.append(word)
            rows.append(("line", words))
    return place_kinds(rows), problems


def dump(rows):
    """Rows -> text, one row on a line: a line's words with their times, a card, a screen's settings, a note.
    A blank row is an empty line, never two in a row, and a card gets one on each side. A word with no time is written without one.
    parse() reads it back."""
    out = []
    for r in rows:
        if r[0] == "line":
            out.append(" ".join("|".join(t if c is None else f"{t}@{clock(c)}" for t, c in w) for w in r[1]))
        elif r[0] == "interlude":
            out += [""] * bool(out and out[-1]) + [write_interlude(r), ""]
        elif r[0] == "screen":
            s = r[1]
            out.append("[" + " | ".join(["screen"] + [f"name {s['name']}"] * bool(s["name"]) + ([f"appears {clock(s['appears'])}"] if s["appears"] is not None else [])
                                        + [f"count {s['count']} {s['unit']}"] * bool(s["count"])
                                        + [f"sound {s['sound']}"] * (s["sound"] != "none")
                                        + [f"pin {s['pin']} {'-' if s['offset'] < 0 else '+'}{clock(abs(s['offset']))}"] * bool(s["pin"])
                                        + [f"before {s['before']}"] * bool(s["before"]) + list(s["other"])) + "]")
        elif r[0] == "note":
            out.append(r[1])
        elif out and out[-1]:                           # never two blank lines in a row
            out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def screens(rows):
    """Row numbers of the lines on each screen, and of the interludes after each: {screen number: [row]}. -1: before the first."""
    out, between = [[]], {}
    for i, r in enumerate(rows):
        if r[0] == "line":
            out[-1].append(i)
        elif r[0] not in ("note", "screen"):
            if out[-1]:
                out.append([])
            if r[0] == "interlude":
                # out ends with an empty list for the next screen, so the last full one is number len(out) - 2; -1 before the first
                between.setdefault(len(out) - 2, []).append(i)
    return [s for s in out if s], between


def place_kinds(rows):
    """The first card before the lyrics is the Title Card, and the last one after them the Outro Card."""
    shown, between = screens(rows)
    for r in rows:
        if r[0] == "interlude": r[3]["kind"] = ""
    # between is a dict: -1 is its key for the cards before the first screen, not a count from the end
    if shown and between.get(-1): rows[between[-1][0]][3]["kind"] = "title"
    if shown and between.get(len(shown) - 1): rows[between[len(shown) - 1][-1]][3]["kind"] = "outro"
    return rows


def start(rows):
    """Where the karaoke starts in the song, in hundredths: at the Title Card. Without one, at the beginning.
    In files edited by hand something may be earlier than that card. Then it starts there, so nothing is lost."""
    if not any(r[0] == "interlude" and r[3]["kind"] == "title" for r in rows): return 0
    return max(0, min([r[2] for r in rows if r[0] == "interlude"] + [t for r in rows if r[0] == "line" for w in r[1] for _, t in w if t is not None]))


def end(rows, length):
    """Where the karaoke ends in the song, in hundredths: when the Outro Card ends, if that is set. Otherwise at the end of the song, which is this long.
    Never before that card comes up or the last word is sung. An end after the song's own is left to build.silences()."""
    ends = next((r[3]["until"] for r in rows if r[0] == "interlude" and r[3]["kind"] == "outro"), None)
    if ends is None: return length
    return min(length, max([ends] + [r[2] for r in rows if r[0] == "interlude"] + [t for r in rows if r[0] == "line" for w in r[1] for _, t in w if t is not None]))


def pitch(rows):
    """The note of the Pitch Pipe, which is a setting of the Title Card. None: it is off, or there is no such card."""
    return next((r[3]["pitch"] for r in rows if r[0] == "interlude" and r[3]["kind"] == "title"), None)


def gap(rows):
    """The Pitch Pipe Gap: from the end of that note to the first word, or to the first click if the count-in before it has a sound, in hundredths. See counting.heard(). None: the note plays at the very start."""
    return next((r[3]["gap"] for r in rows if r[0] == "interlude" and r[3]["kind"] == "title" and r[3]["pitch"] is not None), None)


def volume(rows):
    """The Pitch Pipe Volume of this project, 0 to 100. None: the one from the App Settings."""
    return next((r[3]["volume"] for r in rows if r[0] == "interlude" and r[3]["kind"] == "title" and r[3]["pitch"] is not None), None)


def from_start(rows):
    """The same rows with all times counted from start(), as in the finished files. The words kept from before a pin stay as they are."""
    by = start(rows)
    if not by: return rows
    less = lambda t: None if t is None else t - by
    def moved(r):
        """One row, that much earlier."""
        if r[0] == "line": return ("line", [[[text, less(t)] for text, t in w] for w in r[1]])
        if r[0] == "interlude": return (*r[:2], r[2] - by, {**r[3], "until": less(r[3]["until"])})
        return ("screen", {**r[1], "appears": less(r[1]["appears"])}) if r[0] == "screen" else r
    return [moved(r) for r in rows]


def screen_rows(rows):
    """The row with each screen's settings: {screen number: row}. Screens without one are PLAIN."""
    out = {}
    for n, s in enumerate(screens(rows)[0]):
        i = s[0] - 1
        while i >= 0 and rows[i][0] in ("note", "screen") and n not in out:
            if rows[i][0] == "screen":
                out[n] = i
            i -= 1
    return out


def set_screen(rows, n, **new):
    """Change the settings of screen n."""
    i, first = screen_rows(rows).get(n), screens(rows)[0][n][0]
    settings = {**(rows[i][1] if i is not None else PLAIN), **new}
    if i is not None:
        del rows[i]
        first -= 1
    # a screen with nothing set gets no settings row; the unit doesn't count for that, as it means nothing without a count
    if {**settings, "unit": "beats"} != PLAIN:
        rows.insert(first, ("screen", settings))


# ------------------------------------------------- screens pinned to another one

def content(rows, n):
    """The lines of screen n: [words]."""
    return [rows[i][1] for i in screens(rows)[0][n]]


def pins(rows):
    """[(number of a pinned screen, its settings)]"""
    return [(n, rows[i][1]) for n, i in sorted(screen_rows(rows).items()) if rows[i][1]["pin"]]


def named(rows, name):
    """The number of the screen with this name, or None."""
    return next((n for n, i in sorted(screen_rows(rows).items()) if name and rows[i][1]["name"].casefold() == name.casefold()), None)


def put_lines(rows, new):
    """Give screens other lines: {number: [words]}. They stay between what's before and after them."""
    out, theirs = list(rows), set()
    # the last screen first: its new lines may be more or fewer, and the row numbers of the screens before it must stay right
    for n, s in reversed(list(enumerate(screens(rows)[0]))):
        if n in new:
            notes = [rows[i] for i in range(s[0], s[-1]) if rows[i][0] == "note"]
            lines = [("line", [[list(p) for p in w] for w in l]) for l in new[n]]
            theirs |= {id(p) for l in lines for w in l[1] for p in w}; out[s[0]:s[-1] + 1] = lines + notes
    def times():
        """Every card and syllable of the result, in order: (the syllable if it is one of the new ones, else None; its time)."""
        for r in out:
            if r[0] == "interlude": yield None, r[2]
            for w in r[1] if r[0] == "line" else []:
                for p in w: yield (p if id(p) in theirs else None), p[1]
    high = None
    # from the end back: a new syllable is never later than what comes after it; times that were there already stay
    for p, t in reversed(list(times())):
        if p and high is not None: t = p[1] = min(t, high)
        high = t
    low = 0
    for p, t in times():
        if p: t = p[1] = max(t, low)
        low = max(low, t)
    return out


def pinned(rows):
    """The rows with every pinned screen brought up to date with the one it's pinned to. Only a screen that isn't pinned itself can be followed."""
    new, off = {}, {n for n, _ in pins(rows)}
    for n, s in pins(rows):
        source = named(rows, s["pin"])
        if source is not None and source not in off:
            new[n] = [[[[t, max(0, c + s["offset"])] for t, c in w] for w in l] for l in content(rows, source)]
    return put_lines(rows, new) if new else rows


def offset(lines, source):
    """How much later these lines are sung than the source's: going by the words they share, or else by the first one."""
    a, b = ([(re.sub(r"\W", "", whole(w)).lower(), w[0][1]) for l in x for w in l] for x in (lines, source))
    same = difflib.SequenceMatcher(None, [w for w, _ in a], [w for w, _ in b], False).get_matching_blocks()
    apart = sorted(a[m.a + k][1] - b[m.b + k][1] for m in same for k in range(m.size))
    # the middle one of the sorted differences, so a few words matched in the wrong place don't change it
    return apart[len(apart) // 2] if apart else a[0][1] - b[0][1]


def moved(a, b):
    """How much later all the words of a screen are than they were, or 0 if they didn't all move by the same amount. a, b: its lines before and after."""
    flat = lambda lines: [(j, k, t, c) for j, l in enumerate(lines) for k, w in enumerate(l) for t, c in w]
    a, b = flat(a), flat(b); by = b[0][3] - a[0][3] if a and b else 0
    return by if [(*x[:3], x[3] + by) for x in a] == b else 0


def keep_pins(was, rows):
    """After an edit: the rows with the pinned screens brought along. was: the rows before it. When a word or a line of the screen they follow
    moves, they get the same correction. When all of that screen moves, they stay where they are: when a screen starts is its own.
    A pinned screen may be moved as a whole;
    anything else done to it, or a screen that others follow going away, isn't possible. Returns (rows, why not)."""
    old, now = pins(was), pins(rows)
    if len(old) != len(now): return rows, f"That screen is pinned to {old[0][1]['pin'] if len({s['pin'] for _, s in old}) == 1 else 'another one'}. {UNPIN}"
    if reason := lost(was, rows): return rows, reason
    rows = list(rows)
    for (_, had), (m, own) in zip(old, now):
        a, b = named(was, had["pin"]), named(rows, own["pin"])
        if None in (a, b) or had["offset"] != own["offset"]: continue       # another offset: this was done already, see Editor.settle()
        if by := moved(content(was, a), content(rows, b)): set_screen(rows, m, offset=own["offset"] - by)
    for (n, _), (m, own) in zip(old, pins(rows)):
        a, b = content(was, n), content(rows, m)
        if a == b or b == content(pinned(rows), m): continue
        by = moved(a, b)
        if not by: return rows, f"Those words are pinned to {own['pin']}. Edit them there, or set Pin Lyrics To to None."
        set_screen(rows, m, offset=own["offset"] + by)
    return pinned(rows), None


def shift_settings(rows, first, by):
    """Everything with a time (words, syllables and cards, counted from 0) from number `first` to the end was moved by `by`. Move along
    what the screens hold themselves:
    - a set Appears, and the words kept from before a pin, of every screen that starts there or later;
    - the offset of a pinned screen, when only it or only the screen it follows has moved.
    After this, pinned() puts the words of every pinned screen where they belong: nothing has to be guessed from the words.
    A pinned screen, or one that others follow, cannot be moved in part. Changes rows. Returns why it cannot be done, or None."""
    shown, at, n = screens(rows)[0], [], 0
    for r in rows:                                      # the number of each row's first timed thing
        at.append(n); n += sum(map(len, r[1])) if r[0] == "line" else r[0] == "interlude"
    def side(m):                                        # where screen m is: all of it moved, none of it, or only its last lines
        """Where screen m is, seen from where the move starts: 'after' if all of it moved, 'before' if none of it, 'cut' if only its end did."""
        end = at[shown[m][-1]] + sum(map(len, rows[shown[m][-1]][1]))
        return "after" if at[shown[m][0]] >= first else "before" if end <= first else "cut"
    settings, off = screen_rows(rows), {m for m, _ in pins(rows)}
    for m, s in pins(rows):
        source = named(rows, s["pin"])
        if source is None or source in off: continue    # it follows nothing: see pinned()
        if side(m) == "cut": return f"Screen {m + 1} is pinned to {s['pin']}, so it only moves as a whole. Start from its first line."
        if side(source) == "cut": return f"Screen {m + 1} is pinned to {s['pin']}, and {s['pin']} would only move in part. Start from the first line of {s['pin']}."
        apart = {("before", "after"): -by, ("after", "before"): by}.get((side(m), side(source)))       # both moved, or neither: still as far apart
        if apart: rows[settings[m]] = ("screen", {**s, "offset": s["offset"] + apart})
    for m, i in settings.items():
        s = rows[i][1]
        if side(m) != "after": continue
        new = {"appears": max(0, s["appears"] + by)} if s["appears"] is not None else {}
        if s["before"]: new["before"] = hide([[[[t, c if c is None else max(0, c + by)] for t, c in w] for w in l] for l in unhide(s["before"])])
        if new: rows[i] = ("screen", {**s, **new})


UNPIN = "Set Pin Lyrics To to None first."


def lost(was, rows):
    """Would a screen that others are pinned to be gone, or cut in two, or joined with another?"""
    for name in dict.fromkeys(s["pin"] for _, s in pins(rows)):
        a, b = named(was, name), named(rows, name); follow = [str(n + 1) for n, s in pins(rows) if s["pin"].casefold() == name.casefold()]
        size = lambda x, n: sum(map(len, content(x, n)))
        if a is not None and (b is None or len(screens(was)[0]) != len(screens(rows)[0]) and size(was, a) != size(rows, b)):
            return f"Screen{'s' * (len(follow) > 1)} {', '.join(follow)} {'are' if len(follow) > 1 else 'is'} pinned to {name}, so it has to keep its name and stay one screen."


def place_cards(rows, title, outro, length):
    """Freshly timed lyrics -> the same with a Title Card, an Intro, Interludes, count-ins and an Outro Card.
    title, outro: {"text", "mp4", "mp3g"}, or None to leave it out. length of the song."""
    out = list(rows)
    shown, _ = screens(out)
    said = lambda i: re.sub(r"[^a-z]", "", "".join(t for w in out[i][1] for t, _ in w).lower())
    first, last = out[shown[0][0]][1][0][0][1], out[shown[-1][-1]][1][-1][-1][1]
    new, counts = [], {}
    for n, (a, b) in enumerate(zip(shown, shown[1:])):
        end, start = out[a[-1]][1][-1][-1][1], out[b[0]][1][0][0][1]
        repeats = all(said(i) == said(a[-1]) for i in b)                    # only the last line again
        if start - end > LONG_GAP:
            new.append((a[-1] + 1, interlude("Interlude", end + CARD_AFTER)))
        if start - end > LONG_GAP or start - end > COUNT_GAP and not repeats:
            counts[n + 1] = 4
    front = []
    if title:
        front.append(interlude(title["text"], 0, mp4=title["mp4"], mp3g=title["mp3g"]))
        counts[0] = 4
    # with 10 s or more before the first word there is an Intro card: up at 10 s, or 5 s before that word if that is earlier
    if first >= 1000:
        front.append(interlude("Intro", min(1000, first - 500)))
    if outro:
        # the usual wait after the last word, or half of what is left of the song if that is less, but never under 1 s
        at = last + min(CARD_AFTER, max(100, (length - last) // 2))
        out.append(interlude(outro["text"], at, mp4=outro["mp4"], mp3g=outro["mp3g"]))
    for at, row in reversed(new):
        out.insert(at, row)
    for n, count in counts.items():
        set_screen(out, n, count=count)
    top = next((i for i, r in enumerate(out) if r[0] != "note"), 0)
    out[top:top] = front
    return out


# ------------------------------------------------- the size characters, and card text

def marks(text):
    """The _ and ^ in front of a line's first word."""
    # size characters only count with something else after them: a word of nothing but _ and ^ is left as it is
    return re.match(r"(?:[_^]+(?=[^_^]))?", text)[0]


def bare(text):
    """A line's first word without the _ and ^ in front of it."""
    return text[len(marks(text)):]


def scale(marked):
    """How much bigger or smaller those make the line. They add up, so ^_ changes nothing."""
    return STEP ** (marked.count("^") - marked.count("_"))


def fill(text, about):
    """Card text with its placeholders filled in. A paragraph with nothing but empty ones is left out."""
    before, text, after = ends(text); out = []
    for part in re.split(r"\n[ \t]*\n", text):
        names = [n for n in re.findall(r"\{(\w+)\}", part) if n in about]
        if not names or any(about[n] for n in names):
            out.append(re.sub(r"\{(\w+)\}", lambda m: about.get(m[1], m[0]), part))
    return "\n" * before + "\n\n".join(out) + "\n" * after if out else ""


# ------------------------------------------------- words and screens, apart and together

class Drift(Exception):
    """A screens file doesn't have the same words as words.txt."""
    def __init__(self, at, there, wanted):
        """at: the number of the first word that isn't the same, counted from 1. there: that word in the screens file. wanted: the one in words.txt.
        Either is None where its file has no more words."""
        self.at, self.there, self.wanted = at, there, wanted
        super().__init__(f"There are only {at - 1} words there, and more in words.txt. The next one is \"{wanted}\"." if there is None else
                         f"Word {at} is \"{there}\" there, but words.txt has no more words." if wanted is None else
                         f"Word {at} is \"{there}\" there, but \"{wanted}\" in words.txt.")


def whole(word):
    """A word's text in one piece: its syllables put together, without size characters."""
    return bare("".join(t for t, _ in word))


def sung(lines):
    """The words of these lines the way they are sung, to compare them: without line ends, capitals and punctuation."""
    return [w for w in (re.sub(r"\W", "", whole(w)).casefold() for l in lines for w in l) if w]


def tidy_marks(rows):
    """Only a line's first word can carry size characters."""
    for r in rows:
        for w in r[1][1:] if r[0] == "line" else []:
            w[0][0] = bare(w[0][0])


def split(rows):
    """Rows -> (text of words.txt, text of the screens file)."""
    out, now, before = list(WORDS_HEAD), [], None
    def end():
        if now: out.append(" ".join(now)); now.clear()
    for r in rows:
        if r[0] == "line":
            for w in r[1]:
                if len(now) == 10 or before is not None and w[0][1] - before > 150: end()       # just to keep it readable
                now.append("|".join(f"{bare(t) if not j else t}@{clock(c)}" for j, (t, c) in enumerate(w)))
                before = w[-1][1]
        elif r[0] == "interlude":
            end(); out += ["", write_interlude(r), ""]
        elif r[0] == "note":
            end(); out.append(r[1])
    end()
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip("\n") + "\n"
    return text, write_screens(*layout(rows))


def layout(rows):
    """(words, {number of the first word of each line: (2 if it starts a screen, or 1; the screen's settings or None; size characters)})"""
    words, breaks, starts, settings = [], {}, True, None
    for r in rows:
        if r[0] == "screen":
            settings = r[1]
        elif r[0] == "line":
            breaks[len(words)] = (1 + starts, settings, marks(r[1][0][0][0]))
            words += [whole(w) for w in r[1]]
            starts, settings = False, None
        elif r[0] != "note":
            starts = True
    return words, breaks


def write_screens(words, breaks):
    """What layout() gives -> the text of a screens file:
    every line on a line of its own, an empty line before each new screen, and a screen's settings above it."""
    out, at = list(SCREENS_HEAD), sorted(breaks)
    for a, b in zip(at, at[1:] + [len(words)]):
        kind, settings, size = breaks[a]
        if kind == 2: out.append("")
        if settings: out += dump([("screen", settings)]).splitlines()
        out.append(size + " ".join(words[a:b]))
    return "\n".join(out) + "\n"


def read_screens(text):
    """The text of a screens file -> the same as layout()."""
    words, breaks, starts, settings = [], {}, True, None
    for row in text.lstrip("\ufeff").splitlines():
        row = row.strip()
        if row.startswith("#"): continue
        if not row: starts = True
        elif m := SCREEN.fullmatch(row): settings = read_settings(PLAIN, m[1])
        else:
            size = marks(row.split()[0])
            breaks[len(words)] = (1 + starts, settings, size)
            words += row[len(size):].split(); starts, settings = False, None
    return words, breaks


def read_words(text):
    """The text of words.txt -> [("word", word) or a card or a note]."""
    out = []
    for r in parse(text)[0]:
        if r[0] == "line":
            for w in r[1]:
                w[0][0] = bare(w[0][0]); out.append(("word", w))
        elif r[0] == "interlude" or r[0] == "note" and r[1] not in WORDS_HEAD:
            out.append(r)
    return out


def join(words_text, screens_text):
    """The rows of a song. Drift if the two don't have the same words."""
    things, (there, breaks) = read_words(words_text), read_screens(screens_text)
    wanted = [whole(x[1]) for x in things if x[0] == "word"]
    for i in range(max(len(there), len(wanted))):
        a, b = there[i] if i < len(there) else None, wanted[i] if i < len(wanted) else None
        if a != b: raise Drift(i + 1, a, b)
    rows, line, later, i = [], None, [], 0
    for x in things:
        if x[0] == "word":
            if i in breaks or line is None:
                kind, settings, size = breaks.get(i, (2, None, ""))
                rows += later; later = []
                if kind == 2: rows.append(("blank",))
                if settings: rows.append(("screen", settings))
                line = []; rows.append(("line", line))
                x[1][0][0] = size + x[1][0][0]
            line.append(x[1]); i += 1
        elif x[0] == "note":
            later.append(x)                             # a note never cuts a line in two
        else:
            rows += later + [x]; later, line = [], None
    # written out and read back in: that tidies the blank rows and marks the Title and Outro Card
    return parse(dump(rows + later))[0]


def relay(words, breaks, new, hint=None):
    """Lay out new words the way the old ones were: every break stays where it can. hint: the breaks of another layout
    of the new words, to go by where words were added."""
    hint, found, out = hint or {}, {}, {}
    same = lambda x, y: next((i for i, (a, b) in enumerate(zip(x, y)) if a != b), min(len(x), len(y)))
    top = same(words, new); end = same(words[top:][::-1], new[top:][::-1])         # a chorus comes back: only look where something changed
    found.update((k, k) for k in range(top)); found.update((len(new) - k, len(words) - k) for k in range(1, end + 1))
    for tag, a, b, c, d in difflib.SequenceMatcher(None, words[top:len(words) - end], new[top:len(new) - end], False).get_opcodes():
        if tag in ("equal", "replace"):
            found.update((top + c + k, top + a + k) for k in range(min(b - a, d - c)))
    last, added = -1, []
    for j in range(len(new)):
        if j not in found:
            added.append(j); continue
        k = found[j]
        passed = [breaks[x] for x in range(last + 1, k + 1) if x in breaks]
        # the old breaks up to this word become one: a new screen if any of them was, the last settings among them, the last one's size
        best = (max(p[0] for p in passed), next((p[1] for p in reversed(passed) if p[1]), None), passed[-1][2]) if passed else None
        for x in added:
            if x in hint: out[x] = (hint[x][0], None, hint[x][2])
        if best and added and added[0] in hint and j not in hint: out[added[0]] = best      # they now start that line
        elif best: out[j] = best
        elif added and j in hint: out[j] = (hint[j][0], None, hint[j][2])
        last, added = k, []
    for x in added:
        if x in hint: out[x] = (hint[x][0], None, hint[x][2])
    if new: out[0] = (2, *out.get(0, (2, None, ""))[1:])
    return new, out


def relay_screens(words, breaks, was, rows):
    """The same after pinned screens were brought along: screen by screen, because their words are likely to be all over the song.
    was, rows: the song before and after, with the same screens."""
    hint, new, out, a = layout(rows)[1], [], {}, 0
    for n in range(len(screens(was)[0])):
        old, now = ([whole(w) for l in content(x, n) for w in l] for x in (was, rows)); b = len(new)
        mine = {k - a: v for k, v in breaks.items() if a <= k < a + len(old)}
        if old != now:
            top, mine = mine.get(0), relay(old, mine, now, {k - b: v for k, v in hint.items() if b <= k < b + len(now)})[1]
            mine.pop(0)
            if top: mine[0] = top
        out.update((k + b, v) for k, v in mine.items()); a += len(old); new += now
    return new, out
