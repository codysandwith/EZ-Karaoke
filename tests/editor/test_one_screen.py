"""One screen opened: its settings and its lines."""
import re

from ez_karaoke import editor
from songs import CR, ESC, REDO, SONG, UNDO, UNSUNG, color, head, line, lit, look, pause_at, press, settings, start, text, with_beats


def test_settings_and_lines_in_one_editor():
    """One editor for a screen: its settings, then its lines, from wherever it was opened. Only one more screen is shown."""
    e = start()
    pause_at(e, 1210)
    assert "screen 3" in look(e)
    e.key(CR)
    assert lit(e) == "four" and e.audio.playing and "Appears" in look(e) and "Count-in" in look(e) and "screen 2" in look(e) and "screen 3" not in look(e) and "Intro" not in look(e), look(e)
    assert "this line, on repeat" in look(e)
    press(e, "down")
    assert lit(e) == "four"
    press(e, "up")
    assert lit(e) == "one" and e.audio.t == 900 and e.audio.region == (900, 1250) and e.audio.playing
    for name in ("Pin Lyrics To", "Count-in Sound", "Counted in", "Count-in", "Appears", "Name", "Name"):
        press(e, "up")
        assert lit(e).strip() == name, lit(e)
        assert e.audio.region == (e.appears(0) - 100, 1400) and "this screen, on repeat" in look(e)
    press(e, "t", ",")
    assert "appears 0:08.95" in text(e)
    press(e, UNDO)
    assert "appears 0:" not in text(e) and e.panel == 1
    press(e, " ")
    assert not e.audio.playing and e.panel == 1
    press(e, "?")
    assert e.help
    press(e, ESC)
    press(e, "down", "down", "right")
    assert "count 4 seconds" in text(e)
    press(e, "down", "down", "down", "right", "t", ".", "down")
    assert lit(e) == "four" and not e.nudging and "one@0:10.05" in text(e)
    press(e, UNDO, UNDO)
    assert e.panel == 0 or lit(e) == "one", lit(e)
    press(e, UNDO)
    assert "[screen | count 4 beats]\none@0:10.00" in text(e)
    press(e, *["up"] * 6, ESC)
    assert e.view is None and lit(e).startswith("--- screen 1") and e.audio.region is None and e.done is None
    head(e, 2)
    e.key(CR)
    assert lit(e).strip() == "Name" and not e.audio.playing
    press(e, *["down"] * 6)
    assert lit(e) == "six"
    press(e, ESC)
    assert lit(e) == "six se|ven eight", lit(e)


def test_play_from_the_settings():
    e = start()
    settings(e, 1)
    assert not e.audio.playing
    press(e, " ")
    assert e.audio.playing and e.audio.t == 800 and e.audio.region == (800, 1400)      # play on the settings: the whole screen
    # the keys are never cut off at the edge
    for w in (60, 80, 113):
        for opened, last in ((start(), "DELETE delete"), (line(start(), "one"), "i insert"), (e, "+ - speed")):
            foot = re.sub(r"\x1b\[[\d;]+m", "", "\n".join(opened.draw(w, 40)))
            assert all(k in foot for k in (last, "? help", "SPACE play/pause")), (w, foot)


def test_appears():
    """When a screen appears: arrow onto its line, Enter, nudge or type; words it cuts off are red; the script's own time is back when emptied."""
    e = start()
    first = text(e)
    pause_at(e, 1410)
    press(e, "up")
    assert e.cur[1] == -1 and "Screen 2 appears at 0:13.00, 1.00 s before its first word" in look(e), look(e)
    press(e, "\r", "down")
    assert "Appears             0:13.00" in look(e), look(e)
    press(e, "left")
    assert text(e) == first and e.message == editor.TIMING
    press(e, ",")
    assert "\n\n[screen | appears 0:12.95]\nsix@" in text(e) and e.panel == 1 and "Appears             0:12.95" in look(e), text(e)
    press(e, "\r", *["\b"] * 7, "0:11.5", "\r")
    assert "cuts off: four five" in look(e) and e.cur[1] == -1, look(e)
    press(e, ESC)
    pause_at(e, 1060)
    page = "".join(e.draw(100, 60))
    assert editor.RED + "four" in page and editor.RED + "three" not in page
    e.audio.playing = True
    e.audio.t = 1160
    assert "screen 2 of 3" in look(e)
    e.key(" ")
    e.key("left")
    head(e, 2)
    press(e, "\r", "down", "\r", *["\b"] * 7, "9:00", "\r")
    assert "[screen | appears 0:14.00]" in text(e)      # no later than its first word
    press(e, "\r", *["\b"] * 7, "0", "\r")
    assert "[screen | appears 0:09.10]" in text(e) and "cuts off: one two three four five" in look(e)      # after the one before it came up
    press(e, "\r", "x", "\r")
    assert "Type a time" in e.message
    press(e, "\r", *["\b"] * 7, "\r")
    assert text(e) == first and "app picks" in e.message
    press(e, UNDO)
    assert "0:09.10" in text(e) and e.cur[1] == -1
    press(e, "\x1b", " ")
    assert e.audio.t == 910 - 150
    f = start(None, e.project.folder)
    assert text(f) == text(e)


def test_why_it_cannot_appear_later():
    """Asked for a time after the first word or the count-in: it says which of them is in the way, all of it in a narrow window too."""
    def says(e, *parts):
        page = "".join(re.sub(r"\x1b\[[0-9;]*m", "", "".join(e.draw(80, 24))).split())      # without spaces: a line may end anywhere
        assert all(p in e.message and p.replace(" ", "") in page for p in parts), (e.message, page)
        for width in (59, 80):      # and every row of it is red
            rows = [r for r in e.draw(width, 24) if any(w in r for w in ("It can't appear", "first word '", "count-in starts"))]
            assert rows and all(editor.RED in r for r in rows), rows
    e = start()
    settings(e, 2)
    press(e, "\r", *["\b"] * 7, "0:20", "\r")
    says(e, "Screen 2 appears at 0:14.00 - It can't appear after its first word 'six' at 0:14.00. Move 'six' first")
    press(e, "t", ".")
    says(e, "It can't appear after its first word 'six' at 0:14.00. Move 'six' first")
    assert "[screen | appears 0:14.00]" in text(e)
    e = start(SONG.replace("six@", "[screen | count 1 seconds]\nsix@").replace("four@0:12.00 five@0:12.50", "four@0:11.00 five@0:11.50"))
    settings(e, 2)
    press(e, "\r", *["\b"] * 7, "0:20", "\r")
    first = e.count_ins()[1][0][0]
    assert e.appears(1) == first == 1300, (e.appears(1), first)
    says(e, f"Screen 2 can't appear after its count-in starts at {e.clock(first)}. Shorten the count-in or move the first word")


def test_t_nudges_appears():
    """T and then , . nudge it, < > are fine; it goes when the screens are joined."""
    e = start()
    settings(e, 2)
    press(e, "down", ".")
    assert "Press t first" in e.message and "appears 0:" not in text(e)
    press(e, "down", "t", "<", ",")
    assert "[screen | appears 0:12.94]\nsix@" in text(e), text(e)
    press(e, "left", "shift+left")
    assert e.message == editor.TIMING and "[screen | appears 0:12.94]" in text(e)
    press(e, ESC, "del")
    assert "appears" not in text(e) and "five@0:12.50\nsix@" in text(e)
    press(e, UNDO)
    assert "[screen | appears 0:12.94]" in text(e)


def test_appears_before_a_card():
    """In front of the first word: the card gives way, new lines and cards go above it."""
    folder = with_beats()
    e = start(SONG, folder)
    head(e, 1)
    press(e, "\r", "down", "\r", *["\b"] * 7, "6", "\r", "\x1b")
    assert "[screen | appears 0:06.00 | count 4 beats]" in text(e)
    e.audio.playing = True
    e.audio.t = 650
    assert e.appears(0) == 600 and color(e, "two") == UNSUNG
    e.key(" ")
    press(e, "i", "l", "hey", "\r")
    assert "hey@0:06.50\n\n[screen | appears 0:06.00 | count 4 beats]\none@" in text(e), text(e)


def test_a_card_that_would_not_show():
    e = start()
    head(e, 1)
    press(e, "\r", "down", "\r", *["\b"] * 7, "4", "\r")
    assert "won't show" in e.message


def test_names():
    """Names: shown before the number, one of a kind, and nothing is stored for a screen without one."""
    e = start()
    before = text(e)
    head(e, 2)
    e.key(CR)
    assert re.search(r"Name +<None>\n", look(e)), look(e)
    press(e, CR, *"Big  chorus ", CR)
    assert "[screen | name Big chorus]\nsix@" in text(e) and "--- Big chorus (2 of" in look(e) and re.search("Name +Big chorus\n", look(e)), (text(e), look(e))
    press(e, ESC)
    head(e, 1)
    assert "--- Big chorus (2) [" in look(e)
    e.key(CR)
    press(e, CR, *"big chorus", CR)
    assert "Screen 2 is already called Big chorus" in look(e)
    press(e, "x")
    assert e.taken
    press(e, "n")
    assert not e.taken and "name big" not in text(e) and e.view == "screen"
    press(e, CR, *"big chorus", CR, "y")
    assert "[screen | name big chorus | count 4 beats]\none@" in text(e) and "Big chorus" not in text(e) and "--- screen 2 [" in look(e), text(e)
    press(e, UNDO)
    assert "[screen | name Big chorus]\nsix@" in text(e) and "name big" not in text(e)
    press(e, REDO, CR, *["\b"] * 10, CR)
    assert text(e) == before, text(e)
    press(e, CR, *"a|b", CR)
    assert text(e) == before and "cannot have" in e.message
    press(e, CR, *"Verse", CR, ESC)
    assert "Verse (1) appears at" in look(e) and not e.lyrics.drift()
    again = start(None, e.project.folder)
    assert "--- Verse (1 of" in look(again)


def test_appears_says_that_the_words_stay():
    """And t on a line does move them."""
    e = start(cards=False); settings(e, 1); press(e, "t", ","); assert e.message.endswith("appears at 0:08.95. This doesn't move its words. To do that, press t on a line."), e.message
