"""The sounds of a count-in."""
import numpy as np
import pytest
from ez_karaoke import lyricfile as lf, sounds


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
@pytest.mark.parametrize("name", lf.SOUNDS[1:])
def test_each_one_starts_on_the_beat(name, rate):
    x = sounds.make(name, rate); assert abs(x).max() == pytest.approx(.5) and len(x) < rate * .3
    assert np.argmax(abs(x) > .1) < rate * .002, "it comes late"
    assert abs(x[-10:]).max() < .001, "it ends with a tick"


def test_they_all_sound_different():
    assert len({sounds.make(n, 48000).tobytes() for n in lf.SOUNDS[1:]}) == len(lf.SOUNDS) - 1


def test_the_stick_has_one_hit():
    x = abs(sounds.make("stick", 48000)); assert x[4800:].max() < .02


def test_a_beep_from_before_is_a_stick_now():
    rows, problems = lf.parse("[screen | count 4 beats | sound beep]\none@0:10.00\n")
    assert not problems and "| sound stick]" in lf.dump(rows)


# ---- several tracks after each other
def test_joined_tracks_switch_without_a_tick():
    """Each plays in its own part. Around a switch one fades into the other: two that are the same give the same back."""
    rate = 44100; t = np.arange(rate * 4); a, b = (np.sin(t * f)[:, None].repeat(2, 1).astype("float32") for f in (.05, .02)); read = {"a": a, "b": b, "same": a, "short": b[:rate * 2]}.__getitem__; half = rate // 100
    x = sounds.join([(0, "a"), (1, "b"), (2, "a")], read, rate)
    assert len(x) == len(a) and (x[:rate - half] == a[:rate - half]).all() and (x[rate + half:2 * rate - half] == b[rate + half:2 * rate - half]).all() and (x[2 * rate + half:] == a[2 * rate + half:]).all()
    assert abs(np.diff(x, axis=0)).max() < .06 and abs(sounds.join([(0, "a"), (1, "same"), (2.5, "a")], read, rate) - a).max() < 1e-6
    x = sounds.join([(0, "a"), (1, "short")], read, rate); assert len(x) == len(a) and not x[2 * rate:].any()
    loud = {n: (read(n) * 32000).astype("int16") for n in ("a", "same")}; assert abs(sounds.join([(0, "a"), (1, "same")], loud.__getitem__, rate).astype(int) - loud["a"]).max() <= 2


def test_fades():
    """A Fade-in starts at the switch and a Fade-out ends there. Both make one longer blend, and together the two tracks always stay equally loud."""
    rate = 1000; one, none = np.ones((4000, 1), "float32"), np.zeros((4000, 1), "float32"); read = {"one": one, "none": none, "same": one}.__getitem__
    heard = lambda *marks, **more: sounds.join(marks, read, rate, **more)[:, 0]
    x = heard((0, "none", 0, 0), (2, "one", .5, 0)); assert not x[:2001].any() and x[2250] == pytest.approx(.5) and (x[2500:] == 1).all()
    x = heard((0, "none", 0, .5), (2, "one", 0, 0)); assert not x[:1501].any() and x[1750] == pytest.approx(.5) and (x[2000:] == 1).all()
    x = heard((0, "none", 0, .5), (2, "one", .5, 0)); assert not x[:1501].any() and x[2000] == pytest.approx(.5) and (x[2500:] == 1).all() and abs(np.diff(x)).max() < .002
    for dtype in ("float32", "int16"):
        flat = (one * 30000).astype(dtype); x = sounds.join([(0, "a", 0, 1), (1.5, "b", .7, .3), (2.5, "a", 1, 0)], lambda n: flat, rate); assert abs(x - flat.astype(float)).max() <= 2
    x = heard((0, "one", 1, 1)); assert x[0] == 0 and x[500] == pytest.approx(.5) and (x[1000:3000] == 1).all() and x[3500] == pytest.approx(.5) and x[-1] < .01
    x = heard((0, "one", 1, 1), start=.5, end=3); assert x[500] == 0 and x[1000] == pytest.approx(.5) and x[2500] == pytest.approx(.5) and not x[3000:].any()
