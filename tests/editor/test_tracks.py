"""TAB in the Karaoke Editor: the original song, or the Audio Sequences."""
import re

import pytest
from ez_karaoke import editor
from songs import APP, CR, ESC, Fake, SONG, look, new, press, settings, start

V, I = "deux.ckpt/x_(Vocals).wav", "deux.ckpt/x_(Instrumental).wav"
top = lambda e: next(l for l in e.draw(140, 24) if "Orig" in l)
YELLOW = "\x1b[93m"


def song(**more):
    folder = new()
    for n in (V, I): f = folder / "stems" / n; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x"); (f.parent / "done").touch()
    return start(SONG, folder, **{"karaoke_audio": I, **more})


def test_one_or_the_other():
    e = song(); assert f"{YELLOW}Orig" in top(e) and f"{YELLOW}Seq" not in top(e) and re.search(r"1:00\.00   Orig/Seq   PAUSED", look(e))
    press(e, "\t"); assert f"{YELLOW}Seq" in top(e) and f"{YELLOW}Orig" not in top(e) and e.audio.track == [(0, e.project.folder / "stems" / I)]
    press(e, "\t"); assert f"{YELLOW}Orig" in top(e) and e.audio.track is None


def test_nothing_else_changes():
    e = song(); e.audio.playing = True; e.audio.t = 1234; e.audio.speed = 50; before = e.lyrics.read(), (e.project.folder / "project.yml").read_text(encoding="utf-8")
    press(e, "\t")
    assert (e.audio.playing, e.audio.t, e.audio.speed) == (True, 1234, 50) and before == (e.lyrics.read(), (e.project.folder / "project.yml").read_text(encoding="utf-8"))
    assert not editor.Editor(e.project, "mp4", Fake(), APP).sequenced         # it always opens on the original


def test_without_sequences_it_says_so():
    e = song(karaoke_audio=""); press(e, "\t"); assert not e.sequenced and "There are no Audio Sequences yet" in look(e)


def test_a_track_that_is_gone_or_broken():
    e = song(audio_switches=[{"from": 20, "track": "none/x.wav"}]); press(e, "\t"); assert e.sequenced and "none: x is gone. You hear the original song there." in look(e) and e.audio.track[1] == (2000, None)
    e = song()
    def broken(path): raise OSError
    e.audio.use = broken; press(e, "\t"); assert not e.sequenced and "cannot be played" in look(e)


@pytest.mark.parametrize("where", ["song", "screen", "line", "card", "shift", "downbeat"])
def test_it_works_everywhere_the_player_does(where):
    e = song()
    if where in ("screen", "line"): settings(e, 1)
    if where == "line": press(e, *["down"] * 9)
    if where == "card": e.cur = [next(r for r, x in enumerate(e.rows) if x[0] == "interlude"), 0]; press(e, CR); assert e.panel is not None
    if where == "shift": press(e, "down", "down", "s"); assert e.shifting
    if where == "downbeat": e.mark_downbeat()
    if where != "card": assert re.search(r"TAB track", look(e)), look(e)
    press(e, "\t"); assert e.sequenced and f"{YELLOW}Seq" in top(e)


def test_tab_is_last_of_the_player_keys():
    e = song(); row = next(l for l in (re.sub(r"\x1b\[[\d;]+m", "", l) for l in e.draw(80, 24)) if l.startswith("Player")); assert row.rstrip().endswith("0 restart   TAB track") and len(row.rstrip()) <= 80, row


@pytest.mark.parametrize("where", ["song", "screen", "shift", "downbeat"])
def test_the_help_can_be_read_in_80_by_24(where):
    e = song(); press(e, "\t")
    if where == "screen": settings(e, 1)
    if where == "shift": press(e, "down", "down", "s")
    if where == "downbeat": e.mark_downbeat()
    press(e, "?"); drawn = lambda: [re.sub(r"\x1b\[[\d;]+m", "", l).rstrip() for l in e.draw(80, 24)]; page = drawn(); press(e, "end"); end = drawn()
    assert len(page) <= 24 and any(l.strip() == "OK" for l in end) and any(l.strip().startswith("TAB") for l in page + end), "\n".join(end)


def test_no_tab_while_typing():
    e = song(); settings(e, 1); e.key("up"); press(e, CR); assert e.prompt; press(e, "\t", ESC); assert not e.sequenced
