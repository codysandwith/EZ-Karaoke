"""The sounds of a count-in, and the note of the Pitch Pipe. Click and rimshot are made from scratch. The stick is a recording that is free to share (CC0):
one hit of "Drumsticks 2" by Joseph Sardin, BigSoundBank.com."""
from functools import cache

import numpy as np

from . import lyricfile as lf, pitch
from .paths import HERE


@cache
def stick(rate):
    """The recording, at this many samples a second."""
    import soundfile as sf
    x, own = sf.read(HERE / "stick.wav")
    if own == rate: return x
    padded = np.concatenate([x, np.zeros(own // 10)])       # the conversion goes around: without this silence, a bit of the attack ends up as a tick at the end
    return np.fft.irfft(np.fft.rfft(padded), round(len(padded) * rate / own))[:round(len(x) * rate / own)]


def make(name, rate):
    """One hit, mono, -1 to 1. "pitch G#3" is that note on the Pitch Pipe, and "pitch G#3 60" is the same at 60%."""
    if name.startswith("pitch "): _, note, *volume = name.split(); return pitch.sound(lf.read_note(note), rate) * (float(volume[0]) / 100 if volume else 1)
    t = np.arange(int(rate * 0.15)) / rate
    wave = lambda hz, fade: np.sin(2 * np.pi * hz * t) * np.exp(-t * fade)
    if name == "stick":
        x = stick(rate)
    elif name == "rimshot":
        noise = np.random.default_rng(1).uniform(-1, 1, len(t)) * np.exp(-t * 90)
        x = 0.5 * noise + 0.5 * wave(1750, 70) + 0.35 * wave(480, 45)
    else:                                               # click
        x = wave(1500, 130) + 0.5 * wave(3000, 200)
    return x / abs(x).max() * 0.5


def cut(data, frames, rate):
    """The music up to this frame. If it is cut short, its last 0.02 s fade out, so there is no tick."""
    if frames >= len(data): return data
    out = data[:frames].copy(); n = min(frames, rate // 50)
    out[frames - n:] = (out[frames - n:] * np.linspace(1, 0, n)[:, None]).astype(out.dtype)
    return out


def ramp(y, at, n, down=False):
    """Fade n frames of y from frame at on, right in y: in, or with down out. What falls past its end is left out."""
    part = y[at:at + n]; r = (np.arange(n) / n)[:len(part), None]
    part[:] = (part * (1 - r if down else r)).astype(y.dtype)


def join(marks, read, rate, start=0, end=None):
    """One track out of several. marks: [(when it starts, what, its Fade-in, its Fade-out)], in seconds and by time, the first at 0. The fades may be left out.
    read(what): its sound, at this rate and all with the same channels. It is as long as the first of them.
    Around every switch one fades out while the next fades in, so together they stay equally loud: from the Fade-out before it until the Fade-in after it, or
    for 0.02 s without those, so there is no tick. The first fades in from silence at start, and the last fades out to silence at end: of the finished song."""
    half = rate // 100; frames = lambda s: round(s * rate); out = None
    fades = [(frames(m[2]), frames(m[3])) if len(m) > 2 else (0, 0) for m in marks]; blends = {}       # the switch to each one but the first: (its first frame, how many)
    for i in range(1, len(marks)):
        a = frames(marks[i][0]); before, after = fades[i - 1][1], fades[i][0]
        blends[i] = (a - before, before + after) if before + after > 2 * half else (a - half, 2 * half)
    for what in dict.fromkeys(m[1] for m in marks):     # one at a time, so no more than two are in memory
        x = read(what)
        if out is None: out = np.zeros_like(x)
        for i, m in enumerate(marks):
            if m[1] != what: continue
            first = max(0, blends[i][0]) if i else 0; y = x[first:min(len(out), sum(blends[i + 1])) if i + 1 in blends else len(out)].copy()
            if i: ramp(y, 0, blends[i][1])
            elif fades[i][0]: ramp(y, frames(start), fades[i][0])
            if i + 1 in blends: ramp(y, blends[i + 1][0] - first, blends[i + 1][1], down=True)
            elif fades[i][1]: last = min(len(out), len(out) if end is None else frames(end)) - first; ramp(y, max(0, last - fades[i][1]), fades[i][1], down=True); y[max(0, last):] = 0
            out[first:first + len(y)] += y
    return out


def mix(data, hits, rate):
    """Add [(seconds, name)] to a copy of the music: float, one column per channel."""
    out = data.copy()
    for at, name in hits:
        a = round(at * rate); x = make(name, rate)[max(0, -a):, None]; a = max(0, a)
        x = x[:max(0, len(out) - a)]
        out[a:a + len(x)] += x
    return out
