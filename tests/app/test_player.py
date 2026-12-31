"""The sound in the Karaoke Editor."""
from ez_karaoke import editor
import numpy as np
import pytest
import soundfile as sf
from stage import LONG


def test_extra_sounds_and_silence(song):
    """The same tune at another speed or volume isn't a change; the player's sums."""
    a = editor.Audio(song, volume=50)
    a.extras(500, 100, [(-1, "click"), (.5, "stick")])
    assert len(a.data) == (LONG + 6) * editor.RATE and a.length == LONG * 100
    a.seek(-500)
    assert a.position() == -500 and a.frame == 0
    a.extras(200, 0, [])
    assert a.position() == -200
    a.seek(1000)
    assert a.position() == 1000 and a.frame == 12 * editor.RATE


def test_volume_and_loop(song):
    a = editor.Audio(song, volume=50)
    a.extras(200, 0, [])
    a.seek(1000)
    out = np.zeros((480, 2), "int16")
    a.fill(out, 480, type("W", (), {"outputBufferDacTime": 0}), None)
    assert abs(int(abs(out).max()) - int(abs(a.song).max() * .5)) < 200
    a.loop(100, 200)
    assert a.at(100) == a.frame


def test_silence_before_a_later_start(song):
    """The added silence is played in place of what the song has there, unless that is asked for. Nothing else moves."""
    a = editor.Audio(song); R = editor.RATE; loud = lambda c, n=40: int(abs(a.data[a.at(c):a.at(c + n)]).max())
    a.extras(300, 0, [(8, "click")], 1000)
    assert a.at(0) == 0 and len(a.data) == len(a.song) and not loud(705) and loud(800) and not loud(950) and loud(1000) and loud(600)
    a.seek(750, True)
    assert (a.data[7 * R:10 * R] == a.song[7 * R:10 * R]).all() and a.position() == 750
    a.extras(400, 0, [], 1000)
    assert loud(650)
    a.seek(600)
    assert not loud(600, 400) and a.position() == 600
    a.extras(300, 0, [], 100)                           # more silence than there is song before it
    assert a.at(0) == 2 * R and not loud(-200, 300) and loud(100)
    a.extras(0, 0, [], 1000)
    a.seek(500, True); assert loud(500)


def test_another_track(song, tmp_path):
    """It takes over at the same spot, with the same silence and clicks, and it is as long as the original, whatever the file is."""
    quiet = tmp_path / "quiet.wav"; sf.write(quiet, np.zeros((44100 * 3, 1)), 44100)
    a = editor.Audio(song); a.extras(500, 100, [(1, "click")]); a.seek(1000); a.loop(900, 1100); a.speed = 50
    data, length, frame = a.data, a.length, a.frame; stream = a.stream
    a.use(quiet)
    assert len(a.data) == len(data) and (a.length, a.frame, a.region, a.speed, a.stream) == (length, frame, (900, 1100), 50, stream)
    loud = np.flatnonzero(abs(a.data).max(1) > 3000); assert abs(loud[0] - a.at(100)) < 100 and loud[-1] < a.at(130), "only the click is left"
    a.extras(300, 0, []); assert not a.data.any() and a.position() == 1000
    a.use(None); assert (a.data[a.at(0):] == a.tracks[None]).all() and a.data.any()


def test_a_track_that_cannot_be_read(song, tmp_path):
    a = editor.Audio(song); bad = tmp_path / "bad.wav"; bad.write_bytes(b"no"); before = a.data
    with pytest.raises(OSError): a.use(bad)
    assert a.data is before


# ---- a split can be louder than a file for the speakers can hold: its peaks were cut off
def wave(path, loud, rate=44100): sf.write(path, (np.sin(np.arange(rate * 6) * .05) * loud)[:, None].repeat(2, 1), rate, subtype="FLOAT"); return path
flat = lambda a: int((abs(a.song.astype(int)) >= 32767).sum())
top = lambda a: abs(a.song.astype(int)).max() / 32768


def test_nothing_is_cut_off_and_all_tracks_are_turned_down_the_same(tmp_path):
    song, music, vocals = wave(tmp_path / "song.wav", .8), wave(tmp_path / "music.wav", 1.6), wave(tmp_path / "vocals.wav", .4)
    a = editor.Audio(song, others=[music, vocals]); tops = [top(a)]
    for path in (music, vocals): a.use(path); assert not flat(a), path; tops.append(top(a))
    assert tops == pytest.approx([.5, 1, .25], abs=.02)            # how loud they are next to each other stays
    a.use(None); assert top(a) == pytest.approx(.5, abs=.02)


def test_the_song_itself_can_be_too_loud(tmp_path):
    a = editor.Audio(wave(tmp_path / "song.wav", 1.5)); assert not flat(a) and top(a) == pytest.approx(1, abs=.02)


def test_nothing_is_turned_down_without_a_reason(tmp_path):
    song = wave(tmp_path / "song.wav", .8); bad = tmp_path / "bad.wav"; bad.write_bytes(b"no")
    assert top(editor.Audio(song, others=[wave(tmp_path / "b.wav", .9), bad, tmp_path / "gone.wav"])) == pytest.approx(.8, abs=.02)


def test_the_clicks_are_turned_down_along(tmp_path):
    """As in the finished file, where the whole song is turned down with the clicks in it."""
    song = tmp_path / "song.wav"; sf.write(song, np.zeros((44100 * 6, 2)), 44100); loud = wave(tmp_path / "loud.wav", 2)
    a = editor.Audio(song, others=[loud]); a.extras(0, 0, [(1, "click")]); assert abs(a.data.astype(int)).max() / 32768 == pytest.approx(.25, abs=.02)


def test_the_editor_looks_at_all_the_splits(monkeypatch, tmp_path):
    seen = {}; project = type("P", (), {"song": "song", "stems": lambda s: ["a/x.wav"], "stem": lambda s, n: tmp_path / n})()
    monkeypatch.setattr(editor, "Audio", lambda *a, **k: seen.update(k)); monkeypatch.setattr(editor.ui, "busy", lambda *a: None)
    monkeypatch.setattr(editor, "Editor", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt): editor.preview(None, project, "mp4", {"audio_device": "", "master_volume": 100})
    assert seen["others"] == [tmp_path / "a/x.wav"]


def test_a_song_that_ends_earlier(song):
    """The player stops where the finished song does, also with other vocals and with silence before it."""
    a = editor.Audio(song); whole = a.data.copy(); a.extras(200, 100, [], 0, 1000); R = editor.RATE
    assert len(a.data) == 13 * R and (a.data[2 * R:int(11.97 * R)] == whole[:int(9.97 * R)]).all() and not a.data[12 * R:].any() and a.data.dtype == whole.dtype
    a.extras(0, 0, [], 0, 1000); assert len(a.data) == 10 * R
    a.extras(0, 0, [], 0, a.length); assert (a.data == whole).all()


def test_the_karaoke_with_its_switches(song, tmp_path):
    """The song, then a split from 5 s on, then the song again, with the same silence and clicks."""
    quiet = tmp_path / "quiet.wav"; sf.write(quiet, np.zeros((44100 * LONG, 2)), 44100); R = editor.RATE
    a = editor.Audio(song); a.extras(200, 0, [(1, "click")]); before = a.data; a.use([(0, None), (500, quiet), (1000, None)])
    assert len(a.data) == len(before) and (a.data[:int(6.9 * R)] == before[:int(6.9 * R)]).all() and not a.data[int(7.1 * R):int(11.9 * R)].any() and (a.data[int(12.1 * R):] == before[int(12.1 * R):]).all()
    joined = a.data
    with pytest.raises(OSError): a.use([(0, None), (500, tmp_path / "none.wav")])
    assert a.data is joined
