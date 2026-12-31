"""The help texts."""
import inspect
import re

from ez_karaoke import app, ui
from ez_karaoke.helps import HELP
from stage import CR, ESC, plain


def test_every_screen_has_a_help_text():
    used = re.findall(r'screen="([^"]+)"(?: if .*? else "([^"]+)")?', inspect.getsource(app))
    assert {n for m in used for n in m if n} == set(HELP), used


def test_without_projects_it_starts_on_a_new_one(go):
    go(app.main_menu, CR, "?Song File", ESC, ESC)      # no projects yet: starts on a new one


def test_help_opens_and_closes(go):
    go(app.main_menu, "?? help", "?", "?Help: Main", "?Welcome to EZ Karaoke", "?CTRL+Z: Undo (in the Karaoke Editor)", "!? help", CR, "3", "?Graphics Importer", "?Import New Graphic", ESC, "4", "/", "?Help: App Settings", "?Allows you to configure default settings", "?", "?Help: Main", ESC, "?Help: App Settings", ESC, "?Default Models", ESC, ESC)


def test_every_help_text_can_be_read_in_the_smallest_window():
    """All of it, by scrolling down, with OK at the end. Nothing is cut off at the side."""
    class Reader:
        def __init__(s): s.lines, s.most = [], {}
        def wait(s, draw):
            page = plain(draw(*ui.SMALLEST)).split("\n"); assert len(page) == ui.SMALLEST[1] and max(map(len, page)) < ui.SMALLEST[0], page
            rows = page[3:-2]; s.lines += rows[-1:] if s.lines else rows; s.last = page       # between the title and the keys: each press brings one more
            return "down" if "▼" in "".join(page) else ESC
    for name, text in HELP.items():
        k = Reader(); ui.tell(k, f"Help: {name}", text)
        assert len(text) > 200 and " ".join(text.split()) in " ".join(" ".join(k.lines).split()) and " OK " in "".join(k.last), (name, k.lines)
