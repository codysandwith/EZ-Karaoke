"""The full-song shift and the downbeat."""
import re

from ez_karaoke import editor, lyricfile as lf, project as pj
from songs import APP, CR, ESC, Fake, SONG, SUNG, UNDO, UNSUNG, color, line, lit, look, on, press, setting, start, text, with_beats


def test_full_song_shift():
    folder = with_beats()
    def shifted(by): start(SONG, folder).project.set(full_song_shift=by); return start(SONG, folder)
    e = start(SONG, folder)
    first, up = text(e), e.timing()
    e = shifted(-.5)
    assert e.lag == -50 and text(e) == first
    assert e.timing()[1] == [740, 1300, 3740], (up[1], e.timing()[1])
    assert e.count_ins()[0][0] == [t - 50 for t in up[0][0][0]]
    e.audio.playing = True
    e.audio.t = 1010
    assert lit(e).startswith("two"), lit(e)
    assert color(e, "three") == UNSUNG
    e.audio.t = 1050
    assert color(e, "three") == SUNG
    press(e, " ", "del", UNDO)
    assert e.lag == -50 and setting(folder, "full_song_shift") == -.5


def test_pick_the_downbeat():
    """The downbeat, picked from the Project Settings; the Karaoke Editor says so when it isn't set."""
    folder = with_beats()
    def shifted(by): start(SONG, folder).project.set(full_song_shift=by); return start(SONG, folder)
    e = shifted(0)
    assert "Downbeat not set" in look(e) and editor.YELLOW + "Downbeat not set" in "\n".join(e.draw(120, 40))
    press(e, "s")
    assert e.view is None and "song settings" not in look(e)
    press(e, ESC)
    def marking(): e = editor.Editor(pj.Project(folder), "mp4", Fake(), APP, look=True); e.mark_downbeat(); return e
    e = marking()
    assert lit(e) == "one", lit(e)
    press(e, "right")
    assert lit(e) == "two"
    press(e, "down", "left", "left")
    assert lit(e) == "three"
    press(e, *["right"] * 5)
    assert lit(e) == "ven"
    press(e, "left", CR)
    assert e.done == 0 and setting(folder, "downbeat") == {"word": "seven", "time": 14.5} and "Downbeat" not in look(start(None, folder))
    e = marking()
    assert lit(e) == "se", lit(e)
    press(e, "left", ESC)
    assert e.done == 0 and setting(folder, "downbeat")["time"] == 14.5
    e = marking()
    press(e, " ")
    assert e.audio.playing and e.audio.t == 1300 and "pause, on the word" in look(e)
    e.audio.t = 1060
    press(e, CR)
    assert not e.audio.playing and e.done is None and lit(e) == "two", lit(e)
    press(e, CR)
    assert setting(folder, "downbeat")["word"] == "two"


def test_the_downbeat_follows_its_word():
    """The word that was picked takes the downbeat with it, and so the count-in, however it is moved. Other words don't, and neither does adding or deleting some."""
    folder = with_beats()
    e = start("[screen | count 4 beats]\n" + SONG, folder, cards=False, downbeat={"word": "one", "time": 10.0})
    at = lambda: (setting(folder, "downbeat")["time"], e.count_ins()[0][0])
    first = at()
    assert first == (10.0, [800, 850, 900, 950])
    line(e, "one")
    press(e, ",", "<")
    assert at() == (9.94, [794, 844, 894, 944])         # the word itself
    press(e, UNDO)
    assert at()[0] == 9.95
    press(e, UNDO)
    assert at() == first
    press(e, "t", ".", "t")
    assert at()[0] == 10.05                             # the whole line
    press(e, UNDO, "right", ".", "a", "hey", CR)
    assert at() == first                                # another word, and a new one
    press(e, UNDO, UNDO, ESC)
    press(on(e, "one"), "s", ".", ".", ESC)
    assert at()[0] == 10.1                              # Shift Everything
    press(e, UNDO)
    assert at() == first
    press(line(e, "one"), CR, "\b", "\b", "\b", "won", CR)
    assert at() == first                                # typed again
    press(e, "del")
    assert at() == (10.0, [850, 900, 950, 1000])        # deleted: the time stays, and the count-in goes up to the next word
    folder = with_beats()
    e = start("[screen | count 4 beats]\n" + SONG, folder, cards=False, downbeat={"word": "gone", "time": 9.0})
    press(line(e, "one"), ".")
    assert setting(folder, "downbeat")["time"] == 9.0   # on no word at all


def test_the_help_of_the_downbeat_picker():
    """? opens a page of its own, whole in 80 by 24, and closing it leaves the same word picked. ? help is there while it plays too."""
    folder = with_beats()
    start(SONG, folder)
    e = editor.Editor(pj.Project(folder), "mp4", Fake(), APP, look=True)
    e.mark_downbeat()
    press(e, "right")
    before = lit(e)
    assert "ESC cancel" in look(e)
    assert look(e).split("\n")[-1].endswith("? help")
    press(e, "?")
    page = [re.sub(r"\x1b\[[\d;]+m", "", l) for l in e.draw(80, 24)]
    assert "Help: Select Downbeat" in look(e) and "THE SONG" not in look(e) and lit(e) == " OK "
    assert "Leave without changing anything" in "".join(page) and " OK " in "".join(page) and max(map(len, page)) <= 80 and not any("…" in l for l in page), page
    press(e, ESC)
    assert not e.help and e.done is None and lit(e) == before
    press(e, " ")
    assert e.audio.playing and look(e).split("\n")[-1].endswith("? help")


def test_a_missing_downbeat_only_matters_for_beats():
    """The last look before building only brings it up when something is counted in beats."""
    for count, warned in (("4 beats", True), ("4 seconds", False), ("", False)):
        e = start("[screen | count " + count + "]\n" + SONG if count else SONG, with_beats(), cards=False)
        said = editor.problems(e.project, "mp4", APP, 60)[0]
        assert any("downbeat isn't set" in t for t in said) == warned == ("Downbeat not set" in look(e)), (count, said)


def test_a_big_shift_never_hides_a_word():
    """A big shift never hides a word: the screen comes up before anything lights."""
    folder = with_beats()
    for lag in (-300, -30, 30, 300):
        e = start(SONG, folder)
        e.lag = lag
        for n, s in enumerate(lf.screens(e.rows)[0]):
            assert e.appears(n) <= max(0, min([e.lights([s[0], 0])] + e.count_ins().get(n, ([],))[0])), (lag, n)
