"""setup.py: is everything there that the app needs, and what it says when something isn't. Nothing is installed."""
import datetime
import re
import subprocess
import sys

from ez_karaoke import project as pj
import pytest
from ez_karaoke import setup

FILTERS = " ... ass               V->V       Render ASS subtitles onto input video using the libass library.\n"
ENCODERS = " V....D libx264              libx264 H.264\n A....D libmp3lame           libmp3lame MP3\n"


@pytest.fixture
def here(tmp_path, monkeypatch):
    """A folder that EZ Karaoke was just unpacked in, on a Windows computer that has everything but the Python packages."""
    monkeypatch.setattr(setup, "SETTINGS", tmp_path / "settings.yml")
    monkeypatch.setattr(setup, "STANDARD", tmp_path / "settings.default.yml")
    monkeypatch.setattr(setup, "NEEDS", tmp_path / "requirements.txt")
    monkeypatch.setattr(setup, "READY", tmp_path / "ready.txt")
    monkeypatch.setattr(setup, "SYSTEM", "windows")
    setup.STANDARD.write_text("# The standard settings.\n" + pj.dump(pj.DEFAULTS), encoding="utf-8")
    setup.NEEDS.write_text("numpy\ntorch==2.9.1\ntorchaudio==2.9.1\n", encoding="utf-8")
    programs(monkeypatch)
    return tmp_path


def programs(monkeypatch, there=("ffmpeg", "ffprobe", "UVR_CLI"), filters=FILTERS, encoders=ENCODERS, card=""):
    """Which programs are on the PATH, and what they say. card: the name of the NVIDIA graphics card, if there is one."""
    def said(*cmd):
        if cmd[0] == "nvidia-smi": return card
        if "-filters" in cmd: return filters
        if "-encoders" in cmd: return encoders
        return "Python 3.10.6"
    monkeypatch.setattr(setup.shutil, "which", lambda name: name if name in there else None)
    monkeypatch.setattr(setup, "said", said)


@pytest.fixture
def ran(monkeypatch):
    """The programs that would have been started, without the first word of each. They all work, until ran.fails is part of one."""
    class Ran(list): fails = None
    out = Ran()
    def run(cmd, **more): out.append(cmd[1:]); return subprocess.CompletedProcess(cmd, int(out.fails is not None and out.fails in " ".join(cmd)))
    monkeypatch.setattr(setup.subprocess, "run", run)
    monkeypatch.setattr(setup.sys, "stdin", type("NoKeyboard", (), {"isatty": lambda s: False})())
    return out


# ---- what a program says
def test_said():
    assert setup.said(sys.executable, "-c", "print('hi')").strip() == "hi"
    assert setup.said(sys.executable, "-c", "print('hi'); raise SystemExit(1)") == ""
    assert setup.said("no-such-program-anywhere") == ""


# ---- the checks
@pytest.mark.parametrize(("version", "fine"), [((3, 9), False), ((3, 10), True), ((3, 14), True), ((3, 15), False)])
def test_python_version(monkeypatch, version, fine):
    monkeypatch.setattr(setup.sys, "version_info", (*version, 0))
    assert (setup.check_python() is None) == fine


def test_a_mac_with_an_intel_processor(monkeypatch):
    monkeypatch.setattr(setup, "SYSTEM", "mac")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    assert "Intel" in setup.check_python()
    monkeypatch.setattr(setup.platform, "machine", lambda: "arm64")
    assert setup.check_python() is None


def test_ffmpeg(here, monkeypatch):
    assert setup.check_ffmpeg() is None
    programs(monkeypatch, there=("ffmpeg",))
    assert "not on the PATH" in setup.check_ffmpeg() and "winget" in setup.check_ffmpeg()
    monkeypatch.setattr(setup, "SYSTEM", "mac")
    assert "brew install" in setup.check_ffmpeg()
    programs(monkeypatch, filters=" ... scale  V->V  Scale\n")
    assert "cannot draw lyrics" in setup.check_ffmpeg()
    programs(monkeypatch, encoders=ENCODERS.split("\n")[0] + "\n")
    assert "cannot make MP4 and MP3" in setup.check_ffmpeg()


def test_uvr(here, monkeypatch):
    assert setup.check_uvr() is None
    programs(monkeypatch, there=())
    assert "UVR_CLI is not on the PATH" in setup.check_uvr()


def test_sound_is_only_looked_for_on_linux(here, monkeypatch):
    monkeypatch.setattr(setup.ctypes.util, "find_library", lambda name: None)
    assert setup.check_sound() is None
    monkeypatch.setattr(setup, "SYSTEM", "linux")
    assert "PortAudio" in setup.check_sound()


def test_settings_or_the_standard_ones(here):
    assert setup.check_settings() is None
    setup.STANDARD.unlink()
    assert "download it again" in setup.check_settings()
    setup.SETTINGS.write_text("x")
    assert setup.check_settings() is None


# ---- the App Settings
def test_the_standard_settings_are_those_of_the_app(tmp_path, monkeypatch):
    monkeypatch.setattr(setup, "SETTINGS", tmp_path / "settings.yml")
    setup.make_settings()
    assert pj.load(setup.STANDARD) == pj.DEFAULTS == pj.load(setup.SETTINGS), "settings.default.yml and DEFAULTS in project.py have to say the same"
    assert setup.SETTINGS.read_text(encoding="utf-8").startswith(pj.Settings.HEAD)


def test_settings_that_are_there_stay(here):
    setup.make_settings()
    setup.set_disc_id()
    made = pj.Settings(setup.SETTINGS)
    setup.make_settings()
    assert pj.Settings(setup.SETTINGS) == made


@pytest.mark.parametrize("line", ["default_disc_id: ''\n", "default_disc_id:\n", ""])
def test_a_discid_is_made_up_when_there_is_none(here, line):
    setup.SETTINGS.write_text(pj.dump(pj.DEFAULTS).replace("default_disc_id: ''\n", line), encoding="utf-8")
    setup.set_disc_id()
    made = pj.Settings(setup.SETTINGS)
    assert re.fullmatch(rf"EZK\d{{6}}-{datetime.date.today():%m%d}", made["default_disc_id"]) and {**made, "default_disc_id": ""} == pj.DEFAULTS, made
    setup.set_disc_id()
    assert pj.Settings(setup.SETTINGS) == made


# ---- the Python packages
@pytest.mark.parametrize(("system", "card", "kind"), [("windows", "", "cpu"), ("windows", "NVIDIA GeForce RTX 4070\n", "cu126"), ("windows", "NVIDIA GeForce RTX 5080\n", "cu128")])
def test_which_pytorch(monkeypatch, system, card, kind):
    programs(monkeypatch, card=card)
    monkeypatch.setattr(setup, "SYSTEM", system)
    index, got = setup.torch_from()
    assert got == kind and index[-1].endswith("/" + kind)


def test_install(here, ran, monkeypatch):
    programs(monkeypatch, card="NVIDIA GeForce RTX 4070\n")
    assert setup.install()
    pip, trial = ran
    assert "torch==2.9.1+cu126" in pip and "torchaudio==2.9.1+cu126" in pip and "numpy" in pip and "torchaudio" in trial[-1]
    assert setup.READY.read_text(encoding="utf-8") == setup.NEEDS.read_text(encoding="utf-8")


def test_install_on_a_mac(here, ran, monkeypatch):
    monkeypatch.setattr(setup, "SYSTEM", "mac")
    assert setup.install() and "torch==2.9.1" in ran[0] and "--extra-index-url" not in ran[0]


def test_the_folder_for_the_packages_is_made_first(here, ran, monkeypatch):
    monkeypatch.setattr(setup, "said", lambda *cmd: "")
    assert setup.install() and ran[0][:2] == ["-m", "venv"] and ran[1][:3] == ["-m", "pip", "install"]


@pytest.mark.parametrize("fails", ["pip install", "import ez_karaoke"])
def test_an_install_that_fails_is_tried_again_next_time(here, ran, capsys, fails):
    ran.fails = fails
    assert not setup.install() and not setup.READY.exists() and "That didn't work" in capsys.readouterr().out


def test_n_stops_the_install(here, ran, monkeypatch):
    monkeypatch.setattr(setup.sys, "stdin", type("Keyboard", (), {"isatty": lambda s: True})())
    monkeypatch.setattr("builtins.input", lambda text: "n")
    assert not setup.install() and not ran


# ---- all of it
def test_the_first_start(here, ran, capsys):
    assert setup.main() == 0
    assert "ok        Python" in capsys.readouterr().out and setup.READY.exists()
    assert pj.Settings(setup.SETTINGS)["default_disc_id"].startswith("EZK")


def test_later_starts_say_nothing(here, ran, capsys):
    setup.READY.write_text(setup.NEEDS.read_text(encoding="utf-8"), encoding="utf-8")
    assert setup.main() == 0 and not ran and capsys.readouterr().out == ""


def test_a_new_version_that_needs_something_else(here, ran):
    setup.READY.write_text("numpy\n", encoding="utf-8")
    assert setup.main() == 0 and ran and "torch==2.9.1" in setup.READY.read_text(encoding="utf-8")


def test_nothing_is_installed_while_something_is_missing(here, ran, monkeypatch, capsys):
    programs(monkeypatch, there=("ffmpeg", "ffprobe"))
    assert setup.main() == 1 and not ran and not setup.SETTINGS.exists()
    said = capsys.readouterr().out
    assert "missing   Ultimate Vocal Remover 6" in said and "ok        ffmpeg" in said and "Fix what's missing" in said


def test_installed_with_pip_the_packages_are_there_already(here, ran, capsys):
    assert setup.main(packages=False) == 0 and not ran and not setup.READY.exists() and setup.SETTINGS.exists() and capsys.readouterr().out == ""


def test_nothing_has_to_be_installed_for_setup_itself():
    """setup.py runs before the Python packages are there: with a Python that cannot find any, it still loads."""
    done = subprocess.run([sys.executable, "-S", "-c", "import ez_karaoke.setup"], cwd=setup.APP, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(("number", "code"), [(setup.SETTINGS_SCHEMA, 0), (setup.SETTINGS_SCHEMA + 1, 1)])
def test_after_a_newer_version_nothing_changes(here, ran, capsys, number, code):
    """Not even when packages are missing, and also when it was installed with pip."""
    setup.SETTINGS.write_text(f"schema_version: {number}\ndefault_disc_id: ''\n", encoding="utf-8"); was = setup.SETTINGS.read_bytes()
    assert setup.main() == setup.main(packages=False) == code
    if code: assert not ran and setup.SETTINGS.read_bytes() == was and not setup.READY.exists() and capsys.readouterr().out == (setup.NEWER + "\n") * 2
