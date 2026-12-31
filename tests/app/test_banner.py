"""The banner at the top of the main menu."""
import re

from ez_karaoke import app, ui
from ez_karaoke.paths import BANNER, VERSION
import pytest
from stage import ESC, plain

TITLE = f"EZ Karaoke {VERSION}"
WIDE = max(map(len, BANNER.read_text(encoding="utf-8").splitlines()))


def menu(settings, width, height):
    """The main menu in a window of this size, as lines."""
    class Reader:
        def wait(s, draw): s.page = ui.fit(draw(width, height), width, height); return ESC
    k = Reader(); app.main_menu(k, settings); return plain(k.page).split("\n")


@pytest.mark.parametrize(("width", "height"), [(80, 24), (WIDE + 1, 24), (140, 60)])
def test_all_of_it_shows(settings, width, height):
    """Its letters stay in line, the version is right below it, at its right end, and the whole menu still fits."""
    page = menu(settings, width, height); lines = BANNER.read_text(encoding="utf-8").splitlines(); left = " " * ((width - max(map(len, lines))) // 2)
    assert page[1:1 + len(lines)] == [left + l for l in lines] and page[1 + len(lines)] == left + VERSION.rjust(WIDE) and f"{ui.YELLOW}{VERSION}{ui.OFF}" in app.banner()[-1], "\n".join(page)
    assert len(page) == height and all(any(name in l for l in page) for name in ("Create new project", "Quit", "help")) and TITLE not in "\n".join(page), "\n".join(page)


@pytest.mark.parametrize(("width", "height"), [(WIDE, 24), (80, 14)])
def test_a_small_window_has_a_plain_title(settings, width, height):
    page = "\n".join(menu(settings, width, height)); assert TITLE in page and "█" not in page and "Quit" in page, page


@pytest.mark.parametrize("inside", [None, b"", b"\n\n", b"\xff\xfe"], ids=["no file", "empty", "blank", "not text"])
def test_without_a_banner_there_is_a_plain_title(settings, monkeypatch, tmp_path, inside):
    file = tmp_path / "banner.txt"; monkeypatch.setattr(app, "BANNER", file)
    if inside is not None: file.write_bytes(inside)
    assert app.banner() == [] and TITLE in "\n".join(menu(settings, 80, 24))


def test_the_letters_and_their_shadow_have_colors_of_their_own():
    page = "".join(app.banner()); assert app.LETTERS != app.SHADOW
    assert set("".join(re.findall(re.escape(app.LETTERS) + r"([^\x1b]+)", page))) == {"█"} and set("".join(re.findall(re.escape(app.SHADOW) + r"([^\x1b]+)", page))) == set("╔╗╚╝═║")


def test_other_screens_keep_their_title():
    assert "Colors" in plain(ui.page(80, 24, "Colors", ["x"], ()))
