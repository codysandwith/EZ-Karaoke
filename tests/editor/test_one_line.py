"""One line opened: its words, their times, and where it breaks."""
import json

from ez_karaoke import editor, lyricfile as lf
from songs import CR, ESC, REDO, SONG, SUNG, UNDO, UNSUNG, color, files, line, lit, look, new, pause_at, press, put, start, text, word


def test_a_line_plays_on_repeat():
    """One line: it plays on repeat, a word is picked, and all of it works while it plays."""
    e = start()
    pause_at(e, 1060)
    e.key(CR)
    assert e.view == "screen" and e.audio.playing and e.audio.t == 900 and e.audio.region == (900, 1250), e.audio.region
    assert "one two three \\" in look(e) and "four five \\" not in look(e) and lit(e) == "one", look(e)
    e.audio.t = 1060
    assert color(e, "three") == UNSUNG and color(e, "two") == SUNG
    press(e, " ")
    assert not e.audio.playing
    press(e, "media play")
    assert e.audio.playing
    press(e, "right")
    assert lit(e) == "two" and "two at 0:10.50" in look(e) and "0.50 s after" in look(e)
    press(e, ".")
    assert word(e) == ("two", 1055)
    press(e, "<")
    assert word(e) == ("two", 1054) and e.audio.playing
    press(e, *[","] * 20)
    assert word(e) == ("two", 1000)
    press(e, *["right"] * 5)
    assert lit(e) == "\\" and "joins the next line" in look(e)
    press(e, "e")
    assert not e.prompt
    press(e, CR)
    assert not e.prompt and "end of the line" in e.message
    press(e, ESC)
    assert e.view is None and not e.audio.playing and e.audio.region is None and e.done is None and lit(e) == "one two three"
    press(e, " ")
    assert e.audio.t == 850


def test_the_text_of_a_word():
    """Its text: spelling keeps the time, a space makes two words, | makes syllables that are picked, lit and timed like words."""
    e = line(start(), "one", 1)
    press(e, CR, "\b", "\b", "\b", "TWO", CR)
    assert "TWO@0:10.50" in text(e) and word(e)[0] == "TWO"
    press(e, CR, " baz", ESC)
    assert "TWO@0:10.50 baz@0:10.75 three" in text(e) and word(e)[0] == "TWO", text(e)
    press(e, UNDO)
    press(e, CR, "|bar", CR)
    assert "TWO@0:10.50|bar@0:10.75 three" in text(e), text(e)
    press(e, "right")
    assert word(e) == ("bar", 1075) and lit(e) == "bar"
    press(e, ".", ">")
    assert "TWO@0:10.50|bar@0:10.81 three" in text(e)
    assert "TWO|bar" in look(e)
    e.audio.t = 1060
    assert color(e, "TWO") == SUNG
    press(e, CR, "|x", CR)
    assert "TWO@0:10.50|bar@0:10.81|x@0:10.90 three" in text(e), text(e)
    press(e, CR, *["\b"] * 9, "tubax", CR)
    assert "one@0:10.00 tubax@0:10.50 three" in text(e), text(e)
    press(e, CR, "||", "a||b|", CR)
    assert "tubax@0:10.50|a@" in text(e) and "||" not in text(e)
    press(e, UNDO)
    now = text(e)
    press(e, CR, *["\b"] * 9, CR)
    assert text(e) == now and "Nothing typed" in e.message
    press(e, CR, *["\b"] * 9, "#x", CR)
    assert "cannot start" in e.message
    press(e, CR, ESC)
    assert e.message == "Nothing changed."
    press(e, "a", "x y", ESC)
    assert word(e)[0] == "x" and "tubax@0:10.50 x@0:10.75 y@0:10.87 three" in text(e), text(e)
    press(e, "a", CR)
    assert "Nothing added" in e.message
    press(e, "del")
    assert "tubax@0:10.50 y@0:10.87" in text(e) and word(e)[0] == "y"


def test_delete_a_syllable():
    e = line(start(), "six", 2)
    assert word(e)[0] == "ven"
    press(e, "del")
    assert "se@0:14.50 eight" in text(e) and word(e)[0] == "eight"
    press(e, "del")
    assert text(e).count("eight") == 0 and word(e)[0] == "se"
    press(e, "del", "del")
    assert "only word" in e.message and "six@" in text(e)


def test_line_breaks():
    e = line(start(), "six", 1)
    press(e, "\\")
    assert "six@0:14.00 se@0:14.50|ven@0:14.80\neight@0:15.00" in text(e) and lit(e) == "\\", text(e)      # never inside a word
    # the line break: split, join, and a new line after the last word of a screen, on the same screen
    press(e, "del")
    assert "|ven@0:14.80 eight@" in text(e) and word(e)[0] == "ven"
    press(e, "right")
    assert word(e)[0] == "eight"
    press(e, "right")
    assert word(e)[0] == "eight"      # no break to pick
    press(e, "\\")
    assert e.prompt
    press(e, "la la", CR)
    assert "eight@0:15.00\nla@0:15.60 la@0:15.95\n\n[Interlude" in text(e) and e.view == "screen" and word(e)[0] == "la" and e.audio.t == 1460, text(e)
    press(e, UNDO)
    assert "la@" not in text(e) and e.view == "screen" and word(e)[0] == "eight"
    press(e, "\\", ESC)
    assert "Nothing added" in e.message


def test_0_restarts_the_line():
    """From the music before it, playing or paused, also while the whole line is being timed."""
    e = line(start(), "four", 1); was = text(e)
    for timing in (False, True):
        for playing in (True, False):
            e.audio.playing, e.audio.t = playing, 1230
            e.key("0")
            assert e.audio.t == e.audio.region[0] == 1100 and e.audio.playing == playing and word(e)[0] == "five" and e.nudging == timing
        e.key("t")
    assert text(e) == was


def test_the_help_fits_a_small_window():
    e = line(start(), "four"); press(e, "?")
    page = "\n".join(e.draw(80, 24)); assert "Downbeat not set" in page and "play the line from the beginning" in page and "▼" in page and "▲" not in page, page
    press(e, "end"); page = "\n".join(e.draw(80, 24)); assert "Downbeat not set" in page and " OK " in page and "▲" in page and "▼" not in page, page


def test_t_moves_the_whole_line():
    """T moves the whole line."""
    e = line(start(), "four")
    press(e, "t")
    assert lit(e) == "four five" and "whole line" in look(e)
    press(e, ".", ">", "<", ",", ".", ">")
    assert "four@0:12.06 five@0:12.56" in text(e), text(e)
    assert e.audio.region[0] == 1106
    press(e, *["."] * 40)
    assert "five@0:14.00\n\nsix@0:14.00" in text(e)
    press(e, ".")
    assert "against its neighbor" in e.message
    press(e, "left", "shift+right")
    assert e.message == editor.TIMING and lit(e) == "four five" and "five@0:14.00" in text(e)
    page = look(e).split("\n")
    assert page[-2] == "Player: SPACE play/pause   + - speed   0 restart line   TAB track" and page[-1].startswith("Line: , . adjust timing   < > fine adjust   t or ESC done ") and page[-1].endswith("? help")
    press(e, ESC)
    assert e.view == "screen" and not e.nudging
    press(e, "right")
    assert word(e)[0] == "five"
    press(e, "t", CR)
    assert not e.nudging
    press(e, "t", "t", ESC)
    assert e.view is None


def test_undo_follows_along():
    """Undo follows along."""
    e = line(start(), "one", 1)
    first = text(e)
    press(e, ".", ".", UNDO, UNDO)
    assert text(e) == first and e.view == "screen" and word(e)[0] == "two"
    press(e, UNDO)
    assert "Nothing to undo" in e.message
    press(e, REDO)
    assert "two@0:10.55" in text(e)


def test_a_held_last_word_plays_to_its_end():
    """A long held last word plays to its end, also after a nudge."""
    folder = new()
    put(folder, SONG)
    (folder / "lyrics" / "Made Up" / "timing.json").write_text(json.dumps({"words": [{"text": "five", "start": 12.5, "end": 13.6}]}))
    e = line(start(SONG, folder), "four", 1)
    assert e.audio.region == (1100, 1460)
    press(e, ".")
    assert e.audio.region == (1100, 1465)


def test_size_characters():
    """_ and ^: typed in front of a line, never printed, gone from the middle of one."""
    e = line(start(), "one")
    press(e, CR, "home", "^^_", CR)
    assert "^^_one@0:10.00 two" in text(e) and "^" not in files(e)[0].split("nobody sings.")[1] and "one" in files(e)[0] and word(e)[0] == "one"
    press(e, "del")
    assert "\n^^_two@" in text(e)
    press(e, "right", CR, "home", "_", CR)
    assert "_three" not in text(e)
    press(e, ESC)
    line(e, "four")
    assert "four@" in text(e)
    press(e, CR, "home", "_", CR, ESC)
    line(e, "^^_two", 2)
    press(e, "del")
    assert "three@0:11.00 four@" in text(e), text(e)


def test_size_characters_scale():
    assert abs(lf.scale("^^^") - 1.331) < 1e-9 and lf.scale("^_^_") == 1
