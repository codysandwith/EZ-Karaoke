"""The launcher swaps the app folder after an update, and whatever goes wrong, a version that starts is left.
The real launcher is run, with stand-ins for the old and the new version of the app."""
import os
import re
import shutil
import venv

import launcher as maker
import package
import pytest
from launching import launcher, start, unpack

# What a version does: say its name and what it was started with. The old one asks for the swap for as long as there is an update.
RUNS = "import os, sys; from ez_karaoke import paths; paths.started(); print('ran', {name!r}, *sys.argv[1:], flush=True); sys.exit(77 if {name!r} == 'old' and os.path.exists(paths.MAIN / 'app-update') else {code})"


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """With Python packages that are ready: none."""
    folder = tmp_path_factory.mktemp("home"); venv.create(folder / "EZ Karaoke" / ".venv", with_pip=False); return folder


@pytest.fixture
def main(tmp_path):
    """The old version in app, and the new one in app-update."""
    folder = unpack(tmp_path / "EZ-Karaoke"); (folder / "app" / "ez_karaoke" / "setup.py").write_text("")
    shutil.copytree(folder / "app", folder / "app-update"); say(folder / "app", "old"); say(folder / "app-update", "new"); return folder


def say(app, name, code=0): (app / "ez_karaoke" / "__main__.py").write_text(RUNS.format(name=name, code=code))
def ran(done): return re.findall(r"(?m)(?:^|go on\. )ran (.*)$", done.stdout)        # nobody presses Enter here, so what comes after that question is on the same line
def folders(main): return sorted(f.name for f in main.iterdir() if f.is_dir())
def go(main, home, *args): return start([*launcher(main), *args], main, home)


def test_an_update_is_put_in_place(main, home):
    done = go(main, home, "a song.flac"); assert ran(done) == ["old a song.flac", "new"] and done.returncode == 0, done.stdout          # the song is only for the first start
    assert folders(main) == ["app"]
    again = go(main, home); assert ran(again) == ["new"] and folders(main) == ["app"], again.stdout


def test_the_exit_code_is_the_one_of_the_app(main, home):
    shutil.rmtree(main / "app-update"); say(main / "app", "old", 3); done = go(main, home); assert (ran(done), done.returncode) == (["old"], 3), done.stdout


@pytest.mark.parametrize("broken", ["__main__.py", "paths.py", "setup.py", "python.txt"])
def test_a_new_version_that_cannot_start_is_taken_back(main, home, broken):
    (main / "app-update" / "ez_karaoke" / broken).write_text("3.98 3.99\n" if broken == "python.txt" else "raise SystemExit('it is broken')", newline="\n")
    done = go(main, home); assert ran(done) == ["old", "old"] and done.returncode == 0 and folders(main) == ["app"], done.stdout
    assert "The new version could not start. What went wrong is above." in done.stdout and "The version you had is back" in done.stdout
    assert ("EZ Karaoke needs Python 3.98 to 3.99" if broken == "python.txt" else "it is broken") in done.stdout


def test_a_new_version_that_ran_stays(main, home):
    """It may have changed the settings by then. So it stays when it ends badly, even if the old version couldn't be deleted."""
    os.rename(main / "app", main / "app-old"); os.rename(main / "app-update", main / "app"); (main / "app" / "started").touch(); (main / "app" / "ez_karaoke" / "__main__.py").write_text("print('ran new'); raise SystemExit(1)")
    done = go(main, home); assert ran(done) == ["new"] and done.returncode == 1 and folders(main) == ["app", "app-old"], done.stdout


@pytest.mark.parametrize(("there", "runs"), [(["app-old", "app-update"], "new"), (["app-update"], "new"), (["app-old"], "old")])
def test_a_swap_that_was_cut_off_is_finished(main, home, there, runs):
    os.rename(main / "app", main / "app-old")
    for f in {"app-old", "app-update"} - {*there}: shutil.rmtree(main / f)
    done = go(main, home); assert ran(done) == [runs] and done.returncode == 0 and folders(main) == ["app"], done.stdout


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to rename a folder with an open file in it")
@pytest.mark.parametrize("held", ["app", "app-update"])
def test_a_folder_that_is_in_use(main, home, held):
    """The old version goes on, and the update stays where it was. The stand-in would ask for the swap forever, so here it only asks once."""
    (main / "app" / "ez_karaoke" / "__main__.py").write_text("import sys; from ez_karaoke import paths; asked = paths.MAIN / 'asked'; print('ran old', flush=True); code = 0 if asked.exists() else 77; asked.touch(); sys.exit(code)")
    with open(main / held / "VERSION"): done = go(main, home)
    assert ran(done) == ["old", "old"] and done.returncode == 0 and "The update could not be put in place" in done.stdout and folders(main) == ["app", "app-update"], done.stdout


@pytest.mark.parametrize("own", ["app", "."], ids=["app folder", "copy for development"])
def test_without_a_python_it_says_what_to_do(tmp_path, home, own):
    main = unpack(tmp_path / "x", own); (main / own / "ez_karaoke" / "python.txt").write_text("3.98 3.99\n", newline="\n"); done = go(main, home)
    assert done.returncode == 1 and "EZ Karaoke needs Python 3.98 to 3.99." in done.stdout, done.stdout


def test_without_the_app(main, home):
    shutil.rmtree(main / "app"); shutil.rmtree(main / "app-update"); done = go(main, home); assert done.returncode == 1 and "The app folder is missing" in done.stdout


def test_the_exe_was_made_of_what_is_there_now():
    """After a change to launcher/EZ-Karaoke.cs or the icon, tools/launcher.py has to be run."""
    assert maker.fingerprint().encode() in (package.ROOT / "EZ-Karaoke.exe").read_bytes()
