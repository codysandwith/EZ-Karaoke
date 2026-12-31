"""What the MP3+G and the MP4 show, pixel by pixel."""
import subprocess
import time

from ez_karaoke import build, cdg, counting, drawtime, images, lyricfile as lf
import numpy as np
import pytest
from ez_karaoke import paths
from PIL import Image
from stage import BLACK, CARD, MANY, MINE, play, say, see_through, seen, tone


def test_cards_and_screens_that_are_too_fast(room):
    odd = [[0, 500, [say("A card")]], [500, 700, [say("A card"), say("4 x x x", 5.2, .4)]], [700, 900, [say("A card"), say("3 x x x", 7.2, .4)]], [900, 1300, [say(MANY, 9.5), say("never lit up", 50)]], [1500, 2000, [say(MANY, 15.5)]]] + [[2000 + 80 * i, 2080 + 80 * i, [say(MANY, 20 + .8 * i, .07)] * 5] for i in range(6)] + [[2600, 3000, [say("The end")]]]
    Image.new("RGB", (400, 300), (200, 120, 40)).save(room / "big.png")
    colors = {"background": (0, 0, 0), "unsung": (0, 15, 2), "sung": (15, 15, 15)}
    screens, disc = cdg.compose(odd, 19, [(0, 4.9, str(room / "big.png"))], 30, colors)
    data = b"".join(disc.packets)
    assert len(data) == 30 * 300 * 24 + 96, len(data)
    assert seen(screens[1:5], data, colors) and max([l for _, l in disc.late_words], default=0) < 1.5 and seen(screens[-1:], data, colors)
    a, b = play(data, [3, 14.5])
    assert (a.max(-1) > 0).sum() > 30000 and not b.any()


def test_too_much_text():
    with pytest.raises(SystemExit) as e:
        cdg.compose([[0, 500, [say("Too much text")] * 40]], 19, [], 5, MINE)
    assert str(e.value) == 'The MP3+G has no room for all of the text that starts with "Too much text".'


def test_a_picture_in_13_colors(room):
    images.recolored(see_through()).save(room / "made.png")
    for back in ((0, 0, 0), (1, 2, 6)):
        for deal, moments in ((CARD, (14.9, 19.9)), ([[0, 1600, CARD[0][2]], CARD[2]], (15.9,))):
            mine = {"background": back, "unsung": (15, 15, 15), "sung": (15, 8, 0)}
            screens, disc = cdg.compose(deal, 19, [(0, 20, str(room / "made.png"))], 26, mine)
            data = b"".join(disc.packets)
            assert not disc.unfinished, disc.unfinished
            which, colors = images.reduce(Image.open(room / "made.png"))
            shades = np.array(cdg.shades(mine))
            for got, s_ in zip(play(data, moments), screens):
                words = s_.level > 0
                ring = np.array(Image.fromarray((words * 255).astype(np.uint8)).filter(cdg.ImageFilter.MaxFilter(5))) > 0
                assert (got[words] == shades[s_.level + 2][words]).all() and (got[ring & ~words] == back).all()
                assert (got[(which < 0) & ~words] == back).all() and (got[(which >= 0) & ~ring] == colors[which[(which >= 0) & ~ring]]).all() and len(np.unique(got.reshape(-1, 3), axis=0)) >= 13
            off = (play(data, [22.9])[0] != shades[screens[-1].level]).any(-1).sum()
            assert seen(screens[-1:], data, mine) and not disc.late_words and not off, (back, len(deal), disc.late_words, off, [(x.start, x.end, x.size) for x in screens])


def test_a_picture_that_is_up_too_short(room):
    images.recolored(see_through()).save(room / "made.png")
    _, disc = cdg.compose([[0, 150, CARD[0][2]], [150, 900, [say(MANY, 7)]]], 19, [(0, 1.5, str(room / "made.png"))], 9, MINE)
    assert disc.unfinished and disc.unfinished[0][1] == 1.5 < disc.unfinished[0][2] < 11, disc.unfinished


def test_see_through_parts_of_the_mp4(room, made):
    """The MP4: see-through parts have the project's background color."""
    back = MINE['background']
    images.fit(see_through(), "mp4", lambda *a: 0).save(room / "wide.png")
    (room / "v").mkdir()
    build.write_ass(room / "v" / "a.ass", 50, [[0, 100, [say("x")]]], MINE)
    tone(room / "v" / "a.wav", 1)
    build.make_mp4(made, room / "v" / "a.wav", room / "v" / "a.ass", [(0, 1, room / "wide.png")], 1, back, room / "v" / "a.mp4")
    frame = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", room / "v" / "a.mp4", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, check=True).stdout, np.uint8).reshape(720, 1280, 3).astype(int)
    for at in ((20, 20), (700, 40), (50, 640)):
        assert abs(frame[at] - np.array(back) * 17).max() < 8, (at, frame[at])
    assert abs(frame[600, 1000] - np.array(back) * 17).max() > 40


def test_a_long_count_in_is_on_the_lyrics_screen():
    """The whole count-in is on the lyrics screen, however long it is; the card before it stays as it is."""
    for unit, says in (("seconds", "10 9 8 7 6 5 4 3 2 1"), ("beats", " ".join("◆" * 10))):
        shown, _, hits, _ = build.lay_out("mp4", 54, [[[[["x", 20.0]]]]], {-1: [("Hi", 0, lf.CARD)]}, [{**lf.PLAIN, "count": 10, "unit": unit, "sound": "click"}], [[""]], [i * .5 for i in range(90)], None, 0, 30, 0, 5)
        assert len(shown) == 2 and [x[1] for x in shown[0][2]] == [[[["Hi", None]]]] and " ".join(w[0][0] for w in shown[1][2][0][1]) == says and len(hits) == 10 and shown[0][1] == shown[1][0] == round(hits[0][0] * 100) - 30, shown


def test_measured_drawing_times_are_right():
    paths.GRAPHICS.mkdir()
    images.recolored(see_through()).save(paths.GRAPHICS / "art (mp3g).png")
    deal = [[0, 1500, [say("Big title")]], [1500, 2500, [say("4 3 2 1", 21, 1), say(MANY, 25), say(MANY, 28)]], [2500, 3500, [say(MANY, 31)]]]
    who = [((-1, 0), False), ((0, None), True), ((1, None), False)]
    mine = {"background": (0, 0, 0), "unsung": (15, 15, 15), "sung": (15, 8, 0)}
    found = drawtime.seen(deal, who, [(0, 15, "art (mp3g).png")], 19, MINE)
    assert list(found) == [(-1, 0), (0, None)] and [v[1:] for v in found.values()] == [(15, "end"), (6, "count")], found
    _, disc = cdg.compose(deal, 19, [(0, 15, str(paths.GRAPHICS / "art (mp3g).png"))], 35, mine)
    data = b"".join(disc.packets)
    helper = drawtime.Helper()
    for (job, *_), start, off in zip(found.values(), (0, 15), (0, 15)):
        needs = drawtime.measure(job)
        end, before, after = play(data, [start + 5.9 if start else 14.9])[0], *(play(data, [start + needs + d])[0] for d in (-.15, .05))
        assert needs > .5 and (after == end).all() and (before != end).any(), (start, needs)
        while helper.get(job) is None: time.sleep(.01)
        assert helper.get(job) == needs
    helper.close()
    assert not drawtime.wrong(2.5, 2.5, "end") and drawtime.wrong(2.51, .3, "count") == "Takes 2.6 s to draw, but the count-in starts after 0.3." and "first word is sung after 1.0" in drawtime.wrong(2, 1, "word") and "only up for 1.0" in drawtime.wrong(2, 1, "end")


def test_silence_gives_time_to_draw():
    """A song that starts too soon for the lyrics after the Title Card's graphic to be drawn: with the silence that is added for it, the real file has them finished when the first word lights up."""
    paths.GRAPHICS.mkdir()
    images.recolored(see_through()).save(paths.GRAPHICS / "art (mp3g).png")
    soon = [[[[(w, 1 + i + j / 10)] for j, w in enumerate(MANY.split())] for i in range(6)]]
    first = {-1: [("Hi", 0, {**lf.CARD, "kind": "title", "mp3g": "art (mp3g).png"})]}
    def laid(draw):
        """(what lay_out() gives, the silence at the start, the picture when the first word has just lit up)"""
        pad = round(counting.silence(1, [], None, 0, [(0, True)], 5, draw)[0], 2); out = build.lay_out("mp3g", 19, soon, first, [lf.PLAIN], [[""] * 6], None, None, pad, 40 + pad, 0, 5, draw)
        _, disc = cdg.compose(out[0], 19, [(a, b, str(paths.GRAPHICS / g)) for a, b, g in out[1]], 40 + pad, BLACK)
        return out, pad, play(b"".join(disc.packets), [out[0][1][2][0][1][0][0][1] / 100 + .05])[0]
    (shown, graphics, _, who), pad, half = laid(0)
    job, has, _ = drawtime.seen(shown, who, graphics, 19, MINE)[(0, None)]
    needs = drawtime.measure(job)
    room = drawtime.room(has, shown[1][0] / 100 - pad, needs)
    assert pad == 5 and has == 1 and needs > 1.5 and needs < room <= needs + .02, (pad, has, needs, room)
    (shown, graphics, _, who), pad, now = laid(room)
    whole = laid(room + 1)[2]
    assert pad == round(4 + room, 2) and shown[1][0] == 500 and (now == whole).all() and (half != whole).any(), (pad, room, int((now != whole).sum()), int((half != whole).sum()))
    assert not drawtime.wrong(needs, drawtime.seen(shown, who, graphics, 19, MINE)[(0, None)][1], "word")


def test_blank_lines_are_kept():
    """Blank lines around a card's text are kept, and move the words by the same amount in both formats."""
    assert lf.tidy("\n\n a \n\n") == "\n\na\n\n" and lf.tidy(" \n\n") == "" and lf.show_ends("\na\n\nb\n\n") == "<Blank Line>\na\n\nb\n<Blank Line>\n<Blank Line>" and lf.show_ends("") == ""
    assert lf.fill("\n\n{title}\n\n{label}\n", {"title": "T", "label": ""}) == "\n\nT\n" and lf.fill("\n{label}\n", {"label": ""}) == ""
    row = lf.interlude("\n\na\n", 0)
    assert lf.parse(lf.dump([row]))[0][0][1] == "\n\na\n"


def test_blank_lines_move_the_words(room):
    def high(kind, text):
        shown = build.lay_out(kind, 60 if kind == "mp4" else 19, [[[[["x", 20.0]]]]], {-1: [(text, 0, {**lf.CARD, "kind": "title"})]}, [lf.PLAIN], [[""]], [], None, 0, 30, 0, 5)[0][0]; white = {"background": (0, 0, 0), "unsung": (15, 15, 15), "sung": (15, 15, 15)}
        if kind == "mp4": build.write_ass(room / "c.ass", 60, [shown], white); subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=1280x720", "-vf", "ass=c.ass", "-frames:v", "1", "c.png"], cwd=room, check=True); im = Image.open(room / "c.png")
        else: im = Image.fromarray((cdg.compose([shown], 19, [], 30, white)[0][0].level > 0).astype("uint8") * 255)
        a = np.array(im.convert("L")) > 128; return np.where(a.any(1))[0].mean() / len(a)
    for kind in ("mp4", "mp3g"):
        at = [high(kind, t) for t in ("A\nB\n\n", "A\nB\n", "A\nB", "\nA\nB", "\n\nA\nB")]
        assert all(.015 < b - a < .03 for a, b in zip(at, at[1:])), (kind, at)


def test_the_preview_of_a_card(room):
    images.recolored(see_through()).save(room / "made.png")
    _, disc = cdg.compose([CARD[0], CARD[2]], 19, [(0, 16, str(room / "made.png"))], 26, MINE)
    real = play(b"".join(disc.packets), [15.9])[0] * 17
    assert (np.array(cdg.still(CARD[0], 19, str(room / "made.png"), MINE))[1::4, 1::4] == real).all()
