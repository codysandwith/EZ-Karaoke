"""Where everything of the user's is: in the home folder, whatever folder the app is in, or next to the launcher when there is a settings.yml there.
The real launcher is run too, with a stand-in for the app: see also test_launcher.py."""
import sys
import venv
from pathlib import Path

import pytest
from launching import launcher, start, unpack

SHOW = "from ez_karaoke import paths as p; print(*(ascii(str(x)) for x in (p.SETTINGS, p.VENV, p.LOG, p.LAST, p.GRAPHICS, p.MODELS)), sep='\\n')"
APP = "import os, sys; print('ran', ascii(sys.prefix), *sys.argv[1:])"


@pytest.fixture
def home(tmp_path): folder = tmp_path / "José's home (1)"; folder.mkdir(); return folder


@pytest.fixture
def unpacked(tmp_path): return unpack(tmp_path / "EZ-Karaoke 9")


def code(folder): return folder / "app" if (folder / "app").exists() else folder
def places(folder, home): return [Path(eval(l)).relative_to(folder.parent).parts for l in start([sys.executable, "-c", SHOW], code(folder), home).stdout.splitlines()]


@pytest.mark.parametrize("own", [False, True])
def test_places(unpacked, home, own):
    if own: (unpacked / "settings.yml").write_text("schema_version: 1\n")
    where = (unpacked.name,) if own else (home.name, "EZ Karaoke")
    assert places(unpacked, home) == [(*where, n) for n in ("settings.yml", ".venv", "log.txt", "last_folder.txt", "graphics", "models")]


def test_a_settings_file_in_the_app_folder_is_not_looked_at(unpacked, home):
    """That folder is replaced by an update."""
    (unpacked / "app" / "settings.yml").write_text("schema_version: 1\n"); assert places(unpacked, home)[0] == (home.name, "EZ Karaoke", "settings.yml")


@pytest.mark.parametrize("own", [False, True])
@pytest.mark.parametrize("copy", [False, True], ids=["app folder", "copy for development"])
def test_the_launcher_finds_the_same_packages(tmp_path, home, own, copy):
    unpacked = unpack(tmp_path / "EZ-Karaoke 9", app="." if copy else "app")
    if own: (unpacked / "settings.yml").write_text("schema_version: 1\n")
    (code(unpacked) / "ez_karaoke" / "setup.py").write_text(""); (code(unpacked) / "ez_karaoke" / "__main__.py").write_text(APP)
    packages = (unpacked if own else home / "EZ Karaoke") / ".venv"; venv.create(packages, with_pip=False)
    done = start([*launcher(unpacked), "a.flac"], unpacked, home)
    line = next((l for l in done.stdout.splitlines() if l.startswith("ran ")), None); assert line, done
    assert Path(eval(line[4:-7])).resolve() == packages.resolve() and line.endswith(" a.flac")


def test_the_launcher_stops_when_a_newer_version_was_used(unpacked, home):
    """The real setup.py: it says so before it looks for anything else, and changes nothing."""
    mine = home / "EZ Karaoke"; mine.mkdir(); (mine / "settings.yml").write_text("# mine\nschema_version: 99\nx: 1\n")
    done = start(launcher(unpacked), unpacked, home); version = (unpacked / "app" / "VERSION").read_text().strip()
    assert done.returncode == 1 and f"Error, version {version} cannot be run - the app has already been upgraded to a newer version" in done.stdout, done
    assert [f.name for f in mine.iterdir()] == ["settings.yml"] and (mine / "settings.yml").read_text() == "# mine\nschema_version: 99\nx: 1\n" and not (unpacked / "settings.yml").exists()
