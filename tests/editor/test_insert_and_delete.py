"""Inserting and deleting lines, screens and cards."""
from ez_karaoke import lyricfile as lf
from songs import CR, ESC, UNDO, head, line, look, pause_at, press, start, text, word


def test_insert_and_delete():
    """Insert and delete."""
    e = start()
    pause_at(e, 1060)
    press(e, "i")
    assert "c card" in look(e) and "s screen" in look(e) and "l line" in look(e)
    press(e, ESC)
    assert not e.menu and e.done is None
    press(e, "down", "up", "i", "l", "hey", ESC)
    assert "three@0:11.00\nhey@0:11.33\nfour@" in text(e) and word(e)[0] == "hey" and e.view is None, text(e)
    press(e, UNDO)
    press(e, "i", "s")
    assert "three@0:11.00\n\nfour@" in text(e) and word(e)[0] == "screen 2"
    press(e, "del")
    assert "three@0:11.00\nfour@" in text(e) and word(e)[0] == "four" and "Joined" in e.message
    press(e, "i", "s")
    assert e.prompt
    press(e, "new one", CR)
    assert "five@0:12.50\n\nnew@0:13.00 one@0:13.35\n\nsix@" in text(e), text(e)
    press(e, UNDO)
    press(e, "i", "c")
    assert "may flash" in e.message and e.panel == 0 and "five@0:12.50\n\n[Interlude@0:13.25]\n\nsix" in text(e), text(e)
    press(e, CR, " 2", ESC, ESC)
    assert "[Interlude 2@0:13.25]" in text(e)
    press(e, "down", "del")
    assert "Interlude above" in e.message
    press(e, "up", "del", "down")
    assert "Interlude 2" not in text(e)
    head(e, 1)
    press(e, "del")
    assert "first screen" in e.message
    head(e, 2)
    press(e, "i", "l", "fin", CR)
    assert "eight@0:15.00\nfin@0:15.60\n\n[Interlude" in text(e), text(e)
    press(e, UNDO)      # after a screen: at its end


def test_delete_a_line():
    e = start()
    pause_at(e, 1210)
    press(e, "del")
    assert "four@" not in text(e) and word(e)[0] == "one" or word(e)[0] == "six"
    press(e, UNDO)
    assert "four@0:12.00 five" in text(e)


def test_the_last_line_cannot_go():
    e = start("a@0:01.00\n")
    e.cur = [r for r, x in enumerate(e.rows) if x[0] == "line"][:1] + [0]
    press(e, "del")
    assert "no lyrics" in e.message


def test_insert_from_inside_a_line():
    e = line(start(), "one")
    press(e, "i", "s")
    assert e.view == "screen" and "three@0:11.00\n\nfour@" in text(e) and not e.breaks(e.cur[0])
    press(e, "i", "l", "q", CR)
    assert word(e)[0] == "q" and e.view == "screen"
    press(e, "i", "c")
    assert e.view is None and e.panel == 0 and not e.audio.playing and e.audio.region is None


def test_insert_a_line_in_a_gap():
    """Where the song was paused: in a gap, in the intro, in a count-in."""
    e = start()
    pause_at(e, 2500)
    press(e, "i", "l", "woah oh", CR)
    assert "\n\nwoah@0:25.00 oh@0:25.35\n" in text(e) and word(e) == ("woah", 2500), text(e)
    assert [len(s) for s in lf.screens(e.rows)[0]] == [2, 1, 1, 1]


def test_insert_a_card_after_the_last_word():
    e = start()
    pause_at(e, 1300)
    press(e, "i", "c")
    assert "five@0:12.50\n\n[Interlude@0:13.00]\n\nsix" in text(e), text(e)
    press(e, ESC, "del")
    assert text(start(None, e.project.folder)).count("[Interlude@0") == 1


def test_insert_a_card_before_the_intro():
    e = start()
    pause_at(e, 400)
    press(e, "i", "c")
    assert "\n\n[Intro@0:04.00]\n\n[Intro@0:05.00]\n\n[screen | count 4 beats]\none@" in text(e), text(e)
    assert word(e) == ("Intro", 400)


def test_insert_a_line_before_the_intro():
    e = start()
    pause_at(e, 300)
    press(e, "i", "l", "ooh ooh", CR)
    assert "border (mp3g).png]\n\nooh@0:03.00 ooh@0:03.35\n\n[Intro@0:05.00]\n\n[screen | count 4 beats]\none@" in text(e) and word(e) == ("ooh", 300), text(e)


def test_insert_a_line_in_a_count_in():
    e = start()
    pause_at(e, 3950)
    press(e, "i", "l", "la", CR)
    assert "la@0:39.50\n\n[screen | count 4 beats]\nnine@" in text(e), text(e)


def test_insert_a_card_in_a_count_in():
    e = start()
    pause_at(e, 950)
    press(e, "i", "c")
    assert "[Intro@0:09.50]\n\n[screen | count 4 beats]\none@" in text(e), text(e)
