"""The Audio Sequences in the Karaoke Editor: which track plays from when. The song: screens at 10, 14 and 40 s, an Intro and an Interlude."""
import re

import pytest
from ez_karaoke import build, editor, pitch, project as pj
from songs import APP, CR, ESC, FIVE, Keys, REDO, SONG, UNDO, lit, look, new, on, pause_at, press, setting, settings, start
from test_pitch_pipe import sing

DEUX, ANVUEW, VOCALS = "deux.ckpt/x_(Instrumental).wav", "anvuew.ckpt/x_(Instrumental).wav", "deux.ckpt/x_(Vocals).wav"
ABC = "aa@0:05.00\nbb@0:10.00\ncc@0:20.00\n\ndd@0:30.00\n"
UNSET = "Audio not set - press 'u'"
plain = lambda e, *size: re.sub(r"\x1b\[[\d;]+m", "", "\n".join(e.draw(*size or (100, 60))))
saved = lambda e: pj.Project(e.project.folder).tracks()
bare = lambda seqs: [s[:2] for s in seqs]                # without their fades
fades = lambda e: [s[2:] for s in pj.Project(e.project.folder).sequences()]


def song(text=SONG, *marks, app=APP, **more):
    folder = new()
    for n in (DEUX, ANVUEW, VOCALS): f = folder / "stems" / n; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x"); (f.parent / "done").touch()
    e = start(text, folder, app=app, **{"song": "song.wav", **more})
    if marks: e.project.set_tracks([list(m) for m in marks]); e = editor.Editor(e.project, "mp4", e.audio, app)
    return e


def at(e, t, name=None):
    """Pause here, press u, and pick a track."""
    pause_at(e, t); press(e, "u"); assert e.seq is not None, e.message
    if name: e.picked_track(name)
    return e
def pointed(e): return next(l for l in plain(e).split("\n") if "►" in l).strip()


# ---- no audio
def test_nothing_is_set_to_begin_with():
    e = song(); page = look(e).split("\n"); assert page.index(UNSET) + 1 == page.index("Downbeat not set") if "Downbeat not set" in page else UNSET in page
    assert f"\x1b[91m{UNSET}" in "\n".join(e.draw(140, 60)) and "►" not in look(e)
    settings(e, 2); assert UNSET in look(e); e.close_screen(); e.mark_downbeat(); assert UNSET not in look(e)


def test_the_first_one_begins_at_the_start():
    e = song(); at(e, 3000); assert e.seq == 0 and bare(e.seqs) == [[0, ""]] and saved(e) == []
    assert re.search(r"S1►.*\n", plain(e)) and re.search(r"Sequence +S1\n +Audio Track +<None>\n +Begins +0:00\.00\n +Fade-in +<None>\n +Fade-out +<None>\n +Ends +end of song\n", plain(e)), plain(e)
    press(e, "t", "."); assert "S1 always begins at 0:00.00." in e.message and e.seqs[0][0] == 0
    press(e, "up", CR); assert e.asked == "audio"; e.asked = None; e.picked_track(ANVUEW); assert saved(e) == [[0, ANVUEW]] and UNSET not in look(e)
    press(e, ESC); assert e.seq is None and saved(e) == [[0, ANVUEW]] and "S1►" in plain(e)


def test_leaving_without_a_track_is_no_sequence():
    e = song(); at(e, 1500); press(e, ESC); assert e.seq is None and not e.removing and bare(e.seqs) == [] == saved(e) and UNSET in look(e) and not e.undo
    e = song(SONG, (0, ANVUEW)); at(e, 1500); press(e, "del"); assert e.seq is None and saved(e) == [[0, ANVUEW]]


def test_the_title_card_may_be_later():
    e = song(SONG.replace("one@", "[Hi@0:08.00]\n\none@", 1)); at(e, 1200, DEUX); assert saved(e) == [[0, DEUX]]


# ---- u
def test_u_opens_the_one_that_is_there():
    e = song(ABC, (0, ANVUEW), (600, DEUX), (700, ANVUEW)); on(e, "aa"); press(e, "u"); assert e.seq == 1 and len(e.seqs) == 3        # the first of the two
    press(e, ESC); on(e, "bb"); e.at = 1500; press(e, "u"); assert e.seqs[e.seq][:2] == [1000, ""] and e.seq == 3


def test_a_new_one_begins_at_what_is_highlighted():
    """Once the cursor has been moved, the music no longer counts: a line begins at its first word, a screen when it appears, a card at its own start."""
    e = song(SONG, (0, ANVUEW)); card = next(r for r, x in enumerate(e.rows) if x[0] == "interlude" and x[2] > 1500)
    for place, begins in (([card, 0], e.rows[card][2]), ([next(r for r, x in enumerate(e.rows) if x[0] == "line" and e.pieces(r)[0][0] == "six"), -1], e.appears(1)), ([on(e, "four").cur[0], 0], 1200)):
        pause_at(e, 4050); e.cur, e.moved = place, True; press(e, "u"); assert e.seqs[e.seq][:2] == [begins, ""] and e.cur == place, (place, e.seqs); press(e, ESC)
    pause_at(e, 4050); press(e, "up", "u"); assert e.seqs[e.seq][0] != 4050


def test_the_exact_spot_after_a_pause():
    """Also when a new one was dropped again. Not after moving, or after playing something else meanwhile."""
    e = song(ABC, (0, ANVUEW))
    for _ in range(2): pause_at(e, 2345) if not e.at else None; press(e, "u"); assert e.seqs[e.seq][:2] == [2345, ""]; press(e, ESC)
    press(e, "down", "u"); assert e.seqs[e.seq][0] == e.appears(1); press(e, ESC, "u"); assert e.seqs[e.seq][0] == e.appears(1)


def test_u_while_it_plays():
    e = song(ABC, (0, ANVUEW)); e.audio.playing, e.audio.t = True, 2345; press(e, "u"); assert not e.audio.playing and e.seqs[e.seq][:2] == [2345, ""]


def test_not_on_top_of_another():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); pause_at(e, 1505); on(e, "cc"); e.moved = False; press(e, "u"); assert e.seq is None and "S2 already begins at 0:15.00." in e.message


def test_ninety_nine_is_the_most():
    e = song(ABC, *[(i * 20, DEUX if i % 2 else ANVUEW) for i in range(99)]); on(e, "dd"); e.at = 3500; press(e, "u"); assert e.seq is None and "no more than 99" in e.message


# ---- where it is shown
def test_the_example():
    """At 6 s it points at line A and opens above it. At 15 s that is line B."""
    e = song(ABC, (0, ANVUEW)); at(e, 600, DEUX); lines = lambda: [l for l in plain(e).split("\n") if l.strip()]
    def around(): p = lines(); i = next(i for i, l in enumerate(p) if "S2►" in l); return p[i], p[i - 1]
    assert around()[0].split() == ["S2►", "aa", "\\"] and "Ends" in around()[1]
    press(e, "t", CR); press(e, *["\b"] * 9, *"0:15", CR); assert around()[0].split() == ["S2►", "bb", "\\"] and "Ends" in around()[1] and saved(e)[1] == [1500, DEUX]
    p = lines(); assert any(l.split()[:1] == ["aa"] for l in p[:p.index(around()[0]) - 6]) and sum("Audio Track" in l for l in p) == 1


def test_several_at_one_line_and_the_margin():
    e = song(ABC, (0, ANVUEW)); narrow = next(l for l in plain(e).split("\n") if "dd" in l); assert "S1►" in pointed(e)
    e = song(ABC, (0, ANVUEW), (600, DEUX), (700, ANVUEW), (800, DEUX), (1200, ANVUEW)); assert re.search(r"^S2-4►    aa", plain(e), re.MULTILINE) and re.search(r"^  S5►    bb", plain(e), re.MULTILINE), plain(e)
    assert next(l for l in plain(e).split("\n") if "dd" in l) == "  " + narrow
    light = editor.BLUE; assert f"{light}S2-4►" in "\n".join(e.draw(100, 60))


def test_a_screen_is_pointed_at():
    """Screen 2 comes up at 29 s and is sung from 30 s. What begins in between points at the screen, and opens above it, with the screen before it still in view."""
    e = song(ABC, (0, ANVUEW), (2899, DEUX)); assert e.appears(1) == 2900 and re.search(r"S2► +cc", plain(e)), plain(e)
    on(e, "cc"); press(e, "u", "t"); e.begin(2900); opened = r" cc\n[^►]*\n\n +Sequence +S2\n.*\n.*\n.*\n +Fade-out +<None>\n +Ends +end of song\n\nS2►  --- screen 2 \[0:29\.00\]"
    for c in (2900, 2999): e.begin(c); assert re.search(opened, plain(e)), plain(e)
    assert "--- screen 2" in plain(e, 80, 16) and "Begins" in plain(e, 80, 16)          # also in a small window
    e.begin(3000); assert re.search(r"Ends +end of song\n\nS2► +dd", plain(e)), plain(e)
    e.begin(2950); press(e, ESC); assert e.cur == [e.points_at(2950)[0], -1] and re.search(r"S2►  --- screen 2", plain(e)), plain(e)
    press(e, "u"); assert e.seq == 1 and len(e.seqs) == 2; press(e, ESC)                   # u on the screen's own line opens it
    on(e, "dd"); press(e, "u"); assert e.seqs[e.seq][:2] == [3000, ""]             # and on its first line it does not


def test_a_card_is_pointed_at():
    e = song(SONG, (0, ANVUEW), (2000, DEUX)); e.cur, e.moved = [next(r for r, x in enumerate(e.rows) if x[0] == "interlude" and x[2] > 1500), 0], True
    assert re.search(r"S2►  \[ Interlude", plain(e)), plain(e); press(e, "u"); assert e.seq == 1 and re.search(r"Ends +end of song\n\n *S2►  \[ Interlude", plain(e)), plain(e)
    press(e, ESC, CR); assert e.panel is not None and re.search(r"S2►  Card\n", plain(e)), plain(e)


@pytest.mark.parametrize("size", [(60, 20), (80, 24), (140, 60)])
def test_it_fits(size):
    e = song(ABC, *[(i * 20, DEUX if i % 2 else ANVUEW) for i in range(99)]); on(e, "aa"); press(e, "u")
    for keys in ((), ("t",), ("del",)):
        press(e, *keys); page = plain(e, *size).split("\n"); assert len(page) == size[1] and max(map(len, page)) <= size[0] and "S26-50►" in "\n".join(page) and "Audio Track" in "\n".join(page), "\n".join(page)


def test_its_color_and_its_keys():
    e = song(ABC, (0, ANVUEW)); at(e, 600, DEUX); page = "\n".join(e.draw(140, 60)); assert f"{editor.BLUE} Begins" in page and f"{editor.BLUE}\x1b[7m Audio Track" in page and lit(e).strip() == "Audio Track"
    foot = plain(e, 140, 60).split("\n")[-2:]; assert foot[0].startswith("Player: SPACE play/pause   + - speed") and foot[1].startswith("Sequence: Enter pick track   t timing   left/right previous/next   DELETE remove   ESC done") and foot[1].endswith("? help") and "Lyrics" not in look(e) and "TAB" not in look(e)
    press(e, "\t", "i", "s", "u"); assert e.seq == 1 and not e.menu and not e.shifting


def test_left_and_right_go_through_all_of_them():
    """In order, wherever they are, also two at one line. They stop at the ends."""
    e = song(ABC, (0, ANVUEW), (600, DEUX), (700, ANVUEW), (2100, DEUX)); on(e, "aa"); press(e, "u"); assert e.seq == 1; seen = []
    for k in ("right", "right", "right", "left", "left", "left", "left"): press(e, k); seen.append(e.seq); assert e.cur == e.points_at(e.seqs[e.seq][0]) and re.search(rf"Sequence +S{e.seq + 1}\n", plain(e))
    assert seen == [2, 3, 3, 2, 1, 0, 0] and "This is the first one." in look(e) and len(saved(e)) == 4 and not e.undo
    press(e, "right", "t", "right", "."); assert e.part == 1 and saved(e)[2][0] == 705        # the time stays selected
    e.key(" "); assert e.audio.playing; press(e, "right"); assert not e.audio.playing and e.seq == 3


def test_left_and_right_from_one_without_a_track():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); at(e, 700); assert e.seq == 1; press(e, "right"); assert bare(e.seqs) == saved(e) == [[0, ANVUEW], [1500, DEUX]] and e.seq == 1
    press(e, ESC); at(e, 700); press(e, "left"); assert e.seq == 0 and len(e.seqs) == 2
    press(e, "right"); e.picked_track(""); press(e, "left"); assert e.removing and e.seq == 1; press(e, "n"); assert e.seqs[1][:2] == [1500, ""]


def test_its_help():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); on(e, "bb"); press(e, "u", "?"); assert "Help: Audio Sequence" in look(e) and "Used by both MP4 and MP3+G" in look(e) and "previous / next sequence" in look(e)
    press(e, ESC); assert not e.help and e.seq == 1; press(e, ESC, "?"); assert "Audio Sequences: choose which" in look(e)


# ---- the time
def test_it_can_go_past_others():
    e = song(ABC, (0, ANVUEW), (1000, DEUX), (2000, ANVUEW)); on(e, "bb"); press(e, "u", "t", CR); press(e, *["\b"] * 9, *"25", CR)
    assert e.seq == 2 and saved(e) == [[0, ANVUEW], [2000, ANVUEW], [2500, DEUX]] and re.search(r"Sequence +S3\n", plain(e))
    e.begin(2012); press(e, "<", "<", "<"); assert e.seqs[e.seq][:2] == [1990, DEUX] and e.seq == 1       # it jumps over the one at 20 s
    press(e, CR); press(e, *["\b"] * 9, *"0:20.02", CR); assert "S3 already begins there." in e.message and e.seqs[1][0] == 1990
    e.begin(GAP := editor.GAP); press(e, "<"); assert e.seqs[1][0] == GAP and "as far as" in e.message; e.begin(99999); assert e.seqs[1][0] == GAP
    press(e, CR, "x", CR); assert "Type a time like" in e.message
    press(e, "up", ","); assert "Press t first" in e.message


def test_times_are_those_of_the_editor():
    e = song("one@0:02.00 two@0:03.00\n\nthree@0:20.00\n", (0, ANVUEW), app=FIVE); at(e, 1990, DEUX); assert e.lead > 0 and e.clock(1990) != "0:19.90" and re.search(rf"Begins +{re.escape(e.clock(1990))}\n", plain(e))
    press(e, "t", CR); assert e.prompt[1] == e.clock(1990); press(e, CR); assert saved(e)[1][0] == 1990 and re.search(r"S1►", plain(e))


def test_sound():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); on(e, "bb"); press(e, "u"); assert e.sequenced and len(e.audio.track) == 2; press(e, " "); assert e.audio.playing and e.audio.t == 1300
    e.audio.t = 1700; press(e, " "); assert e.at == 1700 and not e.audio.playing; e.key(" "); e.audio.t = 1800; e.ended(); assert not e.audio.playing and e.seq == 1
    press(e, ESC); assert not e.sequenced and e.audio.track is None         # back to what was heard before
    press(e, "\t", "u"); e.picked_track(VOCALS); assert e.audio.track[1][1].name == "x_(Vocals).wav"; press(e, ESC); assert e.sequenced


# ---- removing and undoing
def test_removing():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); on(e, "bb"); press(e, "u", "del"); assert "Remove S2?" in look(e); press(e, "n"); assert e.seq == 1 and not e.removing
    press(e, "del", "y"); assert e.seq is None and saved(e) == [[0, ANVUEW]]; press(e, UNDO); assert saved(e) == [[0, ANVUEW], [1500, DEUX]] == bare(e.seqs); press(e, REDO); assert saved(e) == [[0, ANVUEW]]


def test_none_for_one_that_was_there():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); on(e, "bb"); press(e, "u"); e.picked_track(""); assert saved(e)[1] == [1500, DEUX] and "<None>" in look(e)
    press(e, ESC); assert e.removing; press(e, "n"); assert e.seq == 1; press(e, ESC, "y"); assert saved(e) == [[0, ANVUEW]] and e.seq is None


def test_the_next_one_takes_the_place_of_the_first():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); e.cur = e.points_at(0); press(e, "u", "del"); assert "S2 then begins at 0:00.00, and becomes S1." in look(e); press(e, "y"); assert saved(e) == [[0, DEUX]]
    press(e, "u", "del", "y"); assert saved(e) == [] and UNSET in look(e)


def test_undo_mixes_with_the_words():
    e = song(ABC, (0, ANVUEW)); at(e, 1500, DEUX); press(e, "t", "."); press(e, UNDO); assert saved(e)[1][0] == 1500 and e.seq == 1; press(e, UNDO); assert e.seq is None and saved(e) == [[0, ANVUEW]]
    press(e, REDO); assert saved(e)[1] == [1500, DEUX]; on(e, "dd"); press(e, "del"); press(e, UNDO); assert saved(e)[1] == [1500, DEUX] and "dd" in look(e)
    again = editor.Editor(e.project, "mp4", e.audio, APP); press(again, UNDO); assert saved(again) == [[0, ANVUEW]]


def test_the_words_move_and_it_stays():
    e = song(ABC, (0, ANVUEW), (1200, DEUX)); on(e, "bb"); press(e, "s", *"." * 60, ESC); assert saved(e)[1] == [1200, DEUX] and next(p for p, m in e.markers().items() if "2" in m) == tuple(e.points_at(1200))


# ---- the list, and the file
def test_the_real_loop_with_its_list():
    e = song(ABC, (0, ANVUEW)); at(e, 1500); k = Keys(e, CR); k.menu = ["down", CR]; editor.loop(e, k); page = k.pages[0]
    assert "Audio Track of S2" in page and page.index("<None>") < page.index("deux: Instrumental") < page.index("deux: Vocals") < page.index("the original song") and saved(e)[1] == [1500, ANVUEW]
    e.done = None; k = Keys(e, CR); k.menu = [ESC]; editor.loop(e, k); assert saved(e)[1] == [1500, ANVUEW]


def test_a_track_that_is_gone():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); (e.project.folder / "stems" / DEUX).unlink(); on(e, "bb"); press(e, "u"); assert "deux: Instrumental is gone" in look(e) and e.audio.track[1] == (1500, None)


def test_what_is_written_wrong_is_left_out():
    e = song(karaoke_audio=ANVUEW, audio_switches=[{"from": 30, "track": DEUX}, {"from": "x", "track": DEUX}, "no", {"from": 20.5, "track": ANVUEW}, {"from": 5}]); assert bare(e.kept) == [[0, ANVUEW], [2050, ANVUEW], [3000, DEUX]]
    assert song(audio_switches=[{"from": 30, "track": DEUX}]).kept == [[0, DEUX, 0, 0]] and song(karaoke_audio=DEUX, audio_switches="no").kept == [[0, DEUX, 0, 0]]
    e = song(ABC, (0, DEUX), (1500, ANVUEW)); assert setting(e.project.folder, "audio_switches") == [{"from": 15.0, "track": ANVUEW}]


def test_make_karaoke_says_when_there_is_none():
    e = song(); said = lambda: editor.problems(e.project, "mp4", APP, 60)[0]; assert said()[0] == "No Audio set - using original audio"; e.project.set_tracks([[0, DEUX]]); assert not any("No Audio" in x for x in said())


def test_the_pitch_pipe_knows_what_is_quiet_across_a_switch():
    e = song(); folder = e.project.folder / "stems"; sing(folder / DEUX, (3, None), (20, 50)); sing(folder / ANVUEW, (1, None), (1, 50), (20, None))
    def quiet(*marks): e.project.set_tracks([[0, ANVUEW], *([round(a * 100), n] for a, n in marks)]); return round(build.quiet(e.project, e.rows), 1)
    e.rows[0] = ("interlude", "Hi", 0, {**e.rows[0][3], "pitch": 56, "kind": "title"})
    assert quiet() == 1 and quiet((.5, DEUX)) == pitch.ROOM and quiet((.5, DEUX), (1.5, ANVUEW)) == 1.5


# ---- fades
def test_fades_are_off_until_they_are_set():
    e = song(ABC, (0, ANVUEW), (1500, DEUX), (2500, ANVUEW)); on(e, "bb"); press(e, "u"); assert re.search(r"Begins +0:15\.00\n +Fade-in +<None>\n +Fade-out +<None>\n +Ends +0:25\.00\n", plain(e)), plain(e)
    assert e.audio.fades is None and setting(e.project.folder, "audio_switches") == [{"from": 15.0, "track": DEUX}, {"from": 25.0, "track": ANVUEW}]
    seen = [lit(e).strip()]
    for k in ("down", "down", "down", "down", "up", "up", "up", "up"): press(e, k); seen.append(lit(e).strip())
    assert seen == ["Audio Track", "Begins", "Fade-in", "Fade-out", "Fade-out", "Fade-in", "Begins", "Audio Track", "Audio Track"]


def test_setting_a_fade():
    """Typed, or step by step. 0 or nothing is none. Saved at once, heard at once, and one undo takes it back."""
    e = song(ABC, (0, ANVUEW), (1500, DEUX), (2500, ANVUEW)); on(e, "bb"); press(e, "u", "down", "down", CR); assert "Fade-in (seconds)" in look(e); press(e, *".5", CR)
    assert fades(e) == [[0, 0], [50, 0], [0, 0]] and re.search(r"Fade-in +0\.50 s\n", plain(e)) and e.audio.fades == ([(0, 0), (50, 0), (0, 0)], e.start, e.finish)
    press(e, ".", ">"); assert fades(e)[1] == [56, 0]; press(e, "down", ",", "."); assert fades(e)[1] == [56, 5]; press(e, ",", ","); assert fades(e)[1] == [56, 0] and re.search(r"Fade-out +<None>", plain(e))
    press(e, UNDO); assert fades(e)[1] == [56, 5] and e.seq == 1; press(e, REDO); assert fades(e)[1] == [56, 0]
    press(e, "up", CR); assert e.prompt[1] == "0.56"; press(e, CR); assert fades(e)[1] == [56, 0]; press(e, CR, "x", CR); assert "Type a number of seconds" in e.message
    press(e, CR, *["\b"] * 5, CR); assert fades(e)[1] == [0, 0] and e.audio.fades is None
    assert e.seqs[1][0] == 1500 and bare(e.seqs) == saved(e)


def test_both_fades_fit_in_the_sequence():
    e = song(ABC, (0, ANVUEW), (1500, DEUX), (1700, ANVUEW)); on(e, "bb"); press(e, "u", "down", "down"); e.fade(150); press(e, "down"); e.fade(100); assert fades(e)[1] == [150, 50] and "as long as it can be" in e.message
    e.begin(1600); assert fades(e)[1] == [150, 50] and re.search(r"Fade-in +1\.00 s\n +Fade-out +<None>", plain(e)) and e.audio.fades[0][1] == (100, 0); e.begin(1500); assert e.audio.fades[0][1] == (150, 50)       # it comes back


def test_space_plays_from_before_the_selected_fade():
    e = song(ABC, (0, ANVUEW), (1500, DEUX), (2500, ANVUEW)); on(e, "bb"); press(e, "u")
    def at(): press(e, " "); t = e.audio.t; press(e, " "); assert not e.audio.playing; return t
    assert at() == 1300; press(e, "down", "down"); assert at() == 1300; press(e, "down"); assert at() == 2300; e.fade(50); assert at() == 2250
    press(e, "right"); assert e.part == 3 and at() == e.finish - 200


def test_the_first_and_the_last_fade_with_the_finished_song():
    """From where it starts until where it ends, also when that changes. A neighbor that takes their place doesn't get a fade from or to silence."""
    e = song(ABC, (0, ANVUEW), (1500, DEUX), (2500, ANVUEW)); e.cur = e.points_at(0); press(e, "u", "down", "down"); e.fade(100); assert fades(e)[0] == [100, 0]
    press(e, "right", "right", "down"); e.fade(200); assert e.seq == 2 and fades(e)[2] == [0, 200] and e.audio.fades[1:] == (e.start, e.finish); was = e.audio.fades
    e.faded = None; e.with_sound(); assert e.audio.fades == was == e.faded           # the sound player is told again when they aren't what it has
    press(e, "left"); e.part = 2; e.fade(30); press(e, "down"); e.fade(40); assert fades(e)[1] == [30, 40]
    press(e, "right", "del", "y"); assert fades(e) == [[100, 0], [30, 0]]; press(e, UNDO); assert fades(e) == [[100, 0], [30, 40], [0, 200]]
    e.cur = e.points_at(0); press(e, "u", "del", "y"); assert fades(e) == [[0, 40], [0, 200]] and saved(e)[0] == [0, DEUX]


def test_the_history_from_before_there_were_fades():
    e = song(ABC, (0, ANVUEW), (1500, DEUX)); on(e, "bb"); press(e, "u", "down", "down"); e.fade(50); old = {k: v for k, v in e.undo[-1].items() if k != "fades"}; e.undo = [old]; press(e, UNDO)
    assert saved(e) == [[0, ANVUEW], [1500, DEUX]] and fades(e) == [[0, 0], [0, 0]] and all(len(x) == 2 for x in old["audio"])
