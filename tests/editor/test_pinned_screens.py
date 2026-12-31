"""Screens pinned to another one."""
import re

from ez_karaoke import build, editor, lyricfile as lf
from songs import CR, ESC, Keys, LA, PINNED, REDO, UNDO, files, head, line, lit, look, pause_at, pin, press, start, text, two


def test_nothing_to_pin_to():
    e = start("a@0:01.00\n\nb@0:02.00\n", cards=False)
    head(e, 1)
    press(e, CR, *["down"] * 5)
    assert "No other screen has a name yet." in look(e)
    press(e, CR)
    assert not e.asked and e.message == "No other screen has a name yet."


def test_pin_change_and_let_go():
    e = start(LA, cards=False)
    before = text(e)
    pin(e, 3, "Chorus1")
    after = "[screen | pin Chorus1 +0:10.10 | before la@0:20.10 dida@0:20.60 oh@0:21.00 oh@0:21.50]\nla@0:20.10 di@0:20.60|da@0:20.90\n^doo@0:21.10\n"
    assert after in text(e) and re.search("Pin Lyrics To +Chorus1", look(e)) and "--- Chorus1* (3 of 4) [" in look(e), (text(e), look(e))
    press(e, UNDO)
    assert text(e) == before
    press(e, REDO)
    assert after in text(e)
    press(e, ESC)
    line(e, "la", 1)
    press(e, CR, *["\b"] * 9, *"hey now", CR, ".", ESC)
    assert "la@0:10.00 hey@0:10.55 now@0:10.80" in text(e) and "la@0:20.10 hey@0:20.65 now@0:20.90\n^doo@0:21.10" in text(e), text(e)      # changed once, changed twice
    line(e, "^doo")
    press(e, "a", *"wop", CR, ESC)
    assert text(e).count("wop") == 2
    saved = text(e)
    head(e, 3)
    e.key("down")
    press(e, CR, "right", ",")
    assert "pinned to Chorus1" in e.message and text(e) == saved
    press(e, "del")
    assert text(e) == saved
    press(e, "\\")
    assert text(e) == saved
    press(e, "t", ".")
    assert "whole screen" in look(e) and "pin Chorus1 +0:10.15" in text(e) and "la@0:20.15 hey@0:20.70 now@0:20.95\n^doo@0:21.15" in text(e) and "la@0:10.00 hey" in text(e), text(e)
    press(e, "t", ESC)
    saved = text(e)
    head(e, 3)
    press(e, "del")
    assert text(e) == saved and "pinned" in e.message, e.message
    head(e, 1)
    e.key("down")
    press(e, "i", "s")
    assert text(e) == saved and "stay one screen" in e.message, e.message
    head(e, 1)
    press(e, CR, "down", "down", "down", "down", "down", CR)
    assert "Screen 3 is pinned to this one." == e.message, e.message
    press(e, *["up"] * 5, CR, *["\b"] * 7, CR)
    assert text(e) == saved and "is pinned to this one" in e.message, e.message
    press(e, CR, *["\b"] * 7, *"Hook", CR, ESC)
    assert "[screen | name Hook]" in text(e) and "pin Hook +0:10.15" in text(e), text(e)
    head(e, 4)
    press(e, CR, CR, *"hook", CR, "y")
    assert "[screen | name hook]\nend@" in text(e) and "hook -0:09.85" in text(e) and "\nend@0:20.15\n" in text(e), text(e)
    press(e, UNDO, ESC)
    saved = text(e)      # the pin goes where the name goes
    pin(e, 3, None)
    assert "Removing Hook pin. Replace with:\nk a copy of Hook   r the pre-pin timing and words   ESC cancel, stay pinned" in look(e), look(e)
    press(e, "x")
    assert e.leaving
    press(e, ESC)
    assert not e.leaving and text(e) == saved
    pin(e, 3, None)
    press(e, "k")
    assert "pin" not in text(e) and "before" not in text(e) and "la@0:20.15 hey@0:20.70" in text(e), text(e)
    press(e, UNDO)
    assert text(e) == saved
    pin(e, 3, None)
    press(e, "r")
    assert "\n\nla@0:20.10 dida@0:20.60 oh@0:21.00 oh@0:21.50\n\n" in text(e) and "pin" not in text(e), text(e)


def test_moving_the_followed_screen_leaves_the_pinned_one():
    """When a pinned screen starts is its own: moving all of the screen it follows leaves it alone, correcting a word there corrects it here too."""
    FOO = "[screen | name Foo]\nfoo@0:20.00 foe@0:21.00 fum@0:22.00\n\nmid@0:40.00\n\n[screen | pin Foo +0:40.00]\nfoo@1:00.00 foe@1:01.00 fum@1:02.00\n"
    BAR = "foo@1:00.00 foe@1:01.00 fum@1:02.00"
    e = start(FOO, cards=False)
    before = text(e)
    line(e, "foo")
    press(e, "t", ".", ".")
    assert "foo@0:20.10 foe@0:21.10 fum@0:22.10" in text(e) and BAR in text(e) and "pin Foo +0:39.90" in text(e), text(e)
    press(e, UNDO, UNDO)
    assert text(e) == before
    e = start(FOO, cards=False)
    e.move([(e.pieces(e.stops()[0][0])[0], 1)], 10, "'foo'")
    assert "foo@0:20.10 foe@0:21.00" in text(e) and "foo@1:00.10 foe@1:01.00 fum@1:02.00" in text(e) and "pin Foo +0:40.00" in text(e), text(e)


def test_followed_screen_split_in_another_file():
    """Another screens file where Foo is only a part of a bigger screen: there it is a correction, and all the files agree."""
    TWO = "[screen | name Foo]\nfoo@0:20.00 foe@0:21.00\nfum@0:22.00\n\nmid@0:40.00\n\n[screen | pin Foo +0:40.00]\nfoo@1:00.00 foe@1:01.00\nfum@1:02.00\n"
    SPLIT = "[screen | name Foo]\nfoo foe\n\nfum\n\nmid\n\n[screen | pin Foo +0:40.00]\nfoo foe\n\nfum\n"
    for shown in ("mp4", "mp3g"):
        e = start(TWO, cards=False)
        two(e)
        e.lyrics.file("Screens 2").write_text(SPLIT, encoding="utf-8")
        e = start(None, e.project.folder, kind=shown)
        line(e, "foo")
        press(e, "t", ".")
        w, screens = files(e)
        assert "0:20.05" in w and "1:00.05" in w and all("pin Foo +0:40.00" in s for s in screens.values()), (shown, w, screens, e.message)
        for s in screens.values():
            r = lf.join(w, s)
            assert lf.dump(lf.pinned(r)) == lf.dump(r)


def test_squeezed_before_the_next_screen():
    """No room for all of it before the next screen: squeezed there, and whole again when there is."""
    e = start(LA.replace("oh@0:21.00 oh@0:21.50\n\nend@0:30.00", "\n\nend@0:20.80"), cards=False)
    pin(e, 3, "Chorus1")
    assert "di@0:20.60|da@0:20.80\n^doo@0:20.80\n\nend@0:20.80" in text(e), text(e)
    press(e, ESC)
    line(e, "end")
    press(e, *["."] * 10)
    assert "da@0:20.90\n^doo@0:21.10\n\nend@0:21.30" in text(e), text(e)


def test_pinned_by_hand():
    e = start(PINNED, cards=False)
    pin(e, 5, None)
    assert "pre-pin" not in look(e) and "k a copy of " in look(e), look(e)
    press(e, "r")
    assert e.leaving
    press(e, "k")
    assert text(e).count("pin Chorus1") == 1      # pinned by hand: nothing to go back to


def test_pin_through_the_drop_down():
    e = start(PINNED, cards=False)
    head(e, 4)
    e.key(CR)
    press(e, *["down"] * 5)
    k = Keys(e, CR)
    k.menu = ["down", CR]
    editor.loop(e, k)
    assert [w.strip() for w in k.pages[0].split("\n") if w.strip()][:3] == ["Pin Lyrics To", "<None>", "Chorus1"], k.pages
    assert "name Bridge | pin Chorus1" in text(e), text(e)


def test_words_cut_off_by_the_next_screen():
    """Too long for its place: the next screen doesn't wait for the words that are cut off."""
    e = start("[screen | name C]\na@0:00.00 b@0:01.00 c@0:02.00 d@0:03.00\n\n[screen | pin C +0:20.00]\nx@0:20.00\n\ne@0:22.00 f@0:23.00\n", cards=False)
    assert e.appears(2) == 2150 and "cuts off: c d" in look(e) or press(e, *["down"] * 4) or e.appears(2) == 2150 and "cuts off: c d" in look(e), (e.appears(2), look(e))
    shown, *_ = build.lay_out("mp4", 50, *build.read(e.project, "mp4"), None, None, 0, 60, 0, 0)
    assert [s[:2] for s in shown][1:] == [[1900, 2150], [2150, 2700]], shown


def test_pins_in_two_screens_files():
    """Screens files of their own, both with the same pin: a change goes everywhere, and None in one lets go in the other."""
    e = start(PINNED, cards=False)
    two(e)
    e = start(None, e.project.folder)
    line(e, "la")
    press(e, ".")
    assert files(e)[0].count("la@0:10.05") == files(e)[0].count("la@0:20.05") == files(e)[0].count("la@0:40.05") == 1 and not e.lyrics.drift()
    press(e, ESC)
    pin(e, 3, None)
    press(e, "r")
    assert "la@0:20.10 la@0:20.60 old@0:21.00" in files(e)[0] and all(t.count("pin Chorus1") == 1 for t in files(e)[1].values()) and not e.lyrics.drift(), files(e)
    other = start(None, e.project.folder, kind="mp3g")
    assert other.name == "Screens 2"
    other.close_screen() if other.view else None
    pin(other, 2, "Bridge")
    assert all("verse" not in t for t in files(other)) and files(other)[1]["Screens 1"].count("here we go") == 2, files(other)
    e = start(None, e.project.folder)
    head(e, 2)
    e.key("down")
    press(e, CR, ".")
    assert 'In "Screens 2": Those words are pinned to Bridge.' in e.message, e.message


def test_a_hand_edit_reaches_the_pinned_screens():
    """Edited by hand: the file is brought up to date when it's opened, and built that way too."""
    e = start(PINNED.replace("la@0:10.00", "lo@0:10.10"), cards=False)
    assert "lo@0:20.10 di" in text(e) and "lo@0:40.10 di" in text(e)


def test_kept_words_with_odd_characters():
    assert lf.unhide(lf.hide([[[["a%[]", 100]]]])) == [[[["a%[]", 100]]]]


def test_the_names_are_yellow():
    """A screen's name is yellow above its lyrics. A pinned one goes by the name it is pinned to, with a *, or by its own if it has one. A red or highlighted line has one color."""
    PINNED = "[screen | name Foo]\nfoo@0:20.00\n\nmid@0:40.00\n\n[screen | {}pin Foo +0:40.00]\nfoo@1:00.00\n"
    page = lambda e: "".join(e.draw(100, 60))
    e = start(PINNED.format(""), cards=False)
    pause_at(e, 4000)
    assert f"{editor.YELLOW}Foo*{editor.OFF}" in page(e) and "--- Foo* (3) [1:0" not in look(e) and "--- Foo* (3) [0:59.00] ---" in look(e) and "--- screen 2 of 3 [0:39.00] ---" in look(e), look(e)
    pause_at(e, 2000)
    assert f"{editor.YELLOW}Foo{editor.OFF}" in page(e) and "--- Foo (1 of 3) [0:19.00] ---" in look(e), look(e)
    e.cur = [e.cur[0], -1]
    assert f"{editor.YELLOW}Foo{editor.OFF}" not in page(e) and lit(e).startswith("--- Foo (1 of 3) ["), lit(e)
    e = start(PINNED.format("name Bar | "), cards=False)
    assert "--- Bar (3), pinned to Foo [0:59.00] ---" in look(e), look(e)
