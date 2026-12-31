"""How big the lyrics can be. One size for the whole song, for each version: the largest at which every screen fits."""
from functools import lru_cache

from . import cdg, lyricfile as lf

NAMES = {"mp4": "MP4", "mp3g": "MP3+G"}
MAXIMUM_LINES = {"mp4": 15, "mp3g": 15}                 # on one screen or card, as it is shown: a long line that wraps counts as 2 or more
RANGE = {"mp4": (30, 72), "mp3g": (10, 26)}             # what the app picks from by itself
LIMIT = {"mp4": 36, "mp3g": 14}                         # smaller is hard to read
USUAL = {"mp4": 54}                                     # the MP4 only gets bigger than this while no extra line has to wrap
BOX = {"mp4": (1220, 660), "mp3g": (cdg.TEXT_BOX[2] - cdg.TEXT_BOX[0], cdg.TEXT_BOX[3] - cdg.TEXT_BOX[1])}
EM = 0.895                                              # the MP4's sizes are the height of a row, not of the letters


def ticks(count):
    """The row a count-in adds above a screen's lines, or none."""
    return (("", ("◆",) * count),) if count else ()


def pixels(kind, size, marked):
    """The size of one line: the size of the lyrics, made bigger or smaller by the line's size characters. The same for both versions:
    kind is not used."""
    return size * lf.scale(marked)


@lru_cache(None)
def width(text, px):
    """How wide text is in pixels at this font size, as cdg.py measures it, for both versions.
    Remembered, as the same words are measured again and again."""
    return cdg.text_width(text, px)


def rows(kind, size, line):
    """How many rows a line needs, and how high they are. (None, height) if a word is wider than the screen. line: (size characters, words)"""
    marked, words = line
    px = max(9 if kind == "mp3g" else 1, round(pixels(kind, size, marked) * (EM if kind == "mp4" else 1)))
    space, n, used, room = max(3, width(" ", px)), 1, 0, BOX[kind][0]
    for w in words:
        wide = width(w, px)
        if wide > room: return None, round(px * 1.16)
        if used and used + space + wide > room: n, used = n + 1, 0
        used += wide + space * bool(used)
    return n, round(px * 1.16)


def count_lines(kind, size, lines):
    """How many lines a screen has when it is shown, with the wrapping. A word that is too wide doesn't add any: that is pointed out by itself."""
    return sum(rows(kind, size, l)[0] or 1 for l in lines)


@lru_cache(None)
def count_card_lines(kind, size, text):
    """The same for a card, whose text is made smaller first if it doesn't fit. text: with its placeholders filled in."""
    lines = card_lines(text)
    if kind == "mp4": return count_lines(kind, fit_card(size, lines), lines)
    screen = cdg.Screen(0, 0, [[[cdg.Piece(w, None, lf.scale(marked))] for w in words if w] for marked, words in lines])
    fits = next(filter(None, (cdg.arrange(screen, cdg.TEXT_BOX, z) for z in range(size, 5, -1))), None)
    return len(fits[0]) if fits else count_lines(kind, 6, lines)


def misfits(kind, size, lines):
    """Which of a screen's lines don't fit at this size: numbers. All of them if it's the height."""
    need = [rows(kind, size, l) for l in lines]
    wide = [i for i, (n, _) in enumerate(need) if n is None]
    if wide: return wide
    return list(range(len(lines))) if sum(n * h for n, h in need) > BOX[kind][1] else []


@lru_cache(None)
def largest(kind, lines):
    """The largest size at which this screen fits."""
    low, high = RANGE[kind]
    size = next((z for z in range(high, low, -1) if not misfits(kind, z, lines)), low)
    usual = USUAL.get(kind)
    if usual and size > usual:
        count = lambda z: sum(rows(kind, z, l)[0] for l in lines)
        size = next(z for z in range(size, usual - 1, -1) if count(z) <= count(usual))
    return size


def automatic(kind, screens):
    """(the size that fits every screen, the number of the screen that keeps it from being bigger, or None)"""
    each = [largest(kind, s) for s in screens]
    size = min(each)
    return size, None if size == RANGE[kind][1] else each.index(size)


def look(kind, size, screens):
    """{(screen, line): "small" or "big"} for the lines that are too small to read or don't fit."""
    out = {}
    for n, lines in enumerate(screens):
        big = misfits(kind, size, lines)
        counts = set(lines[0][1]) == {"◆"}              # the count-in isn't one of the lyrics
        for i, (marked, _) in enumerate(lines[counts:]):
            if i + counts in big or big and counts and big == [0]: out[n, i] = "big"
            elif pixels(kind, size, marked) < LIMIT[kind] - 0.01: out[n, i] = "small"
    return out


def card_lines(text):
    """A card's text as the lines that rows() wants."""
    return [(lf.marks(l), tuple(lf.bare(l).split()) or ("",)) for l in text.split("\n")]


def fit_card(size, lines):
    """The size for a card in the MP4: the project's, or smaller if it doesn't fit."""
    return next((z for z in range(size, 9, -1) if not misfits("mp4", z, tuple(lines))), 10)
