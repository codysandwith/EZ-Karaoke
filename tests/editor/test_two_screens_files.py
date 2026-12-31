"""The MP4 and the MP3+G on screens of their own."""
from ez_karaoke import lyricfile as lf
from songs import CR, ESC, UNDO, files, head, line, look, pause_at, press, start, two


def test_words_are_shared_and_breaks_are_not():
    """The MP4 and the MP3+G on screens of their own: words are shared, breaks aren't."""
    e = start()
    two(e)
    e = start(None, e.project.folder)
    assert e.kinds == ["mp4"] and "MP4   0:" in look(e) and "MP3+G" not in look(e).split("PAUSED")[0]
    line(e, "one", 1)
    press(e, "\\")
    w, s = files(e)
    assert "one two\nthree" in s["Screens 1"] and "one two three\nfour five" in s["Screens 2"]
    press(e, "del")
    press(e, CR, "x yy", CR)
    w, s = files(e)
    assert "one twox yy three" in s["Screens 1"].replace("\nthree", " three") and "one twox yy three\nfour" in s["Screens 2"], s
    press(e, ESC)
    line(e, "four")
    press(e, ESC, "del")
    w, s = files(e)
    assert "four" not in w and "three\n\nsix" in s["Screens 2"], s
    press(e, UNDO)
    assert "three\nfour five\n\nsix" in files(e)[1]["Screens 2"]
    press(e, "i", "s")
    w, s = files(e)
    f = start(None, e.project.folder, kind="mp3g")
    assert f.kinds == ["mp3g"] and f.name == "Screens 2"
    press(f, UNDO)
    assert not f.lyrics.drift() and len(f.undo) == len(e.undo) - 1
    head(f, 2)
    press(f, "i", "l", "brand new", CR)
    w, s = files(f)
    assert "\nbrand new\n" in s["Screens 2"] and "\nbrand new\n" in s["Screens 1"], s      # a new line is one in both
    line(f, "nine")
    press(f, CR, "\b", "\b", "\b", "\b", "#9", ESC)
    assert "cannot start" in f.message


def test_a_card_cuts_a_screen_in_every_version():
    """A card cuts a screen in every version, and nothing is lost when it goes."""
    e = start()
    two(e)
    e = start(None, e.project.folder)
    pause_at(e, 1150)
    press(e, "i", "c")
    f = start(None, e.project.folder, kind="mp3g")
    assert len(lf.screens(f.rows)[0]) == 4
    press(f, UNDO)
    assert len(lf.screens(f.rows)[0]) == 3 and not f.lyrics.drift()


def test_repair():
    """Repair: words come from words.txt, and the breaks that can be placed stay."""
    e = start()
    file = e.lyrics.file("Screens 1")
    file.write_text(file.read_text(encoding="utf-8").replace("four five", "for five six"), encoding="utf-8")
    d = e.lyrics.drift()["Screens 1"]
    assert (d.at, d.there, d.wanted) == (4, "for", "four") and "Word 4" in str(d)
    e.lyrics.repair("Screens 1")
    assert not e.lyrics.drift() and "three\nfour five\n\nsix seven" in file.read_text(encoding="utf-8")
    f = start(None, e.project.folder)
    assert f.undo == []
