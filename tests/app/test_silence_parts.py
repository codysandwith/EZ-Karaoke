"""What added silence is made of: the parts add up to it, and only what really adds time is one."""
import random

from ez_karaoke import app, build, counting as c, lyricfile as lf
import pytest
from stage import ESC

BEATS = [i * .5 for i in range(80)]


def silence(first, last=20, length=30, title=5, outro=5, count=0, draw=0, quiet=None, gap=None, end=None, sound="none", shift=0, appears=None):
    """What build.silences() gives for a song with one screen. title, outro: the minimum of that card, or None without one. end: the start and the end of the Outro Card."""
    card = lambda at, kind, until=None: ("x", at, {**lf.CARD, "kind": kind, "until": until})
    between = {-1: [card(0, "title")]} if title is not None else {}
    if end: between[0] = [card(end[0], "outro", end[1])]
    own = {**lf.PLAIN, "count": count, "sound": sound, "appears": appears}
    return build.silences([[[[("a", first)]], [[("b", last)]]]], between, [own], BEATS, None, shift, title or 0, outro, length, draw, quiet, gap)


def adds_up(total, parts): return bool(parts) == bool(total) and abs(sum(s for _, s in parts) - total) < .0051


@pytest.mark.parametrize("song, parts", [
    (dict(first=0, count=3, draw=2.8), [(c.TITLE, 5), (c.DRAWING, 2.8), (c.COUNT, 1.5)]),                                             # all the parts
    (dict(first=0), [(c.TITLE, 5), (c.LYRICS, 1)]),                                                                                   # only some
    (dict(first=3, count=2), [(c.TITLE, 5), (c.LYRICS, .3), (c.COUNT, 1), (c.INTRO, -3)]),                                            # an intro that covers a part
    (dict(first=8), []),                                                                                                              # and one that covers it all
    (dict(first=8, draw=9.5), [(c.DRAWING, 9.5), (c.INTRO, -1)]),                                                                     # the Title Card has its time already
    (dict(first=1, title=None, count=4), [(c.LYRICS, .3), (c.COUNT, 2), (c.INTRO, -1)]),
    (dict(first=9, quiet=0), [(c.PIPE, 2)]), (dict(first=9, quiet=.5), [(c.PIPE, 2), (c.INTRO, -.5)]),
    (dict(first=2, title=0, count=4, sound="click", quiet=1), [(c.PIPE, 2), (c.COUNT, 1), (c.INTRO, -1)]),
    (dict(first=1, title=0, gap=300), [(c.PIPE, 1.6), (c.GAP, 3), (c.INTRO, -1)]),
    (dict(first=3, title=0, count=4, sound="click", gap=100), [(c.PIPE, 1.6), (c.GAP, 1), (c.COUNT, 2), (c.INTRO, -3)]),              # the gap goes up to the first click
    (dict(first=3, title=0, count=4, gap=100), []),
    (dict(first=0, quiet=0), [(c.TITLE, 5), (c.LYRICS, 1)])])                                                                         # the Pitch Pipe is on, and adds nothing
def test_the_start(song, parts):
    total, _, got, _ = silence(**song); assert [(what, round(s, 2)) for what, s in got] == parts and adds_up(total, got), got


@pytest.mark.parametrize("song, parts", [
    (dict(end=(28, None)), [(c.OUTRO, 5), (c.ENDING, -2)]), (dict(end=(22, None)), []), (dict(end=(28, 4000)), [(c.ENDS, 10)]),
    (dict(last=30, end=(30, None)), [(c.OUTRO, 5), (c.LAST, .3)])])
def test_the_end(song, parts):
    _, total, _, got = silence(first=10, **song); assert [(what, round(s, 2)) for what, s in got] == parts and adds_up(total, got), got


def test_only_what_adds_time():
    """Whatever the song is like: without something that is listed there would be less silence, and without something that isn't there would be just as much."""
    r = random.Random(1); seen = set()
    for _ in range(4000):
        song = dict(first=round(r.uniform(0, 9), 2), title=r.choice((None, 3, 5)), count=r.choice((0, 2, 4)), draw=r.choice((0, 0, 2.83)), sound=r.choice(("none", "click")), shift=r.choice((0, 0, .4, -.4)),
                    **r.choice(({}, dict(quiet=round(r.uniform(0, 2), 2)), dict(gap=r.randrange(500)))))
        total, _, parts, _ = silence(**song); names = {what for what, _ in parts}; seen |= names; assert adds_up(total, parts), (song, parts)
        for what, off in ((c.TITLE, dict(title=0)), (c.PIPE, dict(quiet=None, gap=None)), (c.DRAWING, dict(draw=0))):
            if what == c.TITLE and song["title"] is None: continue
            without = silence(**{**song, **off})[0]; assert (without < total) == (what in names) or abs(without - total) < .011, (what, song, parts, without)
    assert {c.TITLE, c.LYRICS, c.DRAWING, c.COUNT, c.PIPE, c.GAP, c.INTRO} <= seen, seen


def test_what_is_shown_adds_up_too():
    """In tenths of a second, as on the screen."""
    r = random.Random(2)
    for _ in range(3000):
        parts = [(str(n), r.uniform(0, 5)) for n in range(r.randint(1, 4))] + [("-", -r.uniform(0, 2))]; total = round(sum(s for _, s in parts), 2)
        if total <= 0: continue
        shown = c.tenths(total, parts); assert round(sum(float(s) for _, s in shown), 1) == float(f"{total:.1f}") and all(abs(float(s) - dict(parts)[what]) < .11 for what, s in shown), (total, parts, shown)


def test_the_rows_cannot_be_selected(go, timed):
    """From Make Karaoke, one step up is the File name, whatever is in between."""
    timed.set(writers="Me")
    go(app.project_builder, "?of silence at the start", "?Title Card configured minimum", "?Covered by the song's own intro", "up", "\r", "?Without .mp4 or .zip", ESC, ESC, args=(timed,))
