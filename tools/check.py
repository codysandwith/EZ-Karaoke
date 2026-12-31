"""Run every check there is, side by side: the tests and the linter. Run it before a commit.

    python tools/check.py

Use the Python in .venv, which has what the app needs, and add the test tools once: python -m pip install -r requirements-dev.txt
It says which checks passed, shows what a failed one printed,
and ends with exit code 0 only when all of them passed.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = max(2, min(8, (os.cpu_count() or 4) // 2))  # how many tests run at the same time: half of what the computer can do
CHECKS = {
    "the tests": ["-m", "pytest", "-n", str(PARTS), "--dist", "loadgroup", "--tb=short"],
    "the linter": ["-m", "ruff", "check", "--quiet"],
}


def main() -> int:
    """Start them all at once, then report on each. Returns how many failed."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")       # what a failed test printed can hold any sign
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}  # the tests print lyrics with curly quotes
    missing = [m for m in ("pytest", "xdist", "ruff") if importlib.util.find_spec(m) is None]
    if missing:
        sys.exit(f"Not installed: {', '.join(missing)}. Run: python -m pip install -r requirements-dev.txt")
    began = time.time()
    running = {}
    for name, args in CHECKS.items():
        running[name] = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    failed = 0
    for name, program in running.items():
        said = program.communicate()[0]
        if program.returncode == 0:
            print(f"  passed   {name}")
        else:
            failed += 1
            print(f"  FAILED   {name}\n{said.rstrip()}\n")
    print(f"{'All checks passed' if not failed else f'{failed} failed'}, in {time.time() - began:.0f} seconds.")
    return failed


if __name__ == "__main__":
    sys.exit(main())
