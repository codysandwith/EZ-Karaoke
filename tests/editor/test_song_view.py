"""The whole song: playing, the cursor, the silences, leaving and coming back."""
import re

from ez_karaoke import editor, lyricfile as lf
from songs import CR, ESC, REDO, SHOWS, SONG, SUNG, UNDO, UNSUNG, color, line, lit, look, pause_at, press, start, text, with_beats, word


def test_play_pause_jump_and_restart():
    """The whole song: play, pause, jump, restart, also with the media keys. Pausing lands on what is on screen, as a whole line."""
    for play, stop, back, on in ((" ", "0", "left", "right"), ("media play", "media stop", "media previous", "media next")):
        e = start()
        assert e.at == 0
        e.key(play)
        assert e.audio.playing and e.audio.t == 0
        e.audio.t = 1060
        e.key(on)
        assert e.audio.t == 2060 and e.audio.playing
        e.key(back)
        e.key(back)
        assert e.audio.t == 60
        e.key(back)
        assert e.audio.t == 0
        e.audio.t = 1060
        e.key(play)
        assert not e.audio.playing and word(e) == ("one", 1000)
        e.key(play)
        assert e.audio.t == 1060
        e.key(play)
        e.key(on)
        assert e.at == 2060 and word(e)[0] == "Interlude"
        e.key(play)
        assert e.audio.t == 2060
        e.key(stop)
        assert e.audio.t == 0 and e.audio.playing
        e.key(play)
        e.key(on)
        e.key(stop)
        assert e.at == 0 and word(e)[0] == SHOWS
        e.key(play)
        assert e.audio.t == 0


def test_pausing_lands_on_what_is_on_screen():
    for t, what in ((0, SHOWS), (499, SHOWS), (500, "Intro"), (890, "Intro"), (950, "screen 1"), (999, "screen 1"), (1000, "one"), (1890, "six"), (1900, "Interlude"), (3000, "Interlude"), (3950, "screen 3"), (4000, "nine")):
        e = start()
        pause_at(e, t)
        assert word(e)[0] == what, (t, word(e))
        assert what in lit(e), (t, lit(e))
        e.key(" ")
        assert e.audio.t == t
        assert (what if t != 1890 else "eight") in lit(e), (t, lit(e))


def test_paused_shows_the_line_and_playing_shows_the_word():
    e = start()
    pause_at(e, 1060)
    assert lit(e) == "one two three", lit(e)
    e.key(" ")
    assert lit(e) == "two", lit(e)      # paused: the line. Playing: the word


def test_nothing_is_lit_before_the_first_lyrics():
    e = start("one@0:03.00 two@0:04.00\n")
    press(e, "up", "up", "del")
    e.audio.playing = True
    e.audio.t = 100
    assert not lit(e)


def test_a_long_gap_gets_an_interlude():
    assert "[Interlude@0:19.00]" in text(start())


def test_up_and_down_go_through_cards_screens_and_lines():
    """Up and down go through cards, screens and lines, and SPACE then plays from there."""
    e = start()
    seen = []
    for _ in range(12):
        seen.append(word(e)[0])
        e.key("down")
    assert seen == [SHOWS, "Intro", "screen 1", "one", "four", "screen 2", "six", "Interlude", "screen 3", "nine", "nine", "nine"], seen
    press(e, "up", "up", " ")
    assert e.audio.t == 1900 - 150
    press(e, " ")
    pause_at(e, 1210)
    press(e, "down", "down", " ")
    assert e.audio.t == 1400 - 150
    def go(t, k, to, what): e.audio.t = t; e.key(k); assert e.audio.t == to and e.text_of(e.showing(to)) == what, (t, k, e.audio.t, e.showing(to))
    go(1100, "up", 500, "Intro")
    go(1350, "up", 1000, "one")
    go(1750, "up", 1350, "five")
    go(550, "up", 0, SHOWS)
    go(100, "down", 500, "Intro")
    e.key("down")
    assert e.audio.t == 1000
    e.key("down")
    assert e.audio.t == 1150
    e.key("down")
    assert e.audio.t == 1350
    e.key("down")
    assert e.audio.t == 1900


def test_keys_that_are_gone_do_nothing():
    """Keys that are gone do nothing."""
    e = start()
    first = text(e)
    pause_at(e, 1060)
    press(e, *"mbrydxlcnae1h[],.<>k", "\t")
    assert text(e) == first and not e.prompt and not e.help and e.view is None
    press(e, "?")
    assert e.help and lit(e) == " OK "
    press(e, "x", " ", "del")                       # only Enter and ESC close it
    assert e.help and not e.audio.playing
    press(e, CR, "/")
    assert e.help
    press(e, ESC, " ", "?")
    assert e.help and e.audio.playing
    press(e, ESC, "del")
    assert text(e) == first and "pause first" in e.message
    for w, h in ((80, 24), (100, 30)):
        press(e, "?"); e.draw(w, h); press(e, "end")
        assert " OK " in "".join(e.draw(w, h))
        press(e, CR)


def test_the_main_help_from_the_help():
    """? on a help page opens the main help; Enter or ESC goes back one page."""
    e = start()
    for close in (CR, ESC):
        press(e, "?", "?")
        assert "Help: Main" in look(e) and "THE SONG" not in look(e) and lit(e) == " OK "
        press(e, "?")
        assert "Help: Main" in look(e)
        press(e, close)
        assert "THE SONG" in look(e)
        press(e, close)
        assert not e.help and "THE SONG" not in look(e) and e.done is None


def test_the_keys_at_the_bottom():
    """Those that work the same everywhere aren't there, and ? help is on the right. t says what it does."""
    e = start()
    def foot(n=1): return look(e).split("\n")[-n]
    gone = ("up/down", "ESC", "CTRL+Z", "CTRL+Y")
    whole = foot()
    line(e, "one")
    press(e, CR)
    assert foot() == "  > one " and "ESC" not in look(e)      # nothing below what is typed
    press(e, ESC, ESC)
    e = start()
    assert foot(2) == "Player: SPACE play/pause   + - speed   left/right 10 s   0 restart   TAB track" and whole.startswith("Lyrics: Enter edit   i insert   DELETE delete   s shift everything ")
    press(e, "i")
    assert foot() == "l line   s screen   c card (an Interlude)   ESC nothing"
    press(e, ESC)
    line(e, "one")
    words = foot()
    assert foot(3) == "Player: SPACE play/pause   + - speed   0 restart line   TAB track" and foot(2) == "Lyric: , . adjust timing   < > fine adjust   Enter edit   a add word   DELETE delete word" and words.startswith("Line: t line timing   \\ split line   i insert after ")
    press(e, "up")
    screen = foot()
    assert all(f.endswith("? help") and len(f) == 139 and not any(g in f for g in gone) for f in (whole, words, screen)), (whole, words, screen)
    assert foot(2) == "Player: SPACE play/pause   + - speed   TAB track" and screen.startswith("Screen: t screen appearance time ")
    e = start()
    press(e, CR)
    assert foot().startswith("t card appearance time  ") and foot().endswith("  ? help") and "preview" not in foot()
    press(e, "down", "down", "down")
    assert foot().startswith("t card appearance time   p preview  ") and foot().endswith("  ? help")


def test_the_help_of_a_card():
    """? in the settings of a card opens a page of its own, whole in 80 by 24, and closing it leaves the same setting picked."""
    e = start()
    first = text(e)
    press(e, CR, "down", "?")
    page = [re.sub(r"\x1b\[[\d;]+m", "", l) for l in e.draw(80, 24)]
    assert "Help: Card" in look(e) and "THE SONG" not in look(e) and lit(e) == " OK "
    assert "back to the App Settings" in "".join(page) and " OK " in "".join(page) and max(map(len, page)) <= 80 and not any("…" in l for l in page), page
    press(e, "?")
    assert "Help: Main" in look(e)
    press(e, ESC)
    assert "Help: Card" in look(e)
    press(e, CR)
    assert not e.help and e.panel == 1 and text(e) == first


def test_speed():
    """Slower and faster, anywhere but in a text. Not a change to the song, and back to normal next time."""
    e = start()
    first = text(e)
    press(e, "+")
    assert e.audio.speed == 100 and "SPEED" not in look(e)
    press(e, "-", "-", " ")
    assert e.audio.speed == 50 and "50% SPEED" in look(e) and e.audio.playing
    press(e, " ", "-", "-", "-")
    assert e.audio.speed == 25
    line(e, "one")
    assert e.audio.region == (994, 1156) and "25% SPEED" in look(e)
    press(e, "=")
    assert e.audio.region == (975, 1175) and e.audio.playing
    press(e, "up", "+")
    assert e.audio.speed == 75 and e.panel is not None
    press(e, "down", "t", "-")
    assert e.nudging and e.audio.speed == 50
    press(e, ESC, CR, "-", ESC)
    assert "one-@" in text(e) and e.audio.speed == 50
    press(e, UNDO)
    assert text(e) == first and not e.undo and start(None, e.project.folder).audio.speed == 100 and "speed" not in e.lyrics.history.read_text().lower()


def test_silence_is_pointed_out():
    """Long stretches with no lyrics and no interlude are pointed out, in the right place: start, middle (between screens, lines and words) and end."""
    e = start()
    assert look(e).count("silence") == 1 and "~ 19 s of silence ~" in look(e), look(e)      # interludes fill the rest
    e.audio.playing = True
    e.audio.t = 5000
    assert "~ 19 s of silence, 10 to go ~" in look(e), look(e)
    pause_at(e, 1500)
    press(e, "down", "del")
    assert "~ 24 s of silence ~" in look(e), look(e)      # without one, it's silence again


def test_silence_at_the_start():
    e = start()
    press(e, "down", "del", "del")
    assert "~ 10 s of silence ~" in look(e), look(e)
    e.audio.playing = True
    e.audio.t = 750
    assert "~ 10 s of silence, 3 to go ~" in look(e), look(e)


def test_silence_around_cards():
    e = start(cards=False, text="[Hi@0:00.00 | until 0:03.00]\n\none@0:20.00\n\n[Late@0:30.00]\n")
    l = look(e)
    assert l.index("[ Hi") < l.index("~ 17 s") < l.index("one") < l.index("~ 10 s") < l.index("[ Late") and l.count("silence") == 2, l
    press(e, "\r")
    assert "~ 17 s" in look(e)      # also with its settings open


def test_silence_before_a_count_in():
    e = start(cards=False, text="one@0:01.00\n\n[screen | count 4 beats]\ntwo@0:20.00\n\n[Bye@0:21.00]\n")
    assert "~ 18 s" in look(e) or "~ 19 s" in look(e), look(e)
    assert look(e).count("silence") == 1


def test_silence_inside_a_line():
    e = start("a@0:01.00 b@0:09.00\nc@0:20.00\n")
    assert "~ 8 s of silence after 'a' ~" in look(e) and "~ 10 s" in look(e) and look(e).index("~ 10 s") < look(e).index("    c\n"), look(e)


def test_a_short_wait_is_no_silence():
    e = start("a@0:03.00 b@0:08.40\n" + "c@0:09.00\n")
    assert look(e).count("silence") == 1, look(e)


def test_lyrics_that_are_not_on_screen_are_gray():
    """Lyrics are gray while they are not on screen: before they come up, and once a card has replaced them; not while being edited."""
    for t, w, c in ((0, "two", editor.DIM), (890, "two", editor.DIM), (950, "two", UNSUNG), (1100, "two", SUNG), (1850, "six", SUNG), (1950, "six", editor.DIM), (3950, "ten", UNSUNG)):
        for playing in (True, False):
            e = start()
            e.audio.playing = True
            e.audio.t = t
            if not playing:
                e.key(" ")
            assert color(e, w) == c, (t, w, playing, color(e, w))


def test_lyrics_stay_bright_while_they_are_edited():
    e = start()
    pause_at(e, 0)
    press(e, "down", "down", "down")
    assert word(e)[0] == "one"
    press(e, "up", "down")
    assert color(e, "two") == UNSUNG


def test_a_count_in_is_shown_while_playing():
    folder = with_beats()
    e = start(SONG, folder)
    e.key(" ")
    e.audio.t = 860
    assert "◆ ◆ ◆ ◆" in look(e)


def test_restart_while_playing():
    e = start()
    e.key(" ")
    e.audio.t = 3000
    e.key("0")
    assert e.audio.playing and e.audio.t == 0 and "restart" in look(e)


def test_undo_the_place_and_hand_edits_survive_quitting():
    """Undo and redo survive quitting; so does the place."""
    e = line(start(), "one", 1)
    original = text(e)
    press(e, ".", ".", "del")
    after = text(e)
    press(e, UNDO, ESC)
    pause_at(e, 1420)
    f = start(None, e.project.folder)
    assert word(f) == ("six", 1400) and f.at == 1420
    press(f, REDO)
    assert text(f) == after
    press(f, UNDO, UNDO, UNDO)
    assert text(f) == original
    press(f, UNDO)
    assert "Nothing" in f.message
    press(f, REDO, REDO, REDO)
    assert text(f) == after
    # a hand edit between sessions becomes one undo step; words without times get some
    f.lyrics.words.write_text(f.lyrics.words.read_text(encoding="utf-8").replace("ten@0:40.50", "ten@0:40.50 eleven"), encoding="utf-8")
    assert f.lyrics.drift()["Screens 1"].at == 10
    f.lyrics.repair("Screens 1")
    assert not f.lyrics.drift()
    g = start(None, f.project.folder)
    assert not lf.parse(text(g))[1] and "ten@0:40.50 eleven@0:40.90" in text(g), text(g)
    press(g, UNDO)
    assert text(g) == after
    # leaving
    press(g, "q")
    assert g.done is None
    press(g, " ", ESC)
    assert g.done == 0 and not g.audio.playing


def test_escape_from_the_deepest_level():
    e = line(start(), "one")
    press(e, CR, ESC, "t")
    press(e, *[ESC] * 9)
    assert e.done == 0      # from the deepest level out


def test_font_too_small():
    """Too small, too big, and the biggest screen."""
    e = start(font_size={"mp4": 20, "mp3g": 26})
    assert "too small to read" in look(e) and "too big" not in look(e) and "(Biggest" not in look(e)


def test_biggest_screen():
    wide = " ".join(f"{w}@0:{10 + i}.00" for i, w in enumerate(["supercalifragilistic"] * 24))
    e = start(wide + "\n\nla@0:50.00\n")
    assert "(Biggest)" in look(e), look(e)


def test_font_too_big():
    wide = " ".join(f"{w}@0:{10 + i}.00" for i, w in enumerate(["supercalifragilistic"] * 24))
    e = start(wide + "\n\nla@0:50.00\n", font_size={"mp4": 90, "mp3g": 40})
    assert "too big to fit" in look(e)
    # ---- the title card has its minimum: silence is added, and the song can be played from inside it
