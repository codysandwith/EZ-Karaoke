"""Shift Everything with pinned screens."""
from songs import CUT, ESC, PIN_FIRST, PINNED, SHIFTY, UNDO, files, fixed, head, held, look, moved, on, press, start, text, two, when


def test_pinned_screens_move_along():
    """Pinned screens. From between a screen and the ones pinned to it: they keep their distance to each other, and what was there before the pin moves along."""
    e = on(start(PINNED, cards=False), "verse")
    before = text(e)
    press(e, "s", ".")
    assert "wop@0:11.50\n\nverse@0:14.05 one@0:14.55\n\n[screen | pin Chorus1 +0:10.05 | before la@0:20.15 la@0:20.65%0Aold@0:21.05]\nla@0:20.05" in text(e) and "[Mid@0:23.05]" in text(e) and "pin Chorus1 +0:30.05]\nla@0:40.05" in text(e), text(e)
    press(e, ESC, UNDO)
    assert text(e) == before


def test_not_from_inside_a_pinned_screen():
    """From inside a pinned screen, or inside the one it follows: not possible, and it says why."""
    before = PINNED
    e = on(start(PINNED, cards=False), "^doo", 1)
    press(e, "s", ".")
    assert e.shifting and text(e) == before and "Screen 3 is pinned to Chorus1, so it only moves as a whole" in e.message and not e.undo, e.message


def test_not_from_inside_a_followed_screen():
    before = PINNED
    e = on(start(PINNED, cards=False), "^doo", 0)
    press(e, "s", ",")
    assert text(e) == before and "Chorus1 would only move in part" in e.message and not e.undo, e.message


def test_a_pinned_screen_before_the_one_it_follows():
    """A pinned screen that comes before the one it follows stays where it is."""
    e = on(start(PIN_FIRST, cards=False), "mid")
    press(e, "s", ".", ESC)
    assert text(e) == PIN_FIRST.replace("-0:10.00", "-0:10.05").replace("mid@0:15.00", "mid@0:15.05").replace("la@0:20.00 la@0:20.50", "la@0:20.05 la@0:20.55"), text(e)


def test_screen_settings_move_along():
    assert held(SHIFTY, 5, 100) == SHIFTY.replace("appears 0:19.00", "appears 0:20.00").replace("appears 0:29.00", "appears 0:30.00") and held(SHIFTY, 7, 100) == SHIFTY.replace("appears 0:29.00", "appears 0:30.00") and held(SHIFTY, 8, -3000) == SHIFTY.replace("appears 0:29.00", "appears 0:00.00")
    assert held(PIN_FIRST, 2, 100) == PIN_FIRST.replace("-0:10.00", "-0:11.00") and held(PIN_FIRST, 3, 100) == PIN_FIRST.replace("-0:10.00", "-0:11.00") and held(PIN_FIRST, 0, 100) == PIN_FIRST and "only moves as a whole" in held(PIN_FIRST, 1, 100) and "only move in part" in held(PIN_FIRST, 4, 100)


def test_pinned_screens_move_as_far_as_the_rest():
    e = fixed(fixed(start(CUT, cards=False), 4, "Chorus"), 5, "Verse")
    was, before = when(e), text(e)
    head(e, 2)
    press(e, "s", *["."] * 10, ESC)
    assert moved(e, was) == [0] * 3 + [50] * 13 and "pin Chorus +0:20.00 |" in text(e) and "pin Verse +0:33.00 |" in text(e), text(e)
    press(e, UNDO)
    assert text(e) == before


def test_a_held_back_word():
    """A pinned screen whose first word is held behind the word in front of it: that word moves once there is room, and it all comes back."""
    HELD = "[screen | name Chorus]\nca@0:10.00 cb@0:11.00 cc@0:12.00\n\nmid@0:20.00 dle@0:30.10\n\nca@0:30.20 cb@0:31.00 cc@0:32.00\n\nnext@0:40.00\n"
    e = fixed(start(HELD, cards=False), 3, "Chorus")
    was, before, n = when(e), text(e), len(e.undo)
    head(e, 3)
    press(e, "s", ".", ".")
    assert moved(e, was) == [0] * 6 + [10] * 3 and "0.10 s later than it was" in look(e)
    press(e, ".")
    assert moved(e, was) == [0] * 5 + [5, 15, 15, 15] and "pin Chorus +0:20.15" in text(e)
    press(e, *[","] * 3, ESC)
    assert text(e) == before and "Nothing was shifted" in e.message and len(e.undo) == n


def test_two_files_with_different_pins():
    """Two screens files with different pins still agree afterwards, and every one of them opens without changing anything."""
    e = fixed(start(CUT.replace("va@0:42.50 vb@0:43.50 vc@0:44.50", "va@0:43.00 vb@0:44.00 vc@0:45.00"), cards=False), 4, "Chorus")
    two(e)
    e = fixed(start(None, e.project.folder, kind="mp4"), 5, "Verse")
    e = start(None, e.project.folder, kind="mp3g")
    f0, was = files(e), when(e)
    head(e, 2)
    press(e, "s", *["."] * 20, ESC)
    assert e.name == "Screens 2" and moved(e, was) == [0] * 3 + [100] * 13 and "pin Verse +0:34.00" in files(e)[1]["Screens 1"] and all("pin Chorus +0:20.00" in t for t in files(e)[1].values())
    for kind in ("mp4", "mp3g"):
        assert files(start(None, e.project.folder, kind=kind)) == files(e), kind
    press(e, UNDO)
    assert files(e) == f0


def test_kept_words_without_times():
    """Words kept from before a pin that were written without times are left as they are."""
    assert "pin Chorus +0:21.00 | before la di]" in held("[screen | name Chorus]\nla@0:10.00 di@0:11.00\n\nmid@0:20.00\n\n[screen | pin Chorus +0:20.00 | before la di]\nla@0:30.00 di@0:31.00\n", 2, 100)
