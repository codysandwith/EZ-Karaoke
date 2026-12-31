"""The Data Directory: where the graphics, the speech model and the projects are, and moving them to another folder. A move that fails loses nothing."""
import os
import shutil

from ez_karaoke import app, paths, project as pj, speech, work
import pytest
from stage import CR, ESC, have, imported


def files(folder): return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}
def there(folder): return {n: files(folder / n) for n in paths.DATA if (folder / n).exists()}
def left_over(folder): return [d.name for d in folder.iterdir() if d.name.startswith(".")]


@pytest.fixture
def full(settings, made):
    """A Data Directory with something in all of its folders. Returns what is in them."""
    imported("mp4"); speech.folder().mkdir(parents=True); (speech.folder() / "model.pt").write_bytes(b"x" * 1000)
    was = there(settings.data); assert len(was) == 3 and all(was.values()); return was


@pytest.fixture
def new(room): folder = room / "new"; folder.mkdir(); return folder


@pytest.fixture(params=["same drive", "another drive"])
def drive(request, monkeypatch, new):
    """Another drive is one with another number, that nothing can be renamed to."""
    if request.param == "same drive": return request.param
    real, replace, inside = os.stat, os.replace, lambda f: new in (f, *f.parents)
    class Other:
        def __init__(s, f): s.f = real(f)
        def __getattr__(s, name): return 12345 if name == "st_dev" else getattr(s.f, name)
    stat = type(new).stat
    monkeypatch.setattr(type(new), "stat", lambda f, **kw: Other(f) if f == new else stat(f, **kw))
    def across(a, b):
        if inside(pj.Path(a)) != inside(pj.Path(b)): raise OSError("another drive")
        replace(a, b)
    monkeypatch.setattr(pj.os, "replace", across); return request.param


def test_it_starts_next_to_the_settings(room, settings):
    assert settings["data_directory"] == "<here>" and (settings.data, settings.projects, paths.GRAPHICS, paths.MODELS) == (room, room / "projects", room / "graphics", room / "models")
    assert work.env()["TORCH_HOME"] == str(room / "models")


def test_move_everything(room, settings, go, reload, picks, full, new, drive):
    picks(new)
    go(app.app_settings, "@Directories", "@Data Directory", "?Your graphics, models and projects are in", "@Move everything", ESC)
    assert there(new) == full and not there(room) and not left_over(new) and reload().data == new
    assert (paths.GRAPHICS, paths.MODELS) == (new / "graphics", new / "models") and len(have()) == 2 and speech.downloaded("MMS_FA") and work.env()["TORCH_HOME"] == str(new / "models")
    p, = pj.projects(settings); assert p.song.exists()


def test_move_nothing(room, settings, go, reload, picks, full, new):
    picks(new)
    go(app.app_settings, "@Directories", "@Data Directory", "@Use the new folder", ESC)
    assert there(room) == full and not there(new) and reload().data == new and not pj.projects(settings) and not have()


def test_esc_changes_nothing(room, settings, go, reload, picks, full, new):
    picks(new, room)
    go(app.app_settings, "@Directories", "@Data Directory", "?Move everything", ESC, "@Data Directory", "!Move everything", ESC)
    assert there(room) == full and reload().data == room


def test_the_new_folder_has_projects_already(room, settings, go, reload, picks, full, new):
    """They are never mixed: nothing is moved, but the folder can be used."""
    (new / "projects" / "mine").mkdir(parents=True); picks(new)
    with pytest.raises(work.Stopped, match="already"): pj.move_data(settings, new, None)
    go(app.app_settings, "@Directories", "@Data Directory", "?There are projects in both folders", "!Move everything", "@Use the new folder", ESC)
    assert there(room) == full and reload().data == new


def test_nothing_to_move(settings, go, reload, picks, new):
    """As for someone who has just installed a new version, and says where everything is."""
    (new / "projects" / "mine").mkdir(parents=True); picks(new)
    go(app.app_settings, "@Directories", "@Data Directory", "!Move", ESC)
    assert reload().data == new


def test_an_empty_folder_is_not_in_the_way(room, settings, full, new, drive):
    (new / "projects").mkdir(); assert not pj.move_data(settings, new, lambda percent: None) and there(new) == full


def test_not_inside_itself(room, settings, go, reload, picks, full):
    inside = room / "projects" / "in here"; inside.mkdir(); picks(inside, inside); was = there(room)
    go(app.app_settings, "@Directories", "@Data Directory", "@Move everything", "?cannot be inside its own projects folder", CR, "@Data Directory", "@Use the new folder", "?cannot be inside", CR, ESC)
    assert there(room) == was and reload().data == room


@pytest.mark.parametrize("fails", ["graphics", "projects", "settings"])
def test_a_move_that_fails(room, settings, reload, full, new, drive, monkeypatch, fails):
    """At the first folder, at the last, or when the settings are written: everything is where it was."""
    replace, write = pj.os.replace, pj.write
    def stuck(a, b):
        if b == new / fails: raise PermissionError("held")
        replace(a, b)
    def full_disk(path, text): raise OSError("no room")
    monkeypatch.setattr(pj.os, "replace", stuck)
    if fails == "settings": monkeypatch.setattr(pj, "write", full_disk)
    with pytest.raises(work.Stopped, match="everything is still in"): pj.move_data(settings, new, lambda percent: None)
    monkeypatch.setattr(pj, "write", write)
    assert there(room) == full and not any(there(new).values()) and not left_over(new) and reload().data == settings.data == room and paths.GRAPHICS == room / "graphics"


@pytest.mark.parametrize("drive", ["another drive"], indirect=True)
@pytest.mark.parametrize("how", ["stopped", "incomplete", "no room"])
def test_a_copy_that_breaks_off(room, settings, reload, full, new, drive, monkeypatch, how):
    copy = shutil.copy2
    def short(a, b): copy(a, b); pj.Path(b).write_bytes(b"")
    def stop(percent):
        if how == "stopped": raise KeyboardInterrupt
    if how == "incomplete": monkeypatch.setattr(pj.shutil, "copy2", short)
    if how == "no room": monkeypatch.setattr(pj.shutil, "disk_usage", lambda f: type("Usage", (), {"free": 10}))
    with pytest.raises(KeyboardInterrupt if how == "stopped" else work.Stopped): pj.move_data(settings, new, stop)
    assert there(room) == full and not there(new) and not left_over(new) and reload().data == room


@pytest.mark.parametrize("drive", ["another drive"], indirect=True)
def test_an_original_that_cannot_be_removed(room, settings, go, reload, picks, full, new, drive, monkeypatch):
    """Everything is in the new folder, and the app says what is left of the old one."""
    monkeypatch.setattr(pj, "remove", lambda folder: None); picks(new)
    go(app.app_settings, "@Directories", "@Data Directory", "@Move everything", "?couldn't be removed", CR, ESC)
    assert there(new) == there(room) == full and reload().data == new
