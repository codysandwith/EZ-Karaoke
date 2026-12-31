"""The update in the main menu, and its screen."""
import threading

import pytest
from ez_karaoke import app, ui, update
from ez_karaoke.paths import VERSION
from ez_karaoke.work import Stopped
from stage import CR, ESC, Script, plain, press

LONG = "\n".join(f"- line {n}" for n in range(60))


class Found:
    """A check that has its answer already, or gets it later."""
    def __init__(s, notes="- better\n- faster", more=(), later=False): s.new = update.Release("9.0.0", "", 2 * 2 ** 20, "", [("9.0.0", notes), *more]); s.found = None if later else s.new


class At(str):
    """A key that does something first."""
    def __new__(cls, key, act): self = super().__new__(cls, key); self.act = act; return self


def marked(lines): return plain([l for l in lines if ui.INVERT in l]).strip()


class Watch(Script):
    """Keeps which option had the cursor at every key, in a normal window."""
    def __init__(s, *steps): super().__init__(*steps); s.on, s.pages = [], []
    def wait(s, draw): k = super().wait(draw); page = draw(100, 30); s.on.append(marked(page)); s.pages.append(plain(page)); return k


def menu(settings, check, *steps): k = Watch(*steps); app.main_menu(k, settings, check); assert not k.steps, k.steps; return k


# ---- the main menu
def test_it_comes_first_and_is_selected(settings, made):
    k = menu(settings, Found(), ESC); assert k.on == ["1. Update to 9.0.0"]
    assert "2. Create new project" in k.pages[0] and "6. Quit" in k.pages[0]


def test_it_is_yellow(settings):
    class Reader:
        def wait(s, draw): s.page = "\n".join(draw(100, 30)); return ESC
    k = Reader(); app.main_menu(k, settings, Found()); assert f"{ui.YELLOW}{ui.INVERT} 1. Update to 9.0.0 " in k.page


def test_without_one_nothing_is_different(settings):
    assert menu(settings, Found(later=True), ESC).pages == menu(settings, None, ESC).pages


def test_an_answer_before_any_key_moves_the_cursor_there(settings, made):
    check = Found(later=True); seen = []
    class Reader:
        def wait(s, draw): seen.append(marked(draw(100, 30))); check.found = check.new; seen.append(marked(draw(100, 30))); return ESC
    app.main_menu(Reader(), settings, check); assert seen == ["2. Continue existing project", "1. Update to 9.0.0"]


def test_an_answer_after_a_key_leaves_the_cursor_where_it_is(settings, made):
    check = Found(later=True); k = menu(settings, check, "down", At("down", lambda: None), At("down", lambda: setattr(check, "found", check.new)), "up", ESC)
    assert k.on == ["2. Continue existing project", "3. Graphics Importer", "5. Settings", "6. Quit", "5. Settings"]


def test_an_answer_while_on_another_screen(settings, made):
    check = Found(later=True); k = menu(settings, check, "@Settings", At(ESC, lambda: setattr(check, "found", check.new)), "up", "@Quit"); assert "5. Settings" in k.on


def test_every_option_does_what_it_says(settings):
    menu(settings, Found(), "@Update to", "?Update EZ Karaoke", ESC, "@Settings", "?Data Directory", ESC, "1", "?Update EZ Karaoke", ESC, "@Quit")


# ---- the screen
def test_what_it_shows(settings):
    press(settings, lambda k, s: app.update_screen(k, Found().new), f"?You have        {VERSION}", "?New version     9.0.0", "?Download size   2.0 MB", "!better", "@What's new", "?- better", "?Download Now", CR, "!better", "?", "?you keep the version you have", ESC, "?Download size", ESC)


def test_the_notes_of_more_than_one_version(settings):
    press(settings, lambda k, s: app.update_screen(k, Found(more=[("8.0.0", "")]).new), "@What's new", "?9.0.0 - better - faster 8.0.0 There are no notes about this version.", ESC)


def test_long_notes_can_be_read_all_the_way(settings):
    """Down goes through them before it gets to Download Now, and Up goes all the way back."""
    seen, on = set(), []
    class Reader:
        keys = [CR, *["down"] * 80, *["up"] * 80, ESC]
        def wait(s, draw): page = draw(80, 24); text = plain(page); seen.update(n for n in range(60) if f"- line {n}\n" in text + "\n" or f"- line {n} " in text); on.append(marked(page)); return s.keys.pop(0)
    app.update_screen(Reader(), Found(LONG).new); assert seen == set(range(60))
    assert (on[0], on[-1]) == ("What's new ►", "What's new ▼"), on
    assert "Download Now" in on[:82] and on[:82].index("Download Now") > 40, on


# ---- downloading
def fetching(monkeypatch, act): monkeypatch.setattr(update, "fetch", act)


def test_the_download_ends_the_app_with_the_code_for_a_swap(settings, monkeypatch):
    fetching(monkeypatch, lambda new, tell, stop: tell(new.size))
    with pytest.raises(SystemExit) as e: press(settings, lambda k, s: app.update_screen(k, Found().new), "@Download Now")
    assert e.value.code == 77


def test_the_progress_and_stopping_it(settings, monkeypatch):
    """ESC goes back to the screen, and nothing has changed."""
    stopped = threading.Event(); pages = []
    def act(new, tell, stop): tell(new.size // 4); stop.wait(20); stopped.set(); raise KeyboardInterrupt
    class Reader(Script):
        def draw(s, lines): pages.append(plain(lines))
        def get(s): return ESC if "25%" in pages[-1] else None
    fetching(monkeypatch, act); k = Reader("@Download Now", "?Download Now", ESC); app.update_screen(k, Found().new)
    assert not k.steps and stopped.wait(20) and "Downloading version 9.0.0..." in pages[-1] and "█" * 10 + "░" * 30 + "   25%   0.5 of 2.0 MB" in pages[-1], pages[-1]


def test_a_failed_download_says_why_and_the_app_goes_on(settings, monkeypatch):
    def act(*_): raise Stopped("The download was damaged on the way.")
    fetching(monkeypatch, act); menu(settings, Found(), "@Update to", "@Download Now", "?damaged on the way", CR, "?Create new project", ESC)
