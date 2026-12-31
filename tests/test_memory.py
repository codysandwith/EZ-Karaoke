"""How much memory a program of the app takes. Loading numpy once reserved 760 MB on a computer with 28 processor cores."""
import os
import subprocess
import sys

import pytest
from ez_karaoke import OURS, THREADS, app, drawtime, memory, work

MOST = 150          # MB. It is about 22
SAY = """
import ctypes, ctypes.wintypes as w, ez_karaoke.{name}
class Counters(ctypes.Structure): _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [(f"n{{i}}", ctypes.c_size_t) for i in range(8)] + [("reserved", ctypes.c_size_t)]
c = Counters(); c.cb = ctypes.sizeof(c); own = ctypes.windll.kernel32.GetCurrentProcess; own.restype = w.HANDLE
ask = ctypes.windll.psapi.GetProcessMemoryInfo; ask.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
assert ask(own(), ctypes.byref(c), c.cb); print(c.reserved // 2 ** 20)
"""


@pytest.mark.skipif(os.name != "nt", reason="asks Windows")
@pytest.mark.parametrize("name", ["app", "editor", "drawtime"])
def test_a_program_of_the_app_stays_small(name):
    env = {k: v for k, v in work.ENV.items() if k != THREADS}         # as for a user, who has not set it
    took = int(subprocess.run([sys.executable, "-c", SAY.format(name=name)], env=env, capture_output=True, text=True, check=True).stdout)
    assert took < MOST, f"{took} MB"


def test_other_programs_keep_their_threads():
    assert os.environ[THREADS] and (not OURS or THREADS not in work.ENV)


GREEDY = """
import subprocess, sys
from ez_karaoke import memory
assert memory.limit(300 * 2 ** 20)
take = "x = bytearray({} * 2 ** 20); print('got it')"
said = lambda mb: subprocess.run([sys.executable, "-c", take.format(mb)], capture_output=True, text=True)
print(said(50).stdout.strip(), said(400).stderr.strip().splitlines()[-1])
try: bytearray(400 * 2 ** 20)
except MemoryError: print("stopped")
print(memory.peak(memory.limit(200 * 2 ** 20)) < 300 * 2 ** 20)
"""


@pytest.mark.skipif(os.name != "nt", reason="only Windows can limit it")
def test_the_app_and_what_it_starts_cannot_take_more():
    done = subprocess.run([sys.executable, "-c", GREEDY], env=work.ENV, capture_output=True, text=True, check=False)
    assert done.stdout.split("\n")[:3] == ["got it MemoryError", "stopped", "True"], done.stdout + done.stderr


@pytest.mark.skipif(os.name != "nt", reason="only Windows can limit it")
def test_the_limit_is_half_of_the_memory():
    assert memory.half() >= memory.LEAST * memory.GB


def test_it_says_so_when_it_was_the_memory():
    assert ("GB of memory that EZ Karaoke may use" if os.name == "nt" else "than the computer had left") in app.went_wrong(MemoryError()) and app.went_wrong(ValueError("no")) == "Something went wrong: ValueError: no"


def test_the_app_starts_with_the_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(app.log, "LOG", tmp_path / "log.txt")
    asked = []; monkeypatch.setattr(memory, "limit", lambda: asked.append("limit") or 1); monkeypatch.setattr(app, "main", lambda: asked.append("main"))
    assert app.start() == 0 and asked == ["limit", "main"]


def test_the_drawing_program_can_be_stopped_at_any_moment():
    """It had not read everything yet: closing what it reads from fails then."""
    def fails(): raise OSError(22, "Invalid argument")
    done = []; helper = drawtime.Helper()
    helper.program = type("P", (), {"kill": lambda s: done.append("kill"), "wait": lambda s: done.append("wait"), "stdin": type("F", (), {"close": staticmethod(fails)})})()
    helper.close(); assert done == ["kill", "wait"] and helper.program is None
