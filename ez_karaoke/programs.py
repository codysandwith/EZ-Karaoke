"""Where Windows finds the programs that the app runs: ffmpeg, ffprobe and UVR_CLI. And how Python knows which websites are real. Uses nothing but Python itself."""
import importlib.util, os, ssl, sys
from pathlib import Path


def folders(now, saved, uvr):
    """The PATH to use, as a list of folders. now: the one this program was started with. saved: what Windows has written down, which a program that was
    just installed is in, while a window that was open already doesn't know it yet. uvr(folder): is this the folder of Ultimate Vocal Remover?
    That one goes last: it has an ffmpeg of its own, which can't make MP4 files."""
    out, had = [], set()
    for f in (*now, *saved):
        name = os.path.normcase(f.strip().strip('"').rstrip("\\/"))
        if name and name not in had: had.add(name); out.append(f)
    return sorted(out, key=uvr)


def fix_path():
    """Set the PATH of this program, and of what it starts: see folders(). Only on Windows. Nothing outside this program changes."""
    if os.name != "nt": return
    import winreg
    saved = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as k: saved += os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]).split(";")
        except OSError: pass                            # there is none
    def uvr(folder):
        """Is UVR_CLI in it?"""
        try: return (Path(folder.strip('"')) / "UVR_CLI.exe").exists()
        except (OSError, ValueError): return False
    os.environ["PATH"] = ";".join(folders(os.environ.get("PATH", "").split(";"), saved, uvr))


def fix_certificates():
    """Let Python also use the list of certificates that pip brings along, where it has no list of its own. A fresh Windows knows only a few, and gets the others when
    one of its own programs needs them. Python doesn't make it do that, so the page with the vocal models could not be reached there. Those of Windows still count."""
    has = ssl.get_default_verify_paths(); pip = importlib.util.find_spec("pip")
    if has.cafile or has.capath or not pip or not pip.origin: return
    file = Path(pip.origin).parent / "_vendor" / "certifi" / "cacert.pem"
    if file.exists(): os.environ["SSL_CERT_FILE"] = str(file)


def fix_libraries():
    """Let PyTorch find Microsoft's Visual C++ runtime. A fresh Windows doesn't have it, and installing it there takes an administrator. So it comes along with the
    Python packages, as msvc-runtime, which puts it in the main folder of the .venv. Windows doesn't look there by itself."""
    if os.name == "nt" and (Path(sys.prefix) / "msvcp140.dll").exists(): os.add_dll_directory(sys.prefix)
