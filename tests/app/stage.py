"""What the app tests share: a script of keys to press, generated tones and pictures, and a player for the finished MP3+G."""
import re
import threading
from contextlib import contextmanager

from ez_karaoke import app, cdg, images
import numpy as np
from ez_karaoke import paths
import soundfile as sf
from ez_karaoke import ui
from PIL import Image

ESC, CR = "\x1b", "\r"
RATE, LONG = 44100, 24      # the made-up song: samples a second, and its length in seconds
plain = lambda lines: re.sub(r"\x1b\[[\d;]+m", "", "\n".join(lines))
def tone(path, seconds=LONG): sf.write(path, np.sin(np.arange(RATE * seconds) * .05)[:, None].repeat(2, 1) * .3, RATE); return path


class Script:
    """Presses keys. "@Label": go to that option and select it. "del@Label", "left@Label": the same with another key. "=text": type over what's there. "?text", "!text": is it (not) on screen?"""
    def __init__(s, *steps): s.steps, s.moves = list(steps), 0
    def draw(s, lines): pass
    def get(s): return None
    def __enter__(s): return s
    def __exit__(s, *a): pass
    @contextmanager
    def away(s): yield
    def wait(s, draw):
        for t in threading.enumerate(): t.name == "speech" and t.join()
        draw(24, 8)
        for size in (ui.SMALLEST, (80, 24)):
            small = plain(draw(*size)).split("\n"); assert max(map(len, small)) < size[0] and len(small) == size[1], "cut off:\n" + "\n".join(small)
        raw = draw(140, 60); page = plain(raw)
        while s.steps and isinstance(s.steps[0], str) and s.steps[0][:1] in "?!" and len(s.steps[0]) > 1:
            step = s.steps.pop(0); assert (re.sub(r"\s+", "", step[1:]) in re.sub(r"\s+", "", page)) == (step[0] == "?"), (step, page)      # however wide the columns are, and wherever a long line is broken
        assert s.steps, "ran out of keys at:\n" + page
        step = s.steps[0]
        if getattr(step, "act", None): step.act()
        if step.startswith("="):
            s.steps[:1] = ["end"] + ["\b"] * 150 + list(step[1:]) + ["\x1b"]; step = s.steps[0]
        if m := re.fullmatch(r"(del|left|right|)@(.+)", step):
            on = plain([l for l in raw if ui.INVERT in l]); s.moves += 1; assert s.moves < 60, (step, page)
            if m[2] not in on: return "down"
            s.moves = 0; s.steps.pop(0); return m[1] or "\r"
        return s.steps.pop(0)


def press(settings, act, *steps, args=()):
    """Go through a screen with these keys, and use all of them. See Script."""
    k = Script(*steps); app.guard(k, act, k, settings, *args); assert not k.steps, k.steps


# ---- pictures
def have(): return sorted(f.name for f in paths.GRAPHICS.glob("*"))
def imported(*kinds):
    """The picture of the picture fixture, as if it was imported for these formats."""
    paths.GRAPHICS.mkdir(exist_ok=True); Image.new("RGB", (320, 180), (200, 30, 30)).save(paths.GRAPHICS / "pic.png")
    for kind in kinds: Image.new("RGBA", images.SIZE[kind], (200, 30, 30, 255)).save(paths.GRAPHICS / f"pic ({kind}).png")
def photo():
    """A picture with every color there is, and one white square."""
    y, x = np.mgrid[:216, :300]; out = np.dstack([x * 255 // 299, y * 255 // 215, (x + y) % 256, np.full_like(x, 255)]).astype(np.uint8)
    out[100:110, 100:110, :3] = (255, 255, 255); return out
def see_through():
    """The same, with nothing in its top 60 rows."""
    out = photo(); out[:60] = 0; return Image.fromarray(out)


# ---- the finished MP3+G
def play(disc, moments):
    """What a karaoke player shows at those moments: 216 x 300 colors."""
    pix, pal, out, n = np.zeros((216, 300), int), np.zeros((16, 3), int), [], 0
    for t in moments:
        while n < t * 300:
            c = [b & 63 for b in disc[24 * n:24 * n + 24]]; op, d = c[1] if c[0] == 9 else 0, c[4:20]; n += 1
            if op == 1: pix[:] = d[0]
            elif op in (30, 31): pal[8 * (op - 30):8 * (op - 30) + 8] = [(d[i] >> 2, (d[i] & 3) << 2 | d[i + 1] >> 4, d[i + 1] & 15) for i in range(0, 16, 2)]
            elif op == 38: pix[d[2] * 12:d[2] * 12 + 12, d[3] * 6:d[3] * 6 + 6] ^= np.array([[d[1] if row >> (5 - k) & 1 else d[0] for k in range(6)] for row in d[4:16]])
        out.append(pal[pix])
    return out


def seen(screens, disc, colors):
    """Every screen, in the middle of every quiet moment: does each pixel have the color it should?"""
    shades, checks = np.array(cdg.shades(colors)), []
    for s in screens:
        times = sorted({s.start + 1.5} | {float(t) + .2 for t in s.when[np.isfinite(s.when) & (s.when >= 0)]})
        checks += [(t, s) for t in times if t < s.end - .15 and not (abs(s.when - t) < .15).any()]
    for (t, s), got in zip(checks, play(disc, [t for t, _ in checks])):
        want = shades[np.where((s.level > 0) & (s.when < t), s.level + 2, s.level)]; wrong = (got != want).any(-1).sum(); assert wrong < 30, (t, s.start, wrong)
    return len(checks)


say = lambda text, at=None, step=.3: [1, [[[w, None if at is None else round((at + i * step) * 100)]] for i, w in enumerate(text.split())]]      # a line of text; at: when its first word is sung, step: the time to the next one
MANY = "these are quite a lot of words for one line"
CARD = [[0, 1600, [say("Big title")]], [1600, 2000, [say("Big title"), say("See you soon")]], [2000, 2600, [say(MANY, 23)]]]
MINE = {"background": (1, 2, 6), "unsung": (15, 15, 15), "sung": (15, 8, 0)}
BLACK = {**MINE, "background": (0, 0, 0)}
