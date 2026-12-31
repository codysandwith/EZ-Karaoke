"""Updating the app from inside the app. It asks GitHub for the releases, and sends nothing about whoever uses it or their songs.

The new version is put next to the app folder, as app-update. Then the app ends with exit code 77, and the launcher swaps the two folders: see launcher/EZ-Karaoke.cs."""
import hashlib, http.client, json, re, shutil, subprocess, sys, tarfile, tempfile, threading, time, urllib.request, zipfile
from dataclasses import dataclass
from pathlib import Path

from . import log, paths
from .paths import AGENT, VERSION
from .work import ENV, Stopped

RELEASES = "https://api.github.com/repos/codysandwith/EZ-Karaoke/releases?per_page=100"
PACKAGE = {"win32": "-windows.zip", "darwin": "-mac.tar.gz"}.get(sys.platform)          # how the name of the file for this system ends. There is none for Linux
SWAP = 77                       # the exit code that asks the launcher to swap the folders and start again
INSIDE = "EZ-Karaoke/app/"      # where the app is in a package


@dataclass
class Release:
    """The newest version. size: of the download, in bytes. sha256: what the download has to add up to. notes: (version, its release notes) of every version newer than this one, the newest first."""
    version: str
    url: str
    size: int
    sha256: str
    notes: list


def order(version):
    """For putting versions in order: 1.0.0-beta2 is older than 1.0.0-beta10, and both are older than 1.0.0. None if it isn't a version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-([a-z]+)\.?(\d+))?", version)
    return m and (*map(int, m.group(1, 2, 3)), m[4] is None, m[4] or "", int(m[5] or 0))


def possible():
    """Can this app update itself? Not a copy for development, which has no app folder, nor one that pip installed."""
    return bool(paths.MAIN != paths.APP and PACKAGE and order(VERSION))


def newest():
    """The newest release for this system that is newer than this app, or None."""
    with urllib.request.urlopen(urllib.request.Request(RELEASES, headers={"User-Agent": AGENT, "Accept": "application/vnd.github+json"}), timeout=15) as r: found = json.load(r)
    newer = sorted(((v, r) for r in found if (v := order(r["tag_name"])) and v > order(VERSION) and not r["draft"] and not r["prerelease"]), key=lambda x: x[0], reverse=True)
    name = lambda r: r["tag_name"].removeprefix("v")
    for i, (_, r) in enumerate(newer):
        for a in r["assets"]:
            if a["name"].endswith(PACKAGE) and (a.get("digest") or "").startswith("sha256:"):
                return Release(name(r), a["browser_download_url"], a["size"], a["digest"].removeprefix("sha256:"), [(name(x), plain(x["body"] or "")) for _, x in newer[i:]])


class Check:
    """Asks for the newest release in the background, so that starting never waits for it. found: the Release, once there is an answer and it's newer. Without internet nothing happens."""
    def __init__(self):
        self.found = None
        if possible(): threading.Thread(target=self.look, name="update", daemon=True).start()

    def look(self):
        """Runs in a thread of its own."""
        try: self.found = newest()
        except Exception as e: log.write(f"could not look for an update: {e}")


def plain(notes):
    """Release notes without the Markdown signs. What comes after Download is left out: which file to get, and how to check it, is for who does it by hand."""
    notes = re.split(r"(?mi)^[#* ]*Download[* ]*$", notes.replace("\r\n", "\n"))[0]
    notes = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", notes)      # a link: only its text
    return re.sub(r"(?m)^#+ +|\*\*|`", "", notes).strip()


def fetch(release, tell, stop):
    """Download this release and put it next to the app folder, as app-update. tell(bytes so far) is called as it goes. stop: an Event that ends it early.
    It only gets that name when it is complete and could be loaded. Until then nothing has changed."""
    try: temp = Path(tempfile.mkdtemp(prefix="app-download-", dir=paths.MAIN))
    except OSError as e: raise Stopped(f"The update cannot be saved in the app's folder: {e}")
    try:
        file, new, sums = temp / "package", temp / "app", hashlib.sha256(); got = 0
        with urllib.request.urlopen(urllib.request.Request(release.url, headers={"User-Agent": AGENT}), timeout=30) as r, open(file, "wb") as f:
            while piece := r.read(1 << 16):
                if stop.is_set(): raise KeyboardInterrupt
                f.write(piece); sums.update(piece); got += len(piece); tell(got)
        if sums.hexdigest() != release.sha256: raise Stopped("The download was damaged on the way. Nothing was changed. Try again.")
        unpack(file, new)
        if trouble := cannot_start(new): raise Stopped(f"Version {release.version} cannot start on this computer, so nothing was changed.\n{trouble}")
        if stop.is_set(): raise KeyboardInterrupt
        put(new, paths.MAIN / "app-update")
    except (OSError, http.client.HTTPException, zipfile.BadZipFile, tarfile.TarError) as e: raise Stopped(f"The update cannot be downloaded: {e}\nNothing was changed.")
    finally: shutil.rmtree(temp, ignore_errors=True)


def unpack(file, new):
    """The app folder from a package, as this folder."""
    def save(name, read):
        """One file of the package, if it's in the app folder. read() gives what is in it."""
        to = (new / name.removeprefix(INSIDE)).resolve()
        if not name.startswith(INSIDE) or not to.is_relative_to(new.resolve()): return
        to.parent.mkdir(parents=True, exist_ok=True); to.write_bytes(read())
    if zipfile.is_zipfile(file):
        with zipfile.ZipFile(file) as z:
            for i in z.infolist(): i.is_dir() or save(i.filename, lambda i=i: z.read(i))
    else:
        with tarfile.open(file) as t:
            for m in t: m.isfile() and save(m.name, lambda m=m: t.extractfile(m).read())


def cannot_start(new):
    """Why the app in this folder can't start, or "" if it can. If it needs other Python packages than this version, only its setup is tried: that installs them, after the swap."""
    try:
        same = (new / "requirements.txt").read_bytes() == (paths.APP / "requirements.txt").read_bytes()
        code = f"import sys; from ez_karaoke import setup{', app' * same}; sys.exit(setup.check_python())"
        r = subprocess.run([sys.executable, "-B", "-c", code], cwd=new, env={**ENV, "PYTHONPATH": str(new)}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as e: return str(e)
    if r.returncode: log.write(f"the update cannot start:\n{r.stderr}")
    return (r.stderr.strip().splitlines() or ["It gave no reason."])[-1] if r.returncode else ""


def put(new, to):
    """Give the folder its name, in the place of an update that is still there. A virus scanner can hold on to new files for a moment, so it keeps trying for some seconds."""
    for left in range(20, -1, -1):
        try:
            if to.exists(): shutil.rmtree(to)
            new.rename(to); return
        except OSError:
            if not left: raise
            time.sleep(.25)
