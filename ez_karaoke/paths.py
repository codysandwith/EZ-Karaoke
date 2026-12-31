"""Where everything is. The same on Windows, Mac and Linux."""
import importlib.metadata
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent      # the code
APP = HERE.parent                           # the folder with the launchers. Installed with pip there is no such folder
PIP = APP.name in ("site-packages", "dist-packages")
# What belongs to whoever uses the app is never in the app's own folder: that one is replaced by a new version, and this stays.
# Unless there is a settings.yml next to the launchers: then everything stays there. That keeps a copy for development apart from the installed app.
# The launchers have the same rule, to find .venv: EZ-Karaoke.bat and start.sh
ROOT = APP if not PIP and (APP / "settings.yml").exists() else Path.home() / "EZ Karaoke"
SETTINGS = ROOT / "settings.yml"            # the App Settings of whoever uses this, never shared
STANDARD = HERE / "settings.default.yml"    # what they start with
BANNER = HERE / "banner.txt"                 # what the main menu has at the top
SETTINGS_SCHEMA = 1                         # how settings.yml is stored now: its schema_version. When it goes up, see SETTINGS_UPGRADES in project.py
LOG = ROOT / "log.txt"                      # what was run and how it ended, never shared
LAST = ROOT / "last_folder.txt"             # where the last song came from
VENV = ROOT / ".venv"                       # the Python packages, installed by setup.py
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")     # only for setup.py: the app runs on it already
DATA = ("graphics", "models", "projects")   # the folders in the Data Directory
GRAPHICS = ROOT / "graphics"                # imported pictures, never shared
MODELS = ROOT / "models"                    # the speech model for timing words, downloaded on first use


def use(data):
    """From here on the graphics and the speech model are in this Data Directory. The projects are too: Settings.projects says where."""
    global GRAPHICS, MODELS
    GRAPHICS, MODELS = data / "graphics", data / "models"


def version(folder, pip):
    """The app's version. It is only written in the file VERSION, in the folder with the launchers. pip doesn't install that file, but knows the version itself.
    "unknown" if neither can tell: that must not stop the app."""
    try: return (importlib.metadata.version("ez-karaoke") if pip else (folder / "VERSION").read_text(encoding="ascii").strip()) or "unknown"
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError): return "unknown"


VERSION = version(APP, PIP)
AGENT = f"EZ-Karaoke/{VERSION} (https://github.com/codysandwith/EZ-Karaoke)"      # what the app calls itself to the websites it asks. LRCLIB and MusicBrainz want a link in it
