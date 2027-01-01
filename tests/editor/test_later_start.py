"""A Title Card that doesn't start at 0:00.00: the karaoke starts there, later in the song."""
import re
import json

from ez_karaoke import build, lyricfile as lf
import pytest
from songs import APP, CR, FIVE, Keys, beats, editor, look, new, on, pause_at, press, start, text, word

LATE = "[Hi@0:20.00 | title]\n\none@0:30.00 two@0:30.50\n\nsix@0:40.00 seven@0:40.50\n"
TIGHT = LATE.replace("0:20.00", "0:27.00")
starts_at = lambda e: next(r[2] for r in e.rows if r[0] == "interlude")
def late(song=LATE, app=APP, **more): return start(song, cards=False, app=app, **more)
def card(e): e.cur, e.moved = [next(i for i, r in enumerate(e.rows) if r[0] == "interlude"), 0], True; press(e, CR, "down"); return e
def types(e, time): press(e, CR, *["\b"] * 9, *time, CR)


# ---- how far it can go
def test_not_past_the_first_word():
    e = card(late())
    types(e, "0:35")
    assert starts_at(e) == 3000 and "as far as it can go" in e.message and "now starts at 0:30.00" in e.message, e.message
    press(e, ".")
    assert starts_at(e) == 3000 and "as far as it can go" in e.message, e.message


def test_not_past_another_card():
    e = card(late(LATE.replace("one@", "[More@0:25.00]\n\none@")))
    types(e, "0:28")
    assert starts_at(e) == 2500, text(e)


def test_not_past_a_set_appears():
    e = card(late(LATE.replace("one@", "[screen | appears 0:26.00]\none@")))
    types(e, "0:28")
    assert starts_at(e) == 2600, text(e)


def test_nothing_goes_before_it():
    e = on(late(), "one"); press(e, CR, "t", *"," * 300)
    assert e.when(e.cur) == 2000, word(e)
    e = late(LATE.replace("one@", "[More@0:21.00]\n\none@")); e.cur, e.moved = [2, 0], True
    press(e, CR, "down"); types(e, "0:05")
    assert [r[2] for r in e.rows if r[0] == "interlude"] == [2000, 2000], text(e)


@pytest.mark.parametrize("key", ["c", "l"])
def test_an_insert_before_it_goes_after_it(key):
    e = late(); press(e, "left")
    assert e.at == 1000
    press(e, "i", key, *(["hm", CR] if key == "l" else []))
    rows = [r for r in e.rows if r[0] in ("line", "interlude")]
    assert rows[0][3]["kind"] == "title" and rows[0][2] == 2000 and "@0:20.00" in text(e).split("\n\n")[1], text(e)


def test_shift_everything_leaves_it():
    e = late(); e.cur, e.moved = [0, 0], True
    press(e, "s", *"," * 300)
    assert starts_at(e) == 2000 and e.when([2, 0]) == 2000, text(e)


# ---- moving it says where the song starts
def test_it_says_so():
    e = card(late(LATE.replace("0:20", "0:00")))
    types(e, "0:20")
    assert e.message == "Changed the time. The song now starts at 0:20.00.", e.message
    types(e, "0:00")
    assert e.message == "Changed the time. The song starts at the beginning again." and e.top() == 0, e.message


def test_deleting_it_makes_the_next_card_the_start():
    e = late(LATE.replace("one@", "[More@0:25.00]\n\none@")); e.cur, e.moved = [0, 0], True; press(e, "del")
    assert "now starts at 0:25.00" in e.message, e.message


# ---- the times, and playing
def test_times_of_the_song():
    """They are those of the whole song, also with silence added."""
    for e in (late(), late(TIGHT, FIVE)):
        assert f"Hi  {lf.clock(starts_at(e))} ]" in look(e) and f"{lf.clock(starts_at(e))} / 1:00.00" in look(e) and "[0:29.00]" in look(e), look(e)
        assert not re.search(r"~ \d+ s of silence ~", look(e).split("one")[0]), look(e)
    assert e.lead == 300 and e.at == e.top() == 2400 and "~ 3.0 s of silence ~" in look(e) and "Title Card configured minimum" in look(e), look(e)
    types(card(e), "0:26")
    assert starts_at(e) == 2600


def test_playing_from_the_start_and_before():
    e = late(TIGHT, FIVE)
    assert e.audio.t == 2400 and not e.audio.earlier and e.audio.extra[0] == 300 and e.audio.extra[3] == 2700
    e.key("left")                                       # from the silence: into the song before the card
    assert e.at == 1700 and e.audio.earlier and word(e)[0] == "Hi" and "0:17.00 / " in look(e) and "Not in the finished song, which starts at 0:27.00" in look(e), look(e)
    press(e, " ")
    assert e.audio.playing and e.audio.t == 1700 and e.audio.earlier
    pause_at(e, 2500); press(e, " ")
    assert e.audio.t == 2500 and e.audio.earlier        # goes on in the song, not in the silence
    press(e, " ", *["left"] * 5)
    assert e.at == 0 and e.audio.t == 0
    press(e, "0")
    assert e.at == 2400 and not e.audio.earlier and "Title Card configured minimum" in look(e), look(e)
    press(e, "right", "left")
    assert e.at == 2400 + 1000 - 1000 and e.audio.earlier


def test_up_and_down_while_it_plays_before_it():
    e = late(TIGHT, FIVE); press(e, "left", " ", "down")
    assert e.audio.t == 2400 and not e.audio.earlier
    e.audio.pause(); e.at = 2700; press(e, "left", " ", "up")
    assert e.audio.t == 0 and e.audio.earlier


def test_opening_starts_there_and_a_later_pause_is_kept():
    e = late(); pause_at(e, 3500)
    assert editor.Editor(e.project, "mp4", type(e.audio)(), APP).at == 3500
    press(e, "0", "left", "left"); e.save()
    f = editor.Editor(e.project, "mp4", type(e.audio)(), APP)
    assert f.at == f.audio.t == 2000


def test_paused_at_the_start_it_follows():
    e = card(late(LATE.replace("0:20", "0:00"))); types(e, "0:20")
    assert e.at == e.audio.t == 2000
    editor.loop(e, Keys(e))
    assert e.at == 2000


def test_an_appears_stops_at_the_card():
    e = late(); press(e, "down", CR, "down"); types(e, "0:05")
    assert e.appears(0) == 2000, look(e)


# ---- the finished files: the same as from a song that was cut there
@pytest.mark.parametrize("app", [APP, FIVE])
@pytest.mark.parametrize("song", [TIGHT, TIGHT.replace("one@", "[screen | count 4 beats sound click]\none@"), TIGHT.replace("title]", "title | until 0:29.00]"), TIGHT.replace("one@", "[screen | appears 0:28.50]\none@")])
def test_as_if_the_song_was_cut(app, song):
    a = late(song, app, folder=beats(new())); by = 2700
    rows = lf.from_start(a.rows); folder = new(); (folder / "beats.json").write_text(json.dumps({"beats": [i * .5 - by / 100 for i in range(130)]}))
    b = late(lf.dump(rows), app, folder=folder)
    for kind in ("mp4", "mp3g"):
        x, y = build.arrange(a.project, app, kind, 60), build.arrange(b.project, app, kind, 60 - by / 100)
        assert x[1:4] == y[1:4] and x[-3:] == (by / 100, *y[-2:]) and y[-3] == 0, (x, y)
    assert (a.lead, a.appears(0) - by) == (b.lead, b.appears(0)) and a.lead / 100 == x[-2]


def test_the_editor_shows_what_is_built():
    e = late(TIGHT, FIVE); _, shown, *_ , at, pad, _ = build.arrange(e.project, FIVE, "mp4", 60)
    assert shown[0][:2] == [0, 500] and shown[1][0] == e.appears(0) - e.top() == 500 and (at, pad) == (27, 3)


# ---- the other side: the song ends when the Outro Card does
BOTH = {**FIVE, "minimum_outro_card_time": 5}
ENDS = "one@0:10.00 two@0:20.00\n\n[Bye@0:30.00 | until 0:32.00]\n"
def test_the_song_ends_with_the_outro_card():
    """The end of the card is the end of the song, and silence keeps the card up for its minimum. The finished files get the same."""
    e = late(ENDS, BOTH); assert (e.finish, e.tail) == (3200, 300) and "/ 0:35.00" in look(e)
    for kind in ("mp4", "mp3g"):
        got = build.arrange(e.project, BOTH, kind, 60); assert got[-1] == 3 and max(got[1])[:2] == [3000, 3500], got
        assert editor.problems(e.project, kind, BOTH, 60)[2] == 3
    e = late(ENDS.replace("0:32", "0:40"), BOTH); assert (e.finish, e.tail) == (4000, 0) and max(build.arrange(e.project, BOTH, "mp4", 60)[1])[1] == 4000        # long enough by itself
    e = late(ENDS.replace("0:32", "1:10"), BOTH); assert (e.finish, e.tail) == (6000, 1000) and max(build.arrange(e.project, BOTH, "mp4", 60)[1])[1] == 7000       # after the song: silence until then
    e = late(ENDS.replace("[Bye", "[Break@0:25.00 | until 0:26.00]\n[Bye").replace("30.00 | until 0:32.00", "30.00"), BOTH); assert (e.finish, e.tail) == (6000, 0) and [s[:2] for s in sorted(build.arrange(e.project, BOTH, "mp4", 60)[1])][1:] == [[2500, 2600], [3000, 6000]]


def test_no_word_is_left_out_by_the_end():
    """In a file edited by hand the card may end before the last word."""
    e = late("one@0:10.00 two@0:20.00\n\n[Bye@0:15.00 | until 0:16.00]\n", BOTH); assert e.finish == 2000


def test_the_last_card_is_the_outro():
    """Whichever comes last after the lyrics. The one before it, or a card with lyrics after it, ends when the next thing starts."""
    def ends(song, n):
        e = late(song, BOTH); e.cur, e.moved = [[i for i, r in enumerate(e.rows) if r[0] == "interlude"][n], 0], True; press(e, CR); return e.values()[2]
    none = ENDS.replace(" | until 0:32.00", ""); more = none + "\n[Thanks@0:40.00]\n"
    assert ends(none, 0) == "The end of the song file" == ends(more, 1) and ends(more, 0) == "when the next thing starts" == ends(none + "\nmore@0:50.00\n", 0)


def test_setting_where_the_song_ends():
    """In the settings of the Outro Card. It says what happens to the song, and it can be undone."""
    e = late(ENDS.replace(" | until 0:32.00", ""), BOTH); assert (e.finish, e.tail) == (6000, 0)
    e.cur, e.moved = [next(i for i, r in enumerate(e.rows) if r[0] == "interlude"), 0], True; press(e, CR, "down", "down"); assert "The end of the song file" in look(e)
    press(e, CR, *"0:33", CR); assert (e.finish, e.tail) == (3300, 200) and "The song now ends at 0:33.00." in e.message and e.audio.extra[-1] == 3300
    press(e, ","); assert e.finish == 3250; press(e, CR, *["\b"] * 9, CR); assert e.finish == 6000 and "It ends at the end of the song file. The song plays to its end again." in e.message
    press(e, "\x1b", "\x1a"); assert e.finish == 3250
    press(e, "0", *["right"] * 9); assert e.at == e.finish + e.tail - 1


def test_what_is_before_the_song_stays_at_its_start():
    """The added silence and the part that is left out are shown above the first screen only, not above another one that Down goes to while the music is still there."""
    e = late(TIGHT + "\nnine@0:50.00\n", FIVE); assert e.lead and e.at == e.top() and "s of silence ~~" in look(e)
    for earlier in (False, True):
        if earlier: e = late(LATE + "\nnine@0:50.00\n"); press(e, "left"); assert e.before(e.at) and "Not in the finished song" in look(e), look(e)
        seen = []
        for _ in range(12): press(e, "down"); seen.append((e.screen_of(e.cur[0]), "s of silence ~~" in look(e) or "Not in the finished song" in look(e)))
        assert {n for n, _ in seen} >= {1, 2} and all(shown == (n == 0) for n, shown in seen if n is not None), seen
        press(e, *["up"] * 12); assert "s of silence ~~" in look(e) or "Not in the finished song" in look(e)
