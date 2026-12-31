"""Does EZ Karaoke work with another Python, such as one that just came out? Run this with that Python:

    py -3.15 tools/try_python.py [PROJECT FOLDER]        (on Mac and Linux: python3.15 tools/try_python.py)

It makes an environment of its own in a temporary folder, installs in it what setup.py installs (up to 3 GB) and the test tools,
and then runs tools/check.py, and the real speech model and beat finder on a song. The song is that of the project folder, or else of the first project
that has split vocals and lyrics. It is copied, so the project stays as it is. When the .venv of the app is there, the same song is
done with that too, and the times have to agree.
Ends with exit code 0 when all of it worked, and says which files the newest version is written in. The temporary folder is deleted.
"""
from __future__ import annotations

import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ez_karaoke import setup, work

APP = setup.PYTHON      # the Python the app runs on now
CLOSE = 0.05            # seconds two times of the same word or beat may differ
WRITTEN_IN = ("EZ-Karaoke.bat", "ez_karaoke/start.sh", "ez_karaoke/setup.py", "pyproject.toml", "README.md")


def run(*cmd: object) -> bool:
    """Run a program with what it prints on screen. Did it work?"""
    return subprocess.run([str(c) for c in cmd], cwd=ROOT, env=work.env(), check=False).returncode == 0


def install(folder: Path) -> Path | None:
    """The environment, with everything in it. Returns its Python, or None if something cannot be installed."""
    setup.VENV = folder / ".venv"
    setup.READY = setup.VENV / "ready.txt"
    setup.PYTHON = setup.VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    sys.stdin = io.StringIO()       # setup.py asks before it installs, but starting this tool was the answer
    if setup.install() and run(setup.PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", "requirements-dev.txt"):
        return setup.PYTHON
    return None


def find_song(projects: list[Path]) -> tuple[Path, Path] | None:
    """(split vocals, raw lyrics) of the first of these projects that has both."""
    for folder in projects:
        vocals = sorted(folder.glob("stems/*/*(Vocals)*"))
        lyrics = sorted(folder.glob("lyrics/*/raw.txt"))
        if vocals and lyrics:
            return vocals[0], lyrics[0]
    return None


def time_song(python: Path, song: tuple[Path, Path], folder: Path) -> tuple[list[dict], list[float]] | None:
    """(every word with its time, every beat), from the real speech model and beat finder. None if one of them failed."""
    folder.mkdir()
    vocals, lyrics = (Path(shutil.copy(file, folder)) for file in song)      # copies: what the model hears is kept next to the vocals
    timing, beats = folder / "timing.json", folder / "beats.json"
    if not (run(python, "-m", "ez_karaoke.align_words", vocals, lyrics, timing) and run(python, "-m", "ez_karaoke.beats", vocals, beats)):
        return None
    return json.loads(timing.read_text(encoding="utf-8"))["words"], json.loads(beats.read_text(encoding="utf-8"))["beats"]


def compare(new: tuple[list[dict], list[float]], old: tuple[list[dict], list[float]]) -> str:
    """What is wrong with the new times, or "" if they agree with the old ones."""
    (words, beats), (old_words, old_beats) = new, old
    if [w["text"] for w in words] != [w["text"] for w in old_words]:
        return "The words are not the same as with the Python the app runs on now."
    far = sum(abs(w["start"] - x["start"]) > CLOSE for w, x in zip(words, old_words))
    if far:
        return f"{far} of {len(words)} words are more than {CLOSE} s off from the Python the app runs on now."
    if len(beats) != len(old_beats) or any(abs(b - c) > CLOSE for b, c in zip(beats, old_beats)):
        return "The beats are not the same as with the Python the app runs on now."
    return ""


def try_out(folder: Path, projects: list[Path]) -> list[str]:
    """Do all of it. Returns what went wrong."""
    song = find_song(projects)
    if not song:
        return ["There is no project with split vocals and lyrics to time. Make one first, or name its folder."]
    python = install(folder)
    if not python:
        return ["Not everything can be installed. If it is PyTorch, there may be none for this Python yet, or only a newer one than requirements.txt asks for."]
    wrong = []
    if not run(python, "tools/check.py"):
        wrong.append("tools/check.py found something.")
    print("\nTiming a song, and finding its beats...")
    new = time_song(python, song, folder / "new")
    old = time_song(APP, song, folder / "old") if new and APP.exists() else None
    if not new:
        wrong.append("The song could not be timed.")
    elif old:
        wrong += filter(None, [compare(new, old)])
    if new:
        print(f"{len(new[0])} words timed and {len(new[1])} beats found" + (", compared with the Python the app runs on now." if old else "."))
    return wrong


def main() -> int:
    """Try this Python, and say how it went. Returns the exit code."""
    name = f"Python {platform.python_version()}"
    projects = [Path(sys.argv[1])] if len(sys.argv) > 1 else sorted((ROOT / "Projects").glob("*"))
    sys.stdout.reconfigure(line_buffering=True)     # so these lines and those of the programs it runs stay in order in a file
    print(f"Trying EZ Karaoke with {name}.")
    with tempfile.TemporaryDirectory(prefix="ez-karaoke-", ignore_cleanup_errors=True) as folder:
        wrong = try_out(Path(folder), projects)
    if wrong:
        print(f"\nEZ Karaoke does not work with {name} yet:\n" + "\n".join(f"  - {w}" for w in wrong))
        return 1
    print(f"\nEZ Karaoke works with {name}.")
    if setup.check_python():
        print("The launchers don't take it yet. The newest version they take is written in:\n" + "\n".join(f"  {f}" for f in WRITTEN_IN) + "\nChange all of them: tests/test_package.py checks that they say the same.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
