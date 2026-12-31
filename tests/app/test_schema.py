"""The schema version of a project: a newer one is refused, and an older one is copied and then upgraded."""
import os
import shutil

from ez_karaoke import app, project as pj, work
import pytest
from stage import CR, ESC

NOW = pj.SCHEMA


def files(folder):
    """Everything in a folder, and when it was changed."""
    return {f.relative_to(folder).as_posix(): (f.read_bytes(), f.stat().st_mtime_ns) for f in folder.rglob("*") if f.is_file()}


def number(p, n):
    """Give a project another schema version."""
    file = p.folder / p.FILE; text = file.read_text(encoding="utf-8")
    assert f"ez_karaoke: {NOW}\n" in text; file.write_text(text.replace(f"ez_karaoke: {NOW}\n", f"ez_karaoke: {n}\n"), encoding="utf-8")


def left_over(settings): return [d.name for d in settings.projects.iterdir() if d.name.startswith(".")]


@pytest.fixture
def newer_app(monkeypatch):
    """This app is two versions further. The first step renames a setting, and the second changes a file."""
    def one(folder, data): data["writers"] = data.pop("title") + "!"; data["title"] = "Up"
    def two(folder, data): assert data["ez_karaoke"] == NOW + 1; (folder / "two.txt").write_text(data["writers"])
    monkeypatch.setattr(pj, "SCHEMA", NOW + 2); monkeypatch.setattr(pj, "UPGRADES", {NOW: one, NOW + 1: two})
    monkeypatch.setitem(pj.Project.NEW, "ez_karaoke", NOW + 2)


def test_there_is_a_step_for_every_version():
    assert sorted(pj.UPGRADES) == list(range(1, pj.SCHEMA)) and pj.Project.NEW["ez_karaoke"] == pj.SCHEMA


def test_a_newer_project_is_listed_but_not_opened(settings, go, made):
    number(made, NOW + 1)
    with open(made.folder / made.FILE, "a", encoding="utf-8") as f: f.write("something: new\n")
    was = files(made.folder)
    go(app.project_selector, "@Made Up", "?was made with a newer version of EZ Karaoke", "!Split Vocals", CR, "?No/body - Made Up", ESC)
    assert files(made.folder) == was and not left_over(settings)


def test_a_newer_project_whose_settings_look_different(settings, made):
    """Only the title and artist are read, so a value this version would refuse doesn't hide the project."""
    file = made.folder / made.FILE
    file.write_text(f"ez_karaoke: {NOW + 1}\ntitle: 1999\nartist: Me\ncolors: {{background: blue, unsung: x, sung: y}}\nscreens: 5\n", encoding="utf-8")
    was = files(made.folder); p, = pj.projects(settings); assert p.name == "Me - 1999"
    with pytest.raises(work.Stopped): p.set(title="x")
    assert files(made.folder) == was


def test_a_newer_project_is_not_imported(room, settings, go, picks, made):
    away = room / "away"; shutil.copytree(made.folder, away); number(pj.Project(away), NOW + 1); was = files(away)
    picks(away)
    go(app.project_selector, "i", "?was made with a newer version of EZ Karaoke", CR, ESC)
    with pytest.raises(work.Stopped): pj.bring_in(settings, pj.Project(away), True, {"title": "x", "artist": "y"}, made)
    assert files(away) == was and len(pj.projects(settings)) == 1 and not left_over(settings)


def test_the_name_from_before(made):
    file = made.folder / made.FILE; file.write_text("karaoke2: 1\ntitle: Old\nartist: Me\n", encoding="utf-8")
    p = pj.Project(made.folder); assert p.schema == 1 and p.name == "Me - Old"


def test_an_older_project_is_copied_and_upgraded(settings, go, made, newer_app):
    was = files(made.folder)
    listed, = pj.projects(settings); assert listed.schema == NOW and files(made.folder) == was      # the list changes nothing
    go(app.project_selector, "@Made Up", "?No/body - Up", "?Split Vocals", ESC, "?No/body - Up", CR, "?Split Vocals", ESC, ESC)
    p, = pj.projects(settings)
    assert p.folder == made.folder and (p.schema, p["title"], p["writers"]) == (NOW + 2, "Up", "Made Up!") and (p.folder / "two.txt").exists() and p.song.exists()
    kept, = (settings.projects / pj.KEPT).iterdir()                 # opened twice, upgraded once
    assert kept.name == made.folder.name and files(kept) == was and not left_over(settings)


@pytest.mark.parametrize("step", [NOW, NOW + 1])
def test_an_upgrade_that_fails(settings, go, made, newer_app, monkeypatch, step):
    def broken(folder, data): (folder / data["song"] if "song" in data else folder).unlink(); raise ValueError("no good")
    monkeypatch.setitem(pj.UPGRADES, step, broken); was = files(made.folder)
    go(app.project_selector, "@Made Up", "?left as it was: no good", CR, "?No/body - Made Up", ESC)
    assert files(made.folder) == was and not left_over(settings) and not (settings.projects / pj.KEPT).exists()


def test_a_swap_that_fails(settings, made, newer_app, monkeypatch):
    """The copy is upgraded, but cannot take the project's place: the original goes back."""
    real, was = os.replace, files(made.folder)
    def replace(a, b):
        if b == made.folder and a.name.startswith(".new-"): raise PermissionError("held")
        return real(a, b)
    monkeypatch.setattr(pj.os, "replace", replace)
    with pytest.raises(work.Stopped, match="left as it was"): pj.current(pj.Project(made.folder))
    assert files(made.folder) == was and not left_over(settings)


@pytest.mark.parametrize("move", [False, True])
def test_importing_an_older_project(room, settings, made, newer_app, move):
    away = room / "away"; shutil.copytree(made.folder, away); was = files(away)
    p = pj.bring_in(settings, pj.Project(away), move, {"title": "Third", "artist": "Me"})
    assert p.schema == NOW + 2 and p.name == "Me - Third" and (p.folder / "two.txt").exists()
    kept = settings.projects / pj.KEPT / "Me - Third"
    assert files(kept if move else away) == was and away.exists() != move and kept.exists() == move


def test_an_import_that_fails_replaces_nothing(room, settings, made, newer_app, monkeypatch):
    def broken(folder, data): raise ValueError("no good")
    away = room / "away"; shutil.copytree(made.folder, away); monkeypatch.setitem(pj.UPGRADES, NOW + 1, broken); was = files(away), files(made.folder)
    with pytest.raises(work.Stopped): pj.bring_in(settings, pj.Project(away), True, {"title": "Made Up", "artist": "No/body"}, pj.Project(made.folder))
    assert (files(away), files(made.folder)) == was and not left_over(settings)
