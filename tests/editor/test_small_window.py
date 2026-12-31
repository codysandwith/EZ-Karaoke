"""The Karaoke Editor in the smallest window that is allowed."""
import re

from ez_karaoke import editor, ui
import pytest
from songs import CR, SONG, head, on, press, settings, start

plain = lambda e, size=ui.SMALLEST: [re.sub(r"\x1b\[[\d;]+m", "", l).rstrip() for l in e.draw(*size)]
LONG = SONG + "\n" + "\n\n".join(f"word{n}@0:{41 + n}.00 more@0:{41 + n}.50" for n in range(9)) + "\n"


@pytest.mark.parametrize(("name", "opened"), [("HELP", lambda e: None), ("SCREEN_HELP", lambda e: settings(e, 1)), ("CARD_HELP", lambda e: press(e, CR)), ("DOWNBEAT_HELP", lambda e: e.mark_downbeat()), ("SHIFT_HELP", lambda e: press(e, "down", "down", "s"))])
def test_all_of_the_help_can_be_read(name, opened):
    """By scrolling down, with OK at the end."""
    e = start(); opened(e); press(e, "?"); page = plain(e); read = page[:-1]
    for _ in range(60):
        if "▼" not in page[-1]: break
        press(e, "down"); page = plain(e); read.append(page[-2] if "▼" in page[-1] else page[-1])
    assert "▼" not in "".join(page) and any(l.strip() == "OK" for l in page) and len(page) <= ui.SMALLEST[1]
    text = " ".join(" ".join(read + page).split()); missing = [v for _, v in getattr(editor, name) if v not in text]; assert not missing, (missing, text)
    press(e, "home"); assert "▲" not in "".join(plain(e)); press(e, CR); assert not e.help


def test_help_starts_at_the_top_again():
    e = start(); press(e, "?"); plain(e); press(e, "end"); plain(e); press(e, "?"); assert "▲" not in "".join(plain(e)); press(e, CR, CR, "?"); assert "THE SONG" in "\n".join(plain(e))


def test_the_line_at_the_top_goes_on_below():
    """Between two parts of it, never within the time."""
    e = start(); e.project.data["title"] = "A song with quite a long title"; head(e, 1); press(e, CR); e.audio.speed = 50; page = plain(e)
    assert page[0] == "A song with quite a long title   MP4 and MP3+G" and " / 1:00.00   Orig/Seq   PAUSED   50% SPEED" in page[1] and "this screen, on repeat" in "\n".join(page[1:3]), page


def test_arrows_say_that_the_song_goes_on():
    e = start(LONG); up, down = (lambda: "▲" in "\n".join(plain(e))), (lambda: "▼" in "\n".join(plain(e)))
    on(e, "one"); assert down()
    on(e, "word3"); assert up() and down()
    on(e, "word8"); assert up() and not down()
    on(e, "word3"); press(e, CR); page = "\n".join(plain(e, (80, 40)))
    assert e.view == "screen" and "▲" not in page and "▼" not in page, page       # the arrow keys stay on this screen, and here all of it shows
