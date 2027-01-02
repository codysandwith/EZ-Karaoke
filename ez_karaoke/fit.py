"""Lyrics that come with the time of every word, and a copy of the song that may start sooner or later: how far do all the times have to move?
Found by comparing when the words are sung with when the split vocals are loud. No speech model is needed for that."""
import numpy as np, soundfile as sf

STEP = 100                  # how many times a second it looks
REACH = 30                  # seconds: the furthest the words are moved
PARTS, NEAR = 3, 10         # then each third of the words is tried on its own, up to this many seconds further
AGREE = 0.15                # seconds: so close to the whole they all have to end up. On 12 songs it was 0.04 at most, and with the lyrics of another song never this close. A piece that is missing near the end can go unnoticed: smaller parts would show it, but are wrong too often


def loudness(vocals):
    """How loud the vocals are, STEP times a second: from 0 for 35 dB or more below the loud parts, to 1."""
    with sf.SoundFile(vocals) as f:
        hop, out = f.samplerate // STEP, [np.zeros(1)]
        for x in f.blocks(hop * STEP * 20, dtype="float32", always_2d=True):
            n = len(x) // hop; out.append((x[:n * hop].mean(1).reshape(n, hop) ** 2).mean(1))
    db = 10 * np.log10(np.concatenate(out) + 1e-9); db = np.convolve(db, np.ones(3) / 3, "same")
    return np.clip(db - np.percentile(db, 90) + 35, 0, 35) / 35


def alike(a, b, reach):
    """How much a looks like b when b is moved, for every step from -reach to reach."""
    n = 2 * len(a); a, b = a - a.mean(), b - b.mean()
    r = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n); r = np.r_[r[-reach:], r[:reach + 1]]
    return r / (r.std() + 1e-9)


def best(loud, words, reach):
    """The seconds to move these words, up to reach either way, to where they fit best."""
    pad = reach * STEP; size = len(loud) + 2 * pad
    on, begins = np.zeros(size), np.zeros(size)         # when there is singing, and when a word begins: loud after it and quiet before it
    for a, b in words:
        i, j = (max(0, round(x * STEP) + pad) for x in (a, b))
        on[i:j] = 1; begins[i:i + 8] += 1; begins[max(0, i - 8):i] -= 1
    there = np.pad(loud, pad)
    return (int((alike(there, on, pad) + alike(there, begins, pad)).argmax()) - pad) / STEP


def find(vocals, words):
    """(seconds to move the words, is that sure?) vocals: the file with the split vocals. words: [(start, end)] in seconds.
    It isn't sure if a part of the song would rather be somewhere else: then it is another version, or something was cut out of it or added."""
    loud = loudness(vocals); by = best(loud, words, REACH); moved = [(a + by, b + by) for a, b in words]; n = len(words)
    return by, n >= PARTS and all(abs(best(loud, moved[i * n // PARTS:(i + 1) * n // PARTS], NEAR)) <= AGREE for i in range(PARTS))
