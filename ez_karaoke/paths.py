"""Where everything is. The same on Windows, Mac and Linux."""
import importlib.metadata
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent      # the code
# What belongs to whoever uses the app is in the folder with the launchers. Installed with pip there is no such folder, so it gets one.
PIP = HERE.parent.name in ("site-packages", "dist-packages")
ROOT = Path.home() / "EZ Karaoke" if PIP else HERE.parent
SETTINGS = ROOT / "settings.yml"            # the App Settings of whoever uses this, never shared
STANDARD = HERE / "settings.default.yml"    # what they start with
BANNER = HERE / "banner.txt"                 # what the main menu has at the top
GRAPHICS = ROOT / "assets" / "graphics"     # imported pictures, never shared
MODELS = ROOT / "models"                    # the speech model for timing words, downloaded on first use
LOG = ROOT / "log.txt"                      # what was run and how it ended, never shared
LAST = ROOT / "last_folder.txt"             # where the last song came from
VENV = ROOT / ".venv"                       # the Python packages, installed by setup.py
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")     # only for setup.py: the app runs on it already


def version(folder, pip):
    """The app's version. It is only written in the file VERSION, in the folder with the launchers. pip doesn't install that file, but knows the version itself.
    "unknown" if neither can tell: that must not stop the app."""
    try: return (importlib.metadata.version("ez-karaoke") if pip else (folder / "VERSION").read_text(encoding="ascii").strip()) or "unknown"
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError): return "unknown"


VERSION = version(HERE.parent, PIP)
AGENT = f"EZ-Karaoke/{VERSION} (https://github.com/codysandwith/EZ-Karaoke)"      # what the app calls itself to the websites it asks. LRCLIB and MusicBrainz want a link in it
