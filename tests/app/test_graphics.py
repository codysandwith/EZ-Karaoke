"""Importing graphics, and using them on cards."""
import io
import os

from ez_karaoke import app, cards, covers, images, songinfo
import numpy as np
from ez_karaoke import paths
import pytest
from PIL import Image
from ez_karaoke import ui
from stage import CR, ESC, Script, have, imported, photo, plain


def test_every_answer_to_every_question():
    """Graphics: every answer to every question, for both formats."""
    def fitted(size, kind, *answers, color=(200, 30, 30, 255)):
        asked, shown, answers = [], [], list(answers); got = images.fit(Image.new("RGBA", size, color), kind, lambda wrong, ways, seen: asked.append((wrong, ways)) or shown.append(seen(answers[0] or 0)) or answers.pop(0)); assert not answers, asked
        assert all(p.size == images.SIZE[kind] for p in shown) and (not asked or got is None or np.array_equal(np.array(shown[-1]), np.array(got)))      # the last preview is what comes out
        return got and np.array(got)[..., 3] > 127, asked
    for size, kind, answers, ways, filled in (
        ((1280, 720), "mp4", [], [], (1280, 720)), ((300, 216), "mp3g", [], [], (288, 192)), ((288, 216), "mp3g", [], [], (288, 192)), ((288, 192), "mp3g", [], [], (288, 192)),
        ((1920, 1080), "mp4", [], [], (1280, 720)), ((640, 360), "mp4", [0], ["Stretch it"], (1280, 720)), ((640, 360), "mp4", [1], ["Add a border"], (640, 360)),
        ((800, 600), "mp4", [0, 0], ["Add bars", "Stretch it"], (960, 720)), ((800, 600), "mp4", [1, 0], ["Crop the top and bottom", "Stretch it"], (1280, 720)), ((4000, 1000), "mp4", [0], ["Add bars"], (1280, 320)), ((4000, 1000), "mp4", [1], ["Crop the sides"], (1280, 720)),
        ((1024, 768), "mp3g", [], [], (288, 192)), ((1280, 720), "mp3g", [0], ["Add bars"], (288, 144)), ((1280, 720), "mp3g", [1], ["Crop the sides"], (288, 192)), ((100, 400), "mp3g", [0], ["Add bars"], (54, 192)), ((100, 72), "mp3g", [1], ["Add a border"], (100, 72)),
        ((960, 960), "mp3g", [0], ["Add bars"], (216, 192)), ((960, 960), "mp3g", [1], ["Crop the top and bottom"], (288, 192)), ((960, 960), "mp4", [0], ["Add bars"], (720, 720))):
        got, asked = fitted(size, kind, *answers)
        assert got.shape == images.SIZE[kind][::-1], (size, got.shape)
        assert [w[i] for (_, w), i in zip(asked, answers)] == ways, (size, asked)
        assert abs(got.any(0).sum() - filled[0]) <= 2 and abs(got.any(1).sum() - filled[1]) <= 2, (size, kind, answers, got.any(0).sum(), got.any(1).sum())
        assert (got == got[::-1, ::-1]).mean() > .98      # the same on both sides
        if kind == "mp3g": ring = got.copy(); ring[12:-12, 6:-6] = False; assert not ring.any(), size      # nothing where players don't show it
    assert fitted((800, 600), "mp4", None)[0] is None and fitted((800, 600), "mp4", 0, None)[0] is None


def test_no_more_than_13_colors():
    flat = np.zeros((216, 300, 4), np.uint8)
    flat[20:100, 30:200] = (255, 0, 34, 255)
    flat[120:200, 30:200] = (0, 0, 0, 255)
    which, colors = images.reduce(Image.fromarray(flat))
    assert colors.tolist() == [[0, 0, 0], [15, 0, 2]] and (which == -1).sum() == 216 * 300 - 2 * 80 * 170
    every = photo()
    which, colors = images.reduce(Image.fromarray(every))
    assert len(colors) == 13 == len({tuple(c) for c in colors.tolist()}) and colors.min() >= 0 and colors.max() <= 15 and abs(colors[which] * 17. - every[..., :3]).mean() < 45, abs(colors[which] * 17. - every[..., :3]).mean()
    again = images.recolored(Image.fromarray(every))
    assert (images.reduce(again)[1] == colors).all() and len(images.reduce(again, 11)[1]) == 11


def test_nothing_is_kept_when_it_is_called_off(room, go, picks, picture):
    """The screens."""
    other = room / "another" / "pic.png"
    other.parent.mkdir()
    Image.new("RGB", (1280, 720), (0, 200, 0)).save(other)
    picks(picture)
    go(app.graphics, "!Every graphic", "@Import New Graphic", "?Select File <None>", "@Import for MP4", "?Select a file first", "@Select File", "?pic.png", "@Import for MP4", "?too small for the MP4", "?320x180", ESC, "@Go Back", ESC)
    assert have() == [], have()


def test_import_view_replace_and_delete(room, go, picks, picture):
    """The screens."""
    picks(picture, "", picture, room / "last.txt")
    (room / "last.txt").write_text("x")
    viewed = []
    app.view = viewed.append
    go(app.graphics, "@Import New Graphic", "@Select File", "@Import for MP4", "@Stretch it", "?Imported pic (mp4)", "?Import for MP4 done", "@Import for MP3+G", "?wrong aspect ratio", "?too wide", "@Add bars", "?Imported pic (mp3g). It takes about 2 s", "@Select File", "?pic.png", ESC,
        "?pic (mp4)", "?pic (mp3g)", "@pic (mp3g)", "@Import New Graphic", "@Select File", "@Import for MP4", "?Replace pic (mp4)?", "@No, go back", ESC, "!pic 2",
        "@Import New Graphic", "@Select File", "?last.txt", "@Import for MP4", "?isn't a picture", CR, ESC, ESC)
    assert have() == ["pic (mp3g).png", "pic (mp4).png", "pic.png"] and viewed == [paths.GRAPHICS / "pic (mp3g).png"] and (paths.GRAPHICS / "pic.png").read_bytes() == picture.read_bytes(), (have(), viewed)


def test_another_picture_with_the_same_name_replaces_it(room, go, picks, picture, other):
    """It asks, whatever is in the file. No keeps the old one, and yes replaces the graphic and the picture it was made from."""
    imported("mp4"); before = (paths.GRAPHICS / "pic (mp4).png").read_bytes(); picks(other, other)
    go(app.graphics, "@Import New Graphic", "@Select File", "@Import for MP4", "?Replace pic (mp4)?", "@No, go back", ESC, ESC)
    assert have() == ["pic (mp4).png", "pic.png"] and (paths.GRAPHICS / "pic (mp4).png").read_bytes() == before
    go(app.graphics, "@Import New Graphic", "@Select File", "@Import for MP4", "@Yes, replace it", "?Imported pic (mp4)", ESC, "!pic 2", ESC)
    assert have() == ["pic (mp4).png", "pic.png"] and (paths.GRAPHICS / "pic.png").read_bytes() == other.read_bytes()
    assert Image.open(paths.GRAPHICS / "pic (mp4).png").convert("RGB").getpixel((640, 360)) == (0, 200, 0)


def test_the_name_counts_not_the_kind_of_file_or_the_capitals(room, picture):
    imported("mp4"); jpg = room / "PIC.jpg"; Image.new("RGB", (1280, 720), (0, 0, 200)).save(jpg)
    assert images.name_for(jpg, "mp4") == "pic (mp4).png"
    images.save(jpg, "pic (mp4).png", Image.open(jpg)); assert have() == ["pic (mp4).png", "pic.jpg"]
    images.save(paths.GRAPHICS / "pic.jpg", "pic (mp4).png", Image.open(jpg)); assert have() == ["pic (mp4).png", "pic.jpg"]      # picked from the graphics folder itself


def test_pick_for_a_card_and_delete(room, settings, go, picks):
    """The screens."""
    imported("mp4", "mp3g")
    other = room / "another" / "green.png"
    other.parent.mkdir()
    Image.new("RGB", (1280, 720), (0, 200, 0)).save(other)
    go(app.app_settings, "@Default Project", "@Edit Outro Card", "@Graphic for MP3+G", "@pic (mp3g)", "?pic (mp3g)", "up", "up", "@Text", *"\b" * 7, *"done", ESC, ESC, ESC)
    assert settings["outro_card"]["mp3g"] == "pic (mp3g).png" and settings["outro_card"]["text"].endswith("Copyright\ndone")
    go(app.graphics, "!Enter preview", "down", "?Enter preview DELETE delete", "del@pic (mp3g)", "?already been built are unaffected", "@Yes, delete it", ESC)
    assert settings["outro_card"]["mp3g"] == "none" and have() == ["pic (mp4).png", "pic.png"]
    picks(other)
    go(app.graphics, "@Import New Graphic", "@Select File", "@Import for MP4", ESC, ESC)
    go(app.app_settings, "@Default Project", "@Edit Title Card", "@Graphic for MP4", "?<None>", "!Import", "@green (mp4)", "?green (mp4)", ESC, ESC)
    assert settings["title_card"]["mp4"] == "green (mp4).png"
    go(app.graphics, "del@green (mp4)", "@Yes, delete it", ESC)
    assert settings["title_card"]["mp4"] == "none" and have() == ["pic (mp4).png", "pic.png"]


def test_see_a_graphic_before_picking_it(settings, go):
    """p in the list of graphics for a card shows the one that the cursor is on, and picks nothing."""
    imported("mp4"); viewed = []; app.view = viewed.append
    go(app.app_settings, "@Default Project", "@Edit Title Card", "?Default Title Card layout.", "?The text and graphics do not affect existing projects.", "@Graphic for MP4", "?MP4 Graphic", "!p preview", "p", "down", "?p preview", "p", "P", "down", "!p preview", ESC, ESC, ESC)
    assert viewed == [paths.GRAPHICS / "pic (mp4).png"] * 2 and settings["title_card"]["mp4"] == "none"


@pytest.mark.skipif(os.name != "nt", reason="Windows opens pictures in a way of its own")
def test_no_program_to_view_it_with(go, monkeypatch):
    def nothing(file): raise OSError("nothing opens it")
    imported("mp4")
    monkeypatch.setattr(os, "startfile", nothing)
    go(app.graphics, "@pic (mp4)", "?Cannot view image", CR, ESC)


def test_the_order_of_the_graphics(settings, reload, go):
    """The last imported comes first. TAB changes that for every list of graphics and is remembered, and Left and Right on a card follow it."""
    imported("mp4"); old = paths.GRAPHICS / "pic (mp4).png"
    for n, name in enumerate(("b", "a", "c")):
        new = paths.GRAPHICS / f"{name} (mp4).png"; new.write_bytes(old.read_bytes()); os.utime(new, (2_000_000_000 + n,) * 2)
    order = lambda: [cards.next_graphic(settings, "mp4", "none", by) for by in (1, 2, 3)]
    assert order() == ["c (mp4).png", "a (mp4).png", "b (mp4).png"]
    go(app.graphics, "?TAB sort / search", "\t", ESC)
    assert order() == ["a (mp4).png", "b (mp4).png", "c (mp4).png"] and reload()["graphics_sort"] == "alphabetical" and reload()["projects_sort"] == "recent"
    go(app.app_settings, "@Default Project", "@Edit Title Card", "right@Graphic for MP4", "?a (mp4)", CR, "/", "p", "i", CR, "?pic (mp4)", "!a (mp4)", "@pic (mp4)", ESC, ESC)
    assert settings["title_card"]["mp4"] == "pic (mp4).png"
    settings.set(graphics_sort="upside down"); assert reload()["graphics_sort"] == "recent"


def jpg(size=(1500, 1500)):
    out = io.BytesIO(); Image.new("RGB", size, (0, 0, 200)).save(out, "JPEG"); return out.getvalue()


def albums(*titles): return [covers.Album(f"id{n}", t, "Pearl Jam", "Pearl Jam, 2004, Compilation") for n, t in enumerate(titles)]


def test_the_source_is_a_file_or_the_web(go, picks, picture):
    """File comes first, every time. Switching forgets the picture that was picked, but not the artist and the album that were typed."""
    picks(picture)
    go(app.graphics, "@Import New Graphic", "?Source File / Web\n", "?Select File <None>", "!Artist", "@Select File", "?pic.png", "up", "up", "up", "right@Source", "!Select File", "!pic.png", "?Artist <None>", "?Album <None>",
        "@Search Album Art", "?Error: Type an artist or an album first.", "@Import for MP4", "?Error: Search for album art first.", "@Artist", "=Pearl Jam", "?Artist Pearl Jam", "left@Source", "?Select File <None>", "@Source", "?Artist Pearl Jam", ESC,
        "@Import New Graphic", "?Select File <None>", ESC, ESC)


def test_the_rows_of_the_import_screen(go):
    """No blank row under Source, and one above the rows that import."""
    pages = []
    class Look(Script):
        def wait(s, draw): pages.append([l.strip() for l in plain(draw(100, 40)).split("\n")]); return super().wait(draw)
    k = Look("@Source", ESC); app.import_image(k, (0, 0, 0))
    for page, names in ((pages[0], ("Source", "Select File", "", "Import for MP4", "Import for MP3+G", "Go Back")), (pages[-1], ("Source", "Artist", "Album", "Search Album Art", "", "Import for MP4", "Import for MP3+G", "Go Back"))):
        at = next(i for i, l in enumerate(page) if l.startswith("Source")); got = page[at:at + len(names)]
        assert all(l.startswith(n) and bool(l) == bool(n) for l, n in zip(got, names)), got


def test_album_art_from_the_web(go):
    """Search, look at a cover, pick one and import it. A cover is only downloaded once, and the graphic is called after the album."""
    asked, got, viewed = [], [], []; app.view = viewed.append
    covers.search = lambda artist, album, stop: asked.append((artist, album)) or albums("Ten", "rear/view: mirror", "No Cover")
    covers.cover = lambda a, stop: got.append(a.title) or (None if a.title == "No Cover" else (jpg(), ".jpg"))
    go(app.graphics, "@Import New Graphic", "@Source", "@Artist", "=Pearl Jam", "@Album", "= rear ", "@Search Album Art", "?Album Art", "?rear/view: mirror Pearl Jam, 2004, Compilation", "?p preview", "down", "p", "@rear/view: mirror",
        "?Pearl Jam - rear_view_ mirror.jpg", "@Import for MP4", "?wrong aspect ratio", "@Add bars", "?Imported Pearl Jam - rear_view_ mirror (mp4)", "@Import for MP3+G", "@Crop", "?(mp3g). It takes about",
        "@Search Album Art", "@No Cover", "?There is no cover for No Cover. Try another one.", CR, "?Album Art", ESC, "?Pearl Jam - rear_view_ mirror.jpg", ESC, "?Pearl Jam - rear_view_ mirror (mp3g)", ESC)
    assert asked == [("Pearl Jam", "rear")] * 2 and got == ["rear/view: mirror", "No Cover"] and [f.name for f in viewed] == ["Pearl Jam - rear_view_ mirror.jpg"]
    assert have() == [f"Pearl Jam - rear_view_ mirror{e}" for e in (" (mp3g).png", " (mp4).png", ".jpg")] and not viewed[0].exists(), have()


def test_album_art_that_is_not_found(go):
    def busy(*a): raise songinfo.Busy("musicbrainz.org is too busy.")
    covers.search = lambda *a: []
    web = ("@Import New Graphic", "@Source", "@Album", "=Nothing", "@Search Album Art")
    go(app.graphics, *web, "?No album was found for Nothing.", CR, "?Album Nothing", ESC, ESC)
    covers.search = busy
    go(app.graphics, *web, "?musicbrainz.org is too busy.", CR, "?Album Nothing", ESC, ESC)
    covers.search, covers.cover = lambda *a: albums("Ten"), busy
    go(app.graphics, *web, "@Ten", "?too busy", CR, "?Album Art", ESC, "?Import New Graphic", ESC, ESC)
    assert have() == []


def test_cancel_the_search(settings):
    covers.search = lambda artist, album, stop: stop.wait(20) and []
    k = Script("@Import New Graphic", "@Source", "@Album", "=Ten", "@Search Album Art", "?Album Ten", "!Error", ESC, ESC); k.get = lambda: ESC
    app.graphics(k, settings); assert not k.steps


def test_the_steps_of_a_project(go, made):
    """In this order, with a blank line above Make Karaoke, which has no number."""
    go(app.project_screen, "?1. Split Vocals", "?4. Select Downbeat (Optional)", "?5. Download Album Art (Optional)", "?6. Karaoke Editor", "?7. Project Settings \n\n", "?8. Make Karaoke", "7", "?Song Info", ESC, "8", "?Error: There are no timed lyrics yet", ESC, args=(made,))


def test_album_art_for_a_project(settings, made):
    """From the Project screen: Web is on, the artist and the album are filled in, and the cursor is on the search. What's typed there doesn't change the project."""
    asked, marked = [], []; made.set(artist="No/body", album="First"); covers.search = lambda artist, album, stop: asked.append((artist, album)) or albums("First"); covers.cover = lambda a, stop: (jpg(), ".jpg")
    class Look(Script):
        def wait(s, draw): marked.append([l.strip() for l in plain([l for l in draw(100, 40) if ui.INVERT in l]).split("\n")]); return super().wait(draw)
    k = Look("5", "?Import New Graphic", "?Artist No/body", "?Album First", "!Select File", CR, "?Album Art", CR, "?Pearl Jam - First.jpg", "@Import for MP4", "@Add bars", "?Imported Pearl Jam - First (mp4)", "@Album", "=Second", ESC,
             "?5. Download Album Art (Optional)", ESC)
    app.project_screen(k, settings, made)
    assert not k.steps and marked[1][-1].startswith("Search Album Art") and asked == [("No/body", "First")] and made["album"] == "First" and "Pearl Jam - First (mp4).png" in have(), marked[1]


def test_preview_each_answer(room, settings, go, picks):
    """p shows what the answer that the cursor is on gives, on the background color, and imports nothing. The cursor stays where it is."""
    square = room / "square.png"; Image.new("RGB", (960, 960), (200, 30, 30)).save(square); picks(square); looks = []
    settings.set(colors={**settings["colors"], "background": "0 0 10"})
    ui.view = lambda file: looks.append(Image.open(file).convert("RGB").copy()) or True
    go(app.graphics, "@Import New Graphic", "@Select File", "@Import for MP3+G", "?p preview", "p", "?The preview is open in your image viewer.", "down", "?p preview", "P", ESC, "@Import for MP4", "p", ESC, ESC, ESC)
    bars, crop, wide = looks; assert have() == [] and (bars.size, crop.size, wide.size) == ((1200, 864),) * 2 + ((1280, 720),)
    assert bars.getpixel((20, 400)) == wide.getpixel((5, 5)) == (0, 0, 170) == crop.getpixel((20, 400)) == crop.getpixel((600, 44)) and crop.getpixel((28, 52)) == bars.getpixel((600, 400)) == (204, 34, 34) and wide.getpixel((640, 360)) == (200, 30, 30)
