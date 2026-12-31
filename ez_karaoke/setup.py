"""Is everything the app needs here? Installs the Python packages if they are missing, and says what else to do.

Started by the launcher in the main folder, before the app. Uses nothing but Python itself.
Exit code 0: ready.
"""
import ctypes.util, datetime, os, platform, random, re, shutil, subprocess, sys

from . import install as get
from .paths import APP, HERE, PYTHON, SETTINGS, SETTINGS_SCHEMA, STANDARD, VENV, VERSION

READY = VENV / "ready.txt"                              # what was installed, once that worked
NEEDS = APP / "requirements.txt"
LOW, HIGH = (HERE / "python.txt").read_text(encoding="ascii").split()      # the Python versions the app runs on, such as 3.10 and 3.14. The launchers read them there too
SYSTEM = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
NEWER = f"Error, version {VERSION} cannot be run - the app has already been upgraded to a newer version"
PATH_HELP = "Then close this window and start again, so it notices."


def said(*cmd):
    """What a program prints, or "" if it doesn't work."""
    try:
        r = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60, check=False)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def check_python():
    """Is this a Python the app runs on, and not on a Mac with an Intel processor? Returns what to do about it, or None if it's fine."""
    if not int(LOW.split(".")[1]) <= sys.version_info[1] <= int(HIGH.split(".")[1]):
        return f"Install Python {LOW} to {HIGH}. Newer ones have not been tried yet: on https://www.python.org/downloads/ pick {HIGH}."
    if SYSTEM == "mac" and platform.machine() == "x86_64":
        return "PyTorch, which times the words, no longer supports Macs with an Intel processor."


def check_ffmpeg():
    """Are ffmpeg and ffprobe on the PATH, and can this ffmpeg draw lyrics and make MP4 and MP3 files?
    Returns what to do about it, or None if it's fine."""
    how = {"windows": "Install it with: winget install Gyan.FFmpeg", "mac": "Install it with: brew install ffmpeg-full, and do what it says about the PATH",
           "linux": "Install it with your package manager, such as: sudo apt install ffmpeg"}[SYSTEM]
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return f"ffmpeg and ffprobe are not on the PATH. {how}\n{PATH_HELP}"
    if not any(l.split()[1:2] == ["ass"] for l in said("ffmpeg", "-hide_banner", "-filters").splitlines()):
        return f"This ffmpeg cannot draw lyrics (it was made without libass). {how}"
    there = {l.split()[1] for l in said("ffmpeg", "-hide_banner", "-encoders").splitlines() if len(l.split()) > 1}
    if not {"libx264", "libmp3lame"} <= there:
        return f"This ffmpeg cannot make MP4 and MP3 files (it was made without libx264 or libmp3lame). {how}\nIf there is more than one on this computer, the one that comes first on the PATH is used."


def check_uvr():
    """Is Ultimate Vocal Remover's UVR_CLI on the PATH? Returns what to do about it, or None if it's fine."""
    if not shutil.which("UVR_CLI"):
        return f"UVR_CLI is not on the PATH. Install Ultimate Vocal Remover 6, and add its folder to the PATH.\n{PATH_HELP}"


def check_sound():
    """Is PortAudio there, which playing sound needs? Only looked for on Linux. Returns what to do about it, or None if it's fine."""
    if SYSTEM == "linux" and not ctypes.util.find_library("portaudio"):
        return "Install PortAudio with your package manager, such as: sudo apt install libportaudio2"


def check_settings():
    """Is there an App Settings file, or the standard one to make it from? Returns what to do about it, or None if it's fine."""
    if not SETTINGS.exists() and not STANDARD.exists():
        return f"{STANDARD} is missing. It comes with EZ Karaoke, so download it again."


def upgraded():
    """Has a newer version of the app upgraded the App Settings already? Then this one must not touch them, nor the Python packages, which they share.
    Only the number is read: nothing that reads YAML is there yet."""
    found = SETTINGS.exists() and re.search(r"(?m)^schema_version:[ \t]*(\d+)", SETTINGS.read_text(encoding="utf-8-sig"))
    return bool(found) and int(found[1]) > SETTINGS_SCHEMA


def make_settings():
    """The first time, or after they were deleted: start with the standard settings."""
    if SETTINGS.exists(): return
    text = STANDARD.read_text(encoding="utf-8-sig").split("\n", 1)[1]
    replace_settings("# Your App Settings. Change them in the app, or here while it's closed. <here> is the folder this file is in.\n" + text)


def replace_settings(text):
    """Write the App Settings file in one go: to a file next to it, which then takes its place, so it is never left half written."""
    SETTINGS.parent.mkdir(parents=True, exist_ok=True); temp = SETTINGS.with_name(SETTINGS.name + ".new"); temp.write_text(text, encoding="utf-8"); os.replace(temp, SETTINGS)


def set_disc_id():
    """Without a Default DiscID in the App Settings, make one up, such as EZK482913-1224: a random number, and today's month and day."""
    text = SETTINGS.read_text(encoding="utf-8-sig"); new = f"default_disc_id: EZK{random.randint(0, 999999):06}-{datetime.date.today():%m%d}"
    if not re.search(r"(?m)^default_disc_id:", text): text = text.rstrip("\n") + f"\n{new}\n"
    elif re.search(empty := r"(?m)^default_disc_id:[ \t]*(''|\"\"|null|~)?[ \t]*$", text): text = re.sub(empty, new, text, count=1)
    else: return
    replace_settings(text)


CHECKS = [("Python", check_python), ("ffmpeg", check_ffmpeg), ("Ultimate Vocal Remover 6", check_uvr), ("Sound", check_sound), ("Settings", check_settings)]


def torch_from():
    """Where to get PyTorch: the version for the graphics card, if there is one that can be used."""
    if SYSTEM == "mac":
        return []
    card = said("nvidia-smi", "--query-gpu=name", "--format=csv,noheader")
    kind = "cpu" if not card else "cu128" if "RTX 50" in card else "cu126"
    return ["--extra-index-url", f"https://download.pytorch.org/whl/{kind}"], kind


def offer(missing):
    """On Windows: install what is missing, after asking once for all of it. missing: the names of the checks that found something. The vocal models are offered the first time,
    and along with Ultimate Vocal Remover. They are never needed to start: whoever has other ones, or deleted these, isn't asked about them again.
    Returns True when it all worked, False when something didn't, and None if there was nothing to install or the answer was no."""
    first = not SETTINGS.exists(); packages = not READY.exists()
    if SYSTEM != "windows" or not sys.stdin.isatty() or not (missing or first): return None
    if any(name not in ("ffmpeg", "Ultimate Vocal Remover 6") for name in missing): return None
    try: parts = get.parts("ffmpeg" in missing, "Ultimate Vocal Remover 6" in missing, first or "Ultimate Vocal Remover 6" in missing)
    except get.Failed as e: print(f"\n{e}"); return None
    if not parts: return None
    print("\nEZ Karaoke can install these for you:\n")
    for p in parts: print(f"   {p.name:26}{get.big(p.size):>8}   {p.note}")
    if packages: print(f"   {'Python packages':26}{torch_size():>8}   everything else EZ Karaoke is made of")
    print("\nIt asks nothing more after this, so you can leave it running. If it stops halfway, start EZ Karaoke again to go on.")
    if input("Press Enter to install them, or type N to do it yourself: ").strip().lower().startswith("n"): return None
    for i, p in enumerate(parts, 1):
        print(f"\n{p.name} ({i} of {len(parts)})")
        try: p.act()
        except get.Failed as e: print(f"\nThat didn't work. {e}"); return False
    return True


def torch_size():
    """About how big the download of the Python packages is."""
    return "3 GB" if said("nvidia-smi", "--query-gpu=name", "--format=csv,noheader") else "200 MB"


def install(ask=True):
    """The Python packages, in a folder of their own. ask: ask first. Returns whether it worked."""
    print(f"\nThe Python packages still have to be installed, in a folder of their own: {VENV}")
    print("Only new ones are downloaded." if READY.exists() else "It's a big download, up to 3 GB with an NVIDIA graphics card, and only needed once.")
    if ask and sys.stdin.isatty() and input("Press Enter to install them, or type N to stop: ").strip().lower().startswith("n"):
        return False
    wanted = NEEDS.read_text(encoding="utf-8")
    index, kind = torch_from() or ([], "")
    lines = [l + f"+{kind}" if kind and l.startswith("torch") else l for l in wanted.split()]
    run = lambda *cmd: subprocess.run([str(c) for c in cmd], cwd=APP, check=False).returncode == 0
    # three steps, each only if the one before worked: a folder with a working pip (made if need be), the install, and a test import
    if not ((said(PYTHON, "-m", "pip", "--version") or run(sys.executable, "-m", "venv", "--clear", VENV)) and run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir", *index, *lines)
            and run(PYTHON, "-c", "import ez_karaoke, numpy, PIL, yaml, sounddevice, soundfile, torch, torchaudio")):
        print("\nThat didn't work. What went wrong is above. Starting again tries it again.")
        return False
    READY.write_text(wanted, encoding="utf-8")
    return True


def main(packages=True):
    """Stop if a newer version of the app has been used: then nothing is changed. Run every check, and install the Python packages if they are missing or the list of them has changed.
    packages: off when the app was installed with pip, which has done that part.
    The checks are only shown when there is something to do. Then make the App Settings and a Default DiscID if there are none.
    On Windows it offers to install what is missing. Returns the exit code: 0 ready, 1 not."""
    if upgraded(): print(NEWER); return 1
    ready = not packages or READY.exists() and READY.read_text(encoding="utf-8") == NEEDS.read_text(encoding="utf-8") and bool(said(PYTHON, "--version"))
    problems = [(name, check()) for name, check in CHECKS]; missing = [name for name, p in problems if p]
    if missing or not ready:
        print("Checking what EZ Karaoke needs:\n")
        for name, p in problems: print(f"   {'missing' if p else 'ok     '}   {name}")
    did = offer(missing) if packages else None
    if did is False: return 1
    if did: problems = [(name, check()) for name, check in CHECKS]
    if any(p for _, p in problems):
        for name, p in problems:
            if p: print(f"\n{name}: {p}")
        print("\nFix what's missing, then start again.")
        return 1
    if not (ready or install(ask=not did)): return 1
    make_settings(); set_disc_id()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
