"""The Pitch Pipe: a note at the very start of the video, for the first word."""
import re

import numpy as np
import pytest
import soundfile as sf
from ez_karaoke import build, editor, lyricfile as lf, pitch, sounds
from songs import APP, CR, FIVE, UNDO, lit, look, press, start, text

RATE = 44100
C4 = 60
hz = lambda note: 440 * 2 ** ((note - 69) / 12)
SONG = "[Hi@0:00.00 | pitch G#3]\n\none@0:10.00 two@0:10.50\n"


def sing(file, *parts):
    """A file with, one after the other, (seconds, note or None for silence): with overtones, like a voice."""
    file.parent.mkdir(parents=True, exist_ok=True); out = []
    for long, note in parts:
        t = np.arange(int(long * RATE)) / RATE; out.append(sum(np.sin(2 * np.pi * hz(note) * k * t) / k for k in (1, 2, 3)) * .15 if note else np.zeros(len(t)))
    sf.write(file, np.concatenate(out)[:, None].repeat(2, 1), RATE); return file


def track(e, name, key, *parts):
    """Give the project a stem that sounds like this."""
    sing(e.project.folder / "stems" / "m" / name, *parts); e.project.set(**{key: f"m/{name}"}); return e


def on_pitch(e): press(e, CR, *["down"] * 5); assert lit(e).strip() == "Pitch Pipe", lit(e); return e
def note(e): return next(r[3]["pitch"] for r in e.rows if r[0] == "interlude")


# ---- the notes
def test_every_recording_sounds_the_note_it_is_named_after():
    assert len(pitch.RECORDED) == 13
    for n, f in pitch.RECORDED.items():
        x, rate = sf.read(f); x = x[rate // 4:rate * 5 // 4]; loud = abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 18)); real = np.flatnonzero(loud > .05 * loud.max())
        low = real[real < real[0] * 1.03]; heard = 69 + 12 * np.log2(low[np.argmax(loud[low])] * rate / (1 << 18) / 440)      # the lowest one that is really there, not an overtone
        assert abs(heard - n) < .1, (f.name, heard)


@pytest.mark.parametrize("rate", [44100, 48000])
def test_every_note_can_be_played(rate):
    """All just as loud and as long, with no tick at the end, and no further from a recording than two semitones."""
    for n in lf.NOTE_RANGE:
        x = sounds.make(f"pitch {lf.note_name(n)}", rate); p = pitch.played(n)
        assert len(x) == round(pitch.LONG * rate) and np.sqrt((x ** 2).mean()) == pytest.approx(.1) and abs(x).max() < .9 and abs(x[-20:]).max() < .001, n
        assert (p - n) % 12 == 0 and min(abs(p - r) for r in pitch.RECORDED) <= pitch.NEAR, n


def test_too_low_and_too_high_go_to_the_nearest_octave_there_is():
    name = lambda n: lf.note_name(pitch.played(lf.read_note(n)))
    assert [name(n) for n in ("G#2", "A2", "A#2", "C1", "C4", "D7", "D#7", "C8")] == ["G#3", "A3", "A#2", "C3", "C4", "D7", "D#6", "C7"]


# ---- hearing the first word
@pytest.mark.parametrize("n", [40, 49, 57, 64, 76])
def test_it_hears_the_note(tmp_path, n): assert pitch.hear(sing(tmp_path / "a.wav", (1, None), (.6, n), (1, n + 5)), 1, 1.6) == (n, True)


def test_it_says_when_it_isnt_sure(tmp_path):
    assert pitch.hear(sing(tmp_path / "a.wav", *[(.2, n) for n in (50, 53, 56, 59, 62)]), 0, 1)[1] is False
    assert pitch.hear(sing(tmp_path / "b.wav", (3, None)), 1, 2) is None and pitch.hear(tmp_path / "none.wav", 0, 1) is None


# ---- the setting
def test_off_by_default_and_only_on_the_title_card():
    e = start(); assert note(e) is None and "pitch" not in text(e) and not e.timing()[3]
    on_pitch(e); assert "Pitch Pipe          <None>" in look(e), look(e)
    f = start(); press(f, "down", CR); assert "Pitch Pipe" not in look(f)


def test_turning_it_on_suggests_the_note():
    e = track(start(), "a (Vocals).wav", "split_vocals", (10, None), (.5, 56), (5, 60)); on_pitch(e); press(e, "right")
    assert note(e) == 56 and "'one' is sung on G#3" in e.message and e.audio.heard == [56] and "| pitch G#3]" in text(e), (e.message, text(e))
    press(e, "right"); assert note(e) == 57
    press(e, "left", "left"); assert note(e) == 55 and e.audio.heard == [56, 57, 56, 55]
    press(e, "p"); assert e.audio.heard[-1] == 55 and len(e.audio.heard) == 5
    press(e, *[UNDO] * 4); assert note(e) is None


def test_it_says_so_when_there_is_nothing_to_hear():
    e = start(); on_pitch(e); press(e, "left"); assert note(e) == C4 and "haven't been split" in e.message
    e = track(start(), "a (Vocals).wav", "split_vocals", (20, None)); on_pitch(e); press(e, "right"); assert note(e) == C4 and "No clear note was heard in 'one'" in e.message
    e = track(start(), "a (Vocals).wav", "split_vocals", (10, None), *[(.1, n) for n in (50, 53, 56, 59, 62)]); on_pitch(e); press(e, "right"); assert "Not sure" in e.message, e.message


def test_enter_opens_nothing():
    e = on_pitch(start(SONG, cards=False)); press(e, CR); assert e.asked is None and note(e) == 56 and not e.undo and lit(e).strip() == "Pitch Pipe"
    assert "Enter" not in " ".join(v for _, v in editor.CARD_HELP)


def test_a_note_out_of_range_says_what_is_played():
    e = on_pitch(start(SONG.replace("G#3", "G#2"), cards=False)); assert "G#2, played as G#3" in look(e)


def test_delete_turns_it_off():
    """Only on that setting, and the page says so while there is something to turn off."""
    e = on_pitch(start(SONG, cards=False)); assert "DELETE turn it off" in look(e) and e.lead == 200, look(e)
    press(e, "del"); assert note(e) is None and "Pitch Pipe          <None>" in look(e) and "No pitch pipe." in e.message and "DELETE" not in look(e)
    assert "pitch" not in text(e) and e.lead == 0 and not getattr(e.audio, "heard", [])
    press(e, "del"); assert note(e) is None and len(e.undo) == 1
    press(e, UNDO); assert note(e) == 56
    press(e, "up", "del"); assert note(e) == 56 and "[Hi@" in text(e)


def test_reset_turns_it_off():
    e = on_pitch(start(SONG, cards=False)); press(e, "down", CR); assert note(e) is None


def test_the_file():
    rows, bad = lf.parse(SONG); assert not bad and "| pitch G#3]" in lf.dump(rows)
    assert lf.parse(SONG.replace("G#3", "H9"))[1] and lf.parse(SONG.replace("G#3", "E#3"))[1]


def test_the_reasons_for_the_silence_fit():
    e = start(SONG.replace("one@", "[screen | count 2 seconds]\none@"), cards=False); page = " ".join(re.sub(r"\x1b\[[\d;]+m", "", l).strip() for l in e.draw(80, 24))
    assert "time for the Title Card, the pitch pipe and the count-in ~" in page, page


def test_the_help_fits():
    e = on_pitch(start()); press(e, "?"); page = [re.sub(r"\x1b\[[\d;]+m", "", l) for l in e.draw(80, 24)]
    assert "OK" in "".join(page) and "Pitch Pipe" in "".join(page) and all(v in " ".join(" ".join(page).split()) for _, v in editor.CARD_HELP) and len(page) <= 24, "\n".join(page)


# ---- the sound, and the silence it gets
def same(e, app=APP):
    """The finished file has the same silence and sounds as the editor. Returns the silence at the start, in hundredths."""
    for kind in ("mp4", "mp3g"):
        got = build.arrange(e.project, app, kind, 60); assert round(got[6] * 100) == e.lead and got[3][0] == (pitch.AT, "pitch G#3"), got
    assert e.audio.extra[2][0] == (pytest.approx(e.top() / 100 + pitch.AT), "pitch G#3"); return e.lead


@pytest.mark.parametrize("quiet, lead", [(0, 200), (.5, 150), (3, 0)])
def test_it_gets_two_seconds_of_quiet(quiet, lead):
    e = track(start(SONG, cards=False), "k.wav", "karaoke_audio", (quiet, None), (20, 50)); e = editor.Editor(e.project, "mp4", e.audio, APP)
    assert same(e) == lead; press(e, "0"); assert not lead or f"{lead / 100:.1f} s of silence, added so there is time for the Title Card and the pitch pipe" in look(e), look(e)


def test_the_silence_of_the_title_card_counts():
    text = SONG.replace("0:10", "0:02"); without = start(text.replace(" | pitch G#3", ""), cards=False, app=FIVE).lead
    e = track(start(text, cards=False, app=FIVE), "k.wav", "karaoke_audio", (20, 50)); assert same(e, FIVE) == without == 400


def test_a_first_word_in_the_quiet_isnt_quiet():
    e = track(start(SONG.replace("0:10", "0:01"), cards=False), "k.wav", "karaoke_audio", (20, None)); e = editor.Editor(e.project, "mp4", e.audio, APP); assert same(e) == 100


def test_the_count_in_waits_for_it():
    e = track(start(SONG.replace("one@", "[screen | count 2 seconds | sound click]\none@").replace("0:10", "0:03"), cards=False), "k.wav", "karaoke_audio", (20, None))
    e = editor.Editor(e.project, "mp4", e.audio, APP); assert same(e) == 100 and e.audio.extra[2][1] == (1, "click")


def test_a_title_card_later_in_the_song():
    """It plays there, and the quiet at that place counts."""
    e = track(start("[Hi@0:20.00 | pitch G#3]\n\none@0:30.00 two@0:30.50\n", cards=False), "k.wav", "karaoke_audio", (20.5, 50), (1, None), (20, 50))
    assert same(e) == 200 and e.audio.extra[2][0][0] == pytest.approx(18.2)
    e = track(e, "k2.wav", "karaoke_audio", (20, 50), (3, None), (20, 50)); e = editor.Editor(e.project, "mp4", e.audio, APP); assert same(e) == 0 and e.audio.extra[2][0][0] == pytest.approx(20.2)


def test_it_is_heard_in_the_finished_file_and_in_the_editor(tmp_path):
    song = sing(tmp_path / "s.wav", (10, None)); hits = [(.2, "pitch G#3")]; build.mix(song, tmp_path / "o.wav", 0, 0, hits)
    a = editor.Audio(song); a.extras(0, 0, hits)
    for x, rate in (sf.read(tmp_path / "o.wav", always_2d=True), (a.data / 32768, editor.RATE)):
        assert not x[:int(.19 * rate)].any() and not x[int(1.81 * rate):].any(); heard = pitch.pitches(x[rate // 2:rate * 3 // 2, 0], rate); assert abs(69 + 12 * np.log2(np.median(heard[:, 0]) / 440) - 56) < .15


def test_the_note_by_itself_is_as_loud_as_in_the_song(tmp_path):
    played = []
    class Sound:
        def play(s, x, rate, device): played.append((x, rate))
    a = editor.Audio(sing(tmp_path / "s.wav", (3, None)), volume=50); a.sd = Sound(); a.hear(56); (x, rate), = played
    assert x.shape[1] == 2 and rate == editor.RATE and np.allclose(x[:, 0], pitch.sound(56, rate) / 2, atol=1e-6)
