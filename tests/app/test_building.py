"""The finished files of a whole project."""
import json
import subprocess
import zipfile
from pathlib import Path

from ez_karaoke import app, build, cdg, editor, lyricfile as lf
import numpy as np
import pytest
import soundfile as sf
from ez_karaoke import work
from PIL import Image
from stage import CR, ESC, LONG, seen


def test_files_and_silence(settings, built):
    p = built
    mp4, z = p.files(settings).values()
    assert mp4.exists() and z.exists() and mp4.name == "0007 - No_body - Made Up.mp4"
    pad, tail = build.silences(*build.read(p, "mp4")[:3], p.beats, None, 0, 5, 5, LONG)[:2]
    assert pad > 5 and abs(tail - 4) < .01, (pad, tail)
    assert build.silences(*build.read(p, "mp4")[:3], p.beats, None, 0, 5, 3, LONG)[:2] == (pad, round(tail - 2, 2))
    assert abs(work.probe(mp4)[0] - (LONG + pad + tail)) < .1, (work.probe(mp4), pad, tail)
    assert sorted(Path(n).suffix for n in zipfile.ZipFile(z).namelist()) == [".cdg", ".mp3"] and Path(zipfile.ZipFile(z).namelist()[0]).stem == "0007 - No_body - Made Up"
    x, rate = sf.read(p.folder / "build" / "audio-1.flac")
    assert abs(x[int((pad - 3) * rate):int((pad - 1.1) * rate)]).max() < .001 and abs(x[int((pad - 1) * rate):int((pad - .9) * rate)]).max() > .3      # clicks at -1, -0.5, 0, 0.5


def test_lyrics_of_the_mp4(built):
    p = built
    ass = (p.folder / "build" / "mp4.ass").read_text(encoding="utf-8")
    g = json.loads((p.folder / "build" / "mp3g.json").read_text(encoding="utf-8"))["screens"]
    assert "Me & You" in ass and "Copyright" not in ass and "{label}" not in ass and "0:00:00.00,0:00:05.00" in ass, ass
    assert "&H000088FF,&H00FFFFFF,&H00662211,&H80662211" in ass
    assert ass.count("Dialogue") == len(g) + 1 and "{\\fs" in ass


def test_every_moment_of_the_mp3g(settings, built):
    p = built
    _, z = p.files(settings).values()
    with zipfile.ZipFile(z) as f:
        disc = f.read(next(n for n in f.namelist() if n.endswith(".cdg")))
    job = json.loads((p.folder / "build" / "mp3g.json").read_text(encoding="utf-8"))
    same = cdg.compose(job["screens"], job["size"], job["graphics"], len(disc) / 7200, job["colors"])[0]
    assert seen(same, disc, p.colors(settings))


def test_karaoke_editor_has_the_same_times(settings, built):
    """The same schedule in the editor and the finished file."""
    p = built
    pad, *_ = build.silences(*build.read(p, "mp4")[:3], p.beats, None, 0, 5, 5, LONG)
    ass = (p.folder / "build" / "mp4.ass").read_text(encoding="utf-8")
    ed = editor.Editor(p, "mp4", editor.Quiet(LONG * 100), settings, look=True)
    assert abs(ed.lead / 100 - pad) < .011 and [round(t, 2) for t, _ in ed.timing()[3]] == [-1, -.5, 0, .5]
    up = [build.stamp((ed.appears(n) + ed.lead) / 100) for n in range(2)]
    assert all(u in ass for u in up), (up, ass)


def test_overwriting_is_asked_first(settings, go, built):
    """Again: overwriting is asked first; a finished folder for all songs; a file that is in use."""
    p = built
    mp4, _ = p.files(settings).values()
    stamp = mp4.stat().st_mtime_ns
    go(app.project_builder, CR, "?Overwrite these files?", CR, ESC, args=(p,))
    assert mp4.stat().st_mtime_ns == stamp


def test_a_folder_for_all_finished_songs(room, settings, go, built):
    """With a folder for the artist in it, which isn't there yet. The files in the .zip have the song's name only."""
    p = built
    settings.set(finished_karaoke_directory=str(room / "Done"))
    p.set(make="mp3g", file_name="{Artist}/{Title}")
    go(app.project_builder, "!.mp4", "?No_body/Made Up", "@Make Karaoke", "?Done", CR, args=(p,))
    z = room / "Done" / "No_body" / "Made Up.zip"
    assert [f for f in (room / "Done").rglob("*") if f.is_file()] == [z] and sorted(zipfile.ZipFile(z).namelist()) == ["Made Up.cdg", "Made Up.mp3"]


def test_a_preview_of_a_card_is_what_the_file_shows(settings, go, built):
    """A preview of a card with its graphic is what the finished file shows."""
    p = built
    mp4, _ = p.files(settings).values()
    pad, *_ = build.silences(*build.read(p, "mp4")[:3], p.beats, None, 0, 5, 5, LONG)
    row = next(r for r in lf.join(p.lyrics.read()[0], p.lyrics.read()[1][p.screens("mp4")]) if r[0] == "interlude" and r[3]["mp4"] != "none")
    at = row[2] / 100
    p.set(writers="Some One", make="both")
    settings.set(finished_karaoke_directory="")
    go(app.project_builder, "@Make Karaoke", "?Overwrite", CR, "?Done", CR, args=(p,))
    shot = np.array(Image.open(build.preview(p, settings, "mp4", at, LONG)).convert("RGB")).astype(int)
    assert shot.shape == (720, 1280, 3)
    film = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at + pad + .5), "-i", mp4, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, check=True).stdout, np.uint8).reshape(720, 1280, 3).astype(int)
    assert abs(shot - film).mean() < 6 and shot.std() > 5, (abs(shot - film).mean(), shot.std())


def test_no_preview_while_the_card_is_not_shown(settings, built):
    p = built
    with pytest.raises(work.Stopped) as e:
        build.preview(p, settings, "mp4", 2, LONG)
    assert "never on screen" in str(e.value)


@pytest.mark.parametrize("card", ["[Hi@0:00.00 | title]\n\n", ""])
def test_no_lyrics_to_show(settings, built, card):
    """Every word is timed after the end of the song: a plain sentence, and the old files stay."""
    p = built; files = p.files(settings).values(); before = [f.read_bytes() for f in files]
    words, screens = lf.split(lf.parse(f"{card}one@9:00.00 two@9:01.00\n")[0])
    folder = p.folder / "lyrics" / p["raw_lyric_file"]
    (folder / "words.txt").write_text(words, encoding="utf-8")
    for f in (folder / "screens").glob("*.txt"): f.write_text(screens, encoding="utf-8")
    with pytest.raises(work.Stopped) as e:
        build.make(p, settings, lambda file: False)
    assert "after the end of the song" in str(e.value) and before == [f.read_bytes() for f in files]


def test_the_audio_starts_later(tmp_path, song):
    x, rate = sf.read(song, always_2d=True); out = tmp_path / "out.flac"
    long = build.mix(song, out, 2, 1, [], 4); y, _ = sf.read(out, always_2d=True)
    assert abs(long - (LONG - 4 + 3)) < .01 and not abs(y[:2 * rate]).max() and abs(y[2 * rate:3 * rate] - x[4 * rate:5 * rate]).max() < .001      # at full volume at once


def test_the_audio_ends_earlier(tmp_path, song):
    """Cut at a time in the song, whatever the start is. The last bit fades out, and silence follows."""
    x, rate = sf.read(song, always_2d=True); out = tmp_path / "out.flac"
    long = build.mix(song, out, 2, 1, [], 4, 7); y, _ = sf.read(out, always_2d=True)
    assert abs(long - 6) < .01 and abs(y[2 * rate:int(4.97 * rate)] - x[4 * rate:int(6.97 * rate)]).max() < .001 and not abs(y[5 * rate:]).max() and abs(y[5 * rate - 5:5 * rate]).max() < .01


def test_files_that_end_earlier(settings, built, capsys):
    """The whole way: the Outro Card ends 0.8 s after it comes up, so the rest of the song is left out and the card gets its minimum."""
    p = built; words, screens = p.lyrics.read(); name = p.screens("mp4"); rows = [r for r in lf.join(words, screens[name]) if r[0] != "interlude"]
    last = max(t for r in rows if r[0] == "line" for w in r[1] for _, t in w); rows.append(lf.interlude("Bye", last + 50, until=last + 130))
    words, screens[name] = lf.split(rows); p.lyrics.save(words, screens); assert last + 130 < LONG * 100
    build.make(p, settings, None); *_, pad, tail = build.arrange(p, settings, "mp4", LONG)
    assert round(tail, 2) == round(settings["minimum_outro_card_time"] - .8, 2) and "with the Outro Card" in capsys.readouterr().out
    assert all(abs(work.probe(f)[0] - (last / 100 + 1.3 + pad + tail)) < .15 for f in p.files(settings).values() if f.suffix == ".mp4")


def test_files_that_start_later(settings, built, capsys):
    """The whole way: with the Title Card at 0:02.00, both files are 2 s shorter, less the silence it takes."""
    p = built; words, screens = p.lyrics.read(); name = p.screens("mp4"); rows = lf.join(words, screens[name])
    rows = [("line", [[[text, t + 200] for text, t in w] for w in r[1]]) if r[0] == "line" else r for r in rows if r[0] != "interlude"]        # all lyrics 2 s later
    rows.insert(0, lf.interlude("Hi", 200))
    words, screens[name] = lf.split(rows); p.lyrics.save(words, screens)
    build.make(p, settings, None); *_, start, pad, tail = build.arrange(p, settings, "mp4", LONG)
    assert start == 2 and pad and "starting at 0:02.00 in the song" in capsys.readouterr().out
    assert all(abs(work.probe(f)[0] - (LONG - 2 + pad + tail)) < .15 for f in p.files(settings).values() if f.suffix == ".mp4")


def test_a_file_with_switches(settings, built, tmp_path):
    """The whole way: silent from 5 to 10 s, where a silent split takes over, and then the original song. Nothing is left behind."""
    p = built; f = p.folder / "stems" / "none.ckpt" / "x_(Instrumental).wav"; f.parent.mkdir(); sf.write(f, np.zeros((44100 * LONG, 2)), 44100); (f.parent / "done").touch()
    p.set_tracks([[0, "original"], [500, "none.ckpt/x_(Instrumental).wav"], [1000, "original"]]); p.set(make="mp3g")
    build.make(p, settings, None); *_, pad, tail = build.arrange(p, settings, "mp3g", LONG); x, rate = sf.read(p.folder / "build" / "audio-1.flac"); part = lambda a, b: abs(x[int((a + pad) * rate):int((b + pad) * rate)]).max()
    assert part(3, 4.9) > .1 and not part(5.1, 9.9) and part(10.1, 12) > .1 and abs(len(x) / rate - (LONG + pad + tail)) < .01 and not (p.folder / "build" / "tracks.wav").exists()
    f.unlink()
    with pytest.raises(work.Stopped, match="gone: none: Instrumental"): build.make(p, settings, None)


def test_without_audio_it_is_the_original(settings, go, built):
    """Make Karaoke says so, and doesn't stop."""
    p = built; p.set_tracks([]); go(app.project_builder, "?Worth a look:", "?- No Audio set - using original audio", "!Karaoke Audio Track", ESC, args=(p,))
    x, rate = sf.read(p.folder / "build" / "audio-1.flac"); assert abs(x[len(x) // 2:]).max() > .2 and rate == 44100
    p.set_tracks([[0, "original"]]); go(app.project_builder, "!No Audio set", ESC, args=(p,))


def test_a_file_with_fades(settings, built):
    """The song by itself, fading in where the finished song starts and out where it ends. It sounds the same as in the Karaoke Editor."""
    p = built; p.set_tracks([[0, "original"]]); p.set(make="mp3g"); build.make(p, settings, None); *_, pad, tail = build.arrange(p, settings, "mp3g", LONG)
    def made(): x, rate = sf.read(p.folder / "build" / "audio-1.flac"); return x[round(pad * rate):len(x) - round(tail * rate)], rate
    plain, rate = made(); p.set_tracks([[0, "original", 200, 100]]); build.make(p, settings, None); x, _ = made(); at = lambda s: slice(round(s * rate), round((s + .1) * rate)); loud = lambda y, s: np.sqrt((y[at(s)] ** 2).mean())
    assert len(x) == len(plain) and abs(x[:rate // 100]).max() < .01 * abs(plain).max() + 1e-4 and np.allclose(x[3 * rate:5 * rate], plain[3 * rate:5 * rate], atol=1e-3)
    assert loud(x, .95) == pytest.approx(loud(plain, .95) / 2, rel=.05) and loud(x, LONG - .55) == pytest.approx(loud(plain, LONG - .55) / 2, rel=.05)
    a = editor.Audio(p.song); before = a.data / 32768; a.use([(0, None)], ([(200, 100)], 0, a.length)); R = editor.RATE
    heard = lambda y, r, s: np.sqrt((y[round(s * r):round((s + .1) * r)] ** 2).mean())
    for s in (.3, .95, 1.7, 5, LONG - .7, LONG - .3): assert heard(a.data / 32768, R, s) / heard(before, R, s) == pytest.approx(heard(x, rate, s) / heard(plain, rate, s), abs=.02), s
