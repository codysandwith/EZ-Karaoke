"""The Pitch Pipe: a harmonica note at the very start of the video, or just before the first word, for whoever sings that. This hears which note that is, plays it,
and measures whether the song is quiet for long enough. Notes are MIDI numbers, see lyricfile.note_name().

The recordings in pitch_pipe/ are free to share (CC0): a Hohner Super 64 from the Versilian Community Sample Library. Each is named after the note it sounds."""
from functools import cache

import numpy as np

from . import lyricfile as lf
from .paths import HERE

AT, LONG = 0.2, 1.6         # seconds: when the note starts in the video if it has no gap, and how long it is
ROOM = 2.0                  # so much quiet it gets, from the very start
QUIET = 0.01                # nothing louder than this counts as quiet (-40 dB)
NEAR = 2                    # a recording is moved this many semitones at most, so that it keeps sounding like a harmonica
RECORDED = {lf.read_note(f.stem): f for f in sorted((HERE / "pitch_pipe").glob("*.flac"))}
LOWEST, HIGHEST = min(RECORDED) - NEAR, max(RECORDED) + NEAR
STEADY = 0.55               # a word with less of it on its note than this: the note is a guess
CLEAR = 0.2                 # how far a moment may be from a pure tone (0) to have a note
PURER = 0.04                # so much closer to a pure tone, and the note is an octave lower
FEWEST = 5                  # moments with a note that it takes, each 0.01 s
HELD, PART, LEAST = 0.2, 1 / 3, 0.08      # a note is held if it is steady for this many seconds, or for this much of the word, but never for less than the last
NEXT = 5                    # so many words after the first are searched for a held note


def begins(gap, heard, top=0):
    """When the note starts. gap: see lyricfile.gap(). heard: the first click or the first word, see counting.heard(). top: the very start of the video. All but the gap in seconds, on the same clock."""
    return top + AT if gap is None else max(top, heard - gap / 100 - LONG)


def hit(rows, standard):
    """What the note of the Pitch Pipe is called for sounds.make(): "pitch G#3", or "pitch G#3 60" at 60%. standard: the volume from the App Settings, for a project without its own."""
    volume = lf.volume(rows); volume = standard if volume is None else volume
    return f"pitch {lf.note_name(lf.pitch(rows))}" + (f" {volume:g}" if volume != 100 else "")


def played(note):
    """The note that is heard for this one: itself, or the same one in the lowest or the highest octave that the recordings have."""
    while note < LOWEST: note += 12
    while note > HIGHEST: note -= 12
    return note


@cache
def sound(note, rate):
    """The note at this many samples a second, mono, -1 to 1."""
    import soundfile as sf
    note = played(note); near = min(RECORDED, key=lambda n: abs(n - note)); x, own = sf.read(RECORDED[near])
    n = round(LONG * rate); y = np.interp(np.arange(n) * 2 ** ((note - near) / 12) * own / rate, np.arange(len(x)), x)
    y *= np.clip((n - 1 - np.arange(n)) / (.25 * rate), 0, 1)       # the last quarter of a second fades out
    return y / np.sqrt((y ** 2).mean()) * 0.1


def quiet(file, start=0):
    """Seconds of quiet in this file from start on, ROOM at most. 0 if it cannot be read."""
    try: return measured(str(file), file.stat().st_mtime_ns, start)
    except (OSError, RuntimeError): return 0.0          # soundfile's errors are RuntimeErrors


@cache
def measured(file, _, start):
    """quiet(), once for every version of the file."""
    import soundfile as sf
    with sf.SoundFile(file) as f:
        f.seek(min(f.frames, round(start * f.samplerate))); x = f.read(round(ROOM * f.samplerate), always_2d=True)
        loud = np.flatnonzero(abs(x).max(1) > QUIET)
        return loud[0] / f.samplerate if len(loud) else ROOM


def pitches(x, rate, low=65, high=1000, size=2048):
    """The YIN method: for every hundredth of a second (its frequency, how far it is from a pure tone: 0 to about 1)."""
    out = []
    for s in range(0, len(x) - 2 * size, rate // 100):
        f = x[s:s + 2 * size]
        if np.sqrt((f ** 2).mean()) < 0.01: out.append((np.nan, 1)); continue
        # how much the sound differs from itself a bit later, for every bit up to size. It differs least when that is one wave later
        alike = np.fft.irfft(np.fft.rfft(f, 4 * size) * np.conj(np.fft.rfft(f[:size], 4 * size)))[:size]
        power = np.r_[0, np.cumsum(f ** 2)]; differs = power[size] + power[size:2 * size] - power[:size] - 2 * alike
        c = np.r_[1, differs[1:] * np.arange(1, size) / np.maximum(np.cumsum(differs[1:]), 1e-9)]
        a, b = int(rate / high), min(size - 2, int(rate / low)); good = np.flatnonzero(c[a:b] < 0.15)
        t = a + (good[0] if len(good) else c[a:b].argmin())
        while t + 1 < b and c[t + 1] < c[t]: t += 1
        # a strong overtone makes half a wave look like a whole one. The whole one is twice as long, and fits a lot better
        if len(good) and 2 * t + 3 < b and c[twice := 2 * t - 3 + c[2 * t - 3:2 * t + 4].argmin()] < c[t] - PURER: t = twice
        bend = c[t - 1] - 2 * c[t] + c[t + 1]           # between two samples: the lowest point of the curve through three of them
        out.append((rate / (t + (0.5 * (c[t - 1] - c[t + 1]) / bend if bend else 0)), c[t]))
    return np.array(out).reshape(-1, 2)


def moments(vocals, a, b):
    """What is sung from a to b (seconds) in this file, 1.5 s at most: a note for every hundredth of a second, with decimals, and NaN where there is none."""
    import soundfile as sf
    try:
        with sf.SoundFile(str(vocals)) as f:
            rate = f.samplerate; f.seek(min(f.frames, round(max(0, a - 0.03) * rate)))
            x = f.read(round((min(1.5, max(0.25, b - a)) + 0.1) * rate), always_2d=True).mean(1)
    except (OSError, RuntimeError): return np.array([])
    found = pitches(x, rate); return np.where(found[:, 1] < CLEAR, 69 + 12 * np.log2(found[:, 0] / 440), np.nan)


def hear(vocals, a, b):
    """The note that is sung from a to b (seconds) in this file: (note, is that sure?), or None if no note can be heard."""
    notes = moments(vocals, a, b); notes = notes[~np.isnan(notes)]
    if len(notes) < FEWEST: return None
    middle = np.median(notes)
    return round(float(middle)), bool(np.mean(abs(notes - middle) < 0.5) >= STEADY)


def held(vocals, a, b):
    """The note that is held the longest from a to b, or None if none is held long enough: when the voice only slides, for instance."""
    notes = moments(vocals, a, b); best = notes[:0]
    for i in range(len(notes)):
        j = i + len(best) + 1                           # only a longer one matters
        while j <= len(notes) and np.ptp(notes[i:j]) <= 1: best = notes[i:j]; j += 1       # never true with a NaN in it
    return round(float(np.median(best))) if len(best) >= 100 * max(LEAST, min(HELD, PART * (b - a))) else None


def suggest(vocals, words):
    """The note to begin the song with: (note, is that sure?, which word it is from), or None if no note can be heard. words: [(start, end)] in seconds, from the first one on.
    If the first word isn't steady, it is the note that is held in it, or else in one of the next words. If there is none, the middle of what is heard in the first."""
    first = hear(vocals, *words[0])
    if first and first[1]: return *first, 0
    for n, word in enumerate(words[:NEXT + 1]):
        if (note := held(vocals, *word)) is not None: return note, False, n
    return (*first, 0) if first else None
