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


def join(marks, read, rate):
    """One track out of several. marks: [(when it starts, in seconds, what)], by time, the first at 0. read(what): its sound, at this rate and all with
    the same channels. It is as long as the first of them. Around every switch one fades out while the next fades in, for 0.02 s, so there is no tick."""
    half = rate // 100; ramp = (np.arange(2 * half) / (2 * half))[:, None]; out = None
    for what in dict.fromkeys(w for _, w in marks):     # one at a time, so no more than two are in memory
        x = read(what)
        if out is None: out = np.zeros_like(x)
        for i, (at, w) in enumerate(marks):
            if w != what: continue
            a = round(at * rate); b = round(marks[i + 1][0] * rate) if i + 1 < len(marks) else None
            first = max(0, a - half) if i else 0; y = x[first:len(out) if b is None else min(len(out), b + half)].copy()
            if i: n = min(len(y), 2 * half); y[:n] = (y[:n] * ramp[:n]).astype(y.dtype)
            if b is not None: n = max(0, first + len(y) - (b - half)); y[len(y) - n:] = (y[len(y) - n:] * (1 - ramp[:n])).astype(y.dtype)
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
