"""The app's version: written in one place, the file VERSION, and read from there."""
import importlib.metadata
import io
import json
import threading

from ez_karaoke import app, lrclib, paths, songinfo, speech
import package
import pytest


def test_it_comes_from_the_file():
    assert paths.VERSION == (package.ROOT / "VERSION").read_text(encoding="ascii").strip() != "" and paths.AGENT == f"EZ-Karaoke/{paths.VERSION} (https://github.com/codysandwith/EZ-Karaoke)"


def test_installed_with_pip(monkeypatch, tmp_path):
    """Then the file isn't there. One that lies there belongs to something else."""
    (tmp_path / "VERSION").write_text("9.9", encoding="ascii")
    monkeypatch.setattr(importlib.metadata, "version", lambda name: {"ez-karaoke": "1.2.3"}[name])
    assert paths.version(tmp_path, True) == "1.2.3" and paths.version(tmp_path, False) == "9.9"


@pytest.mark.parametrize("inside", [None, b"", b"\xff\xfe"], ids=["no file", "empty", "not text"])
def test_it_never_stops_the_app(tmp_path, inside):
    if inside is not None: (tmp_path / "VERSION").write_bytes(inside)
    assert paths.version(tmp_path, False) == "unknown"


def test_the_main_screen_and_the_log(monkeypatch, tmp_path):
    titles = []
    monkeypatch.setattr(app.log, "LOG", tmp_path / "log.txt"); monkeypatch.setattr(app.memory, "limit", lambda: 1); monkeypatch.setattr(app.pj, "projects", lambda settings: [])
    monkeypatch.setattr(app, "pick", lambda keys, title, *a, **kw: titles.append(title) or ("\x1b", 0)); monkeypatch.setattr(app, "main", lambda: app.main_menu(None, None))
    assert app.start() == 0 and titles == [f"EZ Karaoke {paths.VERSION}"]
    assert f"started EZ Karaoke {paths.VERSION}\n" in (tmp_path / "log.txt").read_text(encoding="utf-8")


def test_websites_are_told_the_same_version(monkeypatch, tmp_path):
    told = []
    def answer(request, timeout):
        told.append(request.get_header("User-agent")); r = io.BytesIO(json.dumps([]).encode()); r.headers = {"Content-Length": "2"}; return r
    monkeypatch.setattr("urllib.request.urlopen", answer); monkeypatch.setattr(speech, "FOLDER", tmp_path)
    lrclib.get(q="x"); songinfo.get("recording", float("inf"), threading.Event(), query="x"); speech.download("MMS_FA", lambda percent: None, threading.Event())
    assert told == [paths.AGENT] * 3
