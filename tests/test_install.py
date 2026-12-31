"""install.py and programs.py: what is offered, for which graphics card, and downloads that break off. Nothing is really installed: the website is on this computer, and the installers are stand-ins."""
import hashlib
import json
import os
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from ez_karaoke import install, programs, setup

DATA = bytes(range(256)) * 4000


@pytest.fixture
def site(monkeypatch, tmp_path):
    """A website with files. site.breaks: after how many bytes each answer breaks off, one after the other. site.asked: (path, where it started)."""
    class Site: files, breaks, asked, ranges = {}, [], [], True
    class Answer(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_GET(self):
            data = Site.files.get(self.path); a = int((self.headers.get("Range") or "bytes=0-")[6:-1]) if Site.ranges else 0; Site.asked.append((self.path, a))
            if data is None: self.send_error(404); return
            self.send_response(206 if a else 200); self.send_header("Content-Length", str(len(data) - a)); self.end_headers()
            self.wfile.write(data[a:][:Site.breaks.pop(0) if Site.breaks else None])
    server = ThreadingHTTPServer(("127.0.0.1", 0), Answer); threading.Thread(target=server.serve_forever, daemon=True).start()
    Site.url = f"http://127.0.0.1:{server.server_port}"; Site.files, Site.breaks, Site.asked = {}, [], []
    monkeypatch.setattr(install, "DOWNLOADS", tmp_path / "downloads"); monkeypatch.setattr(install.time, "sleep", lambda s: None); monkeypatch.setattr(install, "RELEASES", Site.url + "/releases")
    yield Site
    server.shutdown(); server.server_close()


def file(site, name="big.bin", data=DATA): site.files[f"/{name}"] = data; return install.File(name, f"{site.url}/{name}", len(data), hashlib.sha256(data).hexdigest())


# ---- where the programs are
def test_the_path():
    """What was just installed is added at the end, nothing is in it twice, and UVR goes last, because of its own ffmpeg."""
    uvr = lambda f: "Vocal" in f
    assert programs.folders(["C:\\A", "C:\\Vocal", "C:\\B\\", ""], ["C:\\B", "C:\\New"], uvr) == ["C:\\A", "C:\\B\\", "C:\\New", "C:\\Vocal"]


# ---- which version of UVR
@pytest.mark.parametrize(("cards", "kind"), [
    ([], ""), (["Microsoft Basic Display Adapter"], ""), (["Intel(R) UHD Graphics 630"], ""), (["AMD Radeon(TM) Graphics"], ""),
    (["NVIDIA GeForce GTX 1060 6GB"], ""), (["Intel(R) UHD Graphics", "NVIDIA GeForce RTX 4070 Laptop GPU"], ""), (["NVIDIA GeForce RTX 5080"], "_RTX50"), (["NVIDIA GeForce RTX 2060", "NVIDIA GeForce RTX 5060 Ti"], "_RTX50"),
    (["AMD Radeon(TM) Graphics", "AMD Radeon RX 9070 XT"], "_AMD"), (["AMD Radeon RX 7600"], "_AMD"), (["AMD Radeon RX 6800 XT"], "_DirectML"), (["Radeon RX 580 Series"], "_DirectML"), (["AMD Radeon RX 5700"], "_DirectML"),
    (["Intel(R) Arc(TM) A770 Graphics"], "_DirectML"), (["NVIDIA GeForce RTX 3080", "AMD Radeon RX 7600"], "")])
def test_the_version_for_a_graphics_card(cards, kind):
    got, card = install.version_for(cards, 26100); assert got == kind and (not got or card in cards)
    if kind == "_DirectML": assert install.version_for(cards, 18363) == ("", "")          # an older Windows can't use it


def test_its_files_are_those_of_the_newest_uvr_6(site):
    def release(tag, *names, **more): return {"tag_name": tag, "draft": False, "prerelease": False, "assets": [{"name": n, "browser_download_url": f"{site.url}/{n}", "size": 5, "digest": "sha256:ab"} for n in names], **more}
    all_of = lambda v: [f"UVR_v{v}{k}" for k in ("_setup.exe", "_patch.exe", "_RTX50_setup-1.bin", "_RTX50_setup.exe", "_AMD_setup-1.bin", "_AMD_setup-2.bin", "_AMD_setup.exe", "_DirectML_setup.exe")]
    site.files["/releases"] = json.dumps([release("v7.0.0", *all_of("7.0.0")), release("v6.0.9", *all_of("6.0.9")), release("v6.0.10", *all_of("6.0.10")), release("v6.0.11", *all_of("6.0.11"), prerelease=True), release("v6.1.0", "notes.txt")]).encode()
    names = lambda kind: [f.name.removeprefix("UVR_v6.0.10") for f in install.uvr_files(kind)]
    assert [names(k) for k in ("", "_RTX50", "_AMD", "_DirectML")] == [["_setup.exe"], ["_RTX50_setup.exe", "_RTX50_setup-1.bin"], ["_AMD_setup.exe", "_AMD_setup-1.bin", "_AMD_setup-2.bin"], ["_DirectML_setup.exe"]]
    assert install.uvr_files("")[0] == install.File("UVR_v6.0.10_setup.exe", f"{site.url}/UVR_v6.0.10_setup.exe", 5, "ab")
    site.files.clear()
    with pytest.raises(install.Failed, match="cannot be reached"): install.uvr_files("")


# ---- downloading
def test_a_download(site, capsys):
    f = file(site); got = install.download(f); assert got.read_bytes() == DATA and site.asked == [("/big.bin", 0)] and "100%" in capsys.readouterr().out
    install.download(f); assert len(site.asked) == 1         # it is there already


def test_one_that_breaks_off_goes_on_by_itself(site):
    f = file(site); site.breaks = [300_000, 200_000]; assert install.download(f).read_bytes() == DATA and [a for _, a in site.asked] == [0, 300_000, 500_000]


def test_one_that_was_stopped_goes_on_the_next_time(site):
    f = file(site); site.breaks = [100_000] * 6
    with pytest.raises(install.Failed, match="go on where it stopped"): install.download(f)
    site.breaks = []; assert install.download(f).read_bytes() == DATA and site.asked[-1] == ("/big.bin", 600_000)


def test_a_website_that_always_starts_from_the_beginning(site):
    f = file(site); site.breaks = [300_000]; site.ranges = False; assert install.download(f).read_bytes() == DATA


def test_a_damaged_one_is_not_kept(site):
    f = file(site); site.files["/big.bin"] = DATA[:-1] + b"?"
    with pytest.raises(install.Failed, match="damaged"): install.download(f)
    site.files["/big.bin"] = DATA; assert install.download(f).read_bytes() == DATA


# ---- installing
@pytest.fixture
def computer(monkeypatch, tmp_path):
    """A computer without UVR and ffmpeg. computer.there: the programs on the PATH. computer.ran: what was started. computer.works: whether an installer does its work."""
    class Computer: there, ran, works, code = {}, [], True, 0
    Computer.there, Computer.ran = {}, []
    def run(cmd, **more):
        Computer.ran.append(cmd); name = "ffmpeg" if cmd[0] == "winget" else "UVR_CLI"
        if Computer.works: Computer.there[name] = str(tmp_path / name / f"{name}.exe")
        return subprocess.CompletedProcess(cmd, Computer.code)
    monkeypatch.setattr(install.subprocess, "run", run); monkeypatch.setattr(install.shutil, "which", Computer.there.get); monkeypatch.setattr(install.programs, "fix_path", lambda: None); return Computer


def test_ffmpeg_comes_from_winget(computer):
    computer.code = 1; install.install_ffmpeg(); assert computer.ran[0][:5] == ["winget", "install", "--id", "Gyan.FFmpeg", "--exact"]        # its exit code says nothing: see winget()
    computer.there.clear(); computer.works = False
    with pytest.raises(install.Failed): install.install_ffmpeg()


def test_uvr_is_installed_without_questions(site, computer):
    files = [file(site, "setup.exe"), file(site, "setup-1.bin", b"more")]; install.install_uvr(files)
    assert computer.ran == [[str(install.DOWNLOADS / "setup.exe"), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/MERGETASKS=addtopath"]] and not install.DOWNLOADS.exists()


def test_when_the_installer_of_uvr_fails_the_download_stays(site, computer):
    computer.works = False; computer.code = 5
    with pytest.raises(install.Failed, match="code 5") as e: install.install_uvr([file(site, "setup.exe")])
    assert str(install.DOWNLOADS / "setup.exe") in str(e.value) and (install.DOWNLOADS / "setup.exe").exists()


def test_a_model_goes_into_the_folder_of_uvr(site, computer, tmp_path):
    f = file(site, "m.ckpt"); model = install.Model(f.name, f.url, f.size, f.sha256, "Model", "")
    with pytest.raises(install.Failed, match="not there yet"): install.install_model(model)
    computer.there["UVR_CLI"] = str(tmp_path / "uvr" / "UVR_CLI.exe"); install.install_model(model)
    assert [p.name for p in (tmp_path / "uvr/models/MDX_Net_Models").iterdir()] == ["m.ckpt"] and not install.DOWNLOADS.exists()


def test_without_enough_room_nothing_is_downloaded(site, computer, monkeypatch):
    monkeypatch.setattr(install.shutil, "disk_usage", lambda p: type("Usage", (), {"free": 1000})())
    with pytest.raises(install.Failed, match="free space"): install.install_uvr([file(site, "setup.exe")])
    assert not site.asked


# ---- what setup.py offers
@pytest.fixture
def offered(monkeypatch, tmp_path):
    """setup.py on a Windows computer with somebody at the keyboard. offered.answer: what they type. offered.did: what was installed."""
    class Offered: answer, did, fails, asked, wanted = "", [], None, 0, None
    Offered.did = []
    def part(name):
        def act():
            if name == Offered.fails: raise install.Failed("It broke.")
            Offered.did.append(name)
        return install.Part(name, 5 * 2 ** 20, "a note", act)
    def parts(ffmpeg, uvr, models): Offered.wanted = (ffmpeg, uvr, models); return [part(n) for n, w in (("ffmpeg", ffmpeg), ("uvr", uvr), ("model", models)) if w]
    def ask(text): Offered.asked += 1; print(text); return Offered.answer
    monkeypatch.setattr(install, "parts", parts); monkeypatch.setattr(setup, "SYSTEM", "windows"); monkeypatch.setattr("builtins.input", ask); monkeypatch.setattr(setup.sys, "stdin", type("Keyboard", (), {"isatty": lambda s: True})())
    for name in ("SETTINGS", "READY"): monkeypatch.setattr(setup, name, tmp_path / name)
    missing = lambda name, does: (name, lambda: None if does in Offered.did else f"how to get {name}")
    monkeypatch.setattr(setup, "CHECKS", [("Python", lambda: None), missing("ffmpeg", "ffmpeg"), missing("Ultimate Vocal Remover 6", "uvr")]); monkeypatch.setattr(setup, "install", lambda ask=True: Offered.did.append(f"packages, ask={ask}") or True)
    monkeypatch.setattr(setup, "said", lambda *cmd: ""); return Offered


def test_everything_after_one_question(offered, capsys):
    assert setup.main() == 0 and offered.did == ["ffmpeg", "uvr", "model", "packages, ask=False"] and offered.asked == 1 and offered.wanted == (True, True, True)
    said = capsys.readouterr().out; assert "missing   ffmpeg" in said and "5 MB   a note" in said and "Python packages" in said and "how to get" not in said


def test_no_says_how_to_do_it_by_hand(offered, capsys):
    offered.answer = "n"; assert setup.main() == 1 and not offered.did; said = capsys.readouterr().out
    assert "how to get ffmpeg" in said and "how to get Ultimate Vocal Remover 6" in said and "Fix what's missing" in said and not setup.SETTINGS.exists()


def test_when_one_fails_it_stops_there(offered, capsys):
    offered.fails = "uvr"; assert setup.main() == 1 and offered.did == ["ffmpeg"] and "That didn't work. It broke." in capsys.readouterr().out
    offered.fails = None; assert setup.main() == 0 and offered.wanted == (False, True, True)            # the next time it goes on with the rest


def test_without_internet_it_says_how_to_do_it_by_hand(offered, capsys, monkeypatch):
    def parts(*_): raise install.Failed("github.com cannot be reached")
    monkeypatch.setattr(install, "parts", parts); assert setup.main() == 1; said = capsys.readouterr().out; assert "cannot be reached" in said and "how to get ffmpeg" in said


def test_the_models_are_only_offered_the_first_time(offered):
    """Or along with UVR. No is an answer: the app starts without them."""
    offered.did += ["ffmpeg", "uvr"]; offered.answer = "n"; assert setup.main() == 0 and offered.wanted == (False, False, True) and offered.did[-1] == "packages, ask=True"
    offered.wanted = None; assert setup.SETTINGS.exists() and setup.main() == 0 and offered.wanted is None


def test_elsewhere_nothing_is_offered(offered, monkeypatch, capsys):
    monkeypatch.setattr(setup, "SYSTEM", "mac"); assert setup.main() == 1 and not offered.asked and "how to get ffmpeg" in capsys.readouterr().out


def test_the_models_are_the_standard_ones():
    text = setup.STANDARD.read_text(encoding="utf-8"); assert all(f": {m.name}" in text for m in install.MODELS) and len(install.MODELS) == 2


@pytest.mark.skipif(os.name != "nt", reason="only on Windows")
def test_the_path_of_this_computer_can_be_read(): before = os.environ["PATH"]; programs.fix_path(); assert {f.casefold() for f in before.split(";") if f} >= {f.casefold() for f in os.environ["PATH"].split(";") if f}


@pytest.mark.skipif(os.name != "nt", reason="only on Windows")
def test_a_fresh_windows_knows_the_websites(monkeypatch):
    """Windows knows no certificates here, and pip's list makes up for it."""
    monkeypatch.delenv("SSL_CERT_FILE", raising=False); monkeypatch.setattr(ssl, "enum_certificates", lambda store: [])
    assert not ssl.create_default_context().get_ca_certs(); programs.fix_certificates()
    assert any("Starfield Services Root" in str(c["subject"]) for c in ssl.create_default_context().get_ca_certs())


@pytest.mark.skipif(os.name != "nt", reason="only on Windows")
def test_the_libraries_that_come_along_are_found(tmp_path, monkeypatch):
    """Only once they are there. Before the Python packages are installed, there is nothing to look in."""
    looked = []; monkeypatch.setattr(programs.sys, "prefix", str(tmp_path)); monkeypatch.setattr(programs.os, "add_dll_directory", looked.append)
    programs.fix_libraries(); assert not looked
    (tmp_path / "msvcp140.dll").touch(); programs.fix_libraries(); assert looked == [str(tmp_path)]
