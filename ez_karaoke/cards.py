"""The settings of a card on screen: the same in the Karaoke Editor and in the App Settings."""
from . import lyricfile as lf, project as pj, sizes, ui
from .browse import Place, arranged, browse
from .ui import BOLD, INVERT, OFF
from .work import Stopped

NAME = 18                   # how wide the names of the settings are
# the song that a preview in the App Settings is for, as there is no project there
EXAMPLE = {"title": "Don't Stop Believin'", "artist": "Journey", "writers": "Jonathan Cain, Steve Perry, Neal Schon", "label": "Columbia", "album": "Escape", "released": "1981-07-17"}


def sizing(line):
    """How many _ and ^ in front of a line change its size. They are yellow."""
    return len(lf.marks(line))


def text_value(text, silent):
    """What the Text setting shows. silent: does the card have nothing to show at all?"""
    return lf.show_ends(text) or "(none: " + ("what's before it stays up)" if silent else "just the picture)")


def graphic_value(kind, name):
    """What the setting for a graphic shows. A graphic whose file is gone says so."""
    return pj.called(name) + ("" if name == "none" or pj.graphic(kind, name) else " (the file is missing)")


def next_graphic(settings, kind, now, by):
    """Left and Right on a graphic: the one before (by is -1) or after it, in the order that the list has them, with none first."""
    names = pj.graphics(kind); options = ["none"] + [names[i] for i in arranged([pj.imported(n) for n in names], settings["graphics_sort"])]
    return options[((options.index(now) if now in options else 0) + by) % len(options)]


def pick_graphic(keys, settings, kind, now, show, head=""):
    """The list of graphics for a card in one version (mp4 or mp3g). p shows the one that the cursor is on, with show(file).
    Returns the name of a graphic, or "none". None: ESC changes nothing."""
    names = pj.graphics(kind); options = ["none", *names]
    file = lambda i: pj.graphic(kind, options[i]) if i else None
    place = Place(options.index(now) if now in options else 0)
    while True:
        k, at = browse(keys, f"{sizes.NAMES[kind]} Graphic", [pj.called(n) for n in names], [pj.imported(n) for n in names], settings, "graphics_sort", place,
                       [pj.NONE], more=lambda i: (("p", "preview"),) if file(i) else (), use=("p", "P"), head=head)
        if k in ("\r", "\x1b"): return options[at] if k == "\r" else None
        if file(at): show(file(at))


def lines(names, values, at, width, typed=None):
    """The settings as lines for the page: the names on the left, and what they are next to them, however many lines that takes.
    at: the one that the cursor is on. typed: (text, place of the cursor in it) while that one is being typed. width: of the window."""
    out = []
    for j, (name, value) in enumerate(zip(names, values)):
        mark = INVERT if j == at else ""
        if typed and j == at: mark = BOLD; value = "\n".join(ui.special_lines(typed[0], sizing, typed[1]))
        elif name == "Text": value = "\n".join(ui.special_lines(value, sizing))
        first, *more = value.split("\n")
        # right under the first line, past the name
        for l in (f"{mark} {name:{NAME}}{OFF}  {first}", *(" " * (NAME + 3) + l for l in more)): out += ui.fold(l, width, NAME + 3)
    return out


def show(make):
    """Open the preview that make() makes in the computer's image viewer. Returns what to say."""
    try: file = make()
    except (Stopped, OSError) as e: return str(e)
    return "The preview is open in your image viewer." if ui.view(file) else f"Cannot view image. The preview is here:\n{file}"
