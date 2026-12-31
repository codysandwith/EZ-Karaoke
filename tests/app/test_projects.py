"""Starting, opening, importing and deleting projects."""
import os
import shutil
import tempfile
from pathlib import Path

from ez_karaoke import app, project as pj
import pytest
from ez_karaoke import ui, work
from stage import CR, ESC, plain, tone


def test_a_new_project(go, song):
    go(app.new_project, "@Title", "=Made Up", "@Artist", "=No/body", "?Copy / Move", "right@Bring file into project", "right", "left", "left", "@Continue", "?No/body - Made Up", "!Stem Splitter", "?1. Split Vocals", "4", "?Error: There are no timed lyrics yet", "6", "?Error: There are no timed lyrics yet", "!Auto-time Lyrics (Optional)", "?Select Downbeat (Optional)", "@Auto-time Lyrics", "?Error: First split the vocals and import lyrics", ESC, args=(song,))


def test_deleting_is_all_or_nothing(room):
    """Deleting a project is all of it or none of it. While a file in it is open (Windows won't move those), it stays whole, and the new project that was being made is taken away again."""
    home = Path(tempfile.mkdtemp(dir=room))
    kept = type("S", (dict,), {"projects": home})()
    f = home / "Nobody - Held"
    f.mkdir()
    q = pj.Project.make(f, title="Held", artist="Nobody")
    (f / "sub").mkdir()
    (f / "sub" / "b.txt").write_text("b")
    if os.name == "nt":
        with open(f / "sub" / "b.txt"):
            with pytest.raises(work.Stopped) as e:
                pj.delete(kept, q)
            assert "Is something in it open?" in str(e.value)
            temp = home / ".new-1"
            temp.mkdir()
            with pytest.raises(work.Stopped):
                pj.replace(kept, q, temp)
            assert not temp.exists()
        assert (f / "project.yml").exists() and (f / "sub" / "b.txt").exists() and [d.name for d in home.iterdir()] == ["Nobody - Held"]
    (f / "sub" / "b.txt").chmod(0o444)      # a read-only file, such as the copy of a read-only song, goes with the rest
    pj.delete(kept, q)
    assert not list(home.iterdir())


def test_lyrics_with_windows_line_ends(room):
    """Lyrics that come with Windows line ends are kept with plain ones, and the same lyrics are not kept twice."""
    odd = pj.Project.make(Path(tempfile.mkdtemp(dir=room)), title="Made Up", artist="Nobody")
    odd.add_lyrics("a", "one two\r\nthree\r\n")
    odd.add_lyrics("b", "one two\r\nthree\r\n")
    assert odd.lyrics.raw.read_text(encoding="utf-8") == "one two\nthree\n" and len(odd.all_lyrics()) == 1


def test_one_beat_is_none(room):
    """One beat alone is as good as none: nothing can be counted in by it."""
    odd = pj.Project.make(room, title="Made Up", artist="Nobody")
    (odd.folder / "beats.json").write_text('{"beats": [1.5]}')
    assert odd.beats == []
    (odd.folder / "beats.json").write_text('{"beats": [1.5, 2.0]}')
    assert odd.beats == [1.5, 2.0]


def test_a_key_that_only_looks_like_a_number(go):
    def none_left(title, kind, start): raise AssertionError("no picker expected")
    # a key that looks like a number and is none: nothing happens
    ui.system_picker = none_left
    go(app.main_menu, "\u00b2", "\u00b3", "1", "?Song File                  <None>", "@Continue", "?Error: Pick a song file first", ESC, ESC)


def test_tags_are_filled_in(room, go, picks, song, tagged):
    (room / "last.txt").write_text("x")
    picks("", room / "last.txt", song, tagged)
    go(app.new_project, "@Song File", "?<None>", "@Song File", "?failed", CR, "@Song File", "?song.wav", "@Artist", "=By Hand", "@Song File", "?From Tags", "?By Hand", "!Tagger", "?tagged.flac", ESC)
    assert app.LAST.read_text() == str(room)


def test_no_picker_on_this_computer(go, tagged):
    ui.system_picker = lambda *a: None
    go(app.new_project, "@Song File", "?Type or paste", *str(tagged), CR, "?From Tags", "?Tagger", ESC)      # no picker on this computer


def test_the_new_project_is_in_the_list(go, song, made):
    go(app.main_menu, CR, "?Continue existing project", "?No/body - Made Up", ESC, ESC)
    p = made
    assert p.folder.name == "No_body - Made Up" and p.song.exists() and song.exists() and p["disc_id"] == "9999"


def test_a_project_file_from_an_older_version(made):
    p = made
    old = p.folder / p.FILE
    was = old.read_text(encoding="utf-8")
    old.write_text(was.replace("downbeat: null", "the_one: {word: x, time: 1.5}"), encoding="utf-8")
    assert pj.Project(p.folder)["downbeat"] == {"word": "x", "time": 1.5}
    old.write_text(was, encoding="utf-8")


def test_a_second_project_with_another_title(room, settings, go, made):
    go(app.new_project, "@Title", "=made up", "@Artist", "=NO/BODY", "@Continue", "@Go back", "@Title", "=Second", "@Bring file into project", "@Continue", ESC, args=(tone(room / "b.wav"),))
    assert not (room / "b.wav").exists() and len(pj.projects(settings)) == 2


def test_a_project_that_exists_already(settings, go, song, made):
    p = made
    (p.folder / "mark").write_text("x")
    go(app.new_project, "@Title", "=Made Up", "@Artist", "=No/body", "@Continue", "@Open the existing", "?Split Vocals", ESC, args=(song,))
    assert (p.folder / "mark").exists()
    go(app.new_project, "@Title", "=Made Up", "@Artist", "=No/body", "@Continue", "@Overwrite", "?reset your project", CR, ESC, args=(p.song,))
    assert (p.folder / "mark").exists()
    go(app.new_project, "@Title", "=Made Up", "@Artist", "=No/body", "@Continue", "@Overwrite", "@Yes, overwrite", ESC, args=(p.song,))
    assert not (p.folder / "mark").exists() and p.song.exists() and len(pj.projects(settings)) == 1


def test_delete_from_the_list(room, settings, go, made):
    """The list: recent first, delete, import."""
    go(app.new_project, "@Title", "=Second", "@Artist", "=No/body", "@Continue", ESC, args=(tone(room / "b.wav"),))
    go(app.project_selector, "?No/body - Made Up", "del@Second", CR, "del@Second", "@Yes, delete it", "!Second", ESC)
    assert len(pj.projects(settings)) == 1


def test_import(room, settings, go, picks, made):
    p = made
    away = room / "away"
    shutil.copytree(p.folder, away)
    pj.Project(away).set(title="Third")
    picks(room / "Done", away, away, away)
    go(app.project_selector, "!Import a project", "?i import a project", "i", "?isn't an EZ Karaoke project", CR, "i", "@Continue", "?No/body - Third", ESC, "i", "@Continue", "@Open the existing", ESC, "i", "@Title", "=Fourth", "right@Copy or Move", "@Continue", "?No/body - Fourth", ESC, ESC)
    assert not away.exists() and {q["title"] for q in pj.projects(settings)} == {"Made Up", "Third", "Fourth"}


def test_the_list_without_projects(settings, go, picks):
    """Nothing to open or to delete, but importing works: here the picker is closed again."""
    for p in pj.projects(settings): shutil.rmtree(p.folder)
    picks("")
    go(app.project_selector, "?There are no projects yet", "!DELETE", CR, "?press i to import one", "del", "I", "?There are no projects yet", ESC)


def test_the_order_on_a_new_project(settings, song):
    class Reader:
        def wait(s, draw): s.page = plain(draw(400, 60)); return ESC        # so wide that no path takes two rows
    k = Reader(); app.new_project(k, settings, song)
    lines = [l.strip() for l in k.page.split("\n")]; at = next(i for i, l in enumerate(lines) if l.startswith("Song File"))
    names = ["Song File", "Look up Meta Info Online", "", "Title", "Artist", "Writers", "Label", "Album", "Released", "Bring file into project", "Continue"]
    assert all(l.startswith(n) and bool(l) == bool(n) for l, n in zip(lines[at:], names)), lines


def test_only_projects_can_be_deleted(room, settings):
    with pytest.raises(work.Stopped):
        pj.delete(settings, type("P", (), {"folder": room})())
    assert room.exists()


def test_search_and_come_back_to_the_same_project(room, settings, go, made):
    go(app.new_project, "@Title", "=Second", "@Artist", "=No/body", "@Continue", ESC, args=(tone(room / "b.wav"),))
    settings.set(projects_sort="alphabetical")
    go(app.project_selector, "/", *"second", "!Made Up", CR, CR, "?Split Vocals", ESC, "?Made Up", CR, "?Split Vocals", "?Second", ESC, ESC)
