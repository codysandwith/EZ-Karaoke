"""The app tests: each one gets an empty folder with settings of its own, and if it asks for one, a project that is as far along as it needs.

The projects are made with the app itself, each from the one before it, and only once: a test gets a copy.
    made        a new project, with its song
    split       the vocals are split, with two models
    backed      the backing vocals too
    lyrics      three lyric files are imported
    timed       one of them has times
    two_files   the MP4 and the MP3+G have screens of their own
    built       the MP4 and the MP3+G are there
Nothing is looked up, and no speech or vocal model runs.
"""
import json
import re
import shutil
import subprocess

from ez_karaoke import app, covers, editor, fit, lrclib, lrcred, paths, project as pj
import pytest
from ez_karaoke import setup, songinfo, speech, timing, ui
from PIL import Image
from stage import CR, ESC, imported, press, tone

LRC = "\n".join(f"[00:{a:02}.00]{w}" for a, w in ((1, "one two three"), (4, "four five six"), (7, "seven eight nine"), (10, "")))
# What the tests put something else in the place of. It's all put back after each test.
STAND_INS = ((app.log, "LOG"), (app, "LAST"), (app, "run"), (app, "view"), (paths, "GRAPHICS"), (paths, "MODELS"), (ui, "system_picker"), (ui, "view"), (lrclib, "search"), (lrcred, "search"), (fit, "find"), (songinfo, "look_up"), (covers, "search"), (covers, "cover"), (editor, "Audio"), (setup, "SETTINGS"),
             (timing, "score"), (timing, "time_words"), (timing, "find_beats"))


def enter(folder, monkeypatch):
    """From here on, the app only uses this folder. Returns its settings."""
    for module, name in STAND_INS: monkeypatch.setattr(module, name, getattr(module, name))
    monkeypatch.setitem(speech.SPEECH_MODELS["MMS_FA"], "url", (folder / "far.bin").as_uri())
    app.log.LOG, app.LAST = folder / "log.txt", folder / "last.txt"
    app.SCORES.clear()
    file = folder / "settings.yml"
    if not file.exists(): file.write_text(pj.dump({**pj.DEFAULTS, "default_disc_id": "9999"}), encoding="utf-8")
    settings = pj.Settings(file); paths.use(settings.data); return settings


# ---- stand-ins for the programs and the website
def fake_uvr(asked):
    """A UVR that has four models, and makes tones instead of splitting. asked: gets every command it was given."""
    def run(*cmd, **kw):
        if cmd[1] == "list-models": return type("R", (), {"stdout": "VR Arc (1):\n  Old One  [known]\nMDX-Net (2):\n  other.ckpt  [known]\n  becruily_deux.ckpt  [known]\nDemucs (1):\n  v4 | htdemucs\nApollo (1):\n  Not This\n"})()
        asked.append(cmd); out = cmd[cmd.index("--output") + 1]; name = cmd[cmd.index("--model") + 1]
        for part in (("Vocals", "Drums", "Bass") if "demucs" in name else ("Vocals", "Instrumental")): tone(out / f"song_({part}).wav")
    return run


def fake_times(vocals, raw, out):
    """Every line starts at its own time, or else 2 seconds after the one before it, with a word every half second."""
    words, lines = [], []
    for n, l in enumerate(raw.read_text(encoding="utf-8").splitlines()):
        m = re.match(r"\[00:(\d+).00\](.*)", l); a, ws = (int(m[1]), m[2].split()) if m else (n * 2 + 1, l.split()); lines.append([a, ws])
        words += [dict(line=n, text=w, start=a + k * .5, end=a + k * .5 + .4) for k, w in enumerate(ws)]
    out.write_text(json.dumps(dict(words=words, lines=lines)), encoding="utf-8"); return dict(words=words, lines=lines)


def fake_beats(audio, out): out.write_text(json.dumps({"beats": [i * .5 for i in range(48)]}))


# ---- the stages of a project
def make(room, settings, p):
    press(settings, app.new_project, "@Title", "=Made Up", "@Artist", "=No/body", "@Continue", ESC, args=(tone(room / "song.wav"),))


def split_it(room, settings, p):
    app.run = fake_uvr([])
    press(settings, app.project_screen, "1", CR, "?done", ESC, args=(p,))
    press(settings, app.project_screen, "1", "@Full Vocal Split Model", "@v4", "@Split Vocals", ESC, args=(p,))


def split_backing(room, settings, p):
    app.run = fake_uvr([])
    press(settings, app.project_screen, "1", "left@Include", "@Backing Vocal Split Model", "@other.ckpt", "@Split Vocals", "@Use that result", ESC, args=(p,))


def add_lyrics(room, settings, p):
    p.set(split_vocals="becruily_deux.ckpt/song_(Vocals).wav", karaoke_audio="v4 _ htdemucs/song_(Instrumental).wav")
    p.add_lyrics("mine", "one\ntwo"); p.add_lyrics("Nobody - Made Up (live)", "other words"); p.add_lyrics("Nobody - Made Up (First)", LRC)
    imported("mp4"); settings.set(outro_card={**pj.DEFAULTS["outro_card"], "mp4": "pic (mp4).png"})


def time_it(room, settings, p):
    speech.folder().mkdir(parents=True, exist_ok=True); (speech.folder() / "model.pt").write_bytes(b"x")
    timing.time_words, timing.find_beats = fake_times, fake_beats
    press(settings, app.project_screen, "3", "@Auto-time", "?Karaoke Editor", ESC, args=(p,))


def copy_screens(room, settings, p): p.lyrics.copy_screens("Screens 1"); p.use_screens(mp3g="Screens 2")


def build_it(room, settings, p):
    """The first word is 1 second in: silence is added, the count-in is heard, and the outro has no time either."""
    p.set(writers="Me & You", label="", disc_id="0007", colors={"background": "1 2 6", "unsung": "15 15 15", "sung": "15 8 0"})
    w, s = p.lyrics.read()
    one = s["Screens 1"].replace("count 4 beats", "count 4 beats | sound click").replace("three\nfour", "three\n\n_four")
    p.lyrics.save(w.replace("nine@0:08.00", "nine@0:22.50").replace("@0:15.99", "@0:23.00"), {"Screens 1": one, "Screens 2": s["Screens 2"]})
    w = re.sub(r"(Copyright.n\{label\})@[\d:.]+", r"\1@0:23.00", p.lyrics.words.read_text(encoding="utf-8")); p.lyrics.words.write_text(w, encoding="utf-8")
    press(settings, app.project_screen, "8", "?The downbeat isn't set", "?of silence at the start", "?of silence at the end", "?Title Card configured minimum      5.0 s", "?Count-in, 4 beats", "?Covered by the song's own intro", "?Outro Card configured minimum      5.0 s", "?MP4 / MP3+G / Both", "@Format", "left", "left", "left", "!.zip", CR, CR, "right",
          "@Make Karaoke", "?Done", "?.zip", CR, ESC, args=(p,))


STAGES = [("made", make), ("split", split_it), ("backed", split_backing), ("lyrics", add_lyrics), ("timed", time_it), ("two_files", copy_screens), ("built", build_it)]


@pytest.fixture(scope="session")
def shelf(tmp_path_factory):
    """shelf(stage) gives a folder with a project that is that far along. Look, don't touch: every test after this one gets the same."""
    top, there = tmp_path_factory.mktemp("stages"), {}
    def get(at):
        name, step = STAGES[at]
        if name not in there:
            folder = top / name
            if at: shutil.copytree(get(at - 1), folder, dirs_exist_ok=True)
            else: folder.mkdir(exist_ok=True)
            with pytest.MonkeyPatch.context() as monkeypatch:
                settings = enter(folder, monkeypatch); step(folder, settings, next(iter(pj.projects(settings)), None))
            there[name] = folder
        return there[name]
    yield lambda name: get([n for n, _ in STAGES].index(name))
    shutil.rmtree(top, ignore_errors=True)


@pytest.fixture
def room(request, tmp_path):
    """The folder of this test, with a copy of the project it asked for. It goes away after the test: together they would be gigabytes."""
    wanted = [n for n, _ in STAGES if n in request.fixturenames]
    if wanted: shutil.copytree(request.getfixturevalue("shelf")(wanted[-1]), tmp_path, dirs_exist_ok=True)
    yield tmp_path
    shutil.rmtree(tmp_path, ignore_errors=True)


@pytest.fixture(autouse=True)
def settings(room, monkeypatch): return enter(room, monkeypatch)


def stage(name):
    """The fixture for one stage: the project."""
    @pytest.fixture(name=name)
    def project(settings): return pj.projects(settings)[0]
    return project


made, split, backed, lyrics, timed, two_files, built = (stage(n) for n, _ in STAGES)


def pytest_collection_modifyitems(items):
    """All tests with a built project go to the same worker: building takes a few seconds, and this way it happens only once."""
    for item in items:
        if "built" in getattr(item, "fixturenames", ()): item.add_marker(pytest.mark.xdist_group("built"))


# ---- what a test works with
@pytest.fixture
def go(settings):
    """go(screen, *keys, args=()): see Script."""
    return lambda act, *steps, args=(): press(settings, act, *steps, args=args)


@pytest.fixture
def reload(settings): return lambda: pj.Settings(settings.path)


@pytest.fixture
def picks():
    """picks(*paths): what the system's file picker gives, one after the other."""
    def picks(*those): left = iter(map(str, those)); ui.system_picker = lambda title, kind, start: next(left)
    return picks


@pytest.fixture
def uvr():
    """A stand-in for UVR. Gives the list of what it was asked."""
    asked = []; app.run = fake_uvr(asked); return asked


@pytest.fixture
def database():
    """A stand-in for the lyrics databases, and for the test of how well the lyrics fit. lrc.red has the same song as lrclib.net, with a time for every word, and another one without."""
    timed = dict(lines=[[1, ["one", "two"]], [4, []], [4, ["three"]]], words=[dict(line=0, text="one", start=1, end=1.4), dict(line=0, text="two", start=1.5, end=2), dict(line=2, text="three", start=4, end=5)])
    lrcred.search = lambda t, a, n, album: [] if t == "Nope" else [dict(id="A", album="Red", title="Made Up", artist="Nobody", length=24, timed=True, text="[0:01.00]one two\n[0:04.00]\n[0:04.00]three", words=timed), dict(id="B", album="", title="Made Up (demo)", artist="Nobody", length=24, timed=True, text=LRC, words=None)]
    lrclib.search = lambda t, a, n, album: [] if t == "Nope" else [dict(id=1, album="First", title="Made Up", artist="Nobody", length=24, timed=True, text=LRC), dict(id=2, album="", title="Made Up (live)", artist="Nobody", length=90, timed=False, text="other words")]
    timing.score = lambda vocals, raw, stop: 83.2


@pytest.fixture
def speech_model(room):
    """A stand-in for the speech model, which can be downloaded."""
    (room / "far.bin").write_bytes(b"x" * 3_000_000); timing.time_words, timing.find_beats = fake_times, fake_beats


@pytest.fixture
def song(room): return room / "song.wav" if (room / "song.wav").exists() else tone(room / "song.wav")


def tag(file, to, **tags):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", file, *(x for k, v in tags.items() for x in ("-metadata", f"{k}={v}")), to], check=True); return to


@pytest.fixture
def tagged(song, room): return tag(song, room / "tagged.flac", title="From Tags", artist="Tagger")


@pytest.fixture
def both(song, room):
    """A song with every tag but the year."""
    return tag(song, room / "both.flac", title="From Tags", artist="Tagger", composer="One;Two", album="Al", publisher="Pub")


@pytest.fixture
def picture(room): Image.new("RGB", (320, 180), (200, 30, 30)).save(room / "pic.png"); return room / "pic.png"


@pytest.fixture
def other(room):
    """Another picture with the same name."""
    (room / "another").mkdir(); Image.new("RGB", (1280, 720), (0, 200, 0)).save(room / "another" / "pic.png"); return room / "another" / "pic.png"
