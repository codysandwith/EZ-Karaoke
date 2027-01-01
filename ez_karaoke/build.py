"""Make Karaoke: from a project to the MP4 and the MP3+G."""
import json, os, shutil, tempfile
from pathlib import Path

from . import counting, drawtime, log, lyricfile as lf, pitch, sizes
from .project import ORIGINAL, fitted, graphic
from .work import Stopped, part, probe, run


def stamp(t):
    """Seconds -> the time as the MP4's words file writes it: hours:minutes:seconds.hundredths, such as 0:01:23.45."""
    c = round(t * 100)
    return f"{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}"


def rows_of(project, kind):
    """The song, from the files."""
    lyrics = project.lyrics; words, screens = lyrics.read(); name = project.screens(kind)
    try: return lf.pinned(lf.join(words, screens[name]))
    except lf.Drift as e: raise Stopped(f"\"{name}\" doesn't match the words. {e}")


def read(project, kind, rows=None):
    """(screens -> lines -> words -> [(text, time)], {screen before, or -1: [(text, time, settings)]}, [settings of each screen], [size characters])
    rows: the song, if it isn't to be read from the files. All times are counted from where the karaoke starts in the song, see lf.start()."""
    rows = lf.from_start(rows or rows_of(project, kind))
    shown, between = lf.screens(rows); own = lf.screen_rows(rows); about = project.about()
    if not shown: raise Stopped("There are no lyrics.")
    def card(row): return lf.fill(row[1], about), row[2] / 100, row[3]
    cards = {n: [card(rows[i]) for i in v if not lf.silent(("", card(rows[i])[0], 0, rows[i][3]))] for n, v in between.items()}
    marked = [[lf.marks(rows[i][1][0][0][0]) for i in s] for s in shown]
    song = [[[[(lf.bare(t) if not j and not k else t, c / 100) for k, (t, c) in enumerate(w)] for j, w in enumerate(rows[i][1])] for i in s] for s in shown]
    return song, {n: v for n, v in cards.items() if v}, [rows[own[n]][1] if n in own else lf.PLAIN for n in range(len(shown))], marked


def for_sizes(screens, own, marked):
    """The screens as sizes.py wants them."""
    return [sizes.ticks(o["count"]) + tuple((m, tuple("".join(t for t, _ in w) for w in l)) for l, m in zip(s, ms)) for s, o, ms in zip(screens, own, marked)]


def silences(screens, between, own, beats, one, shift, title, outro, length, draw=0, quiet=None, gap=None):
    """Seconds of silence to add: (at the start, at the end, what the first is made of, what the second is made of), the last two as counting.add_up() gives them. length: up to where the song is heard, see lf.end(). draw: seconds to give the first lyrics for being drawn, see drawing_room().
    quiet: what quiet() gives, if the Pitch Pipe plays at the very start. gap: the Pitch Pipe Gap, if it has one, see lf.gap()."""
    first = screens[0][0][0][0][1]; cards = between.get(-1, [])
    count = counting.count_in(own[0], beats, one, first, None)
    asked = own[0]["appears"]
    pad, why = counting.silence(first, count, asked and asked / 100, shift, [(t, s["kind"] == "title") for _, t, s in cards], title, draw)
    if quiet is not None:                               # the Pitch Pipe doesn't play through the first word or the count-in either
        there = min(quiet, first); heard = min([there] + count[:1] * (own[0]["sound"] != "none")); need = pitch.ROOM - heard
        if need > pad + 0.005: why = counting.add_up(need, [(counting.PIPE, pitch.ROOM), (counting.COUNT, there - heard)], counting.INTRO, counting.SHIFT)
        pad = max(pad, need)
    if gap is not None:                                 # room for the whole note. It may play over the song's own intro
        begins = counting.heard(own[0], beats, one, first); need = pitch.LONG + gap / 100 - begins
        if need > pad + 0.005: why = counting.add_up(need, [(counting.PIPE, pitch.LONG), (counting.GAP, gap / 100), (counting.COUNT, first - begins)], counting.INTRO, counting.SHIFT)
        pad = max(pad, need)
    last = between.get(len(screens) - 1, [])
    tail, end = 0.0, []
    if last and last[-1][2]["kind"] == "outro":
        at = max(last[-1][1], screens[-1][-1][-1][-1][1] + max(0, shift) + 0.3)
        short, late = outro - (length - at), (last[-1][2]["until"] or 0) / 100 - length       # its end may also be set to after the song's own
        tail = max(0.0, short, late)
        end = counting.add_up(tail, [(counting.ENDS, late)] if late > short else [(counting.OUTRO, outro)], counting.ENDING, counting.LAST)
    return round(pad, 2), round(tail, 2), why, end


def card_text(kind, size, text):
    """A card's lines, each at its own size, shrunk together if they don't fit. size: the font size of the lyrics."""
    lines = [(lf.marks(l), lf.bare(l)) for l in text.split("\n")]
    of = 1 if kind == "mp3g" else sizes.fit_card(size, sizes.card_lines(text)) / size
    out = []
    for i, (m, l) in enumerate(lines):
        if not l: m = min((lines[j][0] for j in (i - 1, i + 1) if 0 <= j < len(lines)), key=lf.scale)       # an empty line is as high as its smallest neighbor
        out.append([of * lf.scale(m), [[[w, None]] for w in l.split(" ")]])
    return out


def lay_out(kind, size, screens, between, own, marked, beats, one, pad, duration, shift, minimum, draw=0):
    """What is on screen when. duration includes the added silence, pad is what was added at the start. shift: light the words
    and diamonds up this much later (negative: earlier). draw: seconds to give the first lyrics for being drawn, see drawing_room().
    Returns ([[start, end, lines]], [(start, end, graphic)], [(when, sound)], who).
    who: for everything shown, ((number of the screen before it, which card) or (number of the screen, None), does it count down?).
    line = [scale, words]; word = [[text, when it lights up]], or None instead of a time: lit all along. Those times are hundredths."""
    shown, graphics, hits, who = [], [], [], []
    def show(a, b, lines, *name):
        if b - a > 0.02: shown.append([round(a * 100), round(b * 100), lines]); who.append(name)
    sung = [[t for l in s for w in l for _, t in w] for s in screens]
    lights = lambda t: max(0, t + pad + shift)
    times = [[lights(t) for t in ts] for ts in sung]
    starts, last = [], []
    for i, ts in enumerate(sung):
        before = counting.last_sung(sung[i - 1], ts[0]) if i else None
        count = counting.count_in(own[i], beats, one, ts[0], before)
        asked = own[i]["appears"]
        starts.append(counting.appears(ts[0] + pad, [t + pad for t in count], None if before is None else before + pad, starts[-1] if i else None,
                                       None if asked is None else asked / 100 + pad, shift, draw=0 if i else draw))
        if own[i]["sound"] != "none": hits += [(t + pad, own[i]["sound"]) for t in count]
        last.append(([lights(t) for t in count], own[i]["unit"]))

    def interludes(n, a, b):
        """Everything between screen n and the next. Returns when the lyrics before it leave the screen."""
        items = between.get(n, [])
        leave = b
        for k, (text, at, settings) in enumerate(items):
            end = min(max(items[k + 1][1] + pad, a), b) if k + 1 < len(items) else b
            start = 0 if n < 0 and k == 0 and not at else max(at + pad, a)
            if settings["kind"] == "title" and n < 0: start = max(a, counting.title_up(start, end, minimum))
            if start >= end:
                continue
            leave = min(leave, start)
            # the end of the Outro Card is where everything ends, silence included: that's in duration
            until = min(end, settings["until"] / 100 + pad) if settings["until"] is not None and settings["kind"] != "outro" else end
            show(start, until, card_text(kind, size, text) if text else [], (n, k), False)
            if settings[kind] != "none" and until > start:
                graphics.append((round(start, 2), round(until, 2), settings[kind]))
        return leave

    interludes(-1, 0, starts[0])
    for i, s in enumerate(screens):
        nxt = starts[i + 1] if i + 1 < len(screens) else duration
        end = interludes(i, times[i][-1] + 0.3, nxt)
        if i + 1 == len(screens):
            end = min(times[i][-1] + 4, end)
        ticks, unit = last[i]
        rows, light = [], iter(times[i])
        if ticks:                                       # the count-in, above the lyrics
            rows.append([1, [[["◆" if unit == "beats" else str(len(ticks) - j), round(t * 100)]] for j, t in enumerate(ticks)]])
        rows += [[lf.scale(m), [[[part, round(next(light) * 100)] for part, _ in w] for w in l]] for l, m in zip(s, marked[i])]
        show(starts[i], end, rows, (i, None), bool(ticks))
    return shown, graphics, hits, who


def eight(color):
    """0 to 15 -> 0 to 255, exactly what the MP3+G shows"""
    return [17 * n for n in color]


def write_ass(path, size, shown, colors):
    """The words of the MP4, in the form ffmpeg wants them."""
    safe = lambda t: t.replace("\\", "/").replace("{", "(").replace("}", ")")          # those would be commands
    back, unsung, sung = ("{2:02X}{1:02X}{0:02X}".format(*eight(colors[k])) for k in ("background", "unsung", "sung"))       # blue comes first here
    events = []
    for start, end, lines in shown:
        times = [c for _, words in lines for w in words for _, c in w if c is not None]
        rows, now, following = [], start, iter(times[1:] + [end])
        for scale, words in lines:
            row = []
            for w in words:
                bit = ""
                for text, at in w:
                    if at is not None:
                        until = max(now, at, next(following))
                        # \k gives a time in hundredths of a second: an empty one waits until this piece lights up, then its own lasts until the next piece does
                        bit += f"{{\\k{at - now}}}" * (at > now) + f"{{\\k{until - max(now, at)}}}"
                        now = until
                    bit += safe(text)
                row.append(bit)
            rows.append(f"{{\\fs{max(1, round(size * scale))}}}" + " ".join(row))
        if lines and not any(t for w in lines[-1][1] for t, _ in w): rows.append("")         # a blank line at the very end doesn't count in this format
        events.append(f"Dialogue: 0,{stamp(start / 100)},{stamp(end / 100)},Default,,0,0,0,,{{\\an5}}" + ("\\N".join(rows) or "\\h"))
    path.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00{sung},&H00{unsung},&H00{back},&H80{back},-1,0,0,0,100,100,0,0,1,3,2,5,30,30,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n", encoding="utf-8")


def length(project):
    """How long the karaoke track is, in seconds: as long as its first track. Stopped if one of its tracks is gone. Without any, it is the original song."""
    import soundfile as sf
    if gone := project.lost_tracks():
        raise Stopped(f"This audio track is gone: {project.stem_name(gone[0])}\nPick another one in the Karaoke Editor, where it is in red.")
    name = project.track_at(0)
    return probe(project.song)[0] if name == ORIGINAL else sf.info(project.stem(name)).duration


def sequence(project, out, start=0, end=None):
    """The file with the karaoke track. If that is made up of several tracks, has a fade, or is the song itself, it is put together in out.
    start, end: of the finished song, in seconds in the song, where the first may fade in and the last may fade out."""
    import numpy as np, soundfile as sf
    from . import sounds
    marks = project.sequences() or [[0, ORIGINAL, 0, 0]]; names = [m[1] for m in marks if m[1] != ORIGINAL]
    if len(marks) == len(names) == 1 and not any(marks[0][2:]): return project.stem(names[0])
    marks = fitted(marks, round(start * 100), round((length(project) if end is None else end) * 100))
    like = sf.info(project.stem(names[0])) if names else None; rate, channels = (like.samplerate, like.channels) if like else (44100, 2)
    def read(name): return np.frombuffer(run("ffmpeg", "-v", "error", "-i", project.track_file(name), "-map", "0:a:0", "-f", "f32le", "-ac", str(channels), "-ar", str(rate), "-", capture_output=True).stdout, "f4").reshape(-1, channels)
    sf.write(out, sounds.join([(c / 100, n, a / 100, b / 100) for c, n, a, b in marks], read, rate, start, end), rate, subtype="FLOAT")
    return out


def mix(source, out, pad, tail, hits, start=0, end=None):
    """The karaoke track from start to end (seconds; None: all of it), with silence around it and the count-in sounds and the Pitch Pipe in it. Returns its length."""
    import numpy as np, soundfile as sf
    from . import sounds
    x, rate = sf.read(source, dtype="float32", always_2d=True)
    x = (x if end is None else sounds.cut(x, round(end * rate), rate))[round(start * rate):]
    quiet = lambda s: np.zeros((round(s * rate), x.shape[1]), "float32")
    peak = float(abs(x).max()) if len(x) else 0
    x = sounds.mix(np.concatenate([quiet(pad), x, quiet(tail)]), hits, rate)
    loud = max(peak, float(abs(x).max()) if len(x) else 0)
    most = 10 ** (-1 / 20)                              # 1 dB spare for MP3 and AAC
    if loud > most:                                     # turn the whole song down rather than clip
        x *= most / loud
        print(f"   turned down {-20 * np.log10(most / loud):.1f} dB so it doesn't clip")
    sf.write(out, x, rate, subtype="PCM_24")
    return len(x) / rate


def backdrop(back):
    """ffmpeg's arguments for an input that is nothing but the background color, 1280x720 at 30 frames a second. back:
    0 to 15 for red, green and blue."""
    return ["-f", "lavfi", "-i", "color=size=1280x720:rate=30:color=0x{:02X}{:02X}{:02X}".format(*eight(back))]


def picture_graph(ass, graphics, before):
    """ffmpeg's drawing instructions for the MP4: the graphics over the backdrop while they are on, and the words over those.
    before: how many inputs come before the graphics. Returns ([inputs], filter). The result is [o]."""
    pictures, chain, v = [], [], "0:v"
    for n, (x, y, g) in enumerate(graphics, before):
        pictures += ["-i", g]
        chain.append(f"[{n}:v]scale=1280:720:force_original_aspect_ratio=decrease[p{n}]")
        chain.append(f"[{v}][p{n}]overlay=(W-w)/2:(H-h)/2:enable='between(t,{x:.2f},{y - 0.02:.2f})'[v{n}]"); v = f"v{n}"
    return pictures, ";".join(chain + [f"[{v}]ass={ass.name}[words]", "[words]format=FORMAT[o]"])


def make_mp4(project, audio, ass, graphics, duration, back, out):
    """Have ffmpeg make the MP4 and write it to out: the graphics and the words over the background color, with this audio. duration:
    its length in seconds. ffmpeg runs in the folder of the words file, which is named without its folder."""
    pictures, graph = picture_graph(ass, graphics, 2)
    run("ffmpeg", "-v", "error", "-y", *backdrop(back), "-i", audio, *pictures,
        "-filter_complex", graph.replace("FORMAT", "yuv420p"), "-map", "[o]", "-map", "1:a", "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart",
        "-metadata", f"title={project['title']}", "-metadata", f"artist={project['artist']}", out, cwd=ass.parent)


def on_the_beat(project):
    """(beats, the downbeat)"""
    beats, one = project.beats, None
    if beats and project["downbeat"]: beats, one = counting.line_up(beats, project["downbeat"]["time"])
    return beats, one


def quiet(project, rows):
    """Seconds of quiet that the karaoke track begins with, for the Pitch Pipe. None if that is off, or has a gap: then it needs no quiet."""
    if lf.pitch(rows) is None or lf.gap(rows) is not None: return None
    start = at = lf.start(rows) / 100
    while True:                                         # quiet up to where another track takes over: that one may begin with quiet, too
        there = pitch.quiet(project.track_file(project.track_at(round(at * 100))) or project.song, at); after = next((c / 100 for c, _ in project.tracks() if c / 100 > at), None)
        if after is None or at + there < after or after - start >= pitch.ROOM: return min(pitch.ROOM, at + there - start)
        at = after


def arrange(project, settings, kind, length, rows=None, draw=None):
    """Everything about one version, for a karaoke track of this length: (font size, what lay_out() returns..., where in the song it starts,
    silence at the start, at the end). All in seconds, and counted from that start.
    draw: seconds to give the first lyrics for being drawn. None: work that out, see drawing_room()."""
    if draw is None: draw = drawing_room(project, settings, kind, length, rows)
    rows = rows or rows_of(project, kind); start = lf.start(rows) / 100; length = lf.end(rows, length * 100) / 100 - start
    screens, between, own, marked = read(project, kind, rows); beats, one = on_the_beat(project); shift = project["full_song_shift"]
    if start: beats = beats and [b - start for b in beats]
    pad, tail, *_ = silences(screens, between, own, beats, one, shift, settings["minimum_title_card_time"], settings["minimum_outro_card_time"], length, draw, quiet(project, rows), lf.gap(rows))
    size = project["font_size"][kind]
    if size == "automatic": size = sizes.automatic(kind, for_sizes(screens, own, marked))[0]
    shown, graphics, hits, who = lay_out(kind, size, screens, between, own, marked, beats, one, pad, length + pad + tail, shift, settings["minimum_title_card_time"], draw)
    if lf.pitch(rows) is not None: hits.insert(0, (pitch.begins(lf.gap(rows), counting.heard(own[0], beats, one, screens[0][0][0][0][1]) + pad), pitch.hit(rows, settings["default_pitch_pipe_volume"])))
    return size, shown, graphics, hits, who, start, pad, tail


def in_view(project, settings, length, rows=None, draw=0):
    """What the MP3+G draws while you watch: ({who: (what to measure, seconds it has, until what)} as drawtime.seen() gives it,
    when the first lyrics come up, in the song, counted from where the karaoke starts,
    the minimum of the Title Card if they come right after it, or 0: see drawtime.room())"""
    size, shown, graphics, _, who, _, pad, _ = arrange(project, settings, "mp3g", length, rows, draw)
    up = next((a / 100 - pad for (a, _, _), name in zip(shown, who) if name[0] == (0, None)), 0)
    cards = sum(name[0][0] == -1 for name in who)       # those before the first lyrics; if there is one, it is the Title Card
    return drawtime.seen(shown, who, graphics, size, project.colors(settings)), up, settings["minimum_title_card_time"] if cards == 1 else 0


def draws_first(project, kind):
    """Does the drawing of the MP3+G count for this version? A version that shares its screens with the MP3+G gets the same silence,
    so that the Karaoke Editor shows both as they will be."""
    return project["make"] != "mp4" and project.screens(kind) == project.screens("mp3g")


def drawing_room(project, settings, kind, length, rows=None, measure=drawtime.measure):
    """Seconds to give the first lyrics for being drawn in the MP3+G, by adding silence at the start. See drawtime.room().
    They are drawn while you watch if they follow a card with a graphic. Without the silence, they would still be half drawn
    when the count-in or the singing starts, and no Appears time could fix it."""
    if not draws_first(project, kind): return 0
    found, up, least = in_view(project, settings, length, rows)
    job, has, _ = found.get((0, None), (None, 0, ""))
    return drawtime.room(has, up, measure(job), least) if job else 0


def preview(project, settings, kind, at, length):
    """A picture of the card that comes up at this time (in the song, in seconds), as it will look in the finished file. Returns the file."""
    size, shown, graphics, _, _, start, pad, _ = arrange(project, settings, kind, length); now = round((at - start + pad) * 100) + 2; colors = project.colors(settings)
    card = next(((a, b, lines) for a, b, lines in reversed(shown) if a <= now < b), None); name = next((g for a, b, g in graphics if a * 100 <= now < b * 100), None)
    if not card or not name: raise Stopped("This card is never on screen: something else starts at the same time.")
    a, b, lines = card; card = [0, b - a, [[scale, [[[t, None if c is None else c - a] for t, c in w] for w in words]] for scale, words in lines]]
    return picture(kind, card, size, name, colors)


# the font size of the lyrics that the cards in example() go by: about what most songs get
USUAL = {"mp4": 55, "mp3g": 18}


def example(kind, text, name, colors):
    """A picture of a card that isn't in a song, as preview() gives it. text: with its placeholders filled in. name: of its graphic."""
    return picture(kind, [0, 100, card_text(kind, USUAL[kind], text) if text else []], USUAL[kind], name, colors)


def picture(kind, card, size, name, colors):
    """A card with its graphic, made into a picture. card: [0, end, lines], as in lay_out(). Returns the file."""
    file = graphic(kind, name)
    if not file: raise Stopped(f"The graphic is gone: {Path(name).stem}")
    out = Path(tempfile.gettempdir()) / f"EZ Karaoke preview ({kind}).png"
    if kind == "mp3g":
        from . import cdg
        cdg.still(card, size, file, colors).save(out)
        return out
    with tempfile.TemporaryDirectory() as folder:
        ass = Path(folder) / "card.ass"; write_ass(ass, size, [card], colors)
        pictures, graph = picture_graph(ass, [(0, 60, file)], 1)
        run("ffmpeg", "-v", "error", "-y", *backdrop(colors["background"]), *pictures, "-filter_complex", graph.replace("FORMAT", "rgb24"), "-map", "[o]", "-frames:v", "1", out, quiet=True, cwd=folder)
    return out


def make(project, settings, retry):
    """Make the finished files. retry(file): it cannot be overwritten; ask, and return whether to try again. Returns the files."""
    files = project.files(settings); build = project.folder / "build"; build.mkdir(exist_ok=True)
    long = length(project); shift = project["full_song_shift"]
    colors = project.colors(settings)
    print(f"Making {project.name}")
    joined = build / "tracks.wav"; rows = rows_of(project, next(iter(files))); source = sequence(project, joined, lf.start(rows) / 100, lf.end(rows, long * 100) / 100)      # the cards are the same in both versions
    if shift: print(f"   the words light up {abs(shift):.2f} s {'later' if shift > 0 else 'earlier'} (your full-song shift)")
    done, mixed = {}, {}
    for kind, target in files.items():
        size, shown, graphics, hits, who, start, pad, tail = arrange(project, settings, kind, long)
        if all(card is not None for (_, card), _ in who): raise Stopped("No lyrics would be shown: they are all timed after the end of the song. Change their times in the Karaoke Editor.")
        for name in sorted({g for *_, g in graphics if not graphic(kind, g)}): print(f"   the graphic is gone: {Path(name).stem}")
        graphics = [(a, b, graphic(kind, g)) for a, b, g in graphics if graphic(kind, g)]
        end = lf.end(rows_of(project, kind), long * 100) / 100
        key = json.dumps([pad, tail, hits, start, end])
        if key not in mixed:
            if start: print(f"   starting at {lf.clock(round(start * 100))} in the song, with the Title Card")
            if end < long: print(f"   ending at {lf.clock(round(end * 100))} in the song, with the Outro Card")
            if pad or tail: print("   adding " + " and ".join(f"{s:.1f} s of silence at the {where}" for s, where in ((pad, "start"), (tail, "end")) if s))
            audio = build / f"audio-{len(mixed) + 1}.flac"; mixed[key] = audio, mix(source, audio, pad, tail, hits, start, end)
        audio, duration = mixed[key]
        print(f"   the {sizes.NAMES[kind]}, lyrics at {size} pixels")
        if kind == "mp4":
            ass = build / "mp4.ass"; write_ass(ass, size, shown, colors)
            make_mp4(project, audio, ass, graphics, duration, colors["background"], build / "new.mp4"); done[kind] = build / "new.mp4"
        else:
            job = build / "mp3g.json"
            job.write_text(json.dumps({"screens": shown, "audio": str(audio), "artist": project["artist"], "title": project["title"], "name": target.stem if target.suffix else target.name,
                                       "output": str(build / "mp3g"), "size": size, "colors": colors,
                                       "graphics": [(a, b, str(g)) for a, b, g in graphics]}, ensure_ascii=False), encoding="utf-8")
            shutil.rmtree(build / "mp3g", ignore_errors=True)
            run(*part("cdg"), job); done[kind] = build / "mp3g" / target.name
    joined.unlink(missing_ok=True)
    for kind, target in files.items():                  # the old ones stay until all new ones are finished
        target.parent.mkdir(parents=True, exist_ok=True)
        near = target.with_name(target.name + ".new"); shutil.copy2(done[kind], near)
        while True:
            try:
                os.replace(near, target); break
            except PermissionError:
                if not retry(target):
                    near.unlink(missing_ok=True)
                    raise Stopped(f"{target.name} was not replaced. The old one is still there.")
    log.write(f"built {project.name}")
    return list(files.values())
