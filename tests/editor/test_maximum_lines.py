"""The maximum number of lines on a screen or card: more is red in the Karaoke Editor, and Make Karaoke says it. So does it about words after the end."""
import pytest
from ez_karaoke import editor, sizes
from songs import APP, CR, LA, head, look, press, start


@pytest.fixture(autouse=True)
def ten(monkeypatch):
    """These tests are written for a maximum of 10, whatever it is in the app."""
    monkeypatch.setattr(sizes, "MAXIMUM_LINES", {"mp4": 10, "mp3g": 10})


def lines(n, at=10): return "\n".join(f"la{i}@0:{at + i}.00" for i in range(n)) + "\n"
def card(n): return "[" + r"\n".join(f"text{i}" for i in range(n)) + "@0:00.00 | title]\n\n"
def problems(e, kind="mp4"): return editor.problems(e.project, kind, APP, 60)[0]
def page(e): return "\n".join(e.draw(140, 60))


@pytest.mark.parametrize("kind", ["mp4", "mp3g"])
def test_ten_lines_are_fine(kind):
    e = start(card(10) + lines(10), cards=False, kind=kind)
    assert "The maximum is" not in look(e) and not any("lines" in t for t in problems(e, kind))


@pytest.mark.parametrize("kind", ["mp4", "mp3g"])
def test_a_screen_with_too_many(kind):
    e = start(lines(11) + "\nend@0:40.00\n", cards=False, kind=kind)
    assert editor.RED + "---" in page(e).replace(editor.INVERT, "") and "Has 11 lines. The maximum is 10." in look(e)
    assert "Screen 1 has 11 lines. The maximum is 10." in problems(e, kind)
    head(e, 1); press(e, CR)
    assert "Has 11 lines. The maximum is 10." in look(e)


@pytest.mark.parametrize("kind", ["mp4", "mp3g"])
def test_a_card_with_too_many(kind):
    e = start(card(12) + lines(2), cards=False, kind=kind)
    assert editor.RED + "[ text0" in page(e).replace(editor.INVERT, "") and "Has 12 lines. The maximum is 10." in look(e)
    assert "The Title Card at 0:00.00 has 12 lines. The maximum is 10." in problems(e, kind)
    e.cur, e.moved = [0, 0], True; press(e, CR)
    assert e.panel is not None and "Has 12 lines. The maximum is 10." in look(e)


def test_only_the_lines_that_show_count():
    """A paragraph with nothing but empty placeholders is left out, and blank lines count."""
    e = start("[" + r"\n".join(["x"] * 9) + r"\n\n{label}@0:00.00]" + "\n\n" + lines(1), cards=False)
    assert not e.crowded(0)
    e.project.set(label="Someone")
    assert e.crowded(0) == "Has 11 lines. The maximum is 10."


def test_words_after_the_end():
    e = start(LA, cards=False)
    assert not any("after the end" in t for t in problems(e))
    late = editor.problems(e.project, "mp4", APP, 21.2)[0]
    assert "2 words are timed after the end of the song, on screen 3, 4." in late, late


def test_a_long_line_that_wraps_counts():
    """9 lines, of which one takes at least 3 at the size of each version."""
    long = " ".join(f"supercalifragilistic@0:{20 + i}.00" for i in range(9)) + "\n"
    for kind, size in (("mp4", 40), ("mp3g", 14)):
        e = start(lines(8) + long, cards=False, kind=kind, font_size={"mp4": 40, "mp3g": 14}); n = e.lines(kind, size, range(9))
        assert n > 10 and f"Screen 1 has {n} lines. The maximum is 10." in problems(e, kind), n
        assert len(e.size(kind)[2]) == 9       # the whole screen is red


def test_too_many_in_one_version_only():
    """The two versions can wrap differently. The Karaoke Editor says which one it is."""
    e = start(lines(8) + " ".join(f"wonderful@0:{20 + i}.00" for i in range(7)) + "\n", cards=False, font_size={"mp4": 30, "mp3g": 15})
    counts = [e.lines(k, s, range(9)) for k, s in (("mp4", 30), ("mp3g", 15))]
    assert counts[0] <= 10 < counts[1], counts
    assert f"Has {counts[1]} lines in the MP3+G. The maximum is 10." in look(e)
    assert not any("maximum" in t for t in problems(e, "mp4")) and f"Screen 1 has {counts[1]} lines. The maximum is 10." in problems(e, "mp3g")
    e.project.set(make="mp4")
    assert "The maximum is" not in look(e) and "many" not in e.misfits().values()


@pytest.mark.parametrize("kind", ["mp4", "mp3g"])
def test_a_long_line_on_a_card_counts(kind):
    text = "very many words " * 30
    e = start("[" + r"\n".join(["x"] * 7 + [text.strip()]) + "@0:00.00]\n\n" + lines(1), cards=False, kind=kind)
    n = e.lines(kind, e.size(kind)[0], 0)
    assert n > 10 and f"has {n} lines. The maximum is 10." in " ".join(problems(e, kind)), n
