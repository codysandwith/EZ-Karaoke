"""The App Settings and the projects, as they are on disk.

A project is a folder:
    project.yml                 its settings
    the song file
    beats.json                  when every beat is
    stems/<model>/*.wav         what Ultimate Vocal Remover made
    lyrics/<name>/              one for each Raw Lyric File: raw.txt, words.txt, history.json, screens/*.txt,
                                and timing.json, what the speech model found
    build/                      can always be deleted and made again
"""
import json, os, re, shutil, time, traceback
from pathlib import Path

import yaml

from . import counting, images, log, lyricfile as lf, paths
from .browse import LYRIC_SORTS, SORTS
from .speech import SPEECH_MODELS
from .paths import DATA, SETTINGS, SETTINGS_SCHEMA
from .setup import NEWER
from .work import Stopped, safe, write

KINDS = ["mp4", "mp3g"]
PLACES = {"DiscID": "disc_id", "Artist": "artist", "Title": "title", "Album": "album", "Released": "released", "Writers": "writers", "Label": "label"}      # what can be in {curly brackets} in a file name
PLACE = re.compile(r"\{([^{}]*)\}")
# how the Title Format was written before it was typed: still read, and turned into the new way
OLD_FORMATS = ["DiscID - Artist - Title", "Title - Artist DiscID", "Artist - Title - DiscID", "DiscID - Title - Artist", "DiscID Artist - Title",
               "Artist - Title", "Title - Artist", "Title Only", "Title - Artist - DiscID"]
BUILDS = ("mp4", "mp3g", "both")                         # what a project can make
DEFAULTS = {"schema_version": SETTINGS_SCHEMA, "data_directory": "<here>", "finished_karaoke_directory": "", "audio_device": "", "master_volume": 100,
            "preferred_full_vocal_split_model": "becruily_deux.ckpt", "preferred_backing_vocal_split_model": "karaoke_bs_roformer_anvuew.ckpt",
            "preferred_speech_model": "MMS_FA",
            "title_format": "{DiscID} - {Artist} - {Title}", "default_disc_id": "", "default_build_format": "both", "default_pitch_pipe_volume": 100, "minimum_title_card_time": 5, "minimum_outro_card_time": 5,
            "projects_sort": "recent", "graphics_sort": "recent", "lyrics_sort": "closest",
            "colors": {"background": "0 0 0", "unsung": "15 15 15", "sung": "4 7 12"},
            "title_card": {"text": "^^^{title}\n\n___In the style of\n\n^^^{artist}", "mp4": "none", "mp3g": "none"},
            "outro_card": {"text": "___Written by\n{writers}\n\n___Copyright\n{label}", "mp4": "none", "mp3g": "none"}}


def rgb(text, where):
    """"15 0 7" -> (15, 0, 7): the 16 levels an MP3+G has"""
    try: found = tuple(int(n) for n in str(text).split())
    except ValueError: found = ()
    if len(found) != 3 or not all(0 <= n <= 15 for n in found): raise Stopped(f"A color in {where} has to be three numbers from 0 to 15, such as 15 0 7. This one is \"{text}\".")
    return found


def check_name(text):
    """Stop if a file name with {placeholders} has one that doesn't exist. Capitals don't matter."""
    names = {n.lower() for n in PLACES}
    for m in PLACE.finditer(text):
        if m[1].lower() not in names: raise Stopped(f"There is no {m[0]}. You can use {placeholders()}.")


def check_format(text):
    """The same for the Title Format, which also needs a placeholder: without one, every song would get the same name."""
    check_name(text)
    if not PLACE.search(text): raise Stopped(f"Every song would get the same file name. Use at least one of these: {placeholders('or')}.")


def placeholders(word="and"):
    """{DiscID}, {Artist} and so on, as a sentence says it."""
    *some, last = (f"{{{n}}}" for n in PLACES)
    return f"{', '.join(some)} {word} {last}"


class _Text(yaml.SafeDumper):
    """A YAML writer that puts text with line breaks in a block, line under line, so card text stays readable in the file."""


_Text.add_representer(str, lambda d, s: d.represent_scalar("tag:yaml.org,2002:str", s, style="|" if "\n" in s else None))


def dump(data, head=""):
    """Settings -> the text of a YAML file, in the order they are in. head: a comment line to start it with.
    Text of more than one line is written as a block."""
    return head + yaml.dump(data, Dumper=_Text, allow_unicode=True, sort_keys=False, width=1000)


def load(path):
    """The settings in a YAML file, as a dict. Stopped if it cannot be read or doesn't hold settings."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise Stopped(f"Cannot read {path}:\n{e}")
    if not isinstance(data, dict):
        raise Stopped(f"There are no settings in {path}")
    return data


# --------------------------------------------------------------- App Settings

# {number: what upgrades settings.yml from that schema version to the next one}. Each gets what the file says, as a dict, and changes it.
# When SETTINGS_SCHEMA goes up, for the same reasons as SCHEMA below, add one, and never change an old one
SETTINGS_UPGRADES = {}


class Settings(dict):
    """The App Settings: a dict of what the settings file says, with the standard value for anything it leaves out.
    Settings it doesn't know are ignored, and written back when saving: a newer version may have put them there."""
    HEAD = "# Your App Settings. Change them in the app, or here while it's closed. <here> is the folder this file is in.\n"

    def __init__(self, path=SETTINGS):
        """Read the settings file and check it.
        Numbers are kept within their range, and Stopped says what is wrong with a color or the Title Format.
        An older file is upgraded, one schema version at a time, and a copy of it is kept.
        Stopped too if the file is newer than the app, or missing: the launcher makes it."""
        # to JSON and back makes a deep copy: changing a card or a color here never changes DEFAULTS
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        self.path = path
        if not path.exists():
            raise Stopped(f"{path} is missing. Start EZ Karaoke with its launcher, which makes a new one.")
        data = load(path); was = data.get("schema_version", 1)
        if was > SETTINGS_SCHEMA: raise Stopped(NEWER)
        try:
            for n in range(was, SETTINGS_SCHEMA): SETTINGS_UPGRADES[n](data); data["schema_version"] = n + 1
        except Exception as e:
            log.write("an upgrade failed\n" + traceback.format_exc())
            raise Stopped(f"Cannot upgrade the App Settings, so they were left as they were: {e}\nThe details are in {log.LOG}")
        self.other = {k: v for k, v in data.items() if k not in self}                                                   # what it doesn't know,
        self.inside = {k: {a: b for a, b in data[k].items() if a not in v} for k, v in self.items() if isinstance(v, dict) and isinstance(data.get(k), dict)}      # and the same in a card or the colors
        for k, v in data.items():
            if isinstance(self.get(k), dict) and isinstance(v, dict): self[k].update({a: str(b or "") for a, b in v.items() if a in self[k]})
            elif k in self: self[k] = v if v is not None else ""
        for k in ("data_directory", "finished_karaoke_directory", "audio_device", "default_disc_id", "preferred_full_vocal_split_model", "preferred_backing_vocal_split_model"): self[k] = str(self[k])
        for k, low, high in (("master_volume", 0, 100), ("default_pitch_pipe_volume", 0, 100), ("minimum_title_card_time", 0, 60), ("minimum_outro_card_time", 0, 60)):
            # true or yes in the file would pass as a number, since Python counts True as an int: ruled out first
            if isinstance(self[k], bool) or not isinstance(self[k], (int, float)): raise Stopped(f"{k} in {path} has to be a number.")
            self[k] = max(low, min(high, self[k]))
        for text in self["colors"].values(): rgb(text, path)
        self["title_format"] = str(self["title_format"]).strip() or DEFAULTS["title_format"]
        if self["title_format"] in OLD_FORMATS: self["title_format"] = re.sub("DiscID|Artist|Title", r"{\g<0>}", self["title_format"].replace("Title Only", "Title"))
        try: check_format(self["title_format"])
        except Stopped as e: raise Stopped(f"title_format in {path}: {e}")
        if self["preferred_speech_model"] not in SPEECH_MODELS: self["preferred_speech_model"] = DEFAULTS["preferred_speech_model"]
        for k, sorts in (("projects_sort", SORTS), ("graphics_sort", SORTS), ("lyrics_sort", LYRIC_SORTS)):
            if self[k] not in list(sorts): self[k] = DEFAULTS[k]
        if self["default_build_format"] not in BUILDS: self["default_build_format"] = DEFAULTS["default_build_format"]
        if not self["data_directory"]: self["data_directory"] = DEFAULTS["data_directory"]
        if was < SETTINGS_SCHEMA:                       # it can all be read, so now the file changes too
            kept, n = path.with_name(f"{path.stem} before upgrading{path.suffix}"), 2
            while kept.exists(): kept = path.with_name(f"{path.stem} before upgrading {n}{path.suffix}"); n += 1
            shutil.copy2(path, kept); self.set(); log.write(f"upgraded the App Settings from schema version {was} to {SETTINGS_SCHEMA}. As they were: {kept}")

    def set(self, **new):
        """Change settings, and write the file right away."""
        self.update(new)
        write(self.path, dump({**{k: {**v, **self.inside.get(k, {})} if isinstance(v, dict) else v for k, v in self.items()}, **self.other}, self.HEAD))

    def folder(self, text):
        """A folder as it is written in the settings -> its path.
        <here> at the start stands for the folder the settings file is in, and ~ for the home folder."""
        # the replacement is a function: given as text, the backslashes of a Windows path would be read as escapes
        return Path(re.sub(r"^<here>", lambda _: str(self.path.parent), text)).expanduser()

    def written(self, folder):
        """The other way around: a folder as it is written in the settings."""
        folder, here = Path(folder), self.path.parent
        return "<here>" if folder == here else "<here>/" + folder.relative_to(here).as_posix() if here in folder.parents else str(folder)

    @property
    def colors(self):
        """{'background', 'unsung', 'sung': (red, green, blue)}, each from 0 to 15: the colors for projects that have none of their own."""
        return {k: rgb(text, self.path) for k, text in self["colors"].items()}

    @property
    def data(self):
        """The Data Directory, as a path: where the graphics, the speech model and the projects are."""
        return self.folder(self["data_directory"])

    @property
    def projects(self):
        """The folder with the projects, as a path."""
        return self.data / "projects"


# ------------------------------------------------------------- Data Directory

def holds(folder):
    """Which of the folders of a Data Directory are in this folder, with something in them."""
    return [n for n in DATA if (folder / n).is_dir() and any((folder / n).iterdir())]


def check_data(settings, to):
    """Stop if a folder cannot be the Data Directory, because it is inside the old one's graphics, models or projects."""
    if inside := [n for n in DATA if (settings.data / n).resolve() in (to.resolve(), *to.resolve().parents)]:
        raise Stopped(f"The Data Directory cannot be inside its own {inside[0]} folder. Pick another one.\n{to}")


def use_data(settings, to):
    """Use another folder as the Data Directory from now on. What is in the old one stays there."""
    check_data(settings, to); old = settings.data
    settings.set(data_directory=settings.written(to)); paths.use(settings.data); log.write(f"the Data Directory was {old}, and is now {to}")


def sizes(folder):
    """{every file in a folder: its size}"""
    return {f.relative_to(folder): f.stat().st_size for f in folder.rglob("*") if f.is_file()}


def move_data(settings, to, tell):
    """Move everything in the Data Directory to another folder, and use that from now on. All of it or none of it: when something goes wrong, it all stays where it was.
    To another drive it is copied, and the original only goes when all of the copy is there. tell(percent) is called as that goes.
    Returns the folders that couldn't be removed after that. Stopped if one of the folders is there already."""
    old, names, was, moved = settings.data, holds(settings.data), settings["data_directory"], []
    check_data(settings, to)
    if taken := [n for n in holds(to) if n in names]: raise Stopped(f"There is something in {to / taken[0]} already.")
    temp = to / f".new-{time.time_ns()}"; far = [n for n in names if (old / n).stat().st_dev != to.stat().st_dev]
    there = {n: sizes(old / n) for n in far}; whole, done = sum(sum(s.values()) for s in there.values()), 0
    if whole > shutil.disk_usage(to).free: raise Stopped(f"There isn't enough room in {to}. It takes {whole / 1e9:.1f} GB.")
    def copy(a, b):
        """One file, and then how far along it is."""
        nonlocal done
        shutil.copy2(a, b); done += os.path.getsize(b); tell(100 * done // max(whole, 1)); return b
    try:
        for n in far:
            shutil.copytree(old / n, temp / n, copy_function=copy)
            if sizes(temp / n) != there[n]: raise OSError(f"the copy of {n} isn't complete")
        for n in names:
            if (to / n).exists(): (to / n).rmdir()       # there, but empty: Windows doesn't replace it
            os.replace((temp if n in far else old) / n, to / n); moved.append(n)
        use_data(settings, to)
    except BaseException as e:
        for n in moved: os.replace(to / n, (temp if n in far else old) / n)
        settings["data_directory"] = was; shutil.rmtree(temp, ignore_errors=True)
        if isinstance(e, OSError): raise Stopped(f"Cannot move it, so everything is still in {old}. Is something in it open?\n{e}")
        raise
    shutil.rmtree(temp, ignore_errors=True)
    for n in far: remove(old / n)
    return [old / n for n in far if (old / n).exists()]


# ------------------------------------------------------------------- graphics

def graphics(kind):
    """The names of the graphics that can be put on a card, besides none."""
    return images.made(kind)


def graphic(kind, name):
    """The file of a graphic, or None if there is none or it is gone."""
    path = paths.GRAPHICS / name
    return path if name != "none" and path.is_file() else None


def imported(name):
    """When a graphic was imported, for sorting."""
    try: return (paths.GRAPHICS / name).stat().st_mtime
    except OSError: return 0


ORIGINAL = "original"                                    # the song itself, where a track is named. A split is model/file.wav
NONE = "<None>"                                         # how every empty value is shown, on every screen

def called(name):
    """How a card's graphic is shown."""
    return NONE if name == "none" else Path(name).stem


# ------------------------------------------------------------------- projects

class Lyrics:
    """One Raw Lyric File, with its timings and screens."""
    def __init__(self, folder):
        """folder: lyrics/<name> in a project. Its name is the name of the lyrics.
        Nothing is read yet, and words.txt, history.json and timing.json may not be there."""
        self.folder, self.name = folder, folder.name
        self.raw, self.words, self.history, self.timing = (folder / f for f in ("raw.txt", "words.txt", "history.json", "timing.json"))

    @property
    def timed(self):
        """Have these lyrics been timed? Then there is a words.txt and at least one screens file."""
        return self.words.exists() and bool(self.screens())

    def screens(self):
        """The names of the screens files."""
        # numbers in a name sort by their value, and capitals don't matter: Screens 2 comes before Screens 10
        return sorted((f.stem for f in (self.folder / "screens").glob("*.txt")), key=lambda n: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", n)])

    def file(self, name):
        """Where the screens file with this name is, whether it exists or not."""
        return self.folder / "screens" / f"{name}.txt"

    def read(self):
        """(text of words.txt, {name: text of the screens file})"""
        return self.words.read_text(encoding="utf-8-sig"), {n: self.file(n).read_text(encoding="utf-8-sig") for n in self.screens()}

    def save(self, words, screens):
        """Write what changed."""
        (self.folder / "screens").mkdir(exist_ok=True)
        for path, text in [(self.words, words)] + [(self.file(n), t) for n, t in screens.items()]:
            if not path.exists() or path.read_text(encoding="utf-8") != text: write(path, text)

    def copy_screens(self, name):
        """Copy a screens file to a new one, called Screens with the first number that is free. Returns the new name."""
        n = 1
        while self.file(f"Screens {n}").exists(): n += 1
        shutil.copy2(self.file(name), self.file(f"Screens {n}"))
        return f"Screens {n}"

    def drift(self):
        """{screens file: Drift} for those that don't have the same words as words.txt."""
        if not self.words.exists(): return {}
        words, screens = self.read(); out = {}
        for n, text in screens.items():
            try: lf.join(words, text)
            except lf.Drift as e: out[n] = e
        return out

    def repair(self, name):
        """The words come from words.txt. Every break that can still be placed stays."""
        words, screens = self.read()
        new = [lf.whole(x[1]) for x in lf.read_words(words) if x[0] == "word"]
        shutil.copy2(self.file(name), self.folder / "screens" / f"{name}.before-repair")
        write(self.file(name), lf.write_screens(*lf.relay(*lf.read_screens(screens[name]), new)))


BPM = (20, 400)             # what can be typed

SCHEMA = 2                  # how projects are stored now: the number after ez_karaoke in project.yml. It goes for the whole project, with its lyrics and screens files
# It only goes up when something that was there already changes its meaning or its place. A new setting doesn't need it: older versions ignore it, and keep it
# {number: what upgrades a project from that number to the next one}. Each gets the project's folder and what its project.yml says, and changes both.
# project.yml is written after it, with the new number. Add one whenever SCHEMA goes up, and never change an old one
def gap_to_click(words, screens, beats, one):
    """words.txt with its Pitch Pipe Gap counted up to the first click of the count-in, and not up to the first word. The note stays where it was.
    If it was still heard at the first click, it ends right there. screens: the text of the screens file that goes with it."""
    try: rows = lf.pinned(lf.join(words, screens))
    except lf.Drift: return words
    shown, gap = lf.screens(rows)[0], lf.gap(rows)
    if gap is None: return words
    own = lf.screen_rows(rows); first = rows[shown[0][0]][1][0][0][1] / 100
    gap = max(0, gap - round((first - counting.heard(rows[own[0]][1] if 0 in own else lf.PLAIN, beats, one, first)) * 100))
    return re.sub(r"(\| pitch \S+ \| gap )[\d.]+", rf"\g<1>{gap / 100:.2f}", words, count=1)


def gaps_to_click(folder, data):
    """1 -> 2: the Pitch Pipe Gap goes up to the first click, if the count-in has a sound. In all lyrics, and in their undo history."""
    beats, one = every_beat(folder, data.get("bpm")), None; downbeat = data.get("downbeat") or data.get("the_one")
    if beats and downbeat: beats, one = counting.line_up(beats, downbeat["time"])
    for lyrics in (Lyrics(d) for d in (folder / "lyrics").glob("*") if d.is_dir()):
        if not lyrics.timed: continue
        words, screens = lyrics.read(); used = ((data.get("screens") or {}).get(lyrics.name) or {}).get("mp4" if data.get("make") == "mp4" else "mp3g")
        def new(words, screens): return gap_to_click(words, screens.get(used) or next(iter(screens.values())), beats, one) if "| gap " in words and screens else words
        lyrics.save(new(words, screens), {})
        if lyrics.history.exists():
            history = json.loads(lyrics.history.read_text(encoding="utf-8"))
            for state in [history.get("now"), *history.get("undo", []), *history.get("redo", [])]:
                if state: state["words"] = new(state["words"], state["screens"])
            write(lyrics.history, json.dumps(history, ensure_ascii=False))


UPGRADES = {1: gaps_to_click}
KEPT = "Before upgrading"   # the folder next to the projects where they stay as they were before an upgrade. Not listed, but they can be imported


def found_beats(folder):
    """When every beat of the song is, in seconds, from beats.json: as the app heard them. An empty list if the beats haven't been found yet."""
    f = folder / "beats.json"
    beats = json.loads(f.read_text())["beats"] if f.exists() else []
    return beats if len(beats) > 1 else []              # one beat alone gives no tempo to count in by


def every_beat(folder, bpm):
    """When every beat of the song in this folder is, in seconds. With a BPM of the project's own that is an even row of them, from the first beat that was found.
    Otherwise it is what was found. An empty list if there is neither."""
    found = found_beats(folder)
    if not bpm: return found
    first, last, step = found[0] if found else 0, found[-1] if found else 1200, 60 / bpm
    return [first + i * step for i in range(max(2, int((last - first) / step) + 2))]


def fitted(seqs, start, end):
    """Audio Sequences with their fades as long as they can be: both together no longer than the sequence, so that they never overlap. The Fade-in goes first.
    seqs: see Project.sequences(). start, end: of the finished song, in hundredths in the song."""
    out = []
    for i, (c, name, fade_in, fade_out) in enumerate(seqs):
        long = max(0, (seqs[i + 1][0] if i + 1 < len(seqs) else end) - (c if i else start)); fade_in = min(fade_in, long)
        out.append([c, name, fade_in, min(fade_out, long - fade_in)])
    return out


class Project:
    """A project: a folder with a project.yml in it. project['title'] reads one of its settings, and set() changes them."""
    FILE = "project.yml"
    MARKS = {"ez_karaoke", "karaoke2"}                  # what makes it one of ours; the second is the name from before
    HEAD = "# An EZ Karaoke project. Change these in the app, or here while it's closed.\n"
    NEW = {"ez_karaoke": SCHEMA, "title": "", "artist": "", "writers": "", "label": "", "album": "", "released": "", "disc_id": "", "song": "", "raw_lyric_file": "", "split_vocals": "",
           "karaoke_audio": "", "karaoke_fade_in": 0, "karaoke_fade_out": 0, "audio_switches": [], "make": "both", "file_name": "", "font_size": {"mp4": "automatic", "mp3g": "automatic"}, "screens": {},
           "full_song_shift": 0, "downbeat": None, "bpm": None, "colors": {}}

    def __init__(self, folder):
        """Read the project in this folder. Stopped if its project.yml isn't one of ours, or a color in it isn't one.
        Settings that are missing get the value of a new project; so does a font size that isn't a whole number from 6 to 200.
        Names from before are still read.
        One with another schema version is only good for the list: just its title and artist are read, and it cannot be changed. See current()."""
        self.folder = Path(folder)
        self.data = json.loads(json.dumps(self.NEW))
        data = load(self.folder / self.FILE)
        if not self.MARKS & set(data): raise Stopped(f"{self.folder} is not an EZ Karaoke project.")
        self.schema = data.get("ez_karaoke", 1)         # the name from before is always 1
        if self.schema != SCHEMA:
            self.data.update({k: str(data.get(k) or "") for k in ("title", "artist")}, ez_karaoke=self.schema)
            return
        sizes = data.pop("font_size", None) or {}
        if old := data.pop("the_one", None): data.setdefault("downbeat", old)      # what it was called before
        self.data.update({k: v for k, v in data.items() if v is not None})
        for k in KINDS:
            if isinstance(sizes, dict) and isinstance(sizes.get(k), int) and 6 <= sizes[k] <= 200: self.data["font_size"][k] = sizes[k]
        # YAML reads a title such as 1999, or a DiscID of only digits, as a number: text settings are made text again
        for k, v in self.NEW.items():
            if isinstance(v, str): self.data[k] = str(self.data[k])
        own = self["colors"] if isinstance(self["colors"], dict) else {}
        self.data["colors"] = {k: str(own[k]) for k in DEFAULTS["colors"]} if set(DEFAULTS["colors"]) <= set(own) else {}       # all three, or the app's
        for text in self["colors"].values(): rgb(text, self.folder / self.FILE)
        if type(self["bpm"]) not in (int, float) or not BPM[0] <= self["bpm"] <= BPM[1]: self.data["bpm"] = None
        # each is {"from": seconds, "track": name}. One that isn't is left out
        switches = [s for s in self["audio_switches"] if isinstance(s, dict) and type(s.get("from")) in (int, float) and s["from"] > 0 and isinstance(s.get("track"), str)] if isinstance(self["audio_switches"], list) else []
        self.data["audio_switches"] = switches = sorted(switches, key=lambda s: s["from"])
        if switches and not self["karaoke_audio"]: self.data["karaoke_audio"] = switches.pop(0)["track"]      # there always is one at the start
        if self["make"] not in BUILDS: self.data["make"] = "both"

    @classmethod
    def there(cls, folder):
        """Is this folder an EZ Karaoke project?"""
        try: return bool(cls.MARKS & set(load(Path(folder) / cls.FILE)))
        except Stopped: return False

    @classmethod
    def make(cls, folder, **data):
        """Make a new project in this folder, which is made too if it isn't there, and return it. data:
        the settings that aren't those of an empty project, such as the song and its title."""
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / cls.FILE, dump({**cls.NEW, **data}, cls.HEAD))
        return cls(folder)

    def __getitem__(self, k):
        """project['title']: one of its settings."""
        return self.data[k]

    def set(self, **new):
        """Change settings, and write project.yml right away. Stopped if the project has another schema version: most of it wasn't read, and would be lost."""
        if self.schema != SCHEMA: raise Stopped(f"{self.name} cannot be changed: it has schema version {self.schema}, and this is {SCHEMA}.")
        self.data.update(new)
        write(self.folder / self.FILE, dump(self.data, self.HEAD))

    @property
    def name(self):
        """How the project is shown in lists and questions: Artist - Title."""
        return f"{self['artist']} - {self['title']}"

    @property
    def worked_on(self):
        """When something in the project was last changed, for sorting."""
        return (self.folder / self.FILE).stat().st_mtime

    def colors(self, settings):
        """{"background", "unsung", "sung": (red, green, blue)}, its own or the app's"""
        return {k: rgb(text, self.folder / self.FILE) for k, text in (self["colors"] or settings["colors"]).items()}

    @property
    def song(self):
        """Where the song file is: the project keeps its own copy, in its folder."""
        return self.folder / self["song"]

    @property
    def beats(self):
        """When every beat of the song is, in seconds. With a BPM of the project's own that is an even row of them, from the first beat that was found.
        Otherwise it is what was found. An empty list if there is neither."""
        return every_beat(self.folder, self["bpm"])

    @property
    def found_bpm(self):
        """The beats per minute of the beats that were found, or None."""
        found = self.found_beats
        return round(60 * (len(found) - 1) / (found[-1] - found[0]), 2) if found else None

    @property
    def found_beats(self):
        """When every beat of the song is, in seconds, from beats.json: as the app heard them. An empty list if the beats haven't been found yet."""
        return found_beats(self.folder)

    def about(self):
        """What the placeholders on a card stand for."""
        return {k: self[k].strip() for k in ("title", "artist", "writers", "label", "album", "released")}

    # stems: written as "model/file.wav"
    def stems(self):
        folder = self.folder / "stems"
        return [f.relative_to(folder).as_posix() for d in (sorted(folder.iterdir()) if folder.exists() else []) if (d / "done").exists() for f in sorted(d.glob("*.wav"))]

    BACKING = "with backing vocals"                     # what "done" says in a split that keeps them

    def splits(self):
        """{model: does its music keep the backing vocals?}"""
        folder = self.folder / "stems"
        return {d.name: (d / "done").read_text() == self.BACKING for d in (sorted(folder.iterdir()) if folder.exists() else []) if (d / "done").exists()}

    def delete_split(self, model):
        """Delete what one split model made: its folder in stems.
        The folder is moved aside first, which fails if one of its files is open somewhere else, so all of it goes or none. Stopped when it cannot."""
        folder = self.folder / "stems" / model; old = folder.with_name(".old"); shutil.rmtree(old, ignore_errors=True)
        try: os.replace(folder, old)                    # all or nothing
        except OSError as e: raise Stopped(f"Cannot delete it. Is one of its files open in another program?\n{e}")
        # done goes first: if a file cannot be removed, what is left of the folder no longer counts as a split
        (old / "done").unlink(); shutil.rmtree(old, ignore_errors=True)

    def stem(self, name):
        """The file of a stem, written as model/file.wav, or None if none is named or the file is gone."""
        path = self.folder / "stems" / name
        return path if name and path.is_file() else None

    # the Audio Sequences, what is heard in the finished files: karaoke_audio from the start, and audio_switches says what takes over later
    def tracks(self):
        """[[when it starts, in hundredths in the song, the name of the track]], by time. The first starts at 0. A track is a stem, or ORIGINAL.
        None at all: no audio was set, and the finished files get the original song."""
        return [[0, self["karaoke_audio"]], *([round(s["from"] * 100), s["track"]] for s in self["audio_switches"])] if self["karaoke_audio"] else []

    def sequences(self):
        """The same with their fades: [[when it starts, the name of the track, its Fade-in, its Fade-out]], in hundredths. 0 is no fade. See fitted()."""
        fades = [(self["karaoke_fade_in"], self["karaoke_fade_out"]), *((s.get("fade_in"), s.get("fade_out")) for s in self["audio_switches"])]
        return [[*mark, *(round(f * 100) if type(f) in (int, float) and f > 0 else 0 for f in both)] for mark, both in zip(self.tracks(), fades)]

    def set_tracks(self, marks):
        """The other way around, from either of them."""
        fades = [{k: f / 100 for k, f in zip(("fade_in", "fade_out"), m[2:]) if f} for m in marks]; first = fades[0] if marks else {}
        self.set(karaoke_audio=marks[0][1] if marks else "", karaoke_fade_in=first.get("fade_in", 0), karaoke_fade_out=first.get("fade_out", 0),
                 audio_switches=[{"from": m[0] / 100, "track": m[1], **f} for m, f in zip(marks[1:], fades[1:])])

    def track_at(self, c):
        """The name of the track that plays at this moment, in hundredths."""
        return [ORIGINAL, *(name for at, name in self.tracks() if at <= max(0, c))][-1]

    def track_file(self, name):
        """The file of a track, or None if none is named or the file is gone."""
        return self.song if name == ORIGINAL else self.stem(name)

    def lost_tracks(self):
        """The names of the tracks that are used and have no file, each once."""
        return [name for name in dict.fromkeys(n for _, n in self.tracks()) if not self.track_file(name)]

    @property
    def music(self):
        """The file with the music that came out of the same split as the vocals in use, or None."""
        folder = self["split_vocals"].partition("/")[0]
        return next((self.stem(n) for n in self.stems() if folder and n.startswith(folder + "/") and re.search(r"\((instrumental|no vocals)\)", n.lower())), None)

    @staticmethod
    def stem_name(name):
        """How a stem is shown: "becruily_deux: Vocals"."""
        if name == ORIGINAL: return "the original song"
        model, _, file = name.partition("/")
        part = re.findall(r"\(([^()]*)\)", Path(file).stem)
        return f"{re.sub(r'[.](ckpt|onnx|pth|yaml)$', '', model)}: {part[-1] if part else Path(file).stem}"

    # lyrics
    def all_lyrics(self):
        folder = self.folder / "lyrics"
        return [Lyrics(d) for d in sorted(folder.iterdir()) if (d / "raw.txt").exists()] if folder.exists() else []

    @property
    def lyrics(self):
        """The Raw Lyric File in use, or None."""
        return next((l for l in self.all_lyrics() if l.name == self["raw_lyric_file"]), None)

    def add_lyrics(self, name, text):
        """Keep a Raw Lyric File, and use it. One with the same words isn't kept twice, whatever it's called."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")     # Windows line ends would be written out as two line ends each
        if same := next((l for l in self.all_lyrics() if l.raw.read_text(encoding="utf-8") == text), None): self.set(raw_lyric_file=same.name); return
        name, n = safe(name), 2; folder = self.folder / "lyrics" / name
        while folder.exists():
            folder = self.folder / "lyrics" / f"{name} {n}"; n += 1
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / "raw.txt", text)
        self.set(raw_lyric_file=folder.name)

    def screens(self, kind):
        """The name of the screens file this version uses, for the lyrics in use."""
        names = self.lyrics.screens(); mine = (self["screens"].get(self.lyrics.name) or {}).get(kind)
        return mine if mine in names else names[0] if names else None

    def use_screens(self, **names):
        """Set which screens file a version uses, such as mp4='Screens 2', for the lyrics in use.
        Kept for each Raw Lyric File apart, so going back to other lyrics brings back what was picked for them."""
        name = self.lyrics.name
        self.set(screens={**self["screens"], name: {**{k: self.screens(k) for k in KINDS}, **names}})

    def base(self, settings):
        """What the finished files are called, without .mp4 or .zip: the project's own File name, or else the Title Format, with the {placeholders} filled in.
        What comes before a typed / or \\ is a folder. One in the song's own details, such as AC/DC, is not: it becomes a _."""
        words = {n.lower(): self[key].strip() for n, key in PLACES.items()}
        def fill(part):
            """One folder, or the file's own name. "" if there is nothing to fill in."""
            for n, word in words.items():
                # nothing to fill in: what joins it to the rest goes too, or the name starts with " - " or ends with "()"
                p = rf"\{{{n}\}}"
                if not word: part = re.sub(rf"(?i) ?\({p}\)| ?\[{p}\]|{p} - | - {p}| {p}|{p} |{p}", "", part)
            return PLACE.sub(lambda m: words.get(m[1].lower(), m[0]), part).strip()
        *folders, name = map(fill, re.split(r"[/\\]", self["file_name"].strip() or settings["title_format"]))
        return "/".join(map(safe, [*filter(None, folders), name or self.name]))

    def files(self, settings):
        """{kind: where the finished file goes}, for the kinds that are made."""
        where = settings["finished_karaoke_directory"]; folder = settings.folder(where) if where else self.folder
        return {k: folder / (self.base(settings) + {"mp4": ".mp4", "mp3g": ".zip"}[k]) for k in KINDS if self["make"] in ("both", k)}


def projects(settings):
    """Every project in the Data Directory, the most recently worked on first."""
    out = []
    for d in settings.projects.iterdir() if settings.projects.is_dir() else []:
        if (d / Project.FILE).exists() and not d.name.startswith("."):
            try: out.append(Project(d))
            except Stopped as e: log.write(f"skipped a project: {e}")
    return sorted(out, key=lambda p: -p.worked_on)


def find(settings, artist, title):
    """The project with this title and artist, or None."""
    same = lambda p: (p["artist"].strip().casefold(), p["title"].strip().casefold()) == (artist.strip().casefold(), title.strip().casefold())
    return next(filter(same, projects(settings)), None)


def check_schema(project):
    """Stop if a newer version of the app made this project."""
    if project.schema > SCHEMA: raise Stopped(f"{project.name} was made with a newer version of EZ Karaoke. Update EZ Karaoke to open it. Nothing in the project was changed.")


def upgrade(folder):
    """Upgrade the project in this folder, one schema version at a time. Only ever for a copy: if a step fails, the folder is left half done."""
    data = load(folder / Project.FILE)
    try:
        for n in range(data.get("ez_karaoke", 1), SCHEMA):
            UPGRADES[n](folder, data); data["ez_karaoke"] = n + 1
            write(folder / Project.FILE, dump(data, Project.HEAD))
        Project(folder)                                 # can it be read now?
    except Exception as e:
        log.write("an upgrade failed\n" + traceback.format_exc())
        raise Stopped(f"Cannot upgrade the project, so it was left as it was: {e}\nThe details are in {log.LOG}")


def keep(home, folder):
    """Where a project stays as it was before an upgrade: a folder with its name in KEPT, next to the projects, that isn't there yet."""
    base = home / KEPT / folder.name; to, n = base, 2
    while to.exists(): to = base.with_name(f"{base.name} {n}"); n += 1
    to.parent.mkdir(exist_ok=True); return to


def current(project):
    """The project, ready to be opened. An older one is upgraded first: that happens to a copy, which takes its place only when all of it worked.
    The project as it was is kept. Stopped if the project is newer than the app, or if the upgrade fails: then nothing in it has changed."""
    check_schema(project)
    if project.schema == SCHEMA: return project
    folder = project.folder; temp = folder.with_name(f".new-{time.time_ns()}")
    try:
        shutil.copytree(folder, temp); upgrade(temp)
        kept = keep(folder.parent, folder); os.replace(folder, kept)       # all of it or nothing: this fails if something in it is open
        try: os.replace(temp, folder)
        except OSError: os.replace(kept, folder); raise
    except (OSError, shutil.Error) as e: raise Stopped(f"Cannot upgrade the project, so it was left as it was. Is something in it open, or is the disk full?\n{e}")
    finally: shutil.rmtree(temp, ignore_errors=True)    # gone already if all went well
    log.write(f"upgraded {project.name} from schema version {project.schema} to {SCHEMA}. As it was: {kept}")
    return Project(folder)


def free_folder(settings, artist, title):
    """A folder next to the other projects that isn't there yet, named after the song:
    Artist - Title, with 2, 3 and so on behind it if that is taken. It isn't made."""
    base = settings.projects / safe(f"{artist} - {title}"); folder, n = base, 2
    while folder.exists(): folder = base.with_name(f"{base.name} {n}"); n += 1
    return folder


def new(settings, song, move, about, instead_of=None):
    """Make a project around a song file. instead_of: the project it replaces, deleted only once the song is safe."""
    settings.projects.mkdir(parents=True, exist_ok=True)
    temp = settings.projects / f".new-{time.time_ns()}"; temp.mkdir()
    target = temp / safe(song.name)
    try:
        shutil.copy2(song, target)
        if target.stat().st_size != song.stat().st_size: raise OSError("the copy isn't complete")
        Project.make(temp, song=target.name, disc_id=str(settings["default_disc_id"]), make=settings["default_build_format"], **about)
    except OSError as e:
        shutil.rmtree(temp, ignore_errors=True)
        raise Stopped(f"Cannot copy the song: {e}")
    replace(settings, instead_of, temp)
    folder = free_folder(settings, about["artist"], about["title"])
    os.replace(temp, folder)
    if move and song.exists(): 
        try: song.unlink()
        except OSError as e: log.write(f"the song was copied, but the original couldn't be removed: {e}")
    return Project(folder)


def replace(settings, old, temp):
    """Delete the project that a new one takes the place of, if there is one. If it cannot be deleted, the new one that was being made is taken away again."""
    if not old: return
    try: delete(settings, old)
    except Stopped:
        shutil.rmtree(temp, ignore_errors=True); raise


def delete(settings, project):
    """Only ever a project's folder, inside the Data Directory's projects. All of it or none of it: on Windows, while something in it is open, it stays whole.
    Read-only and locked files go too. If something is left all the same, the log says where."""
    folder = project.folder.resolve()
    if folder.parent != settings.projects.resolve() or not Project.there(folder): raise Stopped(f"{folder} is not in {settings.projects}.")
    gone = folder.with_name(f".gone-{time.time_ns()}")    # a hidden name first: that works for the whole folder or not at all
    for tries in range(4):                              # a virus scanner or a sync program may hold on to something for a moment
        try: os.replace(folder, gone); break
        except OSError as e:
            if tries == 3: raise Stopped(f"Cannot delete it. Is something in it open?\n{e}")
            time.sleep(.25)
    remove(gone)
    if gone.exists(): log.write(f"a project was deleted, but not all of it could be removed: {gone}")


def remove(folder):
    """Delete a folder, with its read-only and locked files. What cannot go stays behind, without a word."""
    for d, dirs, files in os.walk(folder):              # a read-only or locked file would stay
        for f in dirs + files:
            for unlock in (lambda x: os.chflags(x, 0), lambda x: os.chmod(x, 0o700)):       # a Mac's lock first: chmod fails on a locked file. Windows and Linux have no chflags
                try: unlock(os.path.join(d, f))
                except (OSError, AttributeError): pass
    shutil.rmtree(folder, ignore_errors=True)


def bring_in(settings, project, move, about, instead_of=None):
    """Copy or move a project into the Data Directory. An older one is upgraded on the way, before anything is replaced.
    If it's moved, the original is then kept as it was. Stopped if the project is newer than the app."""
    check_schema(project); old = project.schema != SCHEMA
    source, home = project.folder.resolve(), settings.projects.resolve()
    if source == home or source in home.parents: raise Stopped(f"{home} is inside that folder, so it cannot be copied into it.")
    home.mkdir(parents=True, exist_ok=True); temp = home / f".new-{time.time_ns()}"
    try: shutil.copytree(source, temp)
    except (OSError, shutil.Error) as e:
        shutil.rmtree(temp, ignore_errors=True)
        raise Stopped(f"Cannot copy the project: {e}")
    if old:
        try: upgrade(temp)
        except Stopped: shutil.rmtree(temp, ignore_errors=True); raise
    replace(settings, instead_of, temp)
    folder = free_folder(settings, about["artist"], about["title"]); os.replace(temp, folder)
    if move:
        try: shutil.move(source, keep(home, folder)) if old else shutil.rmtree(source)
        except OSError as e: log.write(f"the project was copied, but not all of the original could be removed: {e}")
    p = Project(folder); p.set(**about)
    return p
