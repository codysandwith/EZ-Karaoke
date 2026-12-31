"""The first lyrics come up right when the Title Card has had its minimum time. Moving them earlier can only add silence, so the time on screen stays the same."""
import re

import pytest
from ez_karaoke import build, lyricfile as lf, project as pj
from songs import APP, CR, FIVE, TITLE, beats, big, look, new, noise, press, settings, sure, text

NOISE = {"text": "Hi", "mp4": "none", "mp3g": "noise (mp3g).png"}
red = lambda e: {k: w for k, (_, w) in e.drawn().items() if w and k == (0,)}
types = lambda e, time: press(e, CR, *["\b"] * 9, *time, CR)
advice = lambda e: re.search(r"Set Appears to (\d:\d\d\.\d\d) or earlier", red(e)[(0,)])[1]


def fresh(at):
    """A song as the Auto-timer leaves it in a new project: with the default cards and a count-in, and no settings of its own."""
    rows = lf.place_cards(lf.parse(big(at))[0], NOISE, None, 6000)
    return sure(lf.dump(rows), folder=beats(new()))


# ---- the keys say what they do
def test_the_keys_say_where_the_time_went():
    e = sure("[Hi@0:00.00]\n\none@0:05.50 two@0:06.00\n"); settings(e, 1)
    assert (e.lead, e.clock(e.appears(0))) == (50, "0:05.00")
    press(e, ",")
    assert e.lead == 55 and "appears 0:04.45" in text(e) and "0:05.00" in look(e), text(e)
    assert e.message == "Screen 1 stays at 0:05.00, as the Title Card gets its 5 s. 0.05 s of silence was added instead.", e.message
    press(e, "<")
    assert e.lead == 56 and "0.01 s of silence was added instead." in e.message, e.message
    press(e, ".")
    assert e.lead == 51 and "0.05 s of silence was taken away instead." in e.message, e.message
    types(e, "0:04")
    assert e.lead == 151 and "1.00 s of silence was added instead." in e.message, e.message


def test_without_a_minimum_they_just_move_it():
    e = sure("[Hi@0:00.00]\n\none@0:05.50 two@0:06.00\n", app=APP); settings(e, 1); press(e, ",")
    assert e.message.startswith("Screen 1 appears at 0:04.45.") and e.lead == 0, e.message


# ---- the time to draw comes by itself
@pytest.mark.parametrize("make", [lambda: fresh(7), lambda: sure(TITLE + big(5)), lambda: sure(TITLE + "[screen | appears 0:04.00]\n" + big(5))], ids=["a new project", "typed by hand", "with an Appears"])
def test_the_app_adds_what_the_drawing_needs(make):
    noise(); e = make(); assert e.start == 0 and e.lead > 0
    assert not red(e), red(e)
    assert e.clock(e.appears(0)) == "0:05.00" and e.appears(0) >= 0 and "the MP3+G to draw the first lyrics" in look(e), look(e)
    for kind in pj.KINDS: assert round(build.arrange(e.project, FIVE, kind, 60)[-2] * 100) == e.lead, kind        # the finished files get the same


def test_the_keys_once_it_did():
    noise(); e = sure(TITLE + big(5)); settings(e, 1); lead, before = e.lead, text(e)
    press(e, ".")
    assert e.message == "It cannot come up any later: the MP3+G needs this time to draw it." and text(e) == before and e.lead == lead, e.message
    press(e, *"," * 4)
    assert not red(e) and e.lead > lead and "0:05.00" in e.message, (e.message, red(e))


# ---- the red advice can be followed
@pytest.mark.parametrize("how", ["typed", "with the keys"])
@pytest.mark.parametrize("make", [lambda: fresh(8), lambda: sure(TITLE + big(7))], ids=["a new project", "typed by hand"])
def test_the_advice_works(make, how):
    noise(); e = make(); settings(e, 1); time = advice(e)
    assert time == "0:05.00" and e.lead == 0, time          # sooner than that, it is the Title Card's time
    if how == "typed": types(e, time)
    for _ in range(300):
        if not red(e): break
        assert advice(e) == time, "the advice runs away from the keys"
        press(e, ",")
    assert not red(e) and e.clock(e.appears(0)) == time, (red(e), look(e))
    types(e, ""); assert advice(e) == time
