"""Make the MP3+G (.mp3 + .cdg, zipped): cdg.py JOB.json   (written by build.py)

How the picture works
---------------------
CD+G gives us 300 packets a second, each painting one 6x12 tile, on a 300x216
screen with 16 colors. Repainting a full screen takes seconds, so we hide it:
while one screen is being sung, the next one is drawn invisibly, and the
screen change is just a new palette (2 packets).

* A pixel of the screen you see is one of 5 levels: background, the edge or
  the solid part of a letter, and both of those again once it has lit up.
  The edge is halfway between the letter and the background, and smooths it.
* Nothing on the hidden screen has lit up yet, so it needs only 3 levels.
* 5 x 3 = 15, so there is a palette slot for every combination of the two.
* When a screen is over, all of it has lit up. The 6 slots of its unlit words
  are free by then, and become those of the next screen's lit words.
* A packet flips (XORs) the slots of the pixels in one tile in two ways at
  most. step() finds the fewest packets that bring a tile where it should be.
* A card with a picture uses all 16 colors at once, so nothing can be hidden
  behind it. It's drawn in the open, and so is the screen after it.
"""
import itertools
import json
import random
import subprocess
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import images


def find_font(*names):
    """The first of these fonts this computer has. Pillow looks in the system's own font folders."""
    for name in names:
        try:
            return ImageFont.truetype(name, 20).path
        except OSError:
            pass
    sys.exit("None of these fonts is installed: " + ", ".join(names))


FONT = find_font("arialbd.ttf", "Arial Bold.ttf", "Arimo-Bold.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf")
FALLBACK_FONT = find_font("seguisym.ttf", "Apple Symbols.ttf", "DejaVuSans.ttf", "FreeSans.ttf", FONT)  # for symbols such as the diamond

W, H, TW, TH = 300, 216, 6, 12
PPS = 300  # packets per second
# Real players hide the outermost ring of tiles.
TEXT_BOX = (8, 13, 292, 204)    # lyrics: nearly everything a player shows
CARD_SIZE = 17                  # text this small is not made smaller when there is no time to draw it
EDGE, SOLID = 64, 191           # how covered (0-255) a pixel must be to count as either
INPLACE = 40                    # tiles; smaller changes are made on the screen you see

CMD, MEMORY, BORDER, XOR_TILE, CLUT_LOW, CLUT_HIGH = 9, 1, 2, 38, 30, 31


# ----------------------------------------------------------------- the screens

@dataclass
class Piece:
    """Text that lights up at one moment. start=None: lit from the beginning."""
    text: str
    start: float | None
    scale: float


@dataclass
class Screen:
    """One screen: what is shown from start to end, in seconds, and the picture behind it if it is a card with one.
    draw_screen() fills in level, when and size."""
    start: float
    end: float
    lines: list  # line -> word -> [Piece]
    graphic: str | None = None      # the picture behind the words
    level: np.ndarray | None = None     # every pixel: 0 background, 1 edge, 2 solid
    when: np.ndarray | None = None      # when it lights up; -1: lit from the beginning, inf: never
    size: int = 0
    limit: int = 0  # the biggest its text may be; lowered when there is no time to draw that
    plain: bool = False    # no smoothing: there is no time for that either
    wipe: bool = False     # clear everything and draw this screen in the open


def read(shown):
    """The screens as build.py's lay_out() gives them."""
    screens = [Screen(a / 100, b / 100, [[[Piece(t, None if c is None else c / 100, scale) for t, c in w] for w in words if w[0][0]]
                                         for scale, words in lines]) for a, b, lines in shown]
    screens.sort(key=lambda s: s.start)
    for a, b in zip(screens, screens[1:]):
        if a.end > b.start + 0.001:
            print(f"  note: overlapping screens at {b.start:.2f}s; the later one wins")
            a.end = b.start
    return screens


# --------------------------------------------------------------------- drawing

_fonts, _has = {}, {}


def font(name, size):
    """A font file at one size. Loaded once and kept, as the same few are asked for all the time."""
    if (name, size) not in _fonts:
        _fonts[name, size] = ImageFont.truetype(name, size)
    return _fonts[name, size]


def font_for(char, size):
    """The font to draw one character with: the usual one, or the one for symbols when the usual one doesn't have it. That is found by drawing it:
    a missing character comes out the same as one that no font has."""
    if char not in _has:
        f = font(FONT, 40)
        _has[char] = char.isspace() or bytes(f.getmask(char)) != bytes(f.getmask("\uffff"))
    return font(FONT if _has[char] else FALLBACK_FONT, size)


def runs(text, size):
    """Split text so each part uses a font that has its characters."""
    out = []
    for c in text:
        f = font_for(c, size)
        if out and out[-1][1] is f:
            out[-1][0] += c
        else:
            out.append([c, f])
    return out


def text_width(text, size):
    """How wide text is at this font size, in pixels.
    Each part that has its own font is rounded by itself, just as draw_screen() moves along when it draws."""
    return sum(round(f.getlength(t)) for t, f in runs(text, size))


def px(piece, size):
    """The font size of a piece on a screen whose size this is: bigger or smaller by its own scale, and never under 9 pixels."""
    return max(9, round(size * piece.scale))


def word_width(word, size):
    """How wide a word is in pixels. A word is a list of pieces, each at its own font size."""
    return sum(text_width(p.text, px(p, size)) for p in word)


def gap(word, size):
    """The space before a word, in pixels: a space at the font size of its first piece, and at least 3."""
    return max(3, text_width(" ", px(word[0], size)))


def wrap(line, size, width):
    """Break a line into as few rows as fit, keeping the rows even."""
    widths = [word_width(w, size) for w in line]

    def fill(limit):
        """The line's words in rows of at most this many pixels, each filled up before the next one starts.
        A word wider than that gets a row to itself."""
        rows, used = [[]], 0
        for w, ww in zip(line, widths):
            extra = ww + (gap(w, size) if rows[-1] else 0)
            if rows[-1] and used + extra > limit:
                rows.append([])
                used, extra = 0, ww
            rows[-1].append(w)
            used += extra
        return rows

    if not line:
        return [[]]
    if max(widths) > width:
        return None
    best = fill(width)
    # narrow the limit 4 pixels at a time for as long as that takes no more rows: the narrowest gives the most even rows
    for limit in range(width, max(widths) - 1, -4):
        rows = fill(limit)
        if len(rows) > len(best):
            break
        best = rows
    return best


def arrange(screen, box, size):
    """Rows and their heights at one size, or None if they don't fit."""
    rows = []
    for line in screen.lines:
        wrapped = wrap(line, size, box[2] - box[0])
        if wrapped is None:
            return None
        rows += wrapped
    heights = [max(round(px(p, size) * 1.16) for w in r for p in w) if r
               else size // 2 for r in rows]
    return (rows, heights) if sum(heights) <= box[3] - box[1] else None


def layout(screen, box):
    """Pick the largest size at which everything fits; return rows with positions."""
    x0, y0, x1, y1 = box
    fits = {z: a for z in range(6, screen.limit + 1) if (a := arrange(screen, box, z))}
    if not fits:
        first = " ".join("".join(p.text for p in w) for w in next(filter(None, screen.lines), []))
        raise SystemExit(f'The MP3+G has no room for all of the text that starts with "{first}".')
    size = max(fits)
    rows, heights = fits[size]
    screen.size = size
    y = y0 + (y1 - y0 - sum(heights)) // 2
    placed = []
    for row, height in zip(rows, heights):
        if row:
            width = sum(word_width(w, size) for w in row) + sum(gap(w, size) for w in row[1:])
            x = (x0 + x1 - width) // 2
            for i, word in enumerate(row):
                x += gap(word, size) if i else 0
                for piece in word:
                    placed.append((piece, x, y))
                    x += text_width(piece.text, px(piece, size))
        y += height
    return placed


def draw_screen(screen):
    """Lay out a screen's text and draw it: fills in its level and when for every pixel.
    Where two letters touch, a pixel goes with the one that covers it most. Text timed at or after the screen's end never lights up."""
    level, when, best = np.zeros((H, W), np.uint8), np.full((H, W), np.inf), np.zeros((H, W), np.uint8)
    for piece, x, y in layout(screen, TEXT_BOX):
        image = Image.new("L", (W, H))
        draw = ImageDraw.Draw(image)
        size = px(piece, screen.size)
        baseline = y + round(size * 0.93)
        for text, f in runs(piece.text, size):
            draw.text((x, baseline), text, fill=255, font=f, anchor="ls")
            x += round(f.getlength(text))
        cover = np.array(image)
        mine = cover > best                                    # neighboring letters can touch
        when[mine] = -1 if piece.start is None else piece.start if piece.start < screen.end else np.inf
        best = np.maximum(best, cover)
    # without smoothing both limits are 128: the next line turns all of these solid, so no pixel is left as an edge
    level[best > (128 if screen.plain else EDGE)] = 1
    level[best > (128 if screen.plain else SOLID)] = 2
    when[level == 0] = np.inf
    screen.level, screen.when = level, when


# ----------------------------------------------------------------- the palette

def shades(colors):
    """The color of each of the 5 levels."""
    back, unsung, sung = (tuple(colors[k]) for k in ("background", "unsung", "sung"))
    def halfway(c):                                            # half the light, which is not half the number
        return tuple(round(15 * (((a / 15) ** 2.2 + (b / 15) ** 2.2) / 2) ** (1 / 2.2)) for a, b in zip(c, back))
    return [back, halfway(unsung), unsung, halfway(sung), sung]


def palette(colors):
    """16 colors -> the 2 packets that show them."""
    # a color's 12 bits go into two bytes of 6 bits each: red with the top half of green, then the rest of green with blue
    return [packet(instruction, [n for r, g, b in colors[first:first + 8] for n in (r << 2 | g >> 2, (g & 3) << 4 | b)])
            for instruction, first in ((CLUT_LOW, 0), (CLUT_HIGH, 8))]


# --------------------------------------------------------------------- packets

def packet(instruction, data):
    """One packet of 24 bytes: the CD+G mark, the instruction, and its data filled up to 16 bytes with zeroes.
    The bytes for error checking stay zero."""
    data = bytes(data)
    return bytes((CMD, instruction, 0, 0)) + data.ljust(16, b"\0") + b"\0\0\0\0"


def need(changes, _known={}):
    """The fewest packets that make these changes (slot XOR slot) in one tile. Every packet can halve the differences."""
    key = frozenset(changes)
    if key not in _known:
        first = next(iter(key), 0)
        basis = []
        for x in (k ^ first for k in key):
            for b in basis:
                # take out of x what the differences kept so far can already make; what is left, if anything, is new
                x = min(x, x ^ b)
            if x:
                basis.append(x)
        # no change at all takes no packet; the same change for every pixel still takes one, though there are no differences to halve
        _known[key] = 0 if key <= {0} else max(1, len(basis))
    return _known[key]


def moves(key, _known={}):
    """Every packet that brings these changes one packet closer: (the changes that get its second color, first color, second color)."""
    if key not in _known:
        best = {}
        for f in range(16):
            # one way to split the changes in two: those with an odd number of the bits that f picks get the second color
            ones = frozenset(k for k in key if bin(k & f).count("1") & 1)
            for c0 in range(16):
                for c1 in range(16):
                    if (ones, c0, c1) not in best and need({k ^ (c1 if k in ones else c0) for k in key}) < need(key):
                        best[ones, c0, c1] = True
        _known[key] = list(best)
    return _known[key]


def by_tile(a):
    """A screen-sized array as one row for each tile, holding its 72 pixels. The tiles go from left to right, top row first."""
    return a.reshape(H // TH, TH, W // TW, TW).swapaxes(1, 2).reshape(-1, TH * TW)


def groups(*pictures):
    """The combinations of levels that occur in each tile -> how many tiles have exactly those."""
    code = np.zeros((H, W), np.int64)
    for p in pictures:
        code = code * 5 + p
    tiles = by_tile(code)
    # leave out the tiles that are background all over in every one of the pictures
    tiles = tiles[(tiles != tiles[:, :1]).any(1) | (tiles[:, 0] > 0)]
    out = Counter(frozenset(t.tolist()) for t in tiles)
    split = lambda c: tuple(c // 5 ** n % 5 for n in reversed(range(len(pictures))))
    return [([split(c) for c in key], count) for key, count in out.items()]


def touched(a):
    """The tiles with something in them, from the top down."""
    return [(int(c), int(r)) for r, c in np.argwhere(by_tile(a).any(1).reshape(H // TH, W // TW))]


def box(tile):
    """Where one tile's pixels are in a screen-sized array, to use as an index. tile: (column, row)."""
    return np.s_[tile[1] * TH:tile[1] * TH + TH, tile[0] * TW:tile[0] * TW + TW]


class Disc:
    """The packets so far, and what they did to the screen."""

    def __init__(self, colors):
        """Start with an empty screen: memory and border cleared, and all 16 slots the background color, so nothing shows. colors:
        the background, unsung and sung colors, each 0 to 15 for red, green and blue."""
        self.shades = shades(colors)
        self.packets = [packet(MEMORY, [0, i]) for i in range(16)] + [packet(BORDER, [0])]
        self.shown = [self.shades[0]] * 16
        self.packets += palette(self.shown)
        self.clean()
        self.late_words, self.late_screens, self.saved = [], [], {}
        self.known, self.behind, self.open = {}, False, False                                 # behind: too late to finish a screen, so the next one starts over
        self.unfinished = []                                                # pictures: (start, seconds it was up, seconds needed). open: the last thing was one

    def clean(self):
        """Every pixel is slot 0."""
        self.slots, self.v, self.h = (np.zeros((H, W), np.uint8) for _ in range(3))
        self.map = np.arange(15, dtype=np.uint8).reshape(5, 3)              # [visible level][hidden level] -> slot

    def save(self, i):
        """Remember how everything stands just before screen i is shown, so that back_to(i) can return there."""
        self.saved[i] = (len(self.packets), self.shown, self.slots.copy(), self.v.copy(), self.h.copy(), self.map, len(self.late_words), len(self.late_screens), self.behind, self.open, len(self.unfinished))

    def back_to(self, i):
        """Return to how everything stood at save(i): the packets and the notes about lateness made since are dropped, and later saves are forgotten.
        Used when screens are drawn again because there was no time for them."""
        n, self.shown, slots, v, h, self.map, words, late, self.behind, self.open, pictures = self.saved[i]
        self.slots, self.v, self.h = slots.copy(), v.copy(), h.copy()
        del self.packets[n:], self.late_words[words:], self.late_screens[late:], self.unfinished[pictures:]
        self.saved = {k: x for k, x in self.saved.items() if k <= i}

    def step(self, tile):
        """The next packet that brings a tile where v and h say it should be. False if it's there."""
        at = box(tile)
        have = self.slots[at]
        change = have ^ self.map[self.v[at], self.h[at]]
        if not change.any():
            return False
        ones, c0, c1 = self.best_move(frozenset((have * 16 + change).ravel().tolist()))
        mask = np.isin(change, list(ones))
        self.slots[at] ^= np.where(mask, c1, c0).astype(np.uint8)
        # both colors, the tile's row and column, then a byte for each row of pixels, the leftmost pixel in the highest of its 6 bits
        self.packets.append(packet(XOR_TILE, [c0, c1, tile[1], tile[0]] + (mask @ (1 << np.arange(TW)[::-1])).tolist()))
        return True

    def best_move(self, pairs):
        """pairs: slot * 16 + change, of every pixel in the tile."""
        if (pairs, tuple(self.shown)) not in self.known:
            shown, best = self.shown, None
            todo = [(p >> 4, p & 15) for p in pairs]
            for move in moves(frozenset(d for _, d in todo)):
                ones, c0, c1 = move                            # does it show a color that isn't theirs until the next packet?
                flash = sum((y := x ^ (c1 if d in ones else c0)) != x ^ d and shown[y] != shown[x] and shown[y] != shown[x ^ d] for x, d in todo)
                if best is None or flash < best[0]:
                    best = flash, move
                if not flash:
                    break
            self.known[pairs, tuple(self.shown)] = best[1]
        return self.known[pairs, tuple(self.shown)]

    def lit_slots(self, base, goal, hidden, old):
        """base: the slots of the 3 unlit levels. Give the lit ones the free slots that take the fewest packets."""
        free = [k for k in range(16) if k not in base]
        light = groups(goal, hidden)
        light = [([(a, n) for a, n in s if a in (1, 2)], k) for s, k in light]
        draw = [(s, k) for s, k in groups(goal, old, hidden) if any(o != n for _, o, n in s)]
        base = base.tolist()
        def cost(p):
            """The packets it takes if the free slots are handed out in this order:
            lighting up everything on this screen, plus drawing the next one out of sight. p: the free slots in some order; the first six are used."""
            m = base + [p[:3], p[3:6]]
            return (sum(k * need({m[a][n] ^ m[a + 2][n] for a, n in s} | {0}) for s, k in light if s)
                    + sum(k * need({m[a][o] ^ m[a][n] for a, o, n in s}) for s, k in draw))
        best = None
        for _ in range(3):
            p = random.sample(free, len(free))
            now, better = cost(p), True
            while better:
                better = False
                for i, j in itertools.combinations(range(len(p)), 2):
                    q = p[:]
                    q[i], q[j] = q[j], q[i]
                    if (c := cost(q)) < now:
                        p, now, better = q, c, True
            if best is None or now < best[0]:
                best = now, p
        self.map = np.array(base + [best[1][:3], best[1][3:6]], np.uint8)
        m = self.map.tolist()
        return sum(k * need({m[a][o] ^ m[a][n] for a, o, n in s}) for s, k in draw)


def final(s, flip):
    """The levels of a screen when all of it has lit up. flip: see show()."""
    never = np.isinf(s.when) & (s.level > 0)
    return np.where(s.level == 0, 0, s.level + 2 * (never if flip else ~never)).astype(np.uint8)


def first(s, flip):
    """And when it appears."""
    return np.where(s.level == 0, 0, s.level + 2 * ((s.when != -1) if flip else (s.when == -1))).astype(np.uint8)


def flipped(s):
    """Cards are lit from the beginning. They use the levels the other way around: 1 and 2 lit, 3 and 4 not."""
    lit = s.when[s.level > 0]
    return bool(lit.size and (lit == -1).mean() > 0.5)


def show(disc, screens, i):
    """Everything from the moment screen i appears until the next one does. Returns that next one."""
    s = screens[i]
    flip = flipped(s)
    changes = [i]                                              # screens that differ little follow on the same one
    while (k := changes[-1] + 1) < len(screens):
        n = screens[k]
        if abs(screens[k - 1].end - n.start) > 0.001 or n.wipe or len(touched(final(screens[k - 1], flip) != first(n, flip))) > INPLACE:
            break
        changes.append(k)
    after = screens[k] if k < len(screens) else None
    at, end = round(s.start * PPS), round(screens[k - 1].end * PPS)
    blank = np.zeros((H, W), np.uint8)
    goal = first(s, flip)                                      # what you should see by now
    disc.packets += [bytes(24)] * (at - len(disc.packets))
    if i and len(disc.packets) - at > PPS * 0.1:
        disc.late_screens.append((s, (len(disc.packets) - at) / PPS))
    opened, disc.open = s.wipe or disc.open, False
    if opened or disc.behind:
        # Clear both screens at once and draw this (small) one in the open.
        disc.clean()
        disc.packets.append(packet(MEMORY, [0, 0]))
        old = blank
        disc.behind = False
        base = disc.map[:3]
    else:
        # What is left of the old screen turns into hidden levels, and the hidden one into what you see.
        rest = [0, 3, 4] if (disc.v > 2).any() else [0, 1, 2]
        old = np.where(disc.v > 2, disc.v - 2, disc.v)
        base = disc.map[rest].T
        disc.v, disc.h = disc.h, old.copy()
    hidden = after.level if after and not after.wipe else blank
    if after and not after.wipe:                               # words that look different from the rest come after the change
        hidden = np.where(first(after, flipped(after)) > 2, 0, hidden)
    cost = disc.lit_slots(base, s.level, hidden, old)
    look = [0, 3, 4, 1, 2] if flip else range(5)
    disc.shown = [disc.shades[0]] * 16
    for level, slots in enumerate(disc.map):
        for slot in slots:
            disc.shown[slot] = disc.shades[look[level]]
    disc.packets += palette(disc.shown)

    # Everything you see happen: (when to start, when it should be there, the pixels, their levels then)
    jobs, lighting = [], 0
    state = goal.copy()
    for n in changes:
        c = screens[n]
        if n != i:
            new = first(c, flip)
            mask = by_tile(state != new).any(1)
            mask = np.repeat(np.repeat(mask.reshape(H // TH, W // TW), TH, 0), TW, 1)
            jobs.append((round(c.start * PPS) - len(touched(mask)) // 2, None, mask, new))
            state = new.copy()
        for t in np.unique(c.when[np.isfinite(c.when) & (c.when >= 0)]):
            mask = c.when == t
            new = np.where(mask, c.level + (0 if flip else 2), 0).astype(np.uint8)
            tiles = touched(mask)
            m = disc.map
            packets = sum(need((m[state[b], hidden[b]] ^ m[np.where(mask[b], new[b], state[b]), hidden[b]]).ravel().tolist()) for b in map(box, tiles))
            lighting += packets
            jobs.append((max(round(c.start * PPS) + 3, round(t * PPS) - packets // 2), float(t), mask, new))
            state = np.where(mask, new, state)
    # Before the next change, all of it has to be on one side: light up what never did.
    if (state > 2).any() and ((state == 1) | (state == 2)).any() and after and not after.wipe:
        side = (state > 2) if flip else (state == 1) | (state == 2)
        gone = after.start - screens[k - 1].end > 0.001        # nobody sees it then
        jobs.append((end + 2 if gone else end - 2 * len(touched(side)), None, side, np.where(state > 2, state - 2, state + 2).astype(np.uint8)))
    jobs.sort(key=lambda j: j[0])

    # what you see is put right in two rounds: first the solid parts and what has to go, then the edges too
    fix = [(t, True) for t in touched((goal == 2) | (goal == 4) | (disc.v > 0) & (goal == 0))] + [(t, False) for t in touched(goal > 0)]
    fix = [(t, solid) for t, solid in fix if (disc.v[box(t)] != goal[box(t)]).any()]
    solids = sum(solid for _, solid in fix)
    stop = max(round(after.start * PPS), len(disc.packets)) if after else end
    tight = cost + lighting + len(fix) > stop - len(disc.packets)     # then the edges come after all the letters
    todo = touched(old != hidden)
    if tight:
        todo = [(t, True) for t in todo] + [(t, False) for t in touched(hidden == 1)]
    else:
        todo = [(t, False) for t in todo]
    fix, todo, jobs = fix[::-1], todo[::-1], jobs[::-1]
    now_doing, half = [], None
    dark = after is None or after.start - screens[k - 1].end > 0.001
    black = False
    while True:
        now = len(disc.packets)
        while jobs and jobs[-1][0] <= now:
            _, t, mask, new = jobs.pop()
            goal = np.where(mask, new, goal)
            now_doing.insert(0, (t, touched(mask)[::-1], now))
        if dark and not black and now >= end:
            disc.shown = [disc.shades[0]] * 16
            disc.packets += palette(disc.shown)
            black = True
            continue
        if now >= stop and not now_doing and not jobs and not solids and not half:
            break
        if after and now > stop + PPS * 0.1:
            disc.behind = True
            disc.late_words += [(t, now / PPS - t) for t in [d[0] for d in now_doing] + [j[1] for j in jobs] if t is not None]
            break
        if half:                                               # never leave a tile halfway
            if disc.step(half):
                continue
            half = None
        if now_doing:
            t, tiles, _ = now_doing[-1]
            b = box(tiles[-1])
            disc.v[b] = goal[b]
            if not disc.step(tiles[-1]):
                tiles.pop()
                if not tiles:
                    now_doing.pop()
                    if t is not None and now / PPS - t > 0.15:
                        disc.late_words.append((t, now / PPS - t))
        elif fix:
            tile, solid = fix[-1]
            b = box(tile)
            disc.v[b] = np.where((goal[b] == 1) | (goal[b] == 3), 0, goal[b]) if solid else goal[b]
            if disc.step(tile):
                half = tile
            else:
                fix.pop()
                solids -= solid
                if solid and not solids and i and not opened and now / PPS - s.start > 0.1:
                    disc.late_screens.append((s, now / PPS - s.start))
        elif todo and now < stop:
            tile, solid = todo[-1]
            b = box(tile)
            disc.h[b] = np.where(hidden[b] == 1, 0, hidden[b]) if solid else hidden[b]
            if disc.step(tile):
                half = tile
            else:
                todo.pop()
        else:
            due = min([stop] + [j[0] for j in jobs[-1:]] + [end] * (dark and not black))
            disc.packets += [bytes(24)] * max(1, due - now)
    return k


# -------------------------------------------------------------------- pictures

_PACKETS = None


def all_packets():
    """Every packet that could be sent, as (which changes get the second color, first color, second color),
    what each makes of all 16 changes, and need() of every set of changes."""
    global _PACKETS
    if _PACKETS is None:
        f, c0, c1 = (a.ravel() for a in np.meshgrid(*[np.arange(16)] * 3, indexing="ij"))
        odd = np.array([[bin(a & b).count("1") & 1 for b in range(16)] for a in range(16)], bool)[f]
        given = np.where(odd, c1[:, None], c0[:, None])        # [packet][change] -> what it adds
        few = np.array([need([k for k in range(16) if n >> k & 1]) for n in range(1 << 16)], np.uint8)
        _PACKETS = odd, c0, c1, given, 1 << (np.arange(16) ^ given), few
    return _PACKETS


def tile_sets(wanted):
    """The slots in each tile, without the tiles that stay empty."""
    return Counter(frozenset(t) for t in by_tile(wanted).tolist() if any(t))


def arranged(wanted):
    """Which slot every color gets (0 stays 0), so that the tiles take the fewest packets. Returns ([slots], packets)."""
    sets = list(tile_sets(wanted).items())
    cost = lambda p: sum(n * need({p[k] for k in key}) for key, n in sets)
    p = list(range(16)); now, better = cost(p), True
    while better:
        better = False
        for i, j in itertools.combinations(range(1, 16), 2):
            q = p[:]
            q[i], q[j] = q[j], q[i]
            if (c := cost(q)) < now:
                p, now, better = q, c, True
    return p, now


def drawing_time(path):
    """Seconds before all of a picture is there."""
    return arranged((images.reduce(centered(path))[0] + 1).astype(np.uint8))[1] / PPS


def centered(path):
    """The picture in this file, in the middle of the 300x216 screen: cut off where it is larger, see-through where it is smaller."""
    return images.centered(images.load(path), (W, H))


def step_to(disc, tile, wanted, far):
    """The next packet that brings a tile where it should be, the one that looks most like it. far: how different two slots look. False if it's there."""
    at = box(tile)
    have = disc.slots[at].astype(int)
    change = have ^ wanted[at]
    if not change.any():
        return False
    odd, c0, c1, given, after, few = all_packets()
    kinds = np.unique(change)
    left = few[np.bitwise_or.reduce(after[:, kinds], axis=1)]
    good = np.flatnonzero(left < few[sum(1 << int(k) for k in kinds)])
    pairs, counts = np.unique(have * 16 + change, return_counts=True)
    x, d = pairs >> 4, pairs & 15
    best = good[(far[x ^ given[good][:, d], x ^ d] * counts).sum(1).argmin()]
    mask = odd[best][change]
    disc.slots[at] ^= np.where(mask, c1[best], c0[best]).astype(np.uint8)
    disc.packets.append(packet(XOR_TILE, [int(c0[best]), int(c1[best]), tile[1], tile[0]] + (mask @ (1 << np.arange(TW)[::-1])).tolist()))
    return True


def picture_looks(cards, shades):
    """Cards that share a picture. Returns (16 colors, looks): looks(card) says which of them every pixel has."""
    which, colors = images.reduce(centered(cards[0].graphic))
    shown = [shades[n] for n in (0, 3, 4)] + [tuple(int(n) for n in c) for c in colors]
    shown += [shades[0]] * (16 - len(shown))
    def looks(card):
        """Which of the 16 colors every pixel of this card has: 0 background, 1 and 2 the edge and the solid part of its words, 3 and up the picture.
        The picture is left out for 2 pixels around the words, and where it is see-through."""
        around = np.array(Image.fromarray(255 * (card.level > 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
        return np.where(card.level > 0, card.level, np.where(around | (which < 0), 0, which + 3)).astype(np.uint8)
    return shown, looks


def still(card, size, graphic, colors):
    """A card with a picture as it looks once it's drawn, 4 times as large. card: as in lay_out()."""
    s = read([card])[0]
    s.graphic, s.limit = graphic, size
    draw_screen(s)
    shown, looks = picture_looks([s], shades(colors))
    return Image.fromarray((np.array(shown)[looks(s)] * 17).astype(np.uint8)).resize((W * 4, H * 4), Image.NEAREST)


def show_picture(disc, screens, i):
    """A card with a picture, and the ones after it with the same picture: only their words differ. Like show()."""
    s, k = screens[i], i + 1
    while k < len(screens) and screens[k].graphic == s.graphic and abs(screens[k - 1].end - screens[k].start) < 0.001:
        k += 1
    cards = screens[i:k]
    after = screens[k] if k < len(screens) else None
    start, end = round(s.start * PPS), round(cards[-1].end * PPS)
    stop = round(after.start * PPS) if after else end
    disc.packets += [bytes(24)] * (start - len(disc.packets))

    shown, looks = picture_looks(cards, disc.shades)
    goal = looks(s)
    slots, packets = arranged(goal)
    disc.shown = [shown[0]] * 16
    for n, slot in enumerate(slots):
        disc.shown[slot] = shown[n]
    look = images.seen(disc.shown)
    far = ((look[:, None] - look[None]) ** 2).sum(-1)
    slots = np.array(slots)
    disc.clean()
    disc.behind = False
    disc.packets += [packet(MEMORY, [0, 0])] + palette(disc.shown)

    jobs = []                                                  # (when to start, the tiles, what it looks like then)
    state = goal
    for card in cards:
        new = looks(card); tiles = touched(new != state)
        if tiles:                                              # done by the time that card starts
            effort = sum(need((slots[state[b]] ^ slots[new[b]]).ravel().tolist()) for b in map(box, tiles))
            jobs.append((max(start, round(card.start * PPS) - effort), tiles[::-1], new))
        state = new
    jobs = jobs[::-1]
    words = touched(s.level > 0)
    rest = [t for t in touched(goal > 0) if t not in set(words)]
    # The words, a rough version of the whole picture, and then the rest of it.
    todo = ([(t, False) for t in words] + [(t, True) for t in rest] + [(t, False) for t in rest])[::-1]
    doing = []
    while len(disc.packets) < end:
        now = len(disc.packets)
        while jobs and jobs[-1][0] <= now:
            _, tiles, goal = jobs.pop()
            doing = tiles + doing
        if doing:
            if not step_to(disc, doing[-1], slots[goal], far): doing.pop()
        elif todo:
            tile, rough = todo[-1]
            if not step_to(disc, tile, slots[goal], far) or rough:
                todo.pop()
        else:
            disc.packets += [bytes(24)] * max(1, min([end] + [j[0] for j in jobs[-1:]]) - now)
    if todo:
        disc.unfinished.append((s.start, (end - start) / PPS, packets / PPS))
    if stop > end or not after:
        disc.shown = [disc.shades[0]] * 16
        disc.packets += palette(disc.shown)
    disc.open = True
    return k


# ----------------------------------------------------------------------- audio

def probe(path):
    """What ffprobe says about a file's first audio track: codec_name, sample_rate, bit_rate and duration (in seconds), each as text."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,sample_rate,bit_rate:format=duration", "-of",
         "default=nw=1", str(path)], capture_output=True, text=True, check=True)
    return dict(l.split("=", 1) for l in r.stdout.split())


def make_mp3(source, target, artist, title):
    """44.1 kHz constant-bitrate MP3: what picky karaoke players expect."""
    info = probe(source)
    ready = (info["codec_name"], info["sample_rate"], info.get("bit_rate")) == (
        "mp3", "44100", "320000")
    codec = ["-c:a", "copy"] if ready else ["-c:a", "libmp3lame", "-b:a", "320k", "-ar", "44100"]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0",
         "-map_metadata", "-1", *codec, "-id3v2_version", "3", "-metadata", f"artist={artist}",
         "-metadata", f"title={title}", str(target)], check=True)


# ------------------------------------------------------------------------ main

def compose(shown, size, graphics, duration, colors):
    """Lay out every screen and draw it, shrinking text where time is too short. Returns (screens, Disc)."""
    random.seed(1)                                             # the same song gives the same file
    screens = read(shown)
    if screens[0].start > 0.02:                                # something to hide the first one behind
        screens.insert(0, Screen(0, screens[0].start, []))
    for s in screens:
        middle = (s.start + s.end) / 2
        s.graphic = next((g for a, b, g in graphics if a <= middle < b), None)
        s.limit = size
        s.wipe = bool(s.graphic)                               # nothing can be drawn ahead for it
        draw_screen(s)
    disc = Disc(colors)
    tiles = lambda s: len(touched(s.level == 2))
    order = [0]
    while order[-1] < len(screens):
        i = order[-1]
        disc.save(i)
        order.append((show_picture if screens[i].graphic else show)(disc, screens, i))
        s = screens[i]
        late = max((l for x, l in disc.late_screens if x is s), default=0)
        if late <= 0.15:
            continue
        # Its own text must be drawn, and the text two screens back erased
        # (or, after a wipe, the screen before it drawn).
        before, erased = screens[order[-3]], screens[order[max(0, len(order) - 4)]]
        helpers = [s, before if before.wipe else erased]
        helpers = [h for h in helpers if not h.graphic and h.size > CARD_SIZE]
        if helpers:
            for h in helpers:
                h.limit = h.size - 1
        elif helpers := [h for h in (s, before, erased) if not h.graphic and not h.plain]:
            for h in helpers:
                h.plain = True
        elif len(order) > 3 and not before.wipe and not before.graphic and not erased.wipe and tiles(before) < PPS * 0.4:
            before.wipe = True  # small text was not enough; start over with a wipe
            helpers = [h for h in (s, erased) if not h.graphic]
            for h in helpers:
                h.limit = size
        else:
            continue
        for h in helpers:
            draw_screen(h)
        order = order[:max(1, len(order) - 4)]                 # back to where the first of those was drawn
        disc.back_to(order[-1])
    disc.packets += palette([disc.shades[0]] * 16)
    # packets for as long as the audio lasts, rounded up to a multiple of 4: a sector of a CD holds 4
    total = -(-int(duration * PPS + 1) // 4) * 4
    disc.packets += [bytes(24)] * (total - len(disc.packets))
    del disc.packets[total:]
    if screens[-1].end > duration + 1.5:  # the last card is rounded up to a whole second
        print(f"  WARNING: the audio ends {screens[-1].end - duration:.1f}s before the subtitles")
    return screens, disc


def main(job):
    """Make the MP3+G from a job as build.py writes it: the .mp3 and the .cdg in a folder named loose, and a zip of both next to that folder.
    Then says what a viewer might notice: text sizes, screens and words that come late, pictures with too little time."""
    name, output = job["name"], Path(job["output"]); loose = output / "loose"
    loose.mkdir(parents=True, exist_ok=True)
    mp3, cdg = loose / f"{name}.mp3", loose / f"{name}.cdg"
    make_mp3(job["audio"], mp3, job["artist"], job["title"])
    screens, disc = compose(job["screens"], job["size"], job["graphics"], float(probe(mp3)["duration"]), job["colors"])
    cdg.write_bytes(b"".join(disc.packets))
    with zipfile.ZipFile(output / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(mp3, mp3.name)
        z.write(cdg, cdg.name)

    sizes = [s.size for s in screens if (np.isfinite(s.when) & (s.when >= 0)).any()]
    print(f"  {len(job['screens'])} screens, lyric text {min(sizes)}-{max(sizes)}px" if sizes else "")
    for s, late in disc.late_screens:
        print(f"   the screen at {s.start:.2f} s finishes drawing {late:.2f} s late")
    for start, had, needed in disc.unfinished:
        print(f"   the picture at {start:.2f} s needs {needed:.0f} s to appear in full, and is only up for {had:.0f} s")
    if disc.late_words:
        print(f"  {len(disc.late_words)} words light up over 0.15 s late, worst {max(l for _, l in disc.late_words):.2f} s")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
