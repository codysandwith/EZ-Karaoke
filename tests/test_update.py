"""Finding a newer release, downloading it, and what may go wrong. GitHub's answer and the packages are made up, and read from files."""
import hashlib
import itertools
import json
import shutil
import sys
import threading
import venv

import package
import pytest
from ez_karaoke import paths, update
from ez_karaoke.work import Stopped
from launching import launcher, start, unpack

ENDS = {"win32": "-windows.zip"}.get(sys.platform, "-mac.tar.gz")
pack = package.as_zip if ENDS.endswith("zip") else package.as_tar_gz


def files(folder): return {f"app/{f.relative_to(folder).as_posix()}": f.read_bytes() for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts}
def snapshot(folder): return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file() and f.name != "log.txt"}


class Site:
    """GitHub, as a folder with files."""
    def __init__(self, folder): self.folder, self.all = folder, []; folder.mkdir(); self.answer = folder / "releases.json"; self.save()
    def save(self): self.answer.write_text(json.dumps(self.all), encoding="utf-8")
    def add(self, version, data=b"x", body="", **more):
        file = self.folder / f"EZ-Karaoke-{version}{ENDS}"; file.write_bytes(data)
        self.all.append({"tag_name": f"v{version}", "draft": False, "prerelease": False, "body": body, "assets": [{"name": "other.txt", "size": 1, "browser_download_url": "", "digest": None}, {"name": file.name, "size": len(data), "browser_download_url": file.as_uri(), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}], **more}); self.save()


@pytest.fixture
def site(tmp_path, monkeypatch):
    s = Site(tmp_path / "site"); monkeypatch.setattr(update, "RELEASES", s.answer.as_uri()); monkeypatch.setattr(update, "PACKAGE", ENDS); monkeypatch.setattr(update, "VERSION", "1.0.0-beta3"); return s


@pytest.fixture
def main(tmp_path, monkeypatch):
    """An installed app, which this now is as far as update.py knows."""
    folder = unpack(tmp_path / "EZ-Karaoke"); monkeypatch.setattr(paths, "MAIN", folder); monkeypatch.setattr(paths, "APP", folder / "app"); return folder


def newer(main, change=None):
    """The package of a new version: the same app, after change(its folder)."""
    copy = main.parent / "new"; shutil.copytree(main / "app", copy); (copy / "VERSION").write_text("1.0.0-beta4\n")
    if change: change(copy)
    return pack({**files(copy), "README.md": b"read me"}, "EZ-Karaoke", 1_700_000_000)


def fetch(stop=None, tell=lambda n: None): update.fetch(update.newest(), tell, stop or threading.Event())


# ---- which release
def test_the_order_of_versions():
    names = ["1.0.0-beta2", "1.0.0-beta10", "1.0.0-rc1", "1.0.0", "1.0.1-beta1", "1.0.1", "1.10.0", "2.0.0"]
    assert all(update.order(a) < update.order(b) for a, b in itertools.pairwise(names)) and update.order("v1.0.0") == update.order("1.0.0") and update.order("unknown") is None


def test_the_newest_with_the_notes_of_all_newer_ones(site):
    for v in ("1.0.0-beta5", "1.0.0-beta3", "1.0.0-beta10", "1.0.0-beta2"): site.add(v, body=f"about {v}")
    new = update.newest(); assert (new.version, new.size, new.notes) == ("1.0.0-beta10", 1, [("1.0.0-beta10", "about 1.0.0-beta10"), ("1.0.0-beta5", "about 1.0.0-beta5")])


@pytest.mark.parametrize("more", [{"draft": True}, {"prerelease": True}, {"assets": []}, {"tag_name": "something"}])
def test_releases_that_do_not_count(site, more):
    site.add("1.0.0-beta4", **more); assert update.newest() is None
    site.add("1.0.0-beta3"); site.add("1.0.0-beta1"); assert update.newest() is None


def test_notes_without_markdown():
    assert update.plain("# New\r\n**Bold** and `code`, see [the page](https://x.y/z).\r\n- one\r\n\r\n**Download**\r\n- Windows: x.zip\r\n") == "New\nBold and code, see the page.\n- one"
    assert update.plain("Download is faster now") == "Download is faster now"


def test_a_copy_for_development_does_not_look(monkeypatch):
    monkeypatch.setattr(update, "newest", lambda: pytest.fail("it asked")); assert paths.MAIN == paths.APP and not update.possible() and update.Check().found is None


def test_looking_happens_in_the_background(site, main, monkeypatch):
    """Without internet it only goes in the log."""
    written = []; monkeypatch.setattr(update.log, "write", written.append); go = threading.Event(); real = update.newest
    monkeypatch.setattr(update, "newest", lambda: go.wait(20) and real()); site.add("1.0.0-beta4"); check = update.Check(); assert check.found is None
    go.set(); [t.join() for t in threading.enumerate() if t.name == "update"]; assert check.found.version == "1.0.0-beta4" and not written
    site.answer.unlink(); check = update.Check(); [t.join() for t in threading.enumerate() if t.name == "update"]; assert check.found is None and len(written) == 1 and "could not look for an update" in written[0]


# ---- the download
def test_it_ends_up_next_to_the_app(site, main):
    before = snapshot(main); (main / "app-update").mkdir(); (main / "app-update" / "old").write_text("of an earlier try"); data = newer(main); site.add("1.0.0-beta4", data); told = []
    fetch(tell=told.append); after = snapshot(main)
    assert told[-1] == len(data) and {k: v for k, v in after.items() if not k.startswith("app-update/")} == before
    assert {k.removeprefix("app-update/"): v for k, v in after.items() if k.startswith("app-update/")} == snapshot(main.parent / "new")


def broken(new): (new / "ez_karaoke" / "app.py").write_text("raise RuntimeError('it is broken')")
def broken_setup(new): (new / "requirements.txt").write_text("other==1"); (new / "ez_karaoke" / "setup.py").write_text("raise RuntimeError('it is broken')")
def other_python(new): (new / "ez_karaoke" / "python.txt").write_text("3.98 3.99")


@pytest.mark.parametrize(("change", "says"), [(broken, "it is broken"), (broken_setup, "it is broken"), (other_python, "Install Python 3.98 to 3.99")])
def test_one_that_cannot_start_is_not_taken(site, main, change, says):
    before = snapshot(main); site.add("1.0.0-beta4", newer(main, change))
    with pytest.raises(Stopped, match="cannot start on this computer") as e: fetch()
    assert says in str(e.value) and snapshot(main) == before


def test_with_other_packages_only_its_setup_has_to_start(site, main):
    """They are installed after the swap, so the rest can't be tried yet."""
    def change(new): (new / "requirements.txt").write_text("other==1"); broken(new)
    site.add("1.0.0-beta4", newer(main, change)); fetch(); assert (main / "app-update" / "VERSION").exists()


@pytest.mark.parametrize("trouble", ["damaged", "cut off", "gone", "stopped", "stopped at the end", "not a package"])
def test_a_download_that_fails_changes_nothing(site, main, trouble):
    before = snapshot(main); data = b"no package" if trouble == "not a package" else newer(main); site.add("1.0.0-beta4", data); new = update.newest(); file = site.folder / f"EZ-Karaoke-1.0.0-beta4{ENDS}"; stop = threading.Event()
    if trouble == "damaged": file.write_bytes(data[:500] + b"?" + data[501:])
    if trouble == "cut off": file.write_bytes(data[:-1000])
    if trouble == "gone": file.unlink()
    if trouble == "stopped": stop.set()
    tell = (lambda n: n == len(data) and stop.set()) if trouble == "stopped at the end" else lambda n: None
    with pytest.raises(KeyboardInterrupt if trouble.startswith("stopped") else Stopped): update.fetch(new, tell, stop)
    assert snapshot(main) == before and sorted(f.name for f in main.iterdir()) == sorted(["app", launcher(main)[-1].name])


def test_files_outside_the_app_folder_are_not_unpacked(tmp_path):
    (tmp_path / "p").write_bytes(pack({"app/a.txt": b"a", "app/../../b.txt": b"b", "c.txt": b"c", "app/d/e.txt": b"e"}, "EZ-Karaoke", 1_700_000_000))
    update.unpack(tmp_path / "p", tmp_path / "x" / "new"); assert sorted(f.relative_to(tmp_path).as_posix() for f in tmp_path.rglob("*") if f.is_file()) == ["p", "x/new/a.txt", "x/new/d/e.txt"]


def test_what_a_cut_off_download_left_is_cleared_at_the_next_start(main):
    (main / "app-download-abc").mkdir(); (main / "app-download-abc" / "package").write_bytes(b"x"); paths.started(); assert not (main / "app-download-abc").exists() and (main / "app").exists()


# ---- all of it
UPDATES = """import os, sys, threading
from ez_karaoke import paths, update
paths.started(); print("ran", paths.VERSION, flush=True)
update.RELEASES, update.PACKAGE = os.environ["SITE"], os.environ["ENDS"]
new = update.newest()
if new: update.fetch(new, lambda n: None, threading.Event()); sys.exit(update.SWAP)
"""


def test_a_real_update(site, main, monkeypatch):
    """The real launcher starts the old version. That finds the new one, downloads it, and ends. The launcher swaps them and starts the new one, which finds nothing newer. Only the screens are left out."""
    home = main.parent / "home"; venv.create(home / "EZ Karaoke" / ".venv", with_pip=False)
    (main / "app" / "VERSION").write_text("1.0.0-beta3\n"); (main / "app" / "ez_karaoke" / "__main__.py").write_text(UPDATES); real = (main / "app" / "ez_karaoke" / "setup.py").read_text(encoding="utf-8"); assert "def check_python" in real
    (main / "app" / "ez_karaoke" / "setup.py").write_text("def check_python(): pass\n"); (main / "app" / "ez_karaoke" / "app.py").write_text("")          # nothing else is installed there
    site.add("1.0.0-beta4", newer(main)); monkeypatch.setenv("SITE", site.answer.as_uri()); monkeypatch.setenv("ENDS", ENDS)
    done = start(launcher(main), main, home); assert [l for l in done.stdout.splitlines() if l.startswith("ran")] == ["ran 1.0.0-beta3", "ran 1.0.0-beta4"] and done.returncode == 0, done.stdout
    assert sorted(f.name for f in main.iterdir() if f.is_dir()) == ["app"] and (main / "app" / "VERSION").read_text().strip() == "1.0.0-beta4"


def test_the_launchers_know_the_exit_code():
    assert f"const int Update = {update.SWAP};" in (package.ROOT / "launcher/EZ-Karaoke.cs").read_text(encoding="utf-8") and f'"$ended" = {update.SWAP}' in (package.ROOT / "EZ-Karaoke.command").read_text(encoding="utf-8")
