"""The Project Settings."""
from ez_karaoke import app, editor, project as pj
import pytest
from stage import CR, ESC, LONG, Script, plain


def test_screens_files(go, timed):
    """Two screens files; one in use cannot be deleted; lyrics keep their own timings."""
    p = timed
    assert p["make"] == "both"
    go(app.project_settings, "@Build Settings", "left@Build Format", ESC, args=(p,))
    assert p["make"] == "mp3g"
    go(app.project_settings, "@Build Settings", "del@Build Format", ",", CR, ESC, args=(p,))
    assert p["make"] == "both"
    go(app.project_settings, "@Karaoke Settings", "@MP3+G Screens", "@Make a copy", "?Screens 2", "@MP4 Screens", "del@Screens 2", "?in use", CR, ESC, "@MP3+G Screens", "@Screens 1", "@MP4 Screens", "del@Screens 2", "@Yes, delete", ESC, "@MP3+G Screens", "@Make a copy", ESC, args=(p,))
    assert p.screens("mp4") == "Screens 1" and p.screens("mp3g") == "Screens 2"


def test_raw_lyric_file(go, two_files):
    p = two_files
    go(app.project_settings, "@Karaoke Settings", "@Raw Lyric File", "@Nobody - Made Up (live)", "@MP4 Screens", "?no timed lyrics", "@Raw Lyric File", "del@mine", "?Are you sure", "@Yes, delete it", "@Nobody - Made Up (First)", "?Screens 2", ESC, args=(p,))
    assert len(p.all_lyrics()) == 2


def test_the_headers(settings, two_files):
    """Three, closed at first, and what is under them in order."""
    class Reader:
        steps, pages = ["end", CR, "home", "down", CR, "home", CR, ESC], []
        def wait(s, draw): s.pages.append(plain(draw(140, 60))); return s.steps.pop(0)
    k = Reader(); app.project_settings(k, settings, two_files)
    shown = lambda page: [l.strip() for l in page.split("\n") if l.strip()][1:-1]
    names = ["Song Info ▼", "Title", "Artist", "Album", "Released", "Writers", "Label", "Look up Meta Info Online", "Karaoke Settings ▼", "Colors", "Split Vocals", "Raw Lyric File",
             "MP4 Screens", "MP3+G Screens", "Full-song Shift", "BPM", "Build Settings ▼", "DiscID", "File name", "Build Format", "MP4 font size", "MP3+G font size"]
    assert shown(k.pages[0]) == ["Song Info ▶", "Karaoke Settings ▶", "Build Settings ▶"]
    lines = shown(k.pages[-1])
    assert len(lines) == len(names) and all(l.startswith(n) for l, n in zip(lines, names)), lines


def test_names_and_font_sizes(go, two_files):
    p = two_files
    go(app.project_settings, "@Song Info", "@Writers", "=Me & You", "@Label", "=", "@Build Settings", "@DiscID", "=0007", "@MP4 font size", "=12000", "?whole number", CR, "@MP4 font size", "=60", "?60 pixels", "@MP4 font size", "=", "?automatic", "?File name {DiscID} - {Artist} - {Title}", "@File name", "={Titel}", "?There is no {Titel}", CR, "@File name", "=My: {Title}", "?File name My: {Title}", ESC, args=(p,))
    q = pj.Project(p.folder)
    assert q["writers"] == "Me & You" and q["disc_id"] == "0007" and q["file_name"] == "My: {Title}" and q["font_size"] == {"mp4": "automatic", "mp3g": "automatic"}

    go(app.project_settings, "@Build Settings", "@File name", CR, "?File name My: {Title}", "@File name", "=", "?File name {DiscID} - {Artist} - {Title}", ESC, args=(p,))
    assert p["file_name"] == ""
    go(app.project_settings, "@Build Settings", "@File name", CR, ESC, args=(p,))
    assert p["file_name"] == ""        # left as it was: it goes on following the Title Format


def test_full_song_shift(go, two_files):
    p = two_files
    go(app.project_settings, "@Karaoke Settings", "?" + "Full-song Shift".ljust(28) + "<None>", "!, . adjust", *["down"] * 6, "?, . adjust timing < > fine adjust", ",", "?0.05 s earlier", "left", "right", ">", "?0.04 s earlier", CR, "=abc", "?isn't a number", CR, "@Full-song Shift", "?meaning a negative value", "=99", "?10.00 s later", "@Full-song Shift", "=0,5", "?0.50 s later", "@Full-song Shift", "=0", "?" + "Full-song Shift".ljust(28) + "<None>", "!Downbeat", ESC, args=(p,))
    assert p["full_song_shift"] == 0


def test_bpm(go, two_files):
    """What the app found, until another one is typed. Every count-in goes by it, in even beats from the first one on."""
    p = two_files
    f = p.folder / "beats.json"; kept = f.read_text()
    f.write_text('{"beats": [0.3, 0.8, 1.3, 1.8, 2.3]}')
    go(app.project_settings, "@Karaoke Settings", "?BPM 120", "@BPM", "?The app found 120. Leave it empty to use that.", CR, "!the app found", "@BPM", "=x", "?Type a number from 20 to 400", CR, "@BPM", "=9", "?Type a number", CR,
       "@BPM", "=60,5", "?BPM 60.5 the app found 120", "?DELETE back to what the app found", "@BPM", "=60", ESC, args=(p,))
    assert p["bpm"] == pj.Project(p.folder)["bpm"] == 60 and [round(b, 2) for b in p.beats] == [.3, 1.3, 2.3] and len(p.found_beats) == 5
    go(app.project_settings, "@Karaoke Settings", "del@BPM", "!the app found", "@BPM", "=90", "@BPM", "=", "!the app found", ESC, args=(p,))
    assert p["bpm"] is None and p.beats == p.found_beats == [.3, .8, 1.3, 1.8, 2.3]
    f.unlink()
    go(app.project_settings, "@Karaoke Settings", "?BPM <None>", "@BPM", "=100", "?BPM 100", ESC, args=(p,))
    assert p.beats[:3] == [0, .6, 1.2] and not p.found_beats
    p.set(bpm=None); f.write_text(kept)
    for wrong in ("fast", True, 0, 9999):
        p.set(bpm=wrong)
        assert pj.Project(p.folder)["bpm"] is None
    p.set(bpm=None)


def test_downbeat(settings, two_files):
    p = two_files
    class Silent(editor.Quiet):
        def __init__(s, *a, **k): super().__init__(LONG * 100)
        def ended(s): return False
        def loop(s, *a): pass
    loud, editor.Audio = editor.Audio, Silent
    k = Script("!DELETE", "4", "?Select Downbeat (Optional) done", "?DELETE clear it", "del@Split Vocals", "del@Select Downbeat", "!Select Downbeat (Optional) done", "!DELETE", ESC)
    presses = ["right", CR]
    k.get = lambda: presses.pop(0) if presses else None
    app.project_screen(k, settings, p)
    editor.Audio = loud
    assert not k.steps and not presses and p["downbeat"] is None and p.stems()


def test_the_title_renames_the_folder(go, two_files):
    p = two_files
    go(app.project_settings, "@Song Info", "@Title", "=Made Up 2", "?too", "@Yes", "@Title", "=", "?needs a title", CR, ESC, args=(p,))
    assert p.folder.name == "No_body - Made Up 2" and p.song.exists()
    p.set(title="Made Up")


def test_a_screens_file_that_does_not_match_is_repaired(go, two_files):
    """Drift is noticed when the project opens, and repaired."""
    p = two_files
    f = p.lyrics.file("Screens 2")
    good = f.read_text(encoding="utf-8")
    f.write_text(good.replace("five", "fife"), encoding="utf-8")
    go(app.project_screen, "?Word 5 is \"fife\"", "@Leave it", "6", "@MP3+G", "?doesn't match the words", CR, ESC, args=(p,))
    go(app.project_screen, "@Repair", ESC, args=(p,))
    assert f.read_text(encoding="utf-8") == good


def test_colors(settings, go, made):
    p = made
    settings.set(colors={"background": "0 0 0", "unsung": "15 14 3", "sung": "4 7 12"})
    go(app.project_settings, "@Karaoke Settings", "?<App Default>", "@Colors", "up", "right", ESC, ESC, args=(p,))
    own = pj.Project(p.folder)
    assert own["colors"] == {"background": "0 0 0", "unsung": "15 14 3", "sung": "5 7 12"} and settings.colors["sung"] == (4, 7, 12)
    go(app.project_settings, "@Karaoke Settings", "del@Colors", "?<App Default>", ESC, args=(p,))
    assert p["colors"] == pj.Project(p.folder)["colors"] == {}


FORMATS = ["{DiscID} - {Artist} - {Title}", "{Title} - {Artist} {DiscID}", "{Artist} - {Title} - {DiscID}", "{DiscID} {Artist} - {Title}", "{Title}", "{Title} ({DiscID})", "{Title} [{discid}] {ARTIST}", "{DiscID}"]


def test_what_goes_in_the_placeholders(settings, made):
    p = made; was = dict(p.data)
    p.data.update(disc_id="AB12", album="Al: bum", released="1998", writers="W", label="{Artist}", file_name="")
    names = []
    for f in [*FORMATS, "{Album}, {released}, {WRITERS}, {Label}"]:
        settings.update(title_format=f); names.append(p.base(settings))
    assert names == ["AB12 - No_body - Made Up", "Made Up - No_body AB12", "No_body - Made Up - AB12", "AB12 No_body - Made Up", "Made Up", "Made Up (AB12)", "Made Up [AB12] No_body", "AB12", "Al_ bum, 1998, W, {Artist}"], names
    p.data.update(file_name="{Title} mine")
    assert p.base(settings) == "Made Up mine"
    p.data.clear(); p.data.update(was)


@pytest.mark.parametrize(("typed", "album", "name"), [
    ("{Artist}/{Album}/{Title}", "Al", "No_body/Al/Made Up"),               # the / in the artist's name is not a folder
    ("{Artist}\\{Album}\\{Title}", "Al", "No_body/Al/Made Up"),
    ("{Artist}/{Album}/{Title}", "", "No_body/Made Up"),                    # no album: no folder for it
    ("{Artist}/{DiscID} - {Title} ({Album})", "", "No_body/Made Up"),
    ("Mine / {Title} ", "", "Mine/Made Up"),
    ("{Artist}/{Album}/", "Al", "No_body/Al/No_body - Made Up"),            # nothing left for the file: the project's name
    ("{Artist}/{Album}", "", "No_body/No_body - Made Up"),
    ("/", "", "No_body - Made Up"),
    ("//{Title}", "", "Made Up"),                                          # never outside the folder for finished files
    ("../../{Title}", "", "_/_/Made Up"),
    ("C:/{Title}", "", "C_/Made Up"),
    ("con/{Album}/{Title}", "W: ...", "_con/W_/Made Up"),
])
def test_folders_in_the_name(settings, made, typed, album, name):
    """The same for a File name and for the Title Format."""
    p = made; p.data.update(disc_id="", album=album, file_name=typed); assert p.base(settings) == name
    p.data.update(file_name=""); settings.update(title_format=typed); assert p.base(settings) == name
    settings.update(finished_karaoke_directory=str(p.folder / "Out"))
    assert [*p.files(settings).values()] == [p.folder / "Out" / (name + end) for end in (".mp4", ".zip")]


def test_without_a_discid(settings, made):
    """Without a DiscID, what joined it to the rest is gone too; a File name of the user's own is left alone."""
    p = made
    was = dict(p.data)
    p.data.update(disc_id="", file_name="")
    for f in FORMATS:
        settings.update(title_format=f)
        name = p.base(settings)
        assert name == name.strip(" -") and "  " not in name and "- -" not in name and "{" not in name and "(" not in name and "[" not in name and "Made Up" in name, (f, name)
    settings.update(title_format=FORMATS[0])
    assert p.base(settings) == "No_body - Made Up", p.base(settings)
    p.data.update(disc_id="AB12")
    assert p.base(settings) == "AB12 - No_body - Made Up", p.base(settings)
    p.data.update(disc_id="", file_name=" - mine -")
    assert p.base(settings) == "- mine -", p.base(settings)
    p.data.clear()
    p.data.update(was)


def test_the_build_format_is_the_same_in_make_karaoke(go, two_files):
    """Changed in Make Karaoke, it is changed in the Project Settings too, and the other way around."""
    p = two_files; p.set(make="mp4"); lit = lambda label: ("?" + label + " MP4 / MP3+G / Both")
    go(app.project_builder, lit("Format"), "right@Format", ESC, args=(p,)); assert p["make"] == "mp3g" == pj.Project(p.folder)["make"]
    go(app.project_settings, "@Build Settings", lit("Build Format"), "right@Build Format", ESC, args=(p,)); assert p["make"] == "both"
