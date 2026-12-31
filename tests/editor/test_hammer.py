"""Keys pressed at random."""
import random

from ez_karaoke import lyricfile as lf
import pytest
from ez_karaoke import editor, ui
from songs import APP, CR, ESC, NAMED, PINNED, REDO, UNDO, files, press, start, text, two


def whole(lines, width, height):
    """Instead of cutting lines off: there should be nothing to cut."""
    assert width < ui.SMALLEST[0] or max(map(ui.seen, lines)) < width and len(lines) <= height, (width, height, [l for l in lines if ui.seen(l) >= width], len(lines))
    return lines[:height]


@pytest.mark.parametrize("seed", range(80))
def test_any_keys_in_any_order(seed, monkeypatch):
    """The file stays valid, and undo gets all the way back."""
    rnd = random.Random(seed); monkeypatch.setattr(editor, "fit", whole)
    e = start(app={**APP, "minimum_title_card_time": 5, "minimum_outro_card_time": 5} if seed % 2 else APP)
    if seed % 5 > 2:
        e = start(PINNED, cards=False)
    if seed % 4 > 1:
        two(e)
        e = start(None, e.project.folder, kind=("mp4", "mp3g")[seed // 4 % 2])
    first = files(e), e.lag, e.one
    for _ in range(250):
        press(e, rnd.choice([*NAMED, " ", ",", ".", "<", ">", CR, CR, CR, ESC, "\b", UNDO, REDO, "s", "i", "i", "y", "k", "r", "c", "l", "t", "e", "a", "0", "?", "/", "+", "=", "-", "\\", "\\", "|", "-", "2", "@", "#", "[", "_", "^", "é", "b"]))
        if e.asked == "pin":
            e.pin_to(rnd.choice([None, *e.pin_choices()[0]]))
        e.asked = None
        if rnd.random() < .1:
            e.audio.t = rnd.randrange(6000)
        for size in ((80, 24), (30, 8), ui.SMALLEST):
            page = e.draw(*size)
            assert len(page) <= size[1], (size, len(page))
        rows, problems = lf.parse(text(e))
        assert not problems, (seed, problems)
        assert lf.dump(rows) == text(e) == lf.dump(e.rows), seed
        assert not e.lyrics.drift(), (seed, e.lyrics.drift())
        for name, screens in files(e)[1].items():
            rows = lf.join(files(e)[0], screens)
            assert lf.dump(lf.pinned(rows)) == lf.dump(rows), (seed, name)
        assert (e.audio.region is not None) == (e.view == "screen")
        e.done = None
    press(e, *[ESC] * 9)
    assert e.done == 0
    now = files(e), e.lag, e.one
    n = len(e.undo)
    for _ in range(n):
        e.step(True)
    assert (files(e), e.lag, e.one) == first, seed
    for _ in range(n):
        e.step(False)
    assert (files(e), e.lag, e.one) == now, seed
