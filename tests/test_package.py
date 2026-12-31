"""tools/package.py, which makes the release packages, and what must never be committed."""
import io
import subprocess
import tarfile
import zipfile

import package
import pytest

NEVER = (".flac", ".mp3", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aiff", ".aif", ".aup3", ".mp4", ".cdg", ".zip", ".lrc", ".ass", ".png", ".jpg")
FREE = {"ez_karaoke/stick.wav", *(f"ez_karaoke/pitch_pipe/{n}.flac" for n in ["C3", "E3", "G3", "C4", "E4", "G4", "C5", "E5", "G5", "C6", "E6", "G6", "C7"])}     # the recordings that come with the app: CC0
UNIX_LAUNCHERS = ("EZ-Karaoke.command", "ez_karaoke/start.sh")
MADE = {"EZ-Karaoke.command": b"#!/bin/sh\n", "ez_karaoke/app.py": b"print('hi')\n"}


@pytest.fixture(scope="module")
def both():
    """The real packages of the last commit: {file name: its bytes}, first the one for Windows."""
    return package.packages()


@pytest.fixture(scope="module")
def top():
    """The one folder that everything in a package is in."""
    return f"EZ-Karaoke-{package.git('show', 'HEAD:VERSION').decode().strip()}/"


@pytest.fixture(scope="module")
def windows(both):
    with zipfile.ZipFile(io.BytesIO(next(iter(both.values())))) as z: return {n: z.read(n) for n in z.namelist()}


@pytest.fixture(scope="module")
def unix(both):
    """{path: (its bytes, what may be done with it)}"""
    with tarfile.open(fileobj=io.BytesIO([*both.values()][1])) as t: return {m.name: (t.extractfile(m).read(), m.mode) for m in t}


@pytest.fixture(scope="module")
def committed():
    return subprocess.run(["git", "ls-files"], cwd=package.ROOT, capture_output=True, text=True, check=True).stdout.split("\n")


# ---- what goes in
def test_the_app_goes_in_both():
    assert package.wanted("ez_karaoke/app.py", "windows") and package.wanted("ez_karaoke/app.py", "unix")


def test_the_version_goes_in_both():
    assert package.wanted("VERSION", "windows") and package.wanted("VERSION", "unix")       # the app reads it


def test_each_system_gets_its_own_launchers():
    assert package.wanted("EZ-Karaoke.bat", "windows") and not package.wanted("EZ-Karaoke.bat", "unix")
    for launcher in UNIX_LAUNCHERS: assert package.wanted(launcher, "unix") and not package.wanted(launcher, "windows"), launcher


@pytest.mark.parametrize("path", ["CLAUDE.md", "PLAN.md", "ISSUES.md", "EZ-Karaoke.sh", ".gitignore", ".gitattributes", "pyproject.toml", "requirements-dev.txt", "tools/package.py", "tests/editor/songs.py", "ez_karaoke/test_app.py", ".github/workflows/x.yml"])
def test_what_is_left_out(path):
    assert not package.wanted(path, "windows") and not package.wanted(path, "unix")


# ---- the two archive makers, on made-up files: one folder at the top, the launchers can be run, and the same in gives the same out
def test_tar_gz():
    tar = package.as_tar_gz(MADE, "Top-1", 1_700_000_000)
    assert tar == package.as_tar_gz(MADE, "Top-1", 1_700_000_000)
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        assert {m.name: (m.mode, m.mtime) for m in t} == {"Top-1/EZ-Karaoke.command": (0o755, 1_700_000_000), "Top-1/ez_karaoke/app.py": (0o644, 1_700_000_000)}
        assert t.extractfile("Top-1/ez_karaoke/app.py").read() == b"print('hi')\n"


def test_zip():
    zipped = package.as_zip(MADE, "Top-1", 1_700_000_000)
    assert zipped == package.as_zip(MADE, "Top-1", 1_700_000_000)
    with zipfile.ZipFile(io.BytesIO(zipped)) as z:
        assert z.namelist() == ["Top-1/EZ-Karaoke.command", "Top-1/ez_karaoke/app.py"] and z.read("Top-1/EZ-Karaoke.command") == b"#!/bin/sh\n" and z.testzip() is None


# ---- the real packages
def test_names_and_the_same_commit_gives_the_same_files(both, top):
    assert [*both] == [f"{top[:-1]}-windows.zip", f"{top[:-1]}-mac.tar.gz"] and both == package.packages()


def test_everything_is_in_one_folder(windows, unix, top):
    assert all(n.startswith(top) for n in [*windows, *unix])


def test_line_ends_of_the_launchers(windows, unix, top):
    """cmd.exe needs Windows line ends, sh needs Unix ones."""
    bat = windows[top + "EZ-Karaoke.bat"]
    assert b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"") and top + "EZ-Karaoke.bat" not in unix
    for launcher in UNIX_LAUNCHERS:
        data, mode = unix[top + launcher]
        assert mode == 0o755 and data.startswith(b"#!/bin/sh\n") and b"\r" not in data and top + launcher not in windows, launcher


def test_what_the_app_needs_is_in_both(windows, unix, top):
    last = package.git("ls-tree", "-r", "--name-only", "HEAD").decode().split()
    code = [f for f in last if f.startswith("ez_karaoke/") and f.endswith((".py", ".wav", ".flac")) and not f.rsplit("/", 1)[-1].startswith("test_")]
    assert len(code) > 15
    for path in [*code, "README.md", "LICENSE", "VERSION", "requirements.txt", "ez_karaoke/settings.default.yml", "ez_karaoke/banner.txt"]: assert top + path in windows and top + path in unix, path
    assert unix[top + "ez_karaoke/app.py"][0] == windows[top + "ez_karaoke/app.py"]


def test_nothing_private_or_only_for_developers(windows, unix, top):
    """And never anything that could be somebody's music, lyrics or settings."""
    for path in (name[len(top):] for name in [*windows, *unix]):
        assert not path.startswith(("tools/", "tests/", "Projects/", "projects/", "graphics/", "assets/", "songs/", "experiments/", ".venv/", "models/")) and "test_" not in path and path not in ("CLAUDE.md", "settings.yml"), path
        assert not path.lower().endswith(NEVER) or path in FREE, path


# ---- the repository itself
def test_no_music_stems_or_pictures_are_committed(committed):
    assert not [f for f in committed if f.lower().endswith(NEVER) and f not in FREE]


def test_the_owners_notes_are_not_committed(committed):
    assert not {"PLAN.md", "ISSUES.md", "CLAUDE.md"} & set(committed), "PLAN.md, ISSUES.md and CLAUDE.md are not for publishing"


def test_the_python_versions_are_the_same_everywhere():
    """The Python versions that work are written in both launchers, in setup.py, in pyproject.toml and in the README."""
    for name in ("ez_karaoke/setup.py", "EZ-Karaoke.bat", "ez_karaoke/start.sh"):
        text = (package.ROOT / name).read_text(encoding="utf-8")
        assert "(3, 10) <= sys.version_info[:2] <= (3, 14)" in text and "3.10 to 3.14" in text, name          # what is checked, and the sentence a person reads
    assert 'requires-python = ">=3.10, <3.15"' in (package.ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "3.10 to 3.14" in (package.ROOT / "README.md").read_text(encoding="utf-8")
