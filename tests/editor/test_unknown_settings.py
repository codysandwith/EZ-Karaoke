"""Settings from a newer version, on cards and screens: ignored, and still there after saving."""
from ez_karaoke import build, lyricfile as lf, project as pj
import pytest
from songs import APP, SONG, start

NEWER = "[Hi@0:00.00 | sparkle 3 | pitch G#3 | glow | volume loud]\n\n[screen | wobble a b | name Verse]\n" + SONG


def saved(e): l = e.project.lyrics; return l.words.read_text(encoding="utf-8"), l.file("Screens 1").read_text(encoding="utf-8")


def test_they_are_ignored_and_written_back():
    rows, problems = lf.parse(NEWER); assert not problems and lf.pitch(rows) == 56 and lf.volume(rows) is None
    assert "[Hi@0:00.00 | pitch G#3 | sparkle 3 | glow | volume loud]" in lf.dump(rows) and "[screen | name Verse | wobble a b]" in lf.dump(rows)
    assert lf.parse(lf.dump(rows))[0] == rows


@pytest.mark.parametrize("kind", pj.KINDS)
def test_the_karaoke_is_made_without_them(kind):
    e = start(NEWER, cards=False); assert build.arrange(e.project, APP, kind, 60)


def test_they_survive_a_change_in_the_karaoke_editor():
    e = start(NEWER, cards=False); row = lambda kind: next(i for i, r in enumerate(e.rows) if r[0] == kind)
    e.cur = [row("interlude"), 0]; e.set("Changed.", text="Ho"); e.cur = [row("line"), 0]; e.set_screen("Changed.", name="Other")
    e.save(); words, screens = saved(e)
    assert "[Ho@0:00.00 | pitch G#3 | sparkle 3 | glow | volume loud]" in words and "[screen | name Other | wobble a b]" in screens, words + screens


def test_a_screen_with_nothing_else_keeps_them():
    e = start("[screen | wobble]\n" + SONG, cards=False); rows = e.rows
    lf.set_screen(rows, 0, name="A"); lf.set_screen(rows, 0, name=""); assert "[screen | wobble]" in lf.dump(rows)
