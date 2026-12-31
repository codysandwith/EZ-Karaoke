"""For the tests that run the real launcher: EZ-Karaoke.exe on Windows, and else EZ-Karaoke.command."""
import os
import shutil
import subprocess

import package

LAUNCHER = "EZ-Karaoke.exe" if os.name == "nt" else "EZ-Karaoke.command"


def unpack(folder, app="app"):
    """A version as it is after unpacking: the launcher, and the app in its own folder. app=".": a copy for development, with both in one."""
    shutil.copytree(package.ROOT / "ez_karaoke", folder / app / "ez_karaoke", ignore=shutil.ignore_patterns("__pycache__", "pitch_pipe"))
    shutil.copy2(package.ROOT / LAUNCHER, folder)
    for f in ("VERSION", "requirements.txt"): shutil.copy2(package.ROOT / f, folder / app)
    return folder


def launcher(folder): return [folder / LAUNCHER] if os.name == "nt" else ["sh", folder / LAUNCHER]


def start(cmd, folder, home):
    """Run something in this folder, with this home folder and nobody at the keyboard. What it prints goes here, so the launcher opens no window."""
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "PYTHONPATH": str(folder)}
    return subprocess.run([str(c) for c in cmd], cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=90, check=False)
