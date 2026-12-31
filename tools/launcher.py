"""Make EZ-Karaoke.exe, the Windows launcher, out of launcher/EZ-Karaoke.cs and launcher/icon.ico.

    python tools/launcher.py

Run this after changing either of them, and commit the .exe too: the packages are made of what is committed. Only on Windows, which has the compiler built in.
The .exe holds a fingerprint of the files it was made of, so the tests can tell when this was forgotten.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "launcher" / "EZ-Karaoke.cs"
ICON = ROOT / "launcher" / "icon.ico"
EXE = ROOT / "EZ-Karaoke.exe"


def fingerprint() -> str:
    """Of what the .exe is made of. Line ends don't count: Git may change those."""
    return hashlib.sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n") + ICON.read_bytes()).hexdigest()


def main() -> int:
    compiler = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.exists():
        print("This needs Windows, for the compiler that comes with it.")
        return 1
    with tempfile.TemporaryDirectory() as folder:
        mark = Path(folder) / "mark.cs"
        mark.write_text(f'[assembly: System.Reflection.AssemblyMetadata("made of", "{fingerprint()}")]\n', encoding="ascii")
        done = subprocess.run([str(compiler), "/nologo", "/target:winexe", "/optimize+", "/warnaserror+", "/codepage:65001", f"/win32icon:{ICON}", f"/out:{EXE}", str(SOURCE), str(mark)], check=False)
    if done.returncode == 0:
        print(f"{EXE.name}   {EXE.stat().st_size / 1024:.0f} KB")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
