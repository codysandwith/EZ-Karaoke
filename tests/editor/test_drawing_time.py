"""The time the MP3+G needs to draw, and the silence that is added for it."""
import re

from ez_karaoke import build, counting, drawtime, editor, project as pj
from songs import APP, CR, FIVE, Keys, TITLE, big, look, noise, press, settings, slow, start, sure, text, two


def test_too_little_time_is_red():
    noise()
    e, red = slow("[Hi@0:00.00 | mp3g noise (mp3g).png]\n\n" + "\n".join(" ".join(f"something{i}{j}@0:{30 + i}.{j}0" for j in range(4)) for i in range(5)) + "\n\nfive@0:50.00\n")
    assert list(red()) == [0, (0,)] and not red()[0] and (m := re.search(r"Set Appears to (0:2\d\.\d\d) or earlier", red()[(0,)])), red()
    jobs = [v[0] for v in e.laid[1].values()]
    for _ in range(500):
        if all(n for n, _ in e.drawn().values()):
            break
        editor.time.sleep(.02)
    assert editor.RED + "Takes " in "\n".join(e.draw(140, 40)) and editor.RED + "---" in "\n".join(e.draw(140, 40))
    assert any("Screen 1 takes" in t for t in editor.problems(e.project, "mp3g", APP, 60)[0]) and not any("takes" in t for t in editor.problems(e.project, "mp4", APP, 60)[0])
    settings(e, 1)
    assert "MP3+G Drawing Time" in look(e)
    press(e, CR, *["\b"] * 9, *m[1], CR)
    assert not any(red().values()), (m[1], red())
    press(e, CR, *["\b"] * 9, *"0:20", CR)
    assert not any(red().values()) and jobs == [v[0] for v in e.laid[1].values()], red()      # a time doesn't need measuring again
    press(e, "down", CR, "\b", "4", CR, "down", "right")
    assert "count 4 seconds" in text(e) and not any(red().values()) and jobs != [v[0] for v in e.laid[1].values()], red()      # the numbers are one more row
    press(e, "up", "up", CR, *["\b"] * 9, CR)
    assert "Set Appears to 0:2" in red()[(0,)], red()
    e.helper.close()


def test_a_card_that_is_up_too_short():
    noise()
    e, red = slow("[Hi@0:00.00 | mp3g noise (mp3g).png]\n\n[Next@0:02.00]\n\none@0:30.00\n")
    assert "only up for 2.0" in red()[0] and [w for k, w in red().items() if k] == [""], red()
    e.project.set(make="mp4")
    assert e.drawn() == {}


def test_when_a_screen_appears():
    never = float("-inf")
    assert counting.appears(1, [], None, None, floor=never) == 0 and counting.appears(1, [], None, None, floor=never, draw=3.5) == -2.5 and counting.appears(3, [1.5], None, None, floor=never, draw=3.5) == -2
    assert counting.appears(1, [], None, None, asked=0, floor=never, draw=3.5) == -2.5 and counting.appears(1, [], None, None, shift=-.5, floor=never, draw=3.5) == -3 and counting.appears(1, [], None, None, draw=3.5) == 0


def test_how_much_silence():
    assert counting.silence(1, [], None, 0, [(0, True)], 5)[0] == 5 and counting.silence(1, [], None, 0, [(0, True)], 5, 3.5)[0] == 7.5      # the Title Card keeps its 5 seconds, the lyrics get 3.5 instead of 1
    assert counting.silence(8, [], None, 0, [(0, True)], 5)[0] == 0 and counting.silence(8, [], None, 0, [(0, True)], 5, 9.5)[0] == 8.5 and counting.silence(2, [], None, 0, [(0, False)], 5, 3.5)[0] == 2.5 and counting.silence(3, [1.5], None, 0, [], 5, 3.5)[0] == 3.2


def test_room_to_draw():
    assert drawtime.room(1, 0, 3.5) == 3.51 and drawtime.room(1, 0, 3.5233) == 3.54 and drawtime.room(1, 2.5, 3.5) == 0 and drawtime.room(1, 2.49, 3.5) == 3.51 and drawtime.room(1, 0, None) == 0 and drawtime.room(3.5, -2.5, 3.52) == 0 and drawtime.short(1.06, 1) and not drawtime.short(1.05, 1)


def test_silence_to_draw_the_first_lyrics():
    noise()
    e = sure(TITLE + big(1))
    needs = e.drawn()[(0,)][0]
    room = e.room(e.laid_out())
    assert 2 < needs < room <= needs + .02, (needs, room)
    pad = round((4 + room) * 100)
    assert e.lead == pad and e.appears(0) == 500 - pad and not e.drawn()[(0,)][1] and "only up for 5.0" in e.drawn()[0][1], (e.lead, pad, e.appears(0), e.drawn())
    assert f"~ {pad / 100:.1f} s of silence ~" in look(e) and "Title Card configured minimum" in look(e) and "Drawing the first lyrics (MP3+G)" in look(e) and "[0:05.00] ---" in look(e), look(e)
    assert editor.RED + "---" not in "\n".join(e.draw(140, 40))
    # the MP4 shares these screens, so it gets the same silence: the Karaoke Editor shows both
    for kind in pj.KINDS:
        assert build.arrange(e.project, FIVE, kind, 60)[-2] == pad / 100 and editor.problems(e.project, kind, FIVE, 60)[1] == pad / 100 and not any("Screen 1" in t for t in editor.problems(e.project, kind, FIVE, 60)[0])
    shown, *_ = build.arrange(e.project, FIVE, "mp3g", 60)[1:]
    assert [s[:2] for s in shown][:2] == [[0, 500], [500, pad + 930]] and shown[1][2][0][1][0][0][1] == pad + 100, shown[:2]
    settings(e, 1)
    press(e, CR, *["\b"] * 9, *"0:03", CR)
    assert e.message == "It has to come up in the added silence, to leave time for the MP3+G to draw it." and e.lead == pad, e.message
    two(e)
    f = sure(None, folder=e.project.folder)
    # screens of its own: no drawing to wait for
    assert f.kinds == ["mp4"] and f.lead == 500 and build.arrange(f.project, FIVE, "mp4", 60)[-2] == 5 and build.arrange(f.project, FIVE, "mp3g", 60)[-2] == pad / 100


def test_no_silence_for_an_mp4_only():
    noise()
    e = sure(TITLE + big(1), make="mp4")
    assert e.lead == 500 and build.arrange(e.project, FIVE, "mp4", 60)[-2] == 5 and e.drawn() == {}


def test_silence_with_a_count_in():
    noise()
    e = sure(TITLE + "[screen | count 4 seconds]\n" + big(3))
    needs = e.room(e.laid_out())
    assert e.lead == round((6 + needs) * 100) and e.appears(0) == 500 - e.lead and not e.drawn()[(0,)][1], (e.lead, needs)      # the count-in starts 1 s before the song
    assert all(what in look(e) for what in ("Title Card configured minimum", "Count-in, 4 seconds", "Drawing the first lyrics (MP3+G)")) and e.count_ins()[0][0][0] == -100, look(e)


def test_silence_with_a_full_song_shift():
    noise()
    pad = sure(TITLE + big(1)).lead
    e = sure(TITLE + big(1), full_song_shift=-.5)
    assert e.lead == pad + 50 and not e.drawn()[(0,)][1], (e.lead, pad)      # the words light up half a second early: the drawing has to be done by then


def test_silence_with_an_early_appears():
    noise()
    pad = sure(TITLE + big(1)).lead
    e = sure(TITLE + "[screen | appears 0:00.00]\n" + big(2))
    assert e.lead == pad - 100 and not e.drawn()[(0,)][1], (e.lead, pad)      # an Appears that isn't early enough doesn't stand in the way


def test_silence_without_a_title_card_minimum():
    noise()
    pad = sure(TITLE + big(1)).lead
    e = sure("[Hi@0:00.00 | mp3g noise (mp3g).png]\n\n" + big(2), app=APP)
    # a Title Card with no minimum stays up as long as it was
    assert e.lead == pad - 500 and e.appears(0) == 100 - e.lead and not e.drawn()[(0,)][1] and "only up for 1.0" in e.drawn()[0][1], (e.lead, e.drawn())
    press(e, "0")
    assert f"~ {e.lead / 100:.1f} s of silence ~" in look(e) and "Drawing the first lyrics (MP3+G)" in look(e) and "configured minimum" not in look(e), look(e)


def test_lyrics_that_come_up_at_once():
    noise()
    e = sure(TITLE + big(1), app=APP)
    assert e.lead == 0 and e.drawn() == {}      # the lyrics come up at once, the card never shows: nothing is drawn in view


def test_late_enough_for_appears():
    noise()
    e = sure(TITLE + big(20))
    assert e.lead == 0 and "Set Appears to 0:1" in e.drawn()[(0,)][1], e.drawn()      # late enough for Appears: that is the user's call


def test_a_later_screen_gets_no_silence():
    noise()
    e = sure("one@0:01.00\n\n[Hi@0:01.20 | mp3g noise (mp3g).png]\n\n" + big(2))
    assert e.lead == 0 and "the first word is sung after" in e.drawn()[(1,)][1], e.drawn()      # a later screen: no time to ask for that Appears could give


def test_the_silence_grows_when_the_answer_comes():
    """In the Karaoke Editor the measuring takes a moment: the silence grows when the answer comes, the sound gets it, and the very start stays the very start."""
    noise()
    pad = sure(TITLE + big(1)).lead
    e = start(TITLE + big(1), cards=False, app=FIVE)
    assert (e.lead, e.at, e.audio.extra[0]) == (500, -500, 500)
    for _ in range(500):
        if e.room(e.laid_out()):
            break
        editor.time.sleep(.02)
    editor.loop(e, Keys(e))
    assert (e.lead, e.at, e.audio.extra[0], e.audio.t) == (pad, -pad, pad, -pad), (e.lead, e.at, e.audio.extra[0], e.audio.t)
    e.helper.close()
