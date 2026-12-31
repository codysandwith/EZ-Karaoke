"""Shift Everything: s, then , and . move all that comes after the cursor."""
import re

from ez_karaoke import editor, lyricfile as lf, project as pj
from songs import APP, CARD, CR, ESC, Fake, PINNED, REDO, UNDO, files, head, lit, look, new, on, pause_at, press, put, settings, shifty, start, text, two


def test_everything_after_the_cursor_moves():
    """The warning is there twice, as wide as the window, and the red line is above the first thing that moves."""
    e = on(shifty(), "three")
    press(e, "s")
    page = e.draw(100, 30)
    assert "it all moves" not in look(e) and "Left and right" not in look(e)
    assert e.shifting and sum(editor.ALARM in l and "SHIFT EVERYTHING" in l and len(l) > 99 for l in page) == 2
    assert "one two" in look(e).split("▼")[0] and "three four" in look(e).split("▼")[-1] and "From 'three four': not moved yet." in look(e)
    press(e, ".", ">")
    assert "one@0:10.00 two@0:10.50\nthree@0:12.06 four@0:12.56\n\n[Break@0:15.06 | until 0:18.06]\n\n[screen | appears 0:19.06]\nfive@0:20.06 six@0:20.56\n\n[screen | appears 0:29.06]\nseven@0:30.06 eight@0:30.56" in text(e), text(e)
    assert "0.06 s later than it was" in look(e) and len(e.undo) == 1
    for k in ("del", "left", "right", "shift+left", "s", CR, "i", "up", "down", "0", "t", "a", "\\", REDO, "media stop"):
        press(e, k)
        assert e.shifting and "ESC ends it" in e.message and "three@0:12.06" in text(e) and e.view is None and not e.menu, k
    press(e, "?")
    assert e.help and "undo all unsaved changes" in look(e) and lit(e) == " OK "
    press(e, ESC)
    assert e.shifting and not e.help
    press(e, "-")
    assert e.shifting and e.audio.speed == 75
    press(e, "+")
    assert e.audio.speed == 100


def test_it_stops_at_the_neighbors_and_is_one_undo_step():
    """It stops at the word before it, and at the end of the song."""
    e = on(shifty(), "three")
    before = text(e)
    press(e, "s", ".", ">")
    press(e, *[","] * 32)
    assert "two@0:10.50\nthree@0:10.50 four@0:11.00\n\n[Break@0:13.50 | until 0:16.50]\n\n[screen | appears 0:17.50]\nfive@0:18.50" in text(e) and "as far as it can go" in e.message and "1.50 s earlier than it was" in look(e), text(e)
    press(e, ",")
    assert "against its neighbor" in e.message and "three@0:10.50" in text(e)
    e.shift_all(9000)
    assert "eight@1:00.00" in text(e) and "three@0:41.50" in text(e) and "as far as it can go" in e.message
    press(e, ".")
    assert "already at the end of the song" in e.message
    # done: one step to undo, however many keys it took
    assert len(e.undo) == 1
    press(e, ESC)
    assert not e.shifting and e.message == "Shifted everything from there on 29.50 s later. CTRL+Z undoes it." and "SHIFT" not in look(e) and e.done is None
    press(e, UNDO)
    assert text(e) == before and not e.undo
    press(e, REDO)
    assert "eight@1:00.00" in text(e)
    press(e, UNDO)


def test_undo_while_shifting():
    """CTRL+Z while it is on takes back the shift so far, and nothing from before it."""
    e = shifty()
    before = text(e)
    settings(e, 3)
    press(e, ESC)
    press(e, "s", UNDO)
    assert e.shifting and "Nothing has been shifted yet" in e.message and text(e) == before
    press(e, ",", ",", UNDO)
    assert e.shifting and text(e) == before and "Took back the whole shift" in e.message and not e.undo
    press(e, ".", ESC)
    assert not e.shifting and "seven@0:30.05" in text(e) and "six@0:20.50" in text(e) and len(e.undo) == 1
    # there and back again: nothing to undo
    press(e, UNDO, "s", ".", ",", ESC)
    assert not e.shifting and "Nothing was shifted" in e.message and text(e) == before and not e.undo


def test_from_a_card():
    """From a card: it moves too. From the screen itself: the same as from its first line."""
    e = shifty()
    press(e, *["down"] * 4, "s", ",")
    assert "From [ Break ]" in look(e) and "four@0:12.50\n\n[Break@0:14.95 | until 0:17.95]\n\n[screen | appears 0:18.95]\nfive@0:19.95" in text(e), text(e)


def test_from_a_screen():
    e = shifty()
    head(e, 2)
    press(e, "s", ".")
    assert "From screen 2" in look(e) and "[Break@0:15.00 | until 0:18.00]\n\n[screen | appears 0:19.05]\nfive@0:20.05" in text(e)


def test_from_a_first_line():
    e = on(shifty(), "five")
    press(e, "s", ".")
    assert "From screen 2" in look(e) and "until 0:18.00]\n\n[screen | appears 0:19.05]\nfive@0:20.05" in text(e)


def test_the_first_card_stays():
    """The card the song starts with stays: from there, it's everything after it."""
    e = shifty()
    press(e, "s", ".")
    assert "From screen 1" in look(e) and "[Start@0:00.00]\n\none@0:10.05" in text(e) and "eight@0:30.55" in text(e) and "[ Start" in look(e).split("▼")[0]


def test_the_title_card_stays():
    e = start()
    press(e, "s", ",")
    assert "From [ Intro ]" in look(e) and "Nobody@0:00.00" in text(e) and "[Intro@0:04.95]" in text(e) and "ten@0:40.45" in text(e)


def test_while_the_song_plays():
    """While the song plays: s pauses, and it's from the line being sung. SPACE plays from just before that, and the place stays where it is."""
    e = shifty()
    e.audio.playing = True
    e.audio.t = 1210
    press(e, "s")
    assert e.shifting and not e.audio.playing and "From 'three four'" in look(e)
    press(e, " ")
    assert e.audio.playing and e.audio.t == 1200 - editor.RUN_UP
    e.audio.t = 2500
    press(e, ".")
    assert e.audio.playing and "three@0:12.05" in text(e)
    press(e, " ")
    assert not e.audio.playing and e.at == 2500 and "From 'three four'" in look(e)
    press(e, ",", " ", ESC)
    assert not e.audio.playing and not e.shifting and "Nothing was shifted" in e.message and not e.undo


def test_the_other_screens_file_moves_too():
    """The other screens file has Appears times of its own: they move too."""
    e = shifty()
    two(e)
    e = on(start(None, e.project.folder), "five")
    press(e, "s", ".", ESC)
    assert all("[screen | appears 0:19.05]\nfive five" in s.replace("six", "five") and "appears 0:29.05" in s for s in files(e)[1].values()), files(e)[1]
    press(e, UNDO)
    assert all("appears 0:19.00" in s and "appears 0:29.00" in s for s in files(e)[1].values())


def test_a_failed_step_is_taken_back():
    """A step that goes wrong is taken back before the error goes on: half a step is never left to be saved."""
    e = shifty()
    before = e.state()
    def broken(): e.put(e.words()[3], 5000); raise OSError("made up")
    try:
        e.change("", broken)
        assert False
    except OSError:
        assert e.state() == before and not e.undo


def test_s_and_escape_change_nothing():
    """S and ESC with nothing done: as if they were never pressed. SPACE carries on from where it was paused."""
    e = shifty()
    pause_at(e, 1230)
    press(e, "s", ESC)
    assert not e.moved
    e.key(" ")
    assert e.audio.t == 1230


def test_playing_or_shifting_moves_the_place():
    e = shifty()
    pause_at(e, 1230)
    press(e, "s", " ", " ", ESC)
    assert e.moved
    e = shifty()
    pause_at(e, 1230)
    press(e, "s", ".", ESC)
    assert e.moved


def test_the_song_ends_while_shifting():
    """The song plays to its end while it is on: the red line stays on what is being shifted."""
    e = on(shifty(), "three")
    cur = list(e.cur)
    press(e, "s", ".", " ")
    e.audio.t = 6000
    e.ended()
    assert e.shifting and e.cur == cur and not e.audio.playing and "▼" in look(e) and e.message == "That's the end of the song."
    press(e, ",", ESC)
    assert e.cur == cur and "Nothing was shifted" in e.message


def test_the_song_ends_while_picking_the_downbeat():
    """And in the downbeat picker, where only a word can be picked: the last word, not the Outro Card."""
    folder = new()
    put(folder, lf.dump(lf.place_cards(lf.parse("one@0:10.00\n\ntwo@0:50.00\n")[0], CARD, {"text": "by {writers}", "mp4": "none", "mp3g": "none"}, 6000)))
    pj.Project.make(folder, title="Made Up", artist="Nobody", raw_lyric_file="Made Up", writers="Me")
    e = editor.Editor(pj.Project(folder), "mp4", Fake(), APP, look=True)
    e.mark_downbeat()
    press(e, " ")
    e.audio.t = 6000
    e.ended()
    assert e.view == "one" and e.text_of(e.cur) == "two" and not e.audio.playing and e.draw(80, 24)


def test_nothing_is_cut_off_in_80_columns():
    """In a window of 80 columns nothing the mode says is cut off: the warning, the reason why it cannot be done, the keys, the help."""
    bare = lambda e: [re.sub(r"\x1b\[[\d;]+m", "", l) for l in e.draw(80, 24)]
    e = on(start(PINNED, cards=False), "^doo", 1)
    press(e, "s", ".")
    page = bare(e)
    assert max(map(len, page)) <= 80 and sum(editor.SHIFT_ALARM in l for l in page) == 2
    assert "so it only moves as a whole. Start from its" in page[-4] and page[-3].strip() == "first line." and page[-2] == "Player: SPACE play/pause   + - speed   TAB track" and page[-1].startswith("Shift: , . adjust timing   < > fine adjust   CTRL+Z revert changes") and page[-1].endswith("? help"), page[-6:]
    press(e, "?")
    page = bare(e)
    assert max(map(len, page)) <= 80 and len(page) <= 24 and not any("…" in l for l in page) and "A card that the song starts with stays where it is." in "\n".join(page)


def test_appears_cannot_go_below_zero():
    """An Appears cannot go before 0:00.00. Further earlier than that and back again, it is where it was."""
    ZERO = "[Start@0:00.00]\n\n[screen | appears 0:00.20]\none@0:01.00 two@0:01.50\n\n[screen | appears 0:04.00]\nthree@0:05.00\n"
    e = start(ZERO, cards=False)
    press(e, "s", *[","] * 10)
    assert "[screen | appears 0:00.00]\none@0:00.50 two@0:01.00\n\n[screen | appears 0:03.50]\nthree@0:04.50" in text(e)
    press(e, *["."] * 10, ESC)
    assert text(e) == ZERO and "Nothing was shifted" in e.message and not e.undo


def test_a_screens_file_that_does_not_match():
    """Another screens file that doesn't match the words: nothing moves, nothing is saved, and it says which file."""
    DRIFT = "[screen | name Chorus]\nla@0:10.00 di@0:11.00 da@0:12.00\n\nmid@0:20.00 dle@0:21.00\n\n[Break@0:25.00 | until 0:28.00]\n\n[screen | appears 0:29.00]\nend@0:40.00 ing@0:41.00\n"
    e = start(DRIFT, cards=False)
    two(e)
    f = e.lyrics.file("Screens 2")
    f.write_text(f.read_text(encoding="utf-8").replace("mid dle", "middle"), encoding="utf-8")
    e = on(start(None, e.project.folder, kind="mp4"), "mid")
    f0, n = files(e), len(e.undo)
    press(e, "s", ".")
    assert e.shifting and e.message == '"Screens 2" doesn\'t match the words. Open the project again to repair it.' and files(e) == f0 and len(e.undo) == n
    press(e, ESC)
    assert "Nothing was shifted" in e.message and files(e) == f0 and len(e.undo) == n


def test_a_file_laid_out_by_hand_is_left_alone():
    """Another screens file that was laid out by hand is only written again when something in it changes."""
    TIDY = "one@0:10.00 two@0:11.00\nthree@0:12.00 four@0:13.00\n\nfive@0:20.00 six@0:21.00\n\nseven@0:30.00 eight@0:31.00\n"
    e = start(TIDY, cards=False)
    two(e)
    f = e.lyrics.file("Screens 2")
    f.write_text(f.read_text(encoding="utf-8").replace("one two\nthree four", "one two three four"), encoding="utf-8")
    e = on(start(None, e.project.folder, kind="mp4"), "one")
    press(e, "i", "c", ESC)
    f0, n = files(e), len(e.undo)
    on(e, "seven")
    press(e, "s", ".", ",", ESC)
    assert "Nothing was shifted" in e.message and files(e) == f0 and len(e.undo) == n
    on(e, "seven")
    press(e, "s", ".", ESC)
    assert files(e)[1]["Screens 2"] == f0[1]["Screens 2"] and "seven@0:30.05" in files(e)[0] and len(e.undo) == n + 1
