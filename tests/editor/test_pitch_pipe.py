"""The Pitch Pipe: a note at the very start of the video, for the first word."""
import json
import re

import numpy as np
import pytest
import soundfile as sf
from ez_karaoke import build, editor, lyricfile as lf, pitch, project as pj, sounds, ui
from songs import APP, CR, ESC, FIVE, REDO, UNDO, lit, look, press, start, text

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
    assert note(e) == 56 and "'one' is sung on G#3" in e.message and e.audio.heard == [56] and "| pitch G#3 | gap 1.00]" in text(e), (e.message, text(e))
    press(e, "right"); assert note(e) == 57
    press(e, "left", "left"); assert note(e) == 55 and e.audio.heard == [56, 57, 56, 55]
    press(e, "p"); assert e.audio.heard[-1] == 55 and len(e.audio.heard) == 5
    press(e, *[UNDO] * 4); assert note(e) is None


def test_it_says_so_when_there_is_nothing_to_hear():
    e = start(); on_pitch(e); press(e, "left"); assert note(e) == C4 and "haven't been split" in e.message
    e = track(start(), "a (Vocals).wav", "split_vocals", (20, None)); on_pitch(e); press(e, "right"); assert note(e) == C4 and "No clear note was heard in 'one'" in e.message
    e = track(start(), "a (Vocals).wav", "split_vocals", (10, None), *[(.1, n) for n in (50, 53, 56, 59, 62)]); on_pitch(e); press(e, "right"); assert "Not sure" in e.message, e.message


SLIDE = [(.05, n / 2) for n in range(100, 120)]          # a second of it, from D3 to B3, and nothing is held


@pytest.mark.parametrize("parts, note, word", [
    ([(.5, 56), (2, 60)], 56, None),                                            # steady: just that, whatever comes after it
    ([*SLIDE[:6], (.2, 57), (2, 60)], 57, "one"),                               # it ends on a note that is held
    ([*SLIDE[:10], (.5, 60), (2, 64)], 60, "two"),                              # it only slides: the next word
    ([(.5, None), (.5, None), (.5, 62), (2, 64)], 62, "three"),                 # nothing to hear in the first two
    ([*SLIDE[:10], (9, None)], 52, "one")])                                     # nothing is held anywhere: the middle, as it is heard
def test_a_first_word_that_isnt_steady(parts, note, word):
    e = track(start("[Hi@0:00.00]\n\none@0:10.00 two@0:10.50 three@0:11.00 four@0:11.50\n", cards=False), "a (Vocals).wav", "split_vocals", (10, None), *parts); on_pitch(e); press(e, "right")
    assert there(e) == 100 and abs(next(r[3]["pitch"] for r in e.rows if r[0] == "interlude") - note) <= (word == "one" and note == 52), e.message
    assert e.message.startswith("Not sure") == bool(word) and ("'one' has no steady note, but" in e.message) == (word in ("two", "three")), e.message
    assert f"'{word or 'one'}' " + ("may be sung on" if word == "one" else "is sung on") in e.message, e.message


def test_only_the_next_few_words_are_searched():
    words = [(n / 2, n / 2 + .5) for n in range(10)]; heard = {}
    def held(_, a, b): heard[a] = b
    with pytest.MonkeyPatch.context() as m: m.setattr(pitch, "held", held); m.setattr(pitch, "hear", lambda *_: None); assert pitch.suggest(None, words) is None
    assert list(heard) == [n / 2 for n in range(pitch.NEXT + 1)]


def test_a_blip_isnt_held(tmp_path):
    """However short the word is."""
    assert pitch.held(sing(tmp_path / "a.wav", (1, None), (.05, 60), (1, None)), 1, 1.1) is None and pitch.held(sing(tmp_path / "b.wav", (1, None), (.3, 60), (1, None)), 1, 1.3) == 60
    assert pitch.held(tmp_path / "none.wav", 0, 1) is None


@pytest.mark.parametrize("note", [45, 52, 64, 72])
def test_a_strong_overtone_isnt_the_note(tmp_path, note):
    """When the one an octave higher is much louder than the note itself, as in some rock singing."""
    x = np.arange(RATE) / RATE; x = sum(loud * np.sin(2 * np.pi * hz(note) * k * x) for k, loud in ((1, .05), (2, .3), (3, .05), (4, .1)))
    sf.write(tmp_path / "a.wav", x, RATE); first = pitch.pitches(x, RATE)
    assert pitch.hear(tmp_path / "a.wav", 0, 1) == (note, True) and pitch.held(tmp_path / "a.wav", 0, 1) == note, first[:3]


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
    e = on_pitch(start(SONG, cards=False)); press(e, "down", "left", "down", ","); assert lf.gap(e.rows) == 100 and lf.volume(e.rows) == 95
    press(e, "down", CR); assert note(e) is None and "gap" not in text(e) and next((r[3]["gap"], r[3]["volume"]) for r in e.rows if r[0] == "interlude") == (None, None)


def test_the_file():
    rows, bad = lf.parse(SONG); assert not bad and "| pitch G#3]" in lf.dump(rows)
    assert all(lf.pitch(lf.parse(SONG.replace("G#3", n))[0]) is None for n in ("H9", "E#3"))


def test_what_the_silence_is_made_of_fits():
    """At the top of the song, each part on a line of its own, also in the smallest window."""
    e = start(SONG.replace("one@0:10.00", "[screen | count 2 seconds]\none@0:03.00"), cards=False, app=FIVE)
    for size in ((80, 24), ui.SMALLEST):
        page = [re.sub(r"\x1b\[[\d;]+m", "", l).strip() for l in e.draw(*size)]; at = next(i for i, l in enumerate(page) if "s of silence ~" in l); box = page[at:at + 5]
        assert box[0].strip("~") == " 4.3 s of silence " and [l.strip("~ ") for l in box[1:]] == ["Title Card configured minimum      5.0 s", "Showing the first lyrics           0.3 s", "Count-in, 2 seconds                2.0 s", "Covered by the song's own intro   -3.0 s"], page
        assert len({len(l) for l in box}) == 1 and all(l[0] == l[-1] == "~" for l in box), page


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
    assert same(e) == lead; press(e, "0"); assert not lead or f"~ {lead / 100:.1f} s of silence ~" in look(e) and "~   Pitch Pipe " in look(e) and "configured minimum" not in look(e), look(e)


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


# ---- the Pitch Pipe Gap
GAPPED = SONG.replace("G#3]", "G#3 | gap 1.00]")
def on_gap(e): on_pitch(e); press(e, "down", "down"); assert lit(e).strip() == "Pitch Pipe Gap", lit(e); return e
def there(e): return next(r[3]["gap"] for r in e.rows if r[0] == "interlude")


def test_the_gap_is_only_there_with_a_note():
    e = on_pitch(start()); assert "Pitch Pipe Gap" not in look(e); press(e, "down"); assert lit(e).strip() == "Reset to default"
    press(e, "up", "right"); assert there(e) == 100 and "Pitch Pipe Gap      1.00 s before the first word" in look(e), look(e)       # turned on, it begins with the usual one
    press(e, "down", "down", ","); assert there(e) == 105; press(e, "up", "up", "right"); assert there(e) == 105       # another note keeps it
    press(e, "down", "down", "del"); assert there(e) is None and "Pitch Pipe Gap      <None> (plays at the very start)" in look(e), look(e); press(e, "up", "up", "right"); assert there(e) is None; press(e, "down", "down")
    press(e, "up", "up", "del"); assert "Pitch Pipe Gap" not in look(e) and there(e) is None and "gap" not in text(e)
    press(e, "right"); assert there(e) == 100
    f = start(); press(f, "down", CR); assert "Pitch Pipe Gap" not in look(f)


def test_the_keys_of_the_gap():
    """, and < are earlier, as everywhere: further from the first word."""
    e = on_gap(start(SONG, cards=False)); press(e, "left"); assert there(e) is None and not e.undo
    press(e, "."); assert there(e) == 100 and "The pitch pipe ends 1.00 s before the first word." in e.message and "| pitch G#3 | gap 1.00]" in text(e), (e.message, text(e))
    press(e, ","); assert there(e) == 105; press(e, "<"); assert there(e) == 106; press(e, ".", ">"); assert there(e) == 100
    press(e, *["."] * 25); assert there(e) == 0
    press(e, UNDO); assert there(e) == 5
    assert "DELETE no gap" in look(e), look(e); press(e, "del"); assert there(e) is None and "DELETE" not in look(e) and "very start" in e.message


@pytest.mark.parametrize("typed, got", [("2.5", 250), ("0", 0), ("1 s", 100), (".75", 75), ("60", 6000), ("61", 100), ("-1", 100), ("x", 100), ("", None)])
def test_typing_the_gap(typed, got):
    e = on_gap(start(GAPPED, cards=False)); press(e, CR, *["\b"] * 6, *typed, CR); assert there(e) == got, e.message


@pytest.mark.parametrize(("downs", "name"), [(1, "Pitch Pipe Volume"), (2, "Pitch Pipe Gap")])
def test_undoing_the_note_leaves_the_cursor_on_it(downs, name):
    """And not on the setting below, which would be Reset to default."""
    e = on_pitch(start()); press(e, "right", *["down"] * downs); assert lit(e).strip() == name
    press(e, UNDO); assert note(e) is None and lit(e).strip() == "Pitch Pipe"; press(e, REDO); assert note(e) == C4


def test_the_gap_in_the_file():
    rows, bad = lf.parse(GAPPED); assert not bad and "| pitch G#3 | gap 1.00]" in lf.dump(rows)
    assert all(lf.gap(lf.parse(GAPPED.replace("1.00", v))[0]) is None for v in ("soon", "-1"))
    assert "gap" not in lf.dump(lf.parse(GAPPED.replace(" | pitch G#3", ""))[0])


def finished(e, app=APP, vol=""):
    """When the note starts in the finished files, in seconds in the video. The editor has it at the same moment, and as much silence."""
    at = e.audio.extra[2][0][0] - e.top() / 100
    for kind in ("mp4", "mp3g"):
        got = build.arrange(e.project, app, kind, 60); assert round(got[6] * 100) == e.lead and got[3][0] == (pytest.approx(at), f"pitch G#3 {vol}".strip()), (got, at)
    return at


@pytest.mark.parametrize("first, gap, silence, at", [("10", 1, 0, 7.4), ("10", 0, 0, 8.4), ("10", 8.4, 0, 0), ("10", 10, 1.6, 0), ("02", 1, .6, 0), ("00", 1, 2.6, 0)])
def test_it_ends_that_long_before_the_first_word(first, gap, silence, at):
    e = start(SONG.replace("G#3]", f"G#3 | gap {gap:.2f}]").replace("10.00", f"{first}.00").replace("10.50", f"{first}.50"), cards=False)
    assert e.lead == round(silence * 100) and finished(e) == pytest.approx(at) and at + pitch.LONG + gap == pytest.approx(int(first) + silence)


def test_with_a_gap_it_needs_no_quiet():
    """It plays over the music: that's up to who makes the karaoke. But not over the count-in."""
    text = GAPPED.replace("one@", "[screen | count 4 seconds | sound click]\none@")
    e = track(start(text, cards=False), "k.wav", "karaoke_audio", (20, 50)); e = editor.Editor(e.project, "mp4", e.audio, APP)
    assert e.lead == 0 and finished(e) == pytest.approx(3.4) and [round(t, 2) for t, n in e.audio.extra[2] if n == "click"] == [6, 7, 8, 9]


def test_the_gap_while_the_title_card_is_up():
    """The silence for the Title Card is enough for both."""
    e = start(GAPPED.replace("0:10", "0:01"), cards=False, app=FIVE); without = start(SONG.replace(" | pitch G#3", "").replace("0:10", "0:01"), cards=False, app=FIVE)
    assert e.lead == without.lead == 500 and finished(e, FIVE) == pytest.approx(3.4)


def test_the_note_goes_where_the_first_word_goes():
    e = start(GAPPED, cards=False); assert finished(e) == pytest.approx(7.4)
    r = next(i for i, x in enumerate(e.rows) if x[0] == "line"); e.cur = [r, 0]; press(e, CR, *[","] * 10); assert e.when([r, 0]) == 950 and finished(e) == pytest.approx(6.9)
    press(e, ESC); e.project.set(full_song_shift=.5); f = editor.Editor(e.project, "mp4", e.audio, APP); assert finished(f) == pytest.approx(6.9)       # only the highlights are later, the singing isn't


def test_the_gap_with_a_title_card_later_in_the_song():
    e = start("[Hi@0:20.00 | pitch G#3 | gap 1.00]\n\none@0:30.00 two@0:30.50\n", cards=False); assert e.lead == 0 and finished(e) == pytest.approx(7.4)
    e = start("[Hi@0:20.00 | pitch G#3 | gap 1.00]\n\none@0:21.00 two@0:21.50\n", cards=False); assert e.lead == 160 and finished(e) == pytest.approx(0)


def test_where_the_note_is_in_the_sound(tmp_path):
    """In a real file: it's silent again exactly one second before the first word."""
    e = start(GAPPED.replace("0:10", "0:05"), cards=False); hits = build.arrange(e.project, APP, "mp4", 60)[3]
    build.mix(sing(tmp_path / "s.wav", (10, None)), tmp_path / "o.wav", 0, 0, hits); x, rate = sf.read(tmp_path / "o.wav"); loud = np.flatnonzero(abs(x).max(1) > 0)
    assert loud[0] / rate == pytest.approx(2.4, abs=.02) and loud[-1] / rate == pytest.approx(4, abs=.01)


COUNTED = GAPPED.replace("one@", "[screen | count 2 seconds | sound click]\none@")


@pytest.mark.parametrize("sound, upto, what", [("click", 8, "the first click"), ("stick", 8, "the first click"), ("none", 10, "the first word")])
def test_with_a_count_in_it_ends_that_long_before_the_first_click(sound, upto, what):
    """Only if the count-in has a sound."""
    e = on_gap(start(COUNTED.replace(" | sound click", "" if sound == "none" else f" | sound {sound}"), cards=False))
    assert finished(e) + pitch.LONG + 1 == pytest.approx(upto) and f"1.00 s before {what}" in look(e), look(e)
    press(e, ","); assert f"ends 1.05 s before {what}." in e.message and finished(e) + pitch.LONG + 1.05 == pytest.approx(upto)
    press(e, CR); assert f"from the end of the note to {what} (" in look(e), look(e)


def test_the_note_goes_where_the_first_click_goes():
    """When the count-in is made longer, gets another sound or none, or the first word moves."""
    e = start(COUNTED, cards=False); ends = lambda: round(finished(e) + pitch.LONG + 1, 2); assert ends() == 8
    n = next(i for i, r in enumerate(e.rows) if r[0] == "screen"); s = e.rows[n][1]
    def screen(**new): e.rows[n] = ("screen", {**s, **new}); e.save(); return ends()
    assert screen(count=4) == 6 and screen(count=0) == 10 and screen(sound="none") == 10 and screen(sound="stick") == 8
    r = next(i for i, x in enumerate(e.rows) if x[0] == "line"); e.cur = [r, 0]; press(e, CR, *[","] * 10); assert e.when([r, 0]) == 950 and ends() == 7.5


def test_silence_for_a_note_before_the_first_click():
    e = start(COUNTED.replace("0:10", "0:03"), cards=False); assert e.lead == 160 and finished(e) == pytest.approx(0)


def test_the_count_in_of_a_later_screen_doesnt_matter():
    e = on_gap(start(GAPPED + "\n[screen | count 2 seconds | sound click]\nthree@0:20.00\n", cards=False)); assert "before the first word" in look(e) and finished(e) == pytest.approx(7.4)


# ---- gaps from before they went up to the first click
@pytest.mark.parametrize("count, was, now", [("count 2 seconds | sound click", "3.25", "1.25"), ("count 2 seconds | sound click", "1.50", "0.00"), ("count 2 seconds", "1.50", "1.50"),
                                             ("count 4 beats | sound stick", "3.70", "1.62"), ("name x", "2.00", "2.00")])
def test_an_older_gap_is_converted(count, was, now):
    """The note stays where it was, also in the undo history, unless it was over the first click."""
    e = start(COUNTED.replace("count 2 seconds | sound click", count).replace("gap 1.00", f"gap {was}"), cards=False); p = e.project
    (p.folder / "beats.json").write_text(json.dumps({"beats": [i * .52 for i in range(60)]})); p.set(downbeat={"word": "one", "time": 10})
    e = on_gap(editor.Editor(p, "mp4", e.audio, APP)); press(e, "up", "left"); old = p.lyrics.words.read_text(encoding="utf-8"); assert f"gap {was} | volume 95]" in old and len(e.undo) == 1
    folder, data = p.folder, pj.load(p.folder / p.FILE); pj.UPGRADES[1](folder, data)
    assert p.lyrics.words.read_text(encoding="utf-8") == old.replace(f"gap {was}", f"gap {now}")
    f = editor.Editor(p, "mp4", e.audio, APP); f.with_sound(); assert finished(f, vol="95") == pytest.approx(max(0, 10 - float(was) - pitch.LONG) if float(now) else 8 - pitch.LONG)
    press(f, UNDO); assert f"gap {now}]" in text(f) and there(f) == round(float(now) * 100); press(f, REDO); assert f"gap {now} | volume 95]" in text(f)


def test_without_a_gap_nothing_is_converted():
    e = start(COUNTED.replace(" | gap 1.00", ""), cards=False); file = e.project.lyrics.words; was = file.read_text(encoding="utf-8"); pj.UPGRADES[1](e.project.folder, pj.load(e.project.folder / "project.yml")); assert file.read_text(encoding="utf-8") == was


# ---- the Pitch Pipe Volume
SOFT = SONG.replace("G#3]", "G#3 | volume 60]")
def on_volume(e): on_pitch(e); press(e, "down"); assert lit(e).strip() == "Pitch Pipe Volume", lit(e); return e
def own(e): return next(r[3]["volume"] for r in e.rows if r[0] == "interlude")
def loud(x): return np.sqrt((x ** 2).mean())


def test_the_volume_is_only_there_with_a_note():
    e = on_pitch(start()); assert "Pitch Pipe Volume" not in look(e)
    press(e, "right"); assert "Pitch Pipe Volume   " + ui.volume_bar(100) in look(e) and "volume" not in text(e), look(e)
    press(e, "down", "left"); assert own(e) == 95; press(e, "up", "del"); assert own(e) is None and "volume" not in text(e) and "Pitch Pipe Volume" not in look(e)
    f = start(); press(f, "down", CR); assert "Pitch Pipe Volume" not in look(f)


def test_the_keys_of_the_volume():
    e = on_volume(start(SONG, cards=False)); assert "left/right volume" in look(e) and "DELETE" not in look(e)
    press(e, "left", "left"); assert own(e) == 90 and "| pitch G#3 | volume 90]" in text(e) and "plays at 90%" in e.message and ui.volume_bar(90) in look(e), look(e)
    press(e, *["right"] * 5); assert own(e) == 100; press(e, *["left"] * 25); assert own(e) == 0
    press(e, UNDO); assert own(e) == 5
    press(e, "p"); assert (e.audio.heard, e.audio.loud) == ([56], 5)
    assert "DELETE use the default" in look(e); press(e, "del"); assert own(e) is None and "volume" not in text(e) and "DELETE" not in look(e)
    press(e, "p"); assert e.audio.loud == 100


@pytest.mark.parametrize("typed, got", [("42", 42), ("0", 0), ("100", 100), ("80%", 80), ("12,5", 12.5), ("101", 60), ("-1", 60), ("x", 60), ("", 60)])
def test_typing_the_volume(typed, got):
    e = on_volume(start(SOFT, cards=False)); press(e, CR, *["\b"] * 6, *typed, CR); assert own(e) == got and (got != 60 or "0 to 100" in e.message), e.message


def test_the_default_volume():
    """For a project without its own, also when the note is changed. Left and right start from there."""
    app = {**APP, "default_pitch_pipe_volume": 40}; e = on_pitch(start(SONG, cards=False, app=app)); assert ui.volume_bar(40) in look(e) and "volume" not in text(e)
    press(e, "right"); assert e.audio.loud == 40; press(e, "down", "right"); assert own(e) == 45
    assert build.arrange(start(SONG, cards=False, app=app).project, app, "mp4", 60)[3][0][1] == "pitch G#3 40" and build.arrange(start(SOFT, cards=False, app=app).project, app, "mp4", 60)[3][0][1] == "pitch G#3 60"


def test_the_volume_in_the_file():
    rows, bad = lf.parse(SOFT); assert not bad and "| pitch G#3 | volume 60]" in lf.dump(rows)
    assert all(lf.volume(lf.parse(SOFT.replace("volume 60", f"volume {v}"))[0]) is None for v in ("loud", "-1", "101")) and "volume" not in lf.dump(lf.parse(SOFT.replace(" | pitch G#3", ""))[0])


def test_the_volume_is_heard_everywhere(tmp_path):
    """In the finished files, in the editor and with p, the note is at 60%, and the count-in and the song stay as loud as they were."""
    count = "[screen | count 2 seconds | sound click]\none@"; song = sing(tmp_path / "s.wav", (9, None), (3, 50)); got = {}
    for which, words in (("full", SONG), ("soft", SOFT)):
        e = start(words.replace("one@", count), cards=False); hits = [build.arrange(e.project, APP, kind, 60)[3] for kind in ("mp4", "mp3g")]
        assert hits[0] == hits[1] and [n for _, n in hits[0]] == [n for _, n in e.audio.extra[2]], (hits, e.audio.extra)
        build.mix(song, tmp_path / "o.wav", 0, 0, hits[0]); a = editor.Audio(song); a.extras(0, 0, hits[0]); got[which] = [(sf.read(tmp_path / "o.wav")[0], RATE), (a.data / 32768, editor.RATE)]
    for (x, rate), (y, _) in zip(got["full"], got["soft"]):
        split = 3 * rate; assert loud(y[:split]) == pytest.approx(.6 * loud(x[:split]), rel=.01) and loud(x[:split]) > .01 and np.allclose(x[split:], y[split:], atol=1e-4) and loud(x[split:]) > .01
    played = []
    class Sound:
        def play(s, x, rate, device): played.append(x)
    a.sd = Sound(); a.hear(56); a.hear(56, 60); assert np.allclose(played[0] * .6, played[1], atol=1e-6)
