"""The default Title Card and Outro Card in the App Settings: they look and work as a card in the Karaoke Editor."""
import re

from ez_karaoke import app, build, cards, editor, lyricfile as lf, paths, ui
from PIL import Image
import pytest
from stage import CR, ESC, imported, plain


class Keys:
    """Presses keys, and keeps the page that was there before each."""
    def __init__(s, *keys, size=(100, 40)): s.keys, s.size, s.raw = list(keys), size, []
    def wait(s, draw): s.raw.append(draw(*s.size)); return s.keys.pop(0)
    def draw(s, lines): pass
    @property
    def pages(s): return [plain(p) for p in s.raw]


def card(settings, *keys, which="title_card", **more):
    k = Keys(*keys, ESC, **more); app.default_card(k, settings, *next(c[1:] for c in app.CARDS if c[2] == which)); assert not k.keys; return k


def test_it_looks_like_the_one_in_the_karaoke_editor(settings, timed):
    """The same lines, for the settings that both have."""
    imported("mp4"); new = {"text": "\n^^{title}\n\n_by\n{artist}", "mp4": "pic (mp4).png", "mp3g": "gone (mp3g).png"}; settings.set(title_card=new)
    here = card(settings).raw[0]
    ed = editor.Editor(timed, "mp4", editor.Quiet(2400), settings, look=True); ed.rows.insert(0, lf.interlude(new["text"], 0, mp4=new["mp4"], mp3g=new["mp3g"], kind="title"))
    ed.cur, ed.panel = [0, 0], 0; there = ed.draw(100, 40)
    def settings_of(page): return [l.removesuffix(ui.OFF).strip() for l in page if re.search(r"Text  |Graphic for|<Blank Line>|title|artist|_.*by", l) and "Default" not in l]
    assert len(settings_of(here)) == 6 and settings_of(here) == settings_of(there), (here, there)


def test_typing(settings):
    """Right in its place, with what can be in it explained above."""
    settings.set(title_card={"text": "^^one\n_two", "mp4": "none", "mp3g": "none"})
    k = card(settings, CR, "home", "?", ESC, CR, CR, "x", ESC)
    y = lambda c: f"{ui.YELLOW}{c}{ui.OFF}"; first, typing = "\n".join(k.raw[0]), "\n".join(k.raw[1])
    assert f"{y('^')}{y('^')}one" in first and "{writers}" not in first and "{writers}" in typing and f"{y('_')} or {y('^')}" in typing, typing
    assert "Enter new line   arrows move around   ESC done" in k.pages[1] and f"{ui.INVERT}{y('_')}two" in "\n".join(k.raw[2])
    assert settings["title_card"]["text"] == "^^one\n?_two\nx"


def test_a_long_text_keeps_the_cursor_in_view(settings):
    settings.set(title_card={"text": "\n".join(f"line {n}." for n in range(40)), "mp4": "none", "mp3g": "none"})
    k = card(settings, CR, ESC, size=(80, 20))
    assert "line 39." in k.pages[1] and "line 0." not in k.pages[1]


def test_left_and_right_change_a_graphic(settings):
    imported("mp4"); k = card(settings, "right", "down", "right")
    assert settings["title_card"]["mp4"] == "pic (mp4).png" and "p preview" in k.pages[3] and "? help" in k.pages[3] and "preview" not in k.pages[0]
    card(settings, "down", "left"); assert settings["title_card"]["mp4"] == "none"


def test_the_cursor_stops_at_both_ends(settings):
    k = card(settings, "up", *["down"] * 5)
    on = lambda page: plain([l for l in page if ui.INVERT in l]).strip()
    assert on(k.raw[1]).startswith("Text") and on(k.raw[-1]).startswith("Minimum Time (s)")


def test_the_minimum_time(settings):
    """The last setting. Only Enter does something there, and each card has its own."""
    k = card(settings, *["down"] * 3, "p", "left", "right", CR, "\b", "7", CR)
    assert "preview" in k.pages[2] and "preview" not in k.pages[3] and re.search(r"Minimum Time \(s\) +5\n", k.pages[3] + "\n") and re.search(r"Minimum Time \(s\) +7\n", k.pages[-1] + "\n"), k.pages[3]
    assert (settings["minimum_title_card_time"], settings["minimum_outro_card_time"]) == (7, 5)
    card(settings, *["down"] * 3, CR, "\b", "9", ESC, which="outro_card"); assert (settings["minimum_title_card_time"], settings["minimum_outro_card_time"]) == (7, 9)


def test_an_empty_card(settings):
    settings.set(title_card={"text": "", "mp4": "none", "mp3g": "none"}); assert "(none: what's before it stays up)" in card(settings).pages[0]
    settings.set(title_card={"text": "", "mp4": "none", "mp3g": "x (mp3g).png"}); assert "(none: just the picture)" in card(settings).pages[0]


@pytest.mark.parametrize("kind, down", [("mp4", 1), ("mp3g", 2)])
def test_the_preview_shows_an_example_song(settings, monkeypatch, kind, down):
    imported("mp4", "mp3g"); seen, asked = [], []; monkeypatch.setattr(ui, "view", lambda f: seen.append(f) or True)
    was = build.example; monkeypatch.setattr(build, "example", lambda *a: asked.append(a) or was(*a))
    k = card(settings, *["down"] * down, "p", "right", "p")
    assert "Pick a graphic first." in k.pages[down + 1] and "open in your image viewer" in k.pages[-1]
    assert "Don't Stop Believin'" in asked[0][1] and "Journey" in asked[0][1] and "{" not in asked[0][1]
    picture = Image.open(seen[0]).convert("RGB"); assert picture.size == ((1280, 720) if kind == "mp4" else (1200, 864)) and len(picture.getcolors(1 << 24)) > 1
    (paths.GRAPHICS / f"pic ({kind}).png").unlink()
    assert "The graphic is gone: pic" in card(settings, *["down"] * down, "p").pages[-1]


def test_every_name_on_a_card_has_an_example(timed):
    assert set(cards.EXAMPLE) == set(timed.about()) and all(cards.EXAMPLE.values())
