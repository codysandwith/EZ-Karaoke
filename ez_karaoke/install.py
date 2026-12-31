"""Installs what EZ Karaoke needs on Windows: ffmpeg, Ultimate Vocal Remover 6 (UVR) and two vocal models. setup.py asks first. Uses nothing but Python itself.

ffmpeg comes from winget, Windows' own installer. UVR is on winget too, but only in one version, and there are four: one for each kind of graphics card.
So that one comes from UVR's own page on GitHub, and the models come from the pages of their makers. Nothing that is there already is touched."""
import hashlib, http.client, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import programs
from .paths import AGENT, ROOT

RELEASES = "https://api.github.com/repos/Anjok07/ultimatevocalremovergui/releases?per_page=30"
DOWNLOADS = ROOT / "downloads"      # what is being downloaded. A download that was stopped goes on from here
WINGET = ("--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity")
TRIES = 5                           # how often a download that breaks off goes on by itself


class Failed(Exception):
    """Something could not be installed. The message says why."""


@dataclass
class File:
    """Something to download. size: in bytes. sha256: what it has to add up to."""
    name: str
    url: str
    size: int
    sha256: str


@dataclass
class Part:
    """Something to install. size: of the download, in bytes. note: what to say about it. act: installs it, or raises Failed."""
    name: str
    size: int
    note: str
    act: object


@dataclass
class Model(File):
    """A vocal model. title: what people call it."""
    title: str
    note: str


# As UVR's own list of models has them. The names are those of the standard App Settings.
MODELS = (
    Model("becruily_deux.ckpt", "https://huggingface.co/becruily/mel-band-roformer-deux/resolve/main/becruily_deux.ckpt", 435006815, "10255c02295bf3e3865d4ee50ff752d7b19b124ed5fd93b147babc4333eda3aa",
          "Mel-Band Roformer Deux", "vocal model by becruily, license CC BY-NC 4.0: not for commercial use"),
    Model("karaoke_bs_roformer_anvuew.ckpt", "https://huggingface.co/anvuew/karaoke_bs_roformer/resolve/main/karaoke_bs_roformer_anvuew.ckpt", 204486925, "206d04757cb5f75ca3b55f8a0a48f5c26aa2351d4ff3c7adbfc9affa30ea3ae4",
          "BS-Roformer Karaoke", "vocal model by anvuew that keeps the backing vocals, license GPL-3.0"),
)


def big(size):
    """A size to read, such as 415 MB or 1.7 GB."""
    return f"{size / 2 ** 30:.1f} GB" if size >= 2 ** 30 else f"{size / 2 ** 20:.0f} MB"


# ------------------------------------------------------------ what to install

def cards():
    """The names of the graphics cards that are in this computer now."""
    try: r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired): return []
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def version_for(names, build):
    """(how UVR calls the version for these graphics cards, the card it is for). As the table on UVR's page has it. build: of Windows, because the one for older cards needs 19041."""
    for kind, card in (("_RTX50", r"RTX 50\d\d"), ("", r"NVIDIA"), ("_AMD", r"Radeon.* RX [79]\d{3}"), ("_DirectML", r"Radeon.* RX ([56]\d{3}|[45]\d\d)\b|Intel.* Arc\b")):
        if (found := next((n for n in names if re.search(card, n)), None)) and (kind != "_DirectML" or build >= 19041): return kind, found
    return "", ""


def uvr_files(kind):
    """The installer of the newest UVR 6 for this kind of card, and what belongs to it. The installer comes first."""
    try:
        with urllib.request.urlopen(urllib.request.Request(RELEASES, headers={"User-Agent": AGENT, "Accept": "application/vnd.github+json"}), timeout=15) as r: found = json.load(r)
    except (OSError, ValueError, http.client.HTTPException) as e: raise Failed(f"github.com cannot be reached: {e}")
    number = lambda r: tuple(map(int, re.findall(r"\d+", r["tag_name"])))
    for r in sorted((r for r in found if re.fullmatch(r"v6(\.\d+)+", r["tag_name"]) and not r["draft"] and not r["prerelease"]), key=number, reverse=True):
        files = [File(a["name"], a["browser_download_url"], a["size"], a["digest"].removeprefix("sha256:")) for a in r["assets"] if a.get("digest") and re.fullmatch(rf"UVR_v[\d.]+{kind}_setup(\.exe|-\d+\.bin)", a["name"])]
        if any(f.name.endswith(".exe") for f in files): return sorted(files, key=lambda f: not f.name.endswith(".exe"))
    raise Failed("There is no installer for this computer on UVR's page.")


def models_folder():
    """Where UVR has its models of this kind, or None without UVR."""
    uvr = shutil.which("UVR_CLI"); return Path(uvr).parent / "models" / "MDX_Net_Models" if uvr else None


def parts(ffmpeg, uvr, models):
    """What to install, in this order. Each of the three: is it wanted? A model that UVR has already isn't. Raises Failed if UVR's page can't be reached."""
    out = []
    if ffmpeg: out.append(Part("ffmpeg", 264268459, "makes the video and audio files", install_ffmpeg))
    if uvr:
        kind, card = version_for(cards(), sys.getwindowsversion().build); files = uvr_files(kind)
        out.append(Part("Ultimate Vocal Remover 6", sum(f.size for f in files), f"splits the vocals from the music. The version for your {card}" if card else "splits the vocals from the music", lambda: install_uvr(files)))
    there = models_folder()
    if models: out += [Part(m.title, m.size, m.note, lambda m=m: install_model(m)) for m in MODELS if not (there and (there / m.name).exists())]
    return out


# ---------------------------------------------------------------- installing

def install_ffmpeg():
    """With winget, which shows its own progress."""
    winget("Gyan.FFmpeg")
    if not shutil.which("ffmpeg"): raise Failed("winget could not install it.")


def winget(name):
    """Install this with winget. Whether that worked has to be looked at afterwards: it also gives an error for what is there already."""
    try: subprocess.run(["winget", "install", "--id", name, *WINGET], check=False)
    except OSError: raise Failed("winget is not on this computer. It comes with App Installer, in the Microsoft Store.")
    programs.fix_path()


def install_uvr(files):
    """Download UVR's installer and run it. It only shows its progress and asks nothing, and puts UVR on the PATH, which is off unless it is asked for."""
    room(sum(f.size for f in files) * 4)
    there = [download(f) for f in files]
    print("   Installing. This can take a few minutes.", flush=True)
    code = subprocess.run([str(there[0]), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/MERGETASKS=addtopath"], check=False).returncode
    programs.fix_path()
    if code or not shutil.which("UVR_CLI"): raise Failed(f"Its installer stopped with code {code}. You can run it yourself: {there[0]}\nOn its Additional Tasks page, tick \"Add UVR to the command line (PATH)\".")
    clear(there)


def install_model(model):
    """Download a model into UVR's folder."""
    folder = models_folder()
    if not folder: raise Failed("It goes into the folder of Ultimate Vocal Remover, which is not there yet.")
    room(model.size); file = download(model); folder.mkdir(parents=True, exist_ok=True)
    part = folder / (model.name + ".part"); shutil.move(file, part); os.replace(part, folder / model.name); clear([])


def room(size):
    """Is there this much room for it?"""
    DOWNLOADS.mkdir(parents=True, exist_ok=True); free = shutil.disk_usage(DOWNLOADS).free
    if free < size: raise Failed(f"It needs {big(size)} of free space on {DOWNLOADS.anchor}, and there is {big(free)}.")


def clear(files):
    """Delete these downloads, and their folder if that leaves it empty."""
    for f in files: f.unlink(missing_ok=True)
    try: DOWNLOADS.rmdir()
    except OSError: pass                                # something else is still in it


def download(file):
    """Download this, and show how far it is. Goes on where an earlier try stopped, and by itself when it breaks off. Returns where it is."""
    done = DOWNLOADS / file.name; part = DOWNLOADS / (file.name + ".part"); DOWNLOADS.mkdir(parents=True, exist_ok=True)
    if not done.exists():
        for left in range(TRIES, -1, -1):
            try: more(file, part); break
            except (OSError, http.client.HTTPException) as e:
                if not left: print(); raise Failed(f"The download broke off: {e}\nStart again to go on where it stopped.")
                time.sleep(2)
        os.replace(part, done)
    with open(done, "rb") as f:
        sums = hashlib.sha256()
        while piece := f.read(1 << 20): sums.update(piece)
    if sums.hexdigest() != file.sha256: done.unlink(); raise Failed("The download was damaged on the way. Start again to download it once more.")
    return done


def more(file, part):
    """Download what is not there yet of this file."""
    got = part.stat().st_size if part.exists() else 0; shown = 0
    if got > file.size: part.unlink(); got = 0
    if got == file.size: return
    ask = urllib.request.Request(file.url, headers={"User-Agent": AGENT, **({"Range": f"bytes={got}-"} if got else {})})
    with urllib.request.urlopen(ask, timeout=30) as r:
        if got and r.status != 206: got = 0             # this website starts from the beginning
        with open(part, "ab" if got else "wb") as f:
            while piece := r.read(1 << 18):
                f.write(piece); got += len(piece)
                if time.monotonic() - shown > .2 or got == file.size: shown = time.monotonic(); print(f"\r   {file.name}   {100 * got // file.size:3}%   {big(got)} of {big(file.size)}   ", end="", flush=True)
    if got != file.size: raise OSError("not all of it came")
    print(flush=True)
