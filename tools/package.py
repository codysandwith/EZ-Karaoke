"""Make the packages for GitHub's Releases page: a .zip for Windows and a .tar.gz for the Mac.

    python tools/package.py              both packages of the last commit, in dist/
    python tools/package.py --to FOLDER  put them somewhere else
    python tools/package.py --list       only say what would go in each

Only what is committed goes in. So nothing of your own (music, projects, settings, imported pictures) can end up in a package,
and neither can a change that was never committed. Needs git and nothing else.

The same commit always gives the same two files, byte for byte: names are sorted and every date is the commit's.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "EZ-Karaoke"

# For working on the app, not for using it.
LEFT_OUT = (".gitattributes", ".gitignore", "CLAUDE.md", "PLAN.md", "ISSUES.md", "pyproject.toml", "requirements-dev.txt", "EZ-Karaoke.sh")     # the last one is the Linux launcher: there is no release for Linux
LEFT_OUT_FOLDERS = ("tools/", "tests/", ".github/", "launcher/")
ICON = "launcher/icon licenses.txt"     # the only thing from that folder that goes in: the .exe has the icon in it
# The launchers: each package only gets the ones for its own systems.
WINDOWS_ONLY = ("EZ-Karaoke.exe",)
UNIX_ONLY = ("EZ-Karaoke.command",)
# Everything else goes in the folder app, which an update replaces as a whole.
MAIN = (*WINDOWS_ONLY, *UNIX_ONLY, "README.md", "LICENSE")


def git(*args: str) -> bytes:
    """What a git command prints, for the repository this file is in."""
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def wanted(path: str, system: str) -> bool:
    """Does this committed file belong in the package for this system ("windows" or "unix")?"""
    name = path.rsplit("/", 1)[-1]
    if path == ICON: return True
    if path in LEFT_OUT or path.startswith(LEFT_OUT_FOLDERS) or name.startswith("test_"):
        return False
    return path not in (UNIX_ONLY if system == "windows" else WINDOWS_ONLY)


def place(path: str) -> str:
    """Where a committed file is in the package."""
    return path if path in MAIN else "app/" + (path.rsplit("/", 1)[-1] if path == ICON else path)


def contents(system: str, commit: str = "HEAD") -> dict[str, bytes]:
    """Every file of the package for this system, by its path in there, as committed."""
    out = {}
    for path in sorted(git("ls-tree", "-r", "--name-only", "-z", commit).decode("utf-8").split("\0")):
        if path and wanted(path, system):
            out[place(path)] = git("show", f"{commit}:{path}")
    return out


def as_zip(files: dict[str, bytes], top: str, when: int) -> bytes:
    """A .zip with everything in one folder."""
    stamp = time.gmtime(when)[:6]
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path, data in files.items():
            info = zipfile.ZipInfo(f"{top}/{path}", stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return held.getvalue()


def as_tar_gz(files: dict[str, bytes], top: str, when: int) -> bytes:
    """A .tar.gz with everything in one folder. The launchers can be run as they are unpacked."""
    held = io.BytesIO()
    with gzip.GzipFile(fileobj=held, mode="wb", mtime=when) as squeezed, tarfile.open(fileobj=squeezed, mode="w", format=tarfile.PAX_FORMAT) as t:
        for path, data in files.items():
            info = tarfile.TarInfo(f"{top}/{path}")
            info.size, info.mtime = len(data), when
            info.mode = 0o755 if path in UNIX_ONLY else 0o644
            t.addfile(info, io.BytesIO(data))
    return held.getvalue()


def packages(commit: str = "HEAD") -> dict[str, bytes]:
    """Both packages of this commit, by file name. The folder in it has no version in its name: updates are done in that folder."""
    version = git("show", f"{commit}:VERSION").decode("ascii").strip()
    when = int(git("log", "-1", "--format=%ct", commit))
    return {f"{NAME}-{version}-windows.zip": as_zip(contents("windows", commit), NAME, when),
            f"{NAME}-{version}-mac.tar.gz": as_tar_gz(contents("unix", commit), NAME, when)}


def main() -> int:
    asked = argparse.ArgumentParser(description="Make the release packages of the last commit.")
    asked.add_argument("--to", type=Path, default=ROOT / "dist", help="the folder to put them in (default: dist)")
    asked.add_argument("--list", action="store_true", help="only say what would go in each package")
    args = asked.parse_args()
    if args.list:
        for system in ("windows", "unix"):
            print(system + ":", *contents(system), sep="\n  ")
        return 0
    if git("status", "--porcelain", "--untracked-files=no").strip():
        print("Note: there are changes that aren't committed. They are not in the packages.")
    args.to.mkdir(parents=True, exist_ok=True)
    for name, data in packages().items():
        (args.to / name).write_bytes(data)
        print(f"{name}   {len(data) / 1024:.0f} KB   sha256 {hashlib.sha256(data).hexdigest()}")
    print(f"They are in {args.to}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
