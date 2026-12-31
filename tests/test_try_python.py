"""tools/try_python.py, which tries the app with another Python. Nothing is installed and no speech model runs."""
from pathlib import Path

import package
import pytest
import try_python

WORDS = [{"text": "one", "start": 1.0}, {"text": "two", "start": 1.5}]
BEATS = [0.5, 1.0, 1.5]
SONG = WORDS, BEATS


@pytest.fixture
def project(tmp_path):
    for name in ("stems/model/song_(Vocals).wav", "stems/model/song_(Instrumental).wav", "lyrics/Made Up/raw.txt"):
        (tmp_path / "project" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "project" / name).write_text("x")
    return tmp_path / "project"


@pytest.fixture
def steps(monkeypatch, tmp_path):
    """Every step works. steps[name] = what it gives instead."""
    out = {"install": Path("new-python"), "check": True, "new": SONG, "old": SONG}
    monkeypatch.setattr(try_python, "install", lambda folder: out["install"])
    monkeypatch.setattr(try_python, "run", lambda *cmd: out["check"])
    monkeypatch.setattr(try_python, "time_song", lambda python, song, folder: out[folder.name])
    monkeypatch.setattr(try_python, "APP", tmp_path)
    return out


def test_a_song_to_time(project, tmp_path):
    assert [f.name for f in try_python.find_song([tmp_path / "none", project])] == ["song_(Vocals).wav", "raw.txt"]
    assert try_python.find_song([tmp_path]) is None and "no project" in try_python.try_out(tmp_path, [])[0]


def test_times_that_agree():
    assert try_python.compare(SONG, ([WORDS[0], {"text": "two", "start": 1.54}], [0.5, 1.04, 1.5])) == ""
    assert "1 of 2 words" in try_python.compare(SONG, ([WORDS[0], {"text": "two", "start": 1.6}], BEATS))
    assert "not the same" in try_python.compare(SONG, (WORDS[:1], BEATS))
    assert all("beats are not" in try_python.compare(SONG, (WORDS, b)) for b in (BEATS[:2], [0.5, 1.1, 1.5]))


def test_all_of_it_works(project, steps, tmp_path):
    assert try_python.try_out(tmp_path, [project]) == []


@pytest.mark.parametrize(("step", "gives", "says"), [("install", None, "installed"), ("check", False, "check.py"), ("new", None, "could not be timed"), ("old", (WORDS[:1], BEATS), "not the same")])
def test_something_that_does_not_work(project, steps, tmp_path, step, gives, says):
    steps[step] = gives
    wrong = try_python.try_out(tmp_path, [project])
    assert len(wrong) == 1 and says in wrong[0]


def test_the_files_to_change_are_there():
    assert all("3.14" in (package.ROOT / f).read_text(encoding="utf-8") or "<3.15" in (package.ROOT / f).read_text(encoding="utf-8") for f in try_python.WRITTEN_IN)
