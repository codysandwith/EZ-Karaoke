"""Running other programs, and small things that several parts need."""
import json, os, re, subprocess, sys, threading, time
from contextlib import contextmanager
from pathlib import Path

from . import OURS, THREADS, log, paths

ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(paths.APP)}
if OURS: ENV.pop(THREADS, None)         # not for other programs, such as Ultimate Vocal Remover. The parts of the app set it for themselves


class Stopped(Exception):
    """Something cannot go on. The message is for the user."""


def env():
    """ENV, and where the speech model is now: the Data Directory can change while the app runs."""
    return {**ENV, "TORCH_HOME": str(paths.MODELS)}


@contextmanager
def clock(text):
    """Show how long something has been running, for work that cannot say how far along it is."""
    began, over = time.monotonic(), threading.Event()
    def spent(): s = int(time.monotonic() - began); return f"{s // 60}:{s % 60:02}"
    def tick():
        """Runs in a thread of its own: writes the time spent over the same line once a second, until the work is over."""
        while True:
            print(f"\r   {text}  {spent()} ", end="", flush=True)
            if over.wait(1): return
    hand = threading.Thread(target=tick, daemon=True); hand.start(); end = ""
    try: yield; end = f"\r   {text}  done in {spent()}"
    finally: over.set(); hand.join(); print(end, flush=True)


def part(name):
    """The command that starts a part of the app as a program of its own, such as beats. It needs env(), which run() gives it."""
    return sys.executable, "-m", f"ez_karaoke.{name}"


def run(*cmd, quiet=False, stop=None, **kw):
    """Run a program; Stopped if it fails. What it complains about is shown as usual (unless quiet), and kept for the log. stop: an Event that ends it early."""
    cmd = [str(c) for c in cmd]
    kw["stdin"] = subprocess.DEVNULL                    # ffmpeg would take a stray Q as "stop here"
    try:
        if kw.get("capture_output"):
            r = subprocess.run(cmd, env=env(), check=False, **kw)
            code, said = r.returncode, r.stderr
        else:
            r, heard = subprocess.Popen(cmd, env=env(), stderr=subprocess.PIPE, **kw), []
            def listen():
                """Runs in a thread of its own:
                takes what the program complains about as it comes, shows it unless quiet, and keeps the last 100 pieces for the log."""
                while piece := os.read(r.stderr.fileno(), 4096):
                    heard.append(piece); del heard[:-100]
                    if not quiet: sys.stderr.buffer.write(piece); sys.stderr.flush()
            ear = threading.Thread(target=listen, daemon=True); ear.start()
            try:
                while stop:
                    try: r.wait(.1); break
                    except subprocess.TimeoutExpired:
                        if stop.is_set(): raise KeyboardInterrupt
                code = r.wait()
            except KeyboardInterrupt:
                r.kill(); r.wait()
                raise
            ear.join(5)
            said = b"".join(heard).decode("utf-8", "replace")
    except FileNotFoundError:
        raise Stopped(f"{cmd[0]} is not on the PATH.")
    if code:
        # a part of the app that stops with a sentence says it last, with exit code 1. A crash has a traceback or another code
        what = f"{Path(cmd[0]).name} failed (exit code {code})."
        if cmd[:2] == [sys.executable, "-m"] and code == 1 and (said or "").strip() and "Traceback (most recent call last)" not in said:
            what = said.strip().splitlines()[-1]
        log.write(f"{Path(cmd[0]).name} failed (exit code {code}): {subprocess.list2cmdline(cmd)}\n{said}")
        raise Stopped(f"{what} The details are in {log.LOG}")
    return r


def probe(path):
    """(length in seconds, tags)"""
    r = run("ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "format=duration:format_tags:stream_tags:stream=codec_type", "-of", "json",
            path, capture_output=True, text=True, encoding="utf-8")
    d = json.loads(r.stdout)
    if not d.get("streams") or "duration" not in d["format"]:
        raise Stopped(f"There is no music in {path}")
    tags = {}
    for part in [d["format"], *d["streams"]]:
        for k, v in part.get("tags", {}).items():
            tags.setdefault(k.lower(), v)
    return float(d["format"]["duration"]), tags


def safe(name):
    """A name that works as a file name everywhere."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    # names such as CON and LPT1 belong to devices on Windows, in capitals or not and with any ending: they get a _ in front
    return "_" + name if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name) else name or "_"


def write(path, text):
    """Never leaves a half-written file behind."""
    new = path.with_name(path.name + ".new")
    new.write_text(text, encoding="utf-8")
    for wait in (0, .05, .2, .5):                       # Windows may hold the file for a moment
        time.sleep(wait)
        try:
            return os.replace(new, path)
        except PermissionError:
            pass
    os.replace(new, path)
