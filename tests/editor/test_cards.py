"""Cards: their text, times, graphics and kind."""
import re
from pathlib import Path

from ez_karaoke import editor, images, lyricfile as lf, paths, project as pj, ui
from PIL import Image
from songs import CARD, CR, EARLY, ESC, Keys, NAMES, SONG, UNDO, lit, look, new, on, press, put, settings, start, text, with_beats, word


def test_rename_move_and_delete_a_card():
    """Title and intro are separate cards: move, rename, delete; a deleted one stays deleted."""
    e = start()
    press(e, "down")
    assert word(e) == ("Intro", 500)
    press(e, "\r", "t", ".", ">", "<", "left", "right", "up", "\r", " bit", "\x1b", "\x1b")
    assert "[Intro bit@0:05.05]" in text(e)
    press(e, "up")
    assert word(e) == ("Made Up / In the style of / Nobody", 0)
    press(e, "\r")
    assert " Text                Made Up\n\n" + " " * 27 + "In the style of\n\n" + " " * 27 + "Nobody\n" in re.sub(" +\n", "\n", look(e)), look(e)
    press(e, "\x1b")
    press(e, "del")
    assert "[Made Up" not in text(e)
    f = start(None, e.project.folder)
    assert "[Made Up" not in text(f) and "[Intro bit@" in text(f)


def test_text_on_several_lines():
    """Text on several lines, typed in place: new lines, moving up and down, undo."""
    e = start()
    press(e, "\r", "\r", "\r", "Me", "up", "home", "X", "end", "Y", "\t", "\x1b")
    assert e.rows[e.cur[0]][1] == NAMES[:-6] + "XNobodyY\nMe", e.rows
    assert "XNobodyY\\nMe@0:00.00 | mp4 border (mp4).png" in text(e)
    press(e, "\r", *["up"] * 9, "zz", "down", "down", "down", "q", "\x1b")
    assert e.rows[e.cur[0]][1].startswith("zz") and e.panel == 0
    press(e, UNDO, "\r", "\x1b")
    assert e.message == "Nothing changed."
    press(e, UNDO)
    assert e.rows[e.cur[0]][1] == NAMES
    f = start(None, e.project.folder)
    assert text(f) == text(e)


def test_a_medium_wait_only_gets_a_count_in():
    """A wait of 9 to 15 s only gets a count-in, unless the next screen just repeats the last line."""
    e = start("one@0:04.50 two@0:05.00\n\nthree@0:17.00\n\nthree@0:29.00\n")
    assert "two@0:05.00\n\n[screen | count 4 beats]\nthree@0:17.00\n\nthree@" in text(e), text(e)
    assert "--- screen 2 [0:16.00], counts 4 beats ---" in look(e), look(e)


def test_card_and_count_in_settings():
    folder = with_beats()
    e = start(SONG, folder)
    settings(e, 1)
    press(e, "down", "\r", "\b", "16", "\r")
    assert "[Intro@0:05.00]\n\n[screen | count 16 beats]\none@" in text(e)
    assert e.count_ins()[0] == ([*range(200, 1000, 50)], "beats") and e.appears(0) == 170, e.count_ins()      # all of it, with the lyrics
    press(e, "right")
    assert "count 17 beats" in text(e)
    press(e, UNDO)
    press(e, "down", "right")
    assert "count 16 seconds" in text(e)
    assert e.count_ins()[0] == ([*range(-600, 1000, 100)], "seconds") and e.lead >= 630
    press(e, UNDO, "up", "\r", "\b", "\b", "0", "\r")
    assert "[Intro@0:05.00]\n\none@" in text(e) and 0 not in e.count_ins()
    pic = folder / "my [pic].png"
    Image.new("RGBA", (300, 216)).save(pic)
    from_pic = images.name_for(pic, "mp3g")
    images.save(pic, from_pic, Image.open(pic))
    def pick(e): kind, e.asked = e.asked, None; e.picked(kind, from_pic)
    press(e, "\x1b", "up", "\r", *["down"] * 4, "\r")
    pick(e)
    assert "mp3g my _pic_ (mp3g).png]" in text(e) and pj.graphic("mp3g", from_pic) and "my _pic_ (mp3g)" in look(e), text(e)
    assert text(e).count("| mp4 ") == 1
    press(e, "up", "right")
    assert "mp4 border (mp4).png | mp3g my" in text(e)
    press(e, "up", "\r", "0:08", "\r")
    assert "until 0:08.00" in text(e)
    press(e, "\r", *["\b"] * 8, "\r")
    assert "until" not in text(e)
    press(e, "\r", "0:01", "\r")
    assert "before it starts" in e.message
    press(e, "up", "\r", *["\b"] * 8, "9:00", "\r")
    assert "[Intro@0:10.00" in text(e)
    press(e, "up", "\r", " @|]\\n", "\x1b")
    assert e.rows[e.cur[0]][1] == "Intro @|]\\n"
    press(e, "\x1b")
    assert e.panel is None
    f = start(None, folder)
    assert text(f) == text(e)


def test_an_empty_outro_card():
    """An Outro Card without writers or label has nothing to show; cards stand next to the screens, not under them."""
    e = start("one@0:10.00\n\n[by {writers}@0:20.00 | outro]\n")
    assert "\n  [ Outro Card (empty)  0:20.00 ]" in look(e) and "\n  --- screen 1" in look(e) and "s of silence" in look(e), look(e)


def test_pick_a_graphic():
    """A card's graphic: from the ones that were imported, or none. p shows the one that the cursor is on, and picks nothing."""
    e = start()
    press(e, CR, *["down"] * 3)
    had = e.rows[e.cur[0]][3]["mp4"]
    assert had == "border (mp4).png"
    k = Keys(e, CR)
    k.menu = [ESC]
    editor.loop(e, k)
    assert e.rows[e.cur[0]][3]["mp4"] == had
    lines = [w.strip() for w in k.pages[0].split("\n") if w.strip()]
    assert lines[:4] == ["MP4 Graphic", "Sort: Most recent / Alphabetical", "Search:", "<None>"] and "border (mp4)" in lines, lines
    e.done, seen = None, []
    ui.view = lambda file: seen.append(file) or len(seen) == 1
    k = Keys(e, CR)
    k.menu = ["p", "p", CR, "home", "p", ESC]
    editor.loop(e, k)
    assert seen == [paths.GRAPHICS / "border (mp4).png"] * 2 and "p preview" in k.pages[0] and "Cannot view image" in k.pages[2] and "p preview" not in k.pages[4]
    assert e.rows[e.cur[0]][3]["mp4"] == had
    e.done = None
    k = Keys(e, CR)
    k.menu = ["home", CR]
    editor.loop(e, k)
    assert e.rows[e.cur[0]][3]["mp4"] == "none" and "Graphic for MP4     <None>" in look(e), look(e)


def test_size_characters_are_yellow():
    """In front of a line and in the text of a card, also while it is typed. Not further on in a line."""
    y = lambda c: f"{ui.YELLOW}{c}{ui.OFF}"
    e = start("^_one@0:10.00 a_b@0:11.00\n\n[__Hi^@0:20.00]\n", cards=False)
    raw = lambda: "\n".join(e.draw(140, 60))
    assert ui.INVERT + y("^_") in raw() or y("^_") in raw()
    assert y("_") not in raw().replace(y("^_"), "")
    on(e, "^_one")
    press(e, *["down"] * 2, CR)
    assert y("_") * 2 + "Hi^" in raw(), raw()
    press(e, CR, "home")
    assert ui.INVERT + y("_") + y("_") + "Hi^" in raw()


def test_blank_lines_around_a_text():
    f = start()
    press(f, CR, CR, *["left"] * 60, CR, CR, *["right"] * 60, CR, ESC)
    assert (t := f.rows[f.cur[0]][1]).startswith("\n\n") and not t.startswith("\n\n\n") and t.endswith("\n"), t
    assert look(f).count("<Blank Line>") == 3
    again = lf.join(*lf.split(f.rows))
    assert again[f.cur[0]][1] == t if again[f.cur[0]][0] == "interlude" else any(r[1] == t for r in again if r[0] == "interlude")


def test_preview():
    viewed = []
    editor.ui.view = lambda f: viewed.append(Path(f)) or len(viewed) != 2
    f = start()
    f.app = {**f.app}
    Image.new("RGBA", (1280, 720), (90, 0, 0, 255)).save(paths.GRAPHICS / "border (mp4).png")
    Image.new("RGBA", (300, 216), (90, 0, 0, 255)).save(paths.GRAPHICS / "border (mp3g).png")
    press(f, CR)
    assert "p preview" not in look(f)
    press(f, "p")
    assert f.asked is None
    press(f, *["down"] * 3)
    assert "p preview" in look(f)
    for said in ("The preview is open", "Cannot view image. The preview is here:"):
        f.done = None
        editor.loop(f, Keys(f, "p"))
        assert said in look(f), look(f)
    f.done = None
    press(f, "down")
    editor.loop(f, Keys(f, "P"))
    assert [v.name for v in viewed] == ["EZ Karaoke preview (mp4).png"] * 2 + ["EZ Karaoke preview (mp3g).png"] and Image.open(viewed[2]).size == (1200, 864) and Image.open(viewed[0]).size == (1280, 720)
    f.picked("mp3g", "none")
    press(f, "p")
    assert "Pick a graphic first" in look(f) and f.asked is None


def test_an_outro_close_to_the_end():
    """An outro too close to the end."""
    OUT = {"text": "by {writers}\n\n(c) {label}", "mp4": "none", "mp3g": "none"}
    e = start(None, (lambda f: (put(f, lf.dump(lf.place_cards(lf.parse("one@0:10.00\n\ntwo@0:57.00\n")[0], CARD, OUT, 6000))), f)[1])(new()), app=EARLY, writers="Me")
    assert e.tail == 350, e.tail
    assert "[ by Me  0:58.50 ]" in look(e) or press(e, *["down"] * 9) or "[ by Me  0:58.50 ]" in look(e), look(e)


def test_reset_to_default():
    """Its settings: the kind, and back to the default."""
    e = start()
    press(e, CR, CR, "x", ESC, *["down"] * 6)
    assert lit(e).strip() == "Reset to default" and "Kind" not in look(e)
    press(e, CR)
    assert e.rows[e.cur[0]][1] == NAMES


def test_an_intro_has_no_default():
    e = start()
    press(e, "down", CR, *["down"] * 9)
    assert lit(e).strip() == "Graphic for MP3+G" and "\n  Card\n" in look(e)      # the Intro


def test_the_kind_follows_from_the_place():
    """Which card is which follows from its place, whatever an older file says."""
    kinds = lambda rows: [r[3]["kind"] for r in rows if r[0] == "interlude"]
    OLD = "[A@0:00.00 | outro]\n\n[B@0:01.00 | title]\n\none@0:10.00\n\n[C@0:12.00 | title]\n\ntwo@0:20.00\n\n[D@0:22.00]\n\n[E@0:24.00 | title]\n"
    rows, bad = lf.parse(OLD)
    assert not bad and kinds(rows) == ["title", "", "", "", "outro"]
    assert "title" not in lf.dump(rows) and "outro" not in lf.dump(rows) and kinds(lf.parse("one@0:10.00\n\n[C@0:12.00]\n\ntwo@0:20.00\n")[0]) == [""]
    e = start(OLD, cards=False)
    assert kinds(e.rows) == ["title", "", "", "", "outro"]
    press(e, "home", "del")
    assert kinds(e.rows) == ["title", "", "", "outro"] and "B@" in text(e), text(e)
    press(e, UNDO)
    assert kinds(e.rows) == ["title", "", "", "", "outro"]
