"""Count-ins, and the silence they and the Title Card need."""
import re

import pytest
from ez_karaoke import build, editor, lyricfile as lf
from songs import APP, CR, EARLY, ESC, Fake, SHOWS, SONG, UNSUNG, color, look, pause_at, press, settings, start, text, with_beats, word


def test_beats_seconds_or_none():
    """Counted in beats, seconds or none, and the number is remembered."""
    folder = with_beats()
    e = start(SONG, folder)
    settings(e, 1)
    press(e, "down", "\r", "\b", "8", "\r", "down", "right")
    assert "[screen | count 8 seconds]" in text(e)
    press(e, "right")
    assert "[screen" not in text(e).split("one@")[0].split("Freely")[-1].split("Intro")[1] and look(e).count("  <None>\n") == 4, look(e)
    press(e, "right")
    assert "count 8 beats" in text(e)
    press(e, "left", "\r", "\r")
    assert "count 8 seconds" in text(e)
    press(e, "\r", "\x1b")
    settings(e, 1)
    press(e, "down", "down", "\r")
    assert "[screen | count 4 beats]\none@" in text(e)
    # any screen can have one, also without a card; both settings live together; deleting the card in front changes nothing
    settings(e, 2)
    press(e, ",", "down", "right")
    assert "[screen | appears 0:12.95 | count 1 beats]\nsix@" in text(e), text(e)
    press(e, "\x1b")


def test_the_count_in_lands_on_the_word_that_was_picked():
    """However far that word is from the drums, on either side of a beat. The beats are on every half second."""
    for at in (9.76, 9.9, 10.0, 10.08, 10.2, 10.26, 10.4):
        song = SONG.replace("one@0:10.00", f"one@{lf.clock(round(at * 100))}")
        e = start("[screen | count 4 beats]\n" + song, with_beats(), cards=False, downbeat={"word": "one", "time": at})
        assert e.count_ins()[0][0] == [round(at * 100) - n for n in (200, 150, 100, 50)], (at, e.count_ins())


def test_a_typed_bpm():
    """The count-in goes by it, and still lands on the picked word. The finished files get the same beats."""
    e = start("[screen | count 4 beats]\n" + SONG, with_beats(), cards=False, downbeat={"word": "one", "time": 10.0}, bpm=60)
    assert e.count_ins()[0][0] == [600, 700, 800, 900], e.count_ins()
    beats = build.on_the_beat(e.project)
    assert {9, 10} <= {round(b, 3) for b in beats}


def test_a_count_in_without_a_card():
    folder = with_beats()
    e = start(SONG, folder)
    settings(e, 3)
    press(e, "down", "\r", "\b", "12", "\r", "\x1b")
    assert len(e.count_ins()[2][0]) == 12
    e.cur = [next(i for i in range(e.cur[0], 0, -1) if e.rows[i][0] == "interlude"), 0]
    press(e, "del")
    assert "count 12 beats" in text(e) and len(e.count_ins()[2][0]) == 12
    # a long count-in is on the lyrics screen, all of it
    for playing in (True, False):
        e.audio.playing = True
        e.audio.t = 3470
        if not playing:
            e.key(" ")
        assert " ".join("♦" * 12) in look(e) and color(e, "ten") == UNSUNG, look(e)


def test_silence_for_the_title_card():
    e = start("one@0:01.00 two@0:01.50\n", app=EARLY, folder=with_beats())
    assert e.lead == 630 and e.audio.extra[0] == 630, (e.lead, e.appears(0))
    assert e.at == -630 and word(e)[0] == SHOWS and "   0:00.00 / 1:06.30" in look(e) and "~ 6.3 s of silence ~" in look(e) and "Title Card configured minimum" in look(e) and "Count-in, " in look(e), look(e)
    assert "Nobody  0:00.00 ]" in look(e) and "Nobody at 0:00.00" in look(e) and "[0:05.00]" in look(e) and "-0:" not in look(e), look(e)
    old = text(e)
    press(e, "down", CR, *["up"] * 9, "down")
    assert "Appears             0:05.00" in look(e), look(e)
    press(e, ".")
    assert "added silence" in e.message and text(e) == old
    press(e, CR, CR)
    assert "added silence" in e.message and text(e) == old
    press(e, ESC)
    press(e, "up")
    assert e.cur[0] == 0
    press(e, CR, "down")
    press(e, ",")
    assert e.message == editor.STAYS and text(e) == old
    press(e, CR, *["\b"] * 9, *"0:03", CR)
    assert e.message == editor.STAYS and text(e) == old, e.message
    press(e, ESC)
    b = start("one@0:01.00 two@0:01.50\n\n[Mid@0:20.00]\n\nsix@0:40.00\n", app=EARLY, folder=with_beats())
    pause_at(b, 2100)
    lead = b.lead
    assert lead and lf.clock(2000 + lead) in look(b), look(b)
    press(b, CR, "down", CR, *["\b"] * 9, *"0:30", CR)
    assert f"[Mid@{lf.clock(3000 - lead)}]" in text(b) and "0:30.00" in look(b), text(b)
    press(b, "down", CR, *"0:35", CR)
    assert f"until {lf.clock(3500 - lead)}" in text(b) and "0:35.00" in look(b), text(b)
    assert e.count_ins()[0][0] == [-100, -50, 0, 50]
    e.audio.playing = True
    e.audio.t = -131
    assert color(e, "two") == editor.DIM
    e.audio.t = -60
    assert "♦ ♦ ♦ ♦" in look(e) and color(e, "two") == UNSUNG, look(e)
    e.audio.t = 500
    e.key("0")
    assert e.audio.t == -630
    e.key("left")
    assert e.audio.t == -630
    e.key(" ")
    assert e.at == -630
    press(e, "i", "l", "hm", CR)
    assert "hm@0:00.00" in text(e), text(e)


def test_no_silence_when_there_is_time():
    e = start(app=EARLY)
    assert e.lead == 0


def test_count_in_sound():
    """A count-in that can be heard."""
    e = start(SONG, with_beats())
    assert e.audio.extra[2] == []
    settings(e, 1)
    press(e, *["down"] * 3, "right")
    assert "[screen | count 4 beats | sound click]\none@" in text(e) and e.audio.extra[2] == [(t, "click") for t in (8, 8.5, 9, 9.5)], (text(e), e.audio.extra)
    press(e, "left", "left")
    assert "sound rimshot" in text(e)
    press(e, "right")
    assert "sound" not in text(e)


def six(one, first="10.00", count=6, before=""):
    """A song with a beat on every half second. one: the time of the downbeat."""
    e = start(f"{before}[screen | count {count} beats | sound click]\nWhen@0:{first} I@0:10.25 go@0:10.75\ninto@0:12.00\n", with_beats(), cards=False, downbeat={"word": "x", "time": one})
    return e, e.count_ins()[1 if before else 0][0]


def test_as_many_beats_as_asked_before_a_pickup():
    """A measure and two more: the first word is on the 7, before the downbeat on the 9. The last two beats are sung over already, so they don't count."""
    e, shown = six(11.0)
    assert shown == [700, 750, 800, 850, 900, 950] and len(e.audio.extra[2]) == 6, shown
    assert [round(t * 100) for t, _ in build.arrange(e.project, e.app, "mp4", 60)[3]] == [t + e.lead for t in shown]       # the finished file clicks the same
    for first in ("9.95", "10.05"): assert six(11.0, first)[1] == shown, first      # sung a bit early or late, it's still on the 7


def test_a_word_between_two_beats():
    assert six(11.0, "10.20")[1] == [750, 800, 850, 900, 950, 1000]


def test_the_count_goes_right_up_to_the_word():
    """Wherever in the measure it is sung: no beat before it is left out."""
    for one in (8.0, 8.5, 9.0, 9.5, 10.0):
        assert six(one)[1] == [700, 750, 800, 850, 900, 950], one
        assert six(one, "10.20")[1] == [750, 800, 850, 900, 950, 1000], one


TOO_SOON = "The first 2 of 6 beats are cut off: they come too soon after 'la'. Ask for 4 or fewer, or check the timing of the words around it and the downbeat."
AFTER_LA = dict(before="la@0:07.00\n\n")
marks = lambda e: re.findall(r"(\x1b\[[\d;]+m)[♦\d]\x1b", next(l for l in e.draw(140, 60) if "♦" in l))
plain = lambda e, width=140: " ".join(re.sub(r"\x1b\[[\d;]+m", "", "\n".join(e.draw(width, 60))).split())


def test_the_ones_that_are_cut_off_are_red():
    e, shown = six(10.0, **AFTER_LA); settings(e, 2)
    assert shown == [800, 850, 900, 950] and marks(e) == [editor.RED] * 2 + [UNSUNG] * 4, marks(e)
    assert plain(e).count(TOO_SOON) == 1 and plain(e, 80).count(TOO_SOON) == 1, plain(e, 80)         # nothing is lost in a narrow window
    assert f"{editor.RED}6 beats" in "\n".join(e.draw(140, 60))
    e.close_screen(); assert plain(e).count(TOO_SOON) == 1, plain(e)         # in the whole song too
    assert [t for t, _ in e.audio.extra[2]] == [8, 8.5, 9, 9.5]             # they aren't heard either
    assert len(build.arrange(e.project, e.app, "mp4", 60)[3]) == 4


def test_make_karaoke_warns_too():
    e, _ = six(10.0, **AFTER_LA); found = editor.problems(e.project, "mp4", e.app, 60)[0]
    assert f"Screen 2: {TOO_SOON[0].lower()}{TOO_SOON[1:]}" in found, found


def test_nothing_is_red_when_they_all_fit():
    e, _ = six(10.0, count=4, **AFTER_LA); settings(e, 2)
    assert marks(e) == [UNSUNG] * 4 and "cut off" not in plain(e) and not [p for p in editor.problems(e.project, "mp4", e.app, 60)[0] if "cut off" in p]
    e, _ = six(11.0); settings(e, 1); assert marks(e) == [UNSUNG] * 6 and "cut off" not in plain(e)


@pytest.mark.parametrize(("count", "la", "says"), [
    ("5 beats", "7.00", "The first of 5 beats is cut off: it comes too soon after 'la'. Ask for 4 or fewer,"),
    ("2 beats", "9.40", "All 2 beats are cut off: they come too soon after 'la'. Check the timing of the words around it and the downbeat."),
    ("5 seconds", "7.00", "The first 3 of 5 seconds are cut off: they come too soon after 'la'. Ask for 2 or fewer, or check the timing of the words around it."),
])
def test_how_it_says_it(count, la, says):
    e = start(f"la@0:0{la}\n\n[screen | count {count}]\nWhen@0:10.00\n", with_beats(), cards=False, downbeat={"word": "x", "time": 10.0})
    assert says in plain(e), plain(e)


# ---- Select Downbeat
@pytest.mark.parametrize(("time", "says"), [("10.00", ""), ("10.10", ""), ("9.90", ""), ("10.15", "a third of a beat"), ("10.25", "half a beat"), ("9.75", "half a beat"), ("9.87", "a quarter of a beat")])
def test_a_word_that_is_not_on_a_beat(time, says):
    """Only a note: the word that is picked always wins."""
    e = editor.Editor(start(f"go@0:{time} on@0:11.00\n", with_beats(), cards=False).project, "mp4", Fake(), APP, look=True); e.mark_downbeat()
    note = f"'go' is about {says} away from the beats the app hears. That's fine if you count it that way."
    assert (note in plain(e) and note in plain(e, 80)) if says else "away from" not in plain(e), plain(e)
    press(e, CR); assert e.project["downbeat"] == {"word": "go", "time": float(time)}


def test_no_note_without_beats():
    e = editor.Editor(start("go@0:10.25\n", cards=False).project, "mp4", Fake(), APP, look=True); e.mark_downbeat(); assert "away from" not in plain(e)
