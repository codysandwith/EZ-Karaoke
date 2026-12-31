"""Every editor test starts with two graphics that are only there in name, and nothing it changes in the app stays changed."""
import shutil

from ez_karaoke import drawtime, paths, project as pj
import pytest
import songs
from ez_karaoke import ui


@pytest.fixture(autouse=True)
def graphics(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "GRAPHICS", tmp_path / "graphics")
    monkeypatch.setattr(ui, "view", ui.view)     # one test puts something else there
    paths.GRAPHICS.mkdir()
    for kind in pj.KINDS:
        (paths.GRAPHICS / f"border ({kind}).png").write_bytes(b"x")


@pytest.fixture(autouse=True)
def no_program_is_left(monkeypatch):
    """The app closes the program that measures the drawing when the Karaoke Editor closes. A test just stops, so it's done here: over a hundred of them were running once."""
    helpers = []; begin = drawtime.Helper.__init__
    def made(self): begin(self); helpers.append(self)
    monkeypatch.setattr(drawtime.Helper, "__init__", made)
    yield
    for h in helpers: h.close()


@pytest.fixture(scope="session", autouse=True)
def clear_away():
    yield
    shutil.rmtree(songs.ROOM, ignore_errors=True)
