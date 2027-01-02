"""Finding how far the word times have to move, with pretend vocals: a tone wherever a word is sung."""
import random

from ez_karaoke import fit
import numpy as np
import pytest
import soundfile as sf

RATE = 8000


def song(seed=1, n=90):
    """Words of different lengths, with a longer wait after some."""
    r, at, out = random.Random(seed), 5.0, []
    for _ in range(n): long = r.uniform(.15, .7); out.append((at, at + long)); at += long + r.choice((.05, .1, .3, 1.5))
    return out


def sing(path, words, by=0.0, length=120):
    """The vocals, with every word moved by this many seconds."""
    x = np.random.default_rng(1).normal(0, .0005, int(length * RATE)).astype("float32")
    for a, b in words: i, j = (max(0, int((t + by) * RATE)) for t in (a, b)); x[i:j] += .3 * np.sin(np.arange(len(x[i:j])) * .3)
    sf.write(path, np.c_[x, x], RATE, subtype="FLOAT"); return path


@pytest.mark.parametrize("by", [0, .07, 12.5, -4.2])
def test_it_finds_the_shift(tmp_path, by):
    found, sure = fit.find(sing(tmp_path / "v.wav", song(), by), song())
    assert abs(found - by) < .03 and sure


def test_other_lyrics_are_not_sure(tmp_path): assert not fit.find(sing(tmp_path / "v.wav", song(1)), song(2))[1]


def test_a_piece_that_is_missing_is_not_sure(tmp_path):
    """Half the song is in its place and the other half is 6 seconds early: no single shift fits."""
    words = song(); half = len(words) // 2
    assert not fit.find(sing(tmp_path / "v.wav", words[:half] + [(a - 6, b - 6) for a, b in words[half:] if a - 6 > words[half - 1][1]]), words)[1]


def test_silent_or_very_short_vocals(tmp_path):
    sf.write(tmp_path / "v.wav", np.zeros((RATE * 20, 2), "float32"), RATE); assert not fit.find(tmp_path / "v.wav", song())[1]
    sf.write(tmp_path / "v.wav", np.zeros((10, 2), "float32"), RATE); fit.find(tmp_path / "v.wav", [(0, 1)])
