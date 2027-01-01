"""What the editor tests share: made-up songs, pretend audio, and short ways to press keys and to read the page."""
import json
import re
import tempfile
from pathlib import Path

from ez_karaoke import drawtime, editor, lyricfile as lf, paths, project as pj
import yaml
from PIL import Image

ROOM = Path(tempfile.mkdtemp())     # everything the tests write goes in here; conftest.py clears it away

NAMES = "Made Up\n\nIn the style of\n\nNobody"
CARD = {"text": NAMES, "mp4": "border (mp4).png", "mp3g": "border (mp3g).png"}
APP = {**json.loads(json.dumps(pj.DEFAULTS)), "title_card": CARD, "minimum_title_card_time": 0, "minimum_outro_card_time": 0}
EARLY = {**APP, "minimum_title_card_time": 5, "minimum_outro_card_time": 5}
FIVE = {**APP, "minimum_title_card_time": 5}

SONG = """one@0:10.00 two@0:10.50 three@0:11.00
four@0:12.00 five@0:12.50

six@0:14.00 se@0:14.50|ven@0:14.80 eight@0:15.00

nine@0:40.00 ten@0:40.50
"""

PINNED = """[screen | name Chorus1]
la@0:10.00 di@0:10.50|da@0:10.80
^doo@0:11.00 wop@0:11.50

verse@0:14.00 one@0:14.50

[screen | pin Chorus1 +0:10.00 | before la@0:20.10 la@0:20.60%0Aold@0:21.00]
la@0:20.00 di@0:20.50|da@0:20.80
^doo@0:21.00 wop@0:21.50

[Mid@0:23.00]

[screen | name Bridge]
here@0:25.00 we@0:25.50 go@0:26.00

[screen | pin Chorus1 +0:30.00]
la@0:40.00 di@0:40.50|da@0:40.80
^doo@0:41.00 wop@0:41.50
"""

LA = """[screen | name Chorus1]
la@0:10.00 di@0:10.50|da@0:10.80
^doo@0:11.00

verse@0:14.00

la@0:20.10 dida@0:20.60 oh@0:21.00 oh@0:21.50

end@0:30.00
"""

SHIFTY = """[Start@0:00.00]

one@0:10.00 two@0:10.50
three@0:12.00 four@0:12.50

[Break@0:15.00 | until 0:18.00]

[screen | appears 0:19.00]
five@0:20.00 six@0:20.50

[screen | appears 0:29.00]
seven@0:30.00 eight@0:30.50
"""

CUT = "[screen | name Verse]\nva@0:10.00 vb@0:11.00 vc@0:12.00\n\n[screen | name Chorus]\nca@0:20.00 cb@0:21.00 cc@0:22.00 cd@0:23.00\n\nmid@0:30.00\n\nca@0:40.00 cb@0:41.00 cc@0:42.00 cd@0:42.40\n\nva@0:42.50 vb@0:43.50 vc@0:44.50\n\nend@0:50.00\n"
PIN_FIRST = "[screen | pin Late -0:10.00]\nla@0:10.00 la@0:10.50\n\nmid@0:15.00\n\n[screen | name Late]\nla@0:20.00 la@0:20.50\n"
TITLE = "[Hi@0:00.00 | title | mp3g noise (mp3g).png]\n\n"

SUNG, UNSUNG = (editor.paint("", pj.rgb(APP["colors"][k], "")) for k in ("sung", "unsung"))

class Fake:
    length = 6000
    def __init__(s): s.t, s.playing, s.region, s.speed = 0, False, None, 100
    def set_speed(s, p): s.speed = p
    def position(s): return s.t
    def play(s): s.playing = True
    def pause(s): s.playing = False
    def seek(s, c, earlier=False): s.t, s.earlier = c, earlier
    def loop(s, a, b=None): s.region = None if a is None else (a, b)
    def hear(s, note, volume=100): s.heard = [*getattr(s, "heard", []), note]; s.loud = volume
    def extras(s, *what): s.extra = what
    def ended(s): return False
    track = None
    def use(s, path, fades=None): s.track, s.fades = path, fades

def new(): return Path(tempfile.mkdtemp(dir=ROOM))
def put(folder, text):                                  # a whole song as one text -> words.txt and the screens file
    words, screens = lf.split(lf.parse(text)[0]); at = folder / "lyrics" / "Made Up"; (at / "screens").mkdir(parents=True, exist_ok=True)
    (at / "raw.txt").write_text("raw"); (at / "words.txt").write_text(words, encoding="utf-8"); (at / "screens" / "Screens 1.txt").write_text(screens, encoding="utf-8")
def start(text=SONG, folder=None, app=APP, kind="mp4", cards=True, **more):
    """text: without cards, so it gets the ones the Auto-timer would add; unless cards is off."""
    folder = folder or new()
    if text: put(folder, lf.dump(lf.place_cards(lf.parse(text)[0], CARD, None, 6000)) if cards else text)
    if not (folder / "project.yml").exists() or more:
        pj.Project.make(folder, title="Made Up", artist="Nobody", raw_lyric_file="Made Up", **more)
    return editor.Editor(pj.Project(folder), kind, Fake(), app)
def with_beats(): return beats(new())
def setting(folder, key): return yaml.safe_load((folder / "project.yml").read_text(encoding="utf-8"))[key]
def beats(folder): (folder / "beats.json").write_text(json.dumps({"beats": [i * .5 for i in range(130)]})); return folder

NAMED = ("left", "right", "up", "down", "home", "end", "del", "shift+left", "shift+right", "media play", "media stop", "media next", "media previous")
UNDO, REDO, ESC, CR = "\x1a", "\x19", "\x1b", "\r"
def press(e, *keys):
    for k in keys:
        if len(k) > 1 and k not in NAMED:
            for c in k: e.key(c)
        else: e.key(k)
def text(e): return lf.dump(lf.join(*(lambda w, s: (w, s[e.name]))(*e.lyrics.read())))
def word(e): return e.text_of(e.cur), e.when(e.cur)
def pause_at(e, t):
    e.audio.playing = True; e.audio.t = t; e.key(" ")
def line(e, first, p=0):                                # open the line that starts with this word, with piece p picked
    e.cur = next([r, 0] for r, x in enumerate(e.rows) if x[0] == "line" and e.pieces(r)[0][0] == first); e.moved = True
    e.key(CR); assert e.view == "screen"; press(e, *["right"] * p); return e
def head(e, n):
    if e.view == "screen": e.close_screen()
    e.cur, e.moved, e.panel = [lf.screens(e.rows)[0][n - 1][0], -1], True, None
def settings(e, n): head(e, n); e.key(CR); assert lit(e).strip() == "Name"; e.key("down")
look = lambda e: re.sub(r"\x1b\[[\d;]+m", "", "\n".join(e.draw(140, 60)))
def lit(e): return re.sub(r"\x1b\[[\d;]+m", "", "".join(re.findall(r"\x1b\[7m.*?\x1b\[0m", "\n".join(e.draw(140, 60)))))
def color(e, w): return re.findall(r"\x1b\[[\d;]+m", next(l for l in e.draw(140, 60) if re.search(rf"m{w}\x1b", l)).split(w)[0])[-1]
SHOWS = "Made Up / In the style of / Nobody"

def files(e): w, s = e.lyrics.read(); return w, s
def two(e):                                             # the MP3+G gets screens of its own
    e.lyrics.copy_screens("Screens 1"); e.project.use_screens(mp3g="Screens 2")


def pin(e, n, name): head(e, n); e.key(CR); press(e, *["down"] * 5, CR); assert e.asked == "pin", e.message; e.asked = None; e.pin_to(name)
def on(e, first, n=0):                                  # the cursor on the nth line that starts with this word, in the whole song
    e.cur = [[r, 0] for r, x in enumerate(e.rows) if x[0] == "line" and e.pieces(r)[0][0] == first][n]; e.moved = True; return e
shifty = lambda: start(SHIFTY, cards=False)
def held(text, first, by):
    rows = lf.parse(text)[0]; why = lf.shift_settings(rows, first, by); return why or lf.dump(rows)
when = lambda e: [e.get(h) for h in e.words()]
def moved(e, was): return [b - a for a, b in zip(was, when(e))]
def fixed(e, n, name): pin(e, n, name); e.close_screen(); return e


class Keys:
    """Keys for editor.loop(), the real loop. k: pressed in the song, then it ends. menu: pressed in a drop-down, whose pages are kept in pages."""
    def __init__(s, e, *k): s.e, s.k, s.pages = e, list(k), []
    def get(s): return s.k.pop(0) if s.k else None
    def draw(s, page): s.e.done = None if s.k else 1
    def wait(s, draw): s.pages.append(re.sub(r"\x1b\[[\d;]+m", "", "\n".join(draw(80, 24)))); return s.menu.pop(0)


def noise():
    """A graphic that takes long to draw."""
    Image.effect_noise((300, 216), 90).convert("RGBA").save(paths.GRAPHICS / "noise (mp3g).png")
def slow(text, **more):
    e = start(text, cards=False, **more); e.drawn()
    def red():                                          # what's wrong, without waiting for the second program
        e.measure = drawtime.measure; out = {k: w for k, (_, w) in e.drawn().items()}; e.measure = e.helper.get; return out
    return e, red
def big(at): return "\n".join(" ".join(f"something{i}{j}@0:{at + i:02}.{j}0" for j in range(4)) for i in range(5)) + "\n"
def sure(text, app=FIVE, **more):                       # with the drawing times there at once
    e = start(text, cards=False, app=app, **more); e.measure = drawtime.measure; e.timing(); return e
