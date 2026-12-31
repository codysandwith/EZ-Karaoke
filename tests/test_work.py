"""Running other programs, reading songs, and writing files."""
import sys
import threading

import numpy as np
import pytest
import soundfile as sf
from ez_karaoke import paths, speech, work

PYTHON = sys.executable


@pytest.fixture(autouse=True)
def log(tmp_path, monkeypatch):
    monkeypatch.setattr(work.log, "LOG", tmp_path / "log.txt")
    return work.log.LOG


# ---- programs
def test_a_program_that_works(log):
    assert work.run(PYTHON, "-c", "print('hi')", capture_output=True, text=True).stdout.strip() == "hi" and not log.exists()


@pytest.mark.parametrize("how", [{"quiet": True}, {"capture_output": True, "text": True}])
def test_a_program_that_fails_is_in_the_log(log, how):
    with pytest.raises(work.Stopped) as e:
        work.run(PYTHON, "-c", "raise SystemExit('it broke')", **how)
    assert "exit code 1" in str(e.value) and str(log) in str(e.value) and "it broke" in log.read_text(encoding="utf-8")


@pytest.mark.parametrize(("body", "says"), [("import sys; print('a warning', file=sys.stderr); sys.exit('There is no room.')", "There is no room. The details"),
                                            ("raise ValueError('oops')", "failed (exit code 1)"), ("import sys; sys.exit(1)", "failed (exit code 1)"),
                                            ("import sys; print('a warning', file=sys.stderr); sys.exit(3)", "failed (exit code 3)")])
def test_a_part_of_the_app_that_says_why(tmp_path, monkeypatch, body, says):
    (tmp_path / "part_that_stops.py").write_text(body)
    monkeypatch.setitem(work.ENV, "PYTHONPATH", str(tmp_path))
    with pytest.raises(work.Stopped) as e:
        work.run(PYTHON, "-m", "part_that_stops", quiet=True)
    assert says in str(e.value)


def test_a_program_that_is_not_there():
    with pytest.raises(work.Stopped) as e:
        work.run("no-such-program-anywhere", "x")
    assert "no-such-program-anywhere is not on the PATH" in str(e.value)


def test_a_program_that_is_stopped():
    stop = threading.Event()
    threading.Timer(.3, stop.set).start()
    with pytest.raises(KeyboardInterrupt):
        work.run(PYTHON, "-c", "import time; time.sleep(60)", quiet=True, stop=stop)


def test_the_clock(capsys):
    with work.clock("Working..."): pass
    assert "Working...  done in 0:00" in capsys.readouterr().out


# ---- files
def test_probe(tmp_path):
    song = tmp_path / "song.wav"
    sf.write(song, np.zeros(44100 * 2), 44100)
    length, tags = work.probe(song)
    assert abs(length - 2) < .01 and isinstance(tags, dict)
    (tmp_path / "text.wav").write_text("not a song")
    with pytest.raises(work.Stopped):
        work.probe(tmp_path / "text.wav")


@pytest.mark.parametrize(("name", "safe"), [("AC/DC: Live?", "AC_DC_ Live_"), ("con", "_con"), ("LPT1.txt", "_LPT1.txt"), ("Control", "Control"), (" . ", "_"), ("trailing. ", "trailing"), ("é ◆", "é ◆")])
def test_safe_names(name, safe):
    assert work.safe(name) == safe


def test_write_waits_for_a_file_that_is_held(tmp_path, monkeypatch):
    file, tries, replace = tmp_path / "a.txt", [], work.os.replace
    def held(a, b):
        tries.append(1)
        if len(tries) < 3: raise PermissionError
        replace(a, b)
    monkeypatch.setattr(work.os, "replace", held)
    work.write(file, "é")
    assert file.read_text(encoding="utf-8") == "é" and len(tries) == 3 and [f.name for f in tmp_path.iterdir()] == ["a.txt"]


# ---- downloading the speech model
@pytest.fixture
def model(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MODELS", tmp_path / "models")
    monkeypatch.setitem(speech.SPEECH_MODELS["MMS_FA"], "url", (tmp_path / "far.bin").as_uri())
    (tmp_path / "far.bin").write_bytes(b"x" * 3_000_000)
    return speech.folder()


def test_download(model):
    said = []
    speech.download("MMS_FA", said.append, threading.Event())
    assert speech.downloaded("MMS_FA") and said[-1] == 100 and said == sorted(said) and len(list(model.iterdir())) == 1


def test_a_download_that_is_stopped_leaves_nothing(model):
    stop = threading.Event()
    with pytest.raises(KeyboardInterrupt):
        speech.download("MMS_FA", lambda percent: stop.set(), stop)
    assert not list(model.iterdir()) and not speech.downloaded("MMS_FA")
