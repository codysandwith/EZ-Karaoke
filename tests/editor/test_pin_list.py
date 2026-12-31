"""The list of Pin Lyrics To: screens with the same lyrics first."""
import re

from ez_karaoke import editor, ui
import pytest
from songs import CR, ESC, Keys, head, pin, press, start, text

# the third screen has the words of Chorus1 and Chorus2, written and laid out in another way
SONG = """[screen | name Verse]
one@0:01.00 two@0:01.50

[screen | name Chorus1]
Hey,@0:05.00 don't@0:05.50 stop@0:06.00

{}@0:10.00 don’t@0:10.50
Sto|p!@0:11.00

[screen | name Bridge]
hey@0:15.00 don't@0:15.50 stop@0:16.00 now@0:16.50

[screen | name Chorus2]
_hey@0:20.00
don't@0:20.50 (stop)@0:21.00
""".replace("Sto|p!@0:11.00", "Sto@0:11.00|p!@0:11.10")


def opened(e, n, *steps):
    """Open the list on screen n and press these keys. Returns the rows as they are shown first, and the highlighted one."""
    head(e, n); e.key(CR); press(e, *["down"] * 5); k = Keys(e, CR); shown = []
    k.menu = list(steps); wait = k.wait
    def look(draw): shown.append(draw(80, 24)); return wait(draw)
    k.wait = look; editor.loop(e, k); assert all(f"{ui.GREEN}same lyrics{ui.OFF}" in l for l in shown[0] if "same lyrics" in l)
    plain = lambda l: " ".join(re.sub(r"\x1b\[[\d;]+m", "", l).split())
    rows = [l for l in shown[0] if plain(l)][1:]; return [plain(l) for l in rows], next(plain(l) for l in rows if editor.INVERT in l)


def test_matches_come_first():
    e = start(SONG.format("hey"), cards=False)
    assert opened(e, 3, ESC) == (["<None>", "Chorus1 same lyrics", "Chorus2 same lyrics", "Verse", "Bridge"], "Chorus1 same lyrics")


def test_enter_picks_the_first_match():
    e = start(SONG.format("hey"), cards=False); opened(e, 3, CR); assert "| pin Chorus1 +0:05.00 |" in text(e), text(e)


def test_another_screen_can_still_be_picked():
    e = start(SONG.format("hey"), cards=False); opened(e, 3, "down", "down", CR); assert "| pin Verse " in text(e), text(e)


def test_one_match():
    e = start(SONG.format("hey").replace("(stop)", "(stopped)"), cards=False)
    assert opened(e, 3, ESC) == (["<None>", "Chorus1 same lyrics", "Verse", "Bridge", "Chorus2"], "Chorus1 same lyrics")


def test_no_match():
    """The list is as it always was, also when a screen is nearly the same."""
    e = start(SONG.format("ho"), cards=False); before = text(e)
    assert opened(e, 3, CR) == (["<None>", "Verse", "Chorus1", "Bridge", "Chorus2"], "<None>") and text(e) == before


@pytest.mark.parametrize("first, to, rows", [
    ("hey", "Chorus2", ["<None>", "Chorus1 same lyrics", "Chorus2 same lyrics", "Verse", "Bridge"]),
    ("hey", "Bridge", ["<None>", "Chorus1 same lyrics", "Chorus2 same lyrics", "Verse", "Bridge"]),
    ("ho", "Chorus2", ["<None>", "Verse", "Chorus1", "Bridge", "Chorus2"])])
def test_a_screen_that_is_pinned(first, to, rows):
    """It starts on the screen it is pinned to, and its own words from before are compared, not the ones it shows now."""
    e = start(SONG.format(first), cards=False); pin(e, 3, to); press(e, ESC)
    got, on = opened(e, 3, ESC); assert got == rows and on.startswith(to), (got, on)
