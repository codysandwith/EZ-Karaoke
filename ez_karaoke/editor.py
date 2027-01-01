"""Listen to a song and fix its lyrics as it plays, in the terminal.

Started from the Project screen, as the Karaoke Editor. Every change is saved at once, and so is the undo history,
so you can stop at any time. ESC leaves.
"""
import json, math, re, shutil, subprocess, time
from concurrent.futures import ThreadPoolExecutor

from . import build, cards as cd, counting, drawtime, lyricfile as lf, pitch, project as pj, sizes, ui
from .ui import ALARM, BOLD, DIM, GREEN, INVERT, OFF, RED, WHITE, YELLOW, fit, key_groups, key_list, paint
from .work import Stopped, write

RATE = 48000
NUDGE, FINE = 5, 1          # hundredths of a second
BLUE = paint("", (8, 12, 15))      # the Audio Sequences
GAP, MOST = 10, 99          # two of them are at least this far apart, and there are no more than this
PIPE_GAP, WIDEST = 100, 6000       # the Pitch Pipe Gap: what it begins with, and the most it can be, in hundredths
STAYS = "This card starts with the added silence, at 0:00.00."

RUN_UP = 150                # playing starts this long before the line
FIELDS = ["Text", "Starts", "Ends", "Graphic for MP4", "Graphic for MP3+G", "Pitch Pipe", "Pitch Pipe Volume", "Pitch Pipe Gap", "Reset to default"]       # of a card. See Editor.fields()
SCREEN_FIELDS = ["Name", "Appears", "Count-in", "Counted in", "Count-in Sound", "Pin Lyrics To"]
SPEEDS = [25, 50, 75, 100]  # percent. Only for listening here: never saved, never in the finished files
JUMP = 1000                 # Left and Right move this far through the song
AROUND = 100                # what's on repeat gets this much music before and after it. At 50% speed you hear half as long, and so on
BREAK = "\\"                # stands for the end of a line that has another one below it on the same screen
HISTORY = 400
SILENCE = 500               # a stretch longer than this with no lyrics and no interlude is pointed out

TIMING = ", . change the time, < > for fine."
STEPS = {",": (-1, False), ".": (1, False), "<": (-1, True), ">": (1, True)}      # the keys for everything that moves in time: which way, and whether it is a fine step

HELP = [
    ("", "THE SONG"),
    ("SPACE", "play / pause"), ("left right", "jump 10 s back / ahead. Jumping back can extend before the Title Card if it's set ahead of 00:00"), ("0", "restart the song, at the Title Card"),
    ("up down", "pick a card, screen or line"), ("Enter", "edit it"), ("i", "insert a card, screen or line after it"),
    ("DELETE", "delete it. Deleting a screen joins its lyrics to the screen above"),
    ("+ -", "play faster / slower, 25% to 100%. Only here, never in the finished files"),
    ("TAB", "switch between the original song and your Audio Sequences"),
    ("s", "Shift Everything: move it and all that comes after it"),
    ("u", "Audio Sequences: choose which audio track plays from here on. Opens the one at this card, screen or line, or starts a new one there. If you haven't moved since pausing, the new one begins exactly where the music is"),
    ("CTRL+Z CTRL+Y", "undo / redo"), ("ESC", "one step back; everything is already saved"),
    ("", "A CARD, after Enter"),
    ("up down", "pick a setting"), ("left right", "change it"), ("Enter", "type it, or pick from a list"), ("t", "its time: , . to adjust, < > for fine adjustment"), ("p", "on a graphic: see it with the words on it, in your image viewer"),
    ("", "Red words are gone before they're sung, too small to read, or too big to fit. The top of the screen says which."),
]
SCREEN_HELP = [
    ("up down", "go through the screen's settings and its lines. What you're on plays on repeat"), ("SPACE", "play / pause it. + - plays it faster / slower, 25% to 100%"), ("TAB", "switch between the original song and your Audio Sequences"),
    ("", "THE SCREEN'S SETTINGS"),
    ("left right", "change it"), ("Enter", "type it"), ("t", "adjust timing - , . to adjust, < > for fine adjustment"),
    ("", "A LINE"), ("0", "play the line from the beginning"),
    ("left right", "pick a word"), (", .", "move the word earlier / later (< > for fine)"),
    ("Enter", "edit the word. A space makes two words, | splits it into syllables"), ("a", "add a word after it"), ("DELETE", "delete it. Deleting a \\ joins the next line on"),
    ("\\", "end the line after this word"), ("_ ^", "typed in front of a line's first word: the line gets smaller / bigger. Repeat for more"), ("t", "adjust timing of the whole line - , . to adjust, < > for fine adjustment"), ("i", "insert a card, screen or line after this one"),
    ("ESC", "back to the whole song; everything is already saved"),
    ("", "Pin Lyrics To: Use the words and timings of a different screen (e.g. for repeating choruses). Edit them in one place and they change here too."),
]
CARD_HELP = [
    ("", "Help: Card"),
    ("t", "Adjust when the card appears, or ends: , . to adjust, < > for fine adjustment. If this is the Title Card, also adjusts when the song starts. If this is the Outro Card, also adjusts when the song ends."),
    ("p", "On a graphic: see it with the words, in your image viewer"),
    ("Text", "What the card says. _ makes a line smaller, ^ bigger"),
    ("Starts", "When the card appears. The song starts at the Title Card: what comes before it is not in the finished files"),
    ("Ends", "When it goes away. Without a time, it stays until the next thing starts. The song ends when the Outro Card does"),
    ("Pitch Pipe", "Plays the note of the first word. left right turn it on and change the note, p plays it, DELETE turns it off"),
    ("Pitch Pipe Volume", "How loud the note is. DELETE goes back to the default"),
    ("Pitch Pipe Gap", "When to play the note, relative to the first word or count-in sound. Without a gap, it plays at the very start"),
    ("Reset to default", "Only on the Title and Outro Card: back to the App Settings"),
]
SEQUENCE_HELP = [
    ("", "Help: Audio Sequence"),
    ("", "An Audio Sequence plays one audio track until the next sequence begins or the song ends. For example, use them to turn the backing vocals off for a few screens. Used by both MP4 and MP3+G"),
    ("", ""),
    ("SPACE", "play from 2 seconds before the sequence, or before its Fade-out if that is selected / pause"), ("Enter", "pick the track, or type the time or the length of a fade. 0 is no fade"), ("left right", "go to the previous / next sequence"),
    ("t", "when it begins: , . to adjust, < > for fine adjustment"), ("DELETE", "remove it, after asking"), ("ESC", "done. Without a track, the sequence is removed"),
]
DOWNBEAT_HELP = [
    ("", "Help: Select Downbeat"),
    ("", "Pick a word that is sung on the first beat of a bar. Count-ins that count beats use it to land on the right beat. This only works for songs in 4/4."),
    ("", ""),
    ("", "If the beat-based count-in is way off, make sure you picked a word that actually falls on the downbeat (it can help to clap/count along \"1 2 3 4 1 2 3 4...\")."),
    ("", ""),
    ("", "If the count-in seems to rush or drag, make sure the highlight timing of your downbeat word is as perfect as you can get it, as it is used as the basis for the count-in."),
    ("", ""),
    ("SPACE", "Play. Again: pause, on the word being sung"), ("Arrows", "Pick another word"), ("+ -", "Play faster / slower"), ("TAB", "Switch between the original song and your Audio Sequences"),
    ("Enter", "Use this word"), ("ESC", "Leave without changing anything"),
]
SHIFT_HELP = [
    ("", "SHIFT EVERYTHING"),
    ("", "Every word, card and screen from the red line to the end of the song moves, all by the same amount. What comes before the red line stays where it is."),
    (", .", "earlier / later, 0.05 s at a time"),
    ("< >", "the same, 0.01 s at a time"),
    ("SPACE", "play from just before the red line / pause"), ("+ -", "play faster / slower"), ("TAB", "switch between the original song and your Audio Sequences"),
    ("CTRL+Z", "undo all unsaved changes"),
    ("ESC", "done. After that, one CTRL+Z still takes back all of it"),
    ("", "It cannot go further back than the word or card before the red line, or past the end of the song. A card that the song starts with stays where it is."),
]
SHIFT_ALARM = "SHIFT EVERYTHING: from the red line to the end of the song"
DRIFTED = "\"{}\" doesn't match the words. Open the project again to repair it."
SHIFT_LINE = "▼ ▼ ▼   everything from here to the end of the song moves   ▼ ▼ ▼"


class Editor:
    """The Karaoke Editor for one song: its rows of lyrics, cards and screens, the cursor, the undo history and what is on show.
    key() takes each key that is pressed and draw() gives the lines for the terminal.
    With look it changes nothing on disk, as when it is only used to find problems."""
    def __init__(self, project, kind, audio, settings, look=False, measure=None):
        """kind: the version to show, "mp4" or "mp3g". look: change nothing on disk.
        measure: how to find out how long the MP3+G takes to draw something, as drawtime.measure() does. None: a second program
        does it meanwhile, and the answer is there a little later."""
        self.project, self.lyrics, self.audio, self.app, self.looking = project, project.lyrics, audio, settings, look
        self.kind, self.name = kind, project.screens(kind)
        c = project.colors(settings); back = c["background"] if any(c["background"]) else None      # black is what a terminal has already
        self.sung, self.unsung = (paint("", c[k], back) for k in ("sung", "unsung"))
        self.kinds = [k for k in pj.KINDS if project.screens(k) == self.name]       # every version that uses these screens
        self.message, self.prompt, self.done, self.help = "", None, None, False
        self.reading = {"a": 0}                        # where a help page is, when it is longer than the window: see ui.page()
        self.view = None                                # None: the whole song. Or "screen" (editing one), "one" (picking the downbeat)
        self.taken = None                               # (name, screen that has it): asking whether to take it over
        self.leaving = False                            # asking what to do with the words of a screen that gets unpinned
        self.menu = self.nudging = False                # choosing what to insert; , . < > move the whole line
        self.shifting = None                            # Shift Everything is on: {"first": the first thing that moves, "name", "base": the song when it began, "total": how far it moved since, "open": is there something to take back?, ...}
        self.panel = None                               # which setting of a card is selected, when open
        self.moved = False                              # has the cursor been moved since the song was paused?
        # the Audio Sequences: [[when it begins, in hundredths in the song, the name of its track, its Fade-in, its Fade-out]], by time, the first at 0. See Project.sequences()
        self.kept = project.sequences()                 # as they are saved
        self.seqs = [list(s) for s in self.kept]        # the same, and maybe one whose track hasn't been picked yet: its name is ""
        self.seq = None                                 # the number of the one that is open, counted from 0
        self.faded = None                               # the fades that the sound player has now, see fades()
        self.exact = None                               # where the music was when it was opened, if the cursor hadn't been moved since the pause
        self.part, self.removing = 0, False             # which of its settings is selected: 0 the track, 1 the time, 2 the Fade-in, 3 the Fade-out; asking whether to remove it
        self.sequenced = False                          # what is heard: the sequences, or the original song. TAB
        self.asked = None                               # (kind) a graphic has to be picked, or previewed; the loop does that
        words, screens = self.lyrics.read(); there = {"words": words, "screens": screens}
        history = self.lyrics.history
        old = json.loads(history.read_text(encoding="utf-8")) if history.exists() else {}
        self.undo, self.redo = old.get("undo", []), old.get("redo", [])
        self.others = {n: t for n, t in screens.items() if n != self.name}
        self.rows = lf.join(words, screens[self.name])
        self.one, self.lag = project["downbeat"], round(project["full_song_shift"] * 100)     # full-song shift: the highlights come this much later than the singing
        self.ends = self.word_ends()
        self.beats = project.beats
        self.counted, self.sized, self.laid, self.first = (None, None), (None, None), (None, {}), (None, None)
        self.helper = drawtime.Helper(); self.measure = measure or self.helper.get
        self.lead = self.tail = 0                       # silence added at the start and end
        self.why = [], []                               # what each of them is made of, see counting.add_up()
        self.start = lf.start(self.rows)                # where the karaoke starts in the song: at the Title Card
        self.finish = lf.end(self.rows, audio.length)   # and where it ends: when the Outro Card does, or at the end of the song
        self.earlier = False                            # listening to the part of the song before that?
        self.begun = None                               # what top() was when the sound player last heard of it
        self.cur = [0, 0]                               # row, and word or syllable. -1: the screen that starts at this row
        self.at = old.get("at", 0)
        self.fill_times()
        self.rows = lf.parse(lf.dump(lf.pinned(self.rows)))[0]      # tidied up, as it is written
        self.words_now = [lf.whole(x[1]) for x in lf.read_words(words) if x[0] == "word"]; self.follow()
        now = old.get("now")
        if now and {k: now[k] for k in there} != there:         # edited by hand since last time: make that an undo step
            self.undo.append({**now, "cur": [0, 0]})
            self.redo = []
        self.sung_then = self.sung_words()              # as of the last save: see downbeat_follows()
        self.with_sound()
        self.at = max(self.top(), min(self.at, self.finish)) if self.at and not 0 < self.at < self.start else self.top()
        self.cur = self.row_at(self.at)
        self.save()
        audio.seek(self.at)

    # ------------------------------------------------------------ the lyrics

    def word_ends(self):
        """When each word stops, as far as the speech model could tell: {(text, start): end}."""
        f = self.lyrics.timing
        return {(w["text"], round(w["start"] * 100)): round(w["end"] * 100) for w in json.loads(f.read_text(encoding="utf-8"))["words"]} if f.exists() else {}

    def silences(self):
        """Long stretches with no lyrics and no interlude, where one could go: {(row, word or syllable) before it, or None at the start: (from, to)}.
        An interlude lasts until the next thing, unless it has an end. One with nothing to show fills nothing."""
        out, last, end = {}, None, lf.start(self.rows)
        for r, row in enumerate(self.rows):
            if row[0] == "interlude" and not self.nothing(row):
                if row[2] - end > SILENCE:
                    out[last] = (end, row[2])
                last, end = (r, 0), self.finish if row[3]["until"] is None else max(row[2], row[3]["until"])
            for k, w in enumerate(row[1] if row[0] == "line" else []):
                if w[0][1] - end > SILENCE:
                    out[last] = (end, w[0][1])
                last = (r, self.piece(r, k + 1) - 1)
                # where the speech model heard the word end; if it has nothing for this word, half a second after its last syllable starts
                end = max(w[-1][1], self.ends.get((lf.whole(w), w[0][1]), w[-1][1] + 50))
        if self.finish - end > SILENCE:
            out[last] = (end, self.finish)
        return out

    def timing(self):
        """(count-ins, when each screen appears, words that are gone before they are sung), worked out again after every change.
        count-ins: {screen: ([when each beat or second falls], unit)}. In hundredths."""
        # the time given for drawing is part of the key: it is 0 until it has been measured, and then all of this is worked out again
        key = self.laid_out(); draw = self.room(key); key += (draw,)
        if self.counted[0] != key:
            beats, one = self.beats, None
            if beats and self.one:
                beats, one = counting.line_up(beats, self.one["time"])
            shown, between = lf.screens(self.rows)
            lag = self.lag / 100
            out, up, cut, hits, self.lost = {}, [], {}, [], {}
            self.start, self.finish = lf.start(self.rows), lf.end(self.rows, self.audio.length); self.lead, self.tail, *self.why = self.silence(shown, between, beats, one, draw)
            for n, rows in enumerate(shown):
                first, last = self.when([rows[0], 0]) / 100, []
                sung = counting.last_sung([c / 100 for r in shown[n - 1] for _, c in self.pieces(r)], first) if n else None
                st = self.settings(n)
                if st["count"]:
                    last = counting.count_in(st, beats, one, first, sung)
                    # on screen the count-in lights up later by the full-song shift, like the words; its sounds, below, keep the song's own times
                    out[n] = ([round((t + lag) * 100) for t in last], st["unit"])
                    self.lost[n] = [round((t + lag) * 100) for t in counting.cut_off(st, beats, one, first, sung)]
                    if st["sound"] != "none": hits += [(t, st["sound"]) for t in last]
                # in seconds, as counting works. Only the first screen is given time to be drawn, out of the silence added at the start
                up.append(counting.appears(first, last, sung, up[-1] if n else None, None if st["appears"] is None else st["appears"] / 100, lag, self.top() / 100, 0 if n else draw))
                if n:
                    # words of the screen before that light up less than 0.1 s before this one comes up, or after it: they are gone too soon
                    cut[n] = [(r, k) for r in shown[n - 1] for k, (_, at) in enumerate(self.pieces(r)) if at + self.lag + 10 > round(up[n] * 100)]
            if lf.pitch(self.rows) is not None: hits.insert(0, (pitch.begins(lf.gap(self.rows), counting.heard(self.settings(0), beats, one, self.when([shown[0][0], 0]) / 100), self.top() / 100), pitch.hit(self.rows, self.app["default_pitch_pipe_volume"])))
            self.counted = (key, (out, [round(t * 100) for t in up], cut, hits))
        return self.counted[1]

    def laid_out(self):
        """All that decides what is on screen when. While it stays the same, nothing is worked out again."""
        return lf.dump(self.rows), json.dumps(self.one), self.lag

    def draws(self):
        """Does it matter here how long the MP3+G takes to draw? As build.draws_first(), without looking at the files every time."""
        return "mp3g" in self.kinds and self.project["make"] != "mp4"

    def in_view(self, key):
        """What the MP3+G draws while you watch, before any silence is added for that: what build.in_view() gives.
        key: what laid_out() gives now. Worked out again only when that changes."""
        if self.first[0] != key: self.first = key, build.in_view(self.project, self.app, self.audio.length / 100, self.rows)
        return self.first[1]

    def room(self, key):
        """Seconds the first lyrics are given for being drawn in the MP3+G, by adding silence at the start: see build.drawing_room().
        0 as long as it hasn't been measured. key: what laid_out() gives now."""
        if not self.draws(): return 0
        # (0, None) stands for the first screen of lyrics; if it is not in there, it needs no room
        found, up, least = self.in_view(key); job, has, _ = found.get((0, None), (None, 0, ""))
        return drawtime.room(has, up, self.measure(job), least) if job else 0

    def silence(self, shown, between, beats, one, draw=0):
        """The silence the finished song gets, in hundredths, and what it is made of: (at the start, at the end, parts, parts), see build.silences(). draw: what room() gives."""
        about = self.project.about(); start = lf.start(self.rows); rows = lf.from_start(self.rows)       # as build reads them
        if start: beats = beats and [b - start / 100 for b in beats]
        # the cards after each screen (-1: before the first) that have something to show: (text with placeholders filled in, start in seconds, settings)
        cards = {n: [(t, r[2] / 100, r[3]) for r in map(rows.__getitem__, v) if not lf.silent(("", t := lf.fill(r[1], about), 0, r[3]))] for n, v in between.items()}
        own = lf.screen_rows(rows)
        # the lyrics as build wants them: screens of lines of words of syllables, each (text, time in seconds)
        times = [[[[(t, c / 100) for t, c in w] for w in rows[i][1]] for i in s] for s in shown]
        pad, tail, *why = build.silences(times, {n: v for n, v in cards.items() if v}, [rows[own[n]][1] if n in own else lf.PLAIN for n in range(len(shown))], beats, one, self.lag / 100,
                                   self.app["minimum_title_card_time"], self.app["minimum_outro_card_time"], (self.finish - start) / 100, draw, build.quiet(self.project, self.rows), lf.gap(self.rows))
        return round(pad * 100), round(tail * 100), *why

    def made_of(self, parts):
        """The parts of some silence, as counting.add_up() gives them, with how long the count-in is behind its name."""
        unit = self.settings(0)["unit"]; count = len(self.timing()[0].get(0, ([], ""))[0])
        return [(f"{what}, {count} {unit if count > 1 else unit[:-1]}" if what == counting.COUNT else what, s) for what, s in parts]

    def with_sound(self):
        """Give the sound player the silence, the count-in sounds, the Pitch Pipe and the start and end of the finished song.
        Paused at the very start, it stays at the very start, also when that has moved."""
        hits = self.timing()[3]; top = self.top()
        if self.sequenced and self.faded != self.fades(): self.listen(True)      # the finished song starts or ends somewhere else now
        self.audio.extras(self.lead, self.tail, hits, self.start, self.finish)
        if not self.audio.playing and self.view != "screen" and not self.before(self.at) and (self.at == self.begun or self.at < top): self.at = top; self.seek(top)
        self.begun = top

    def top(self):
        """The very start of the finished song, in hundredths in the song: where the Title Card is, less the silence that is added before it."""
        return self.start - self.lead

    def before(self, t):
        """Is this in the part of the song that is left out, before the Title Card? Only LEFT goes there. Otherwise the time just before that card is
        the silence that is added in the finished song, if any."""
        return self.earlier and t < self.start

    def seek(self, t, earlier=False):
        """Go to a time in the song. earlier: if it is before the Title Card, hear what the song has there, and not the added silence."""
        self.earlier = earlier and 0 <= t < self.start
        self.audio.seek(t, self.earlier)

    def size(self, kind):
        """(the font size of a version, the screen that keeps it from being bigger or None, {row: "small", "big", or "many": its screen has too many lines})"""
        chosen = self.project["font_size"][kind]; key = (lf.dump(self.rows), chosen)
        if self.sized[0] != key: self.sized = (key, {})
        if kind not in self.sized[1]:
            shown = lf.screens(self.rows)[0]
            # each screen as sizes wants it: the row of its count-in if it has one, then every line as (its size characters, its words)
            screens = [sizes.ticks(self.settings(n)["count"]) + self.for_sizes(s) for n, s in enumerate(shown)]
            size, biggest = sizes.automatic(kind, screens) if chosen == "automatic" else (chosen, None)
            # sizes numbers the lines within each screen, leaving out the count-in's row: here that becomes the row number
            wrong = {shown[n][i]: v for (n, i), v in sizes.look(kind, size, screens).items()}
            for s in shown:
                if self.lines(kind, size, s) > sizes.MAXIMUM_LINES[kind]: wrong = {**dict.fromkeys(s, "many"), **wrong}
            self.sized[1][kind] = size, biggest, wrong
        return self.sized[1][kind]

    def drawn(self):
        """What is seen being drawn in the MP3+G: {row of a card, or (number of a screen,): (seconds or None: not known yet, what's wrong with that)}"""
        if not self.draws(): return {}
        key = self.laid_out(); draw = self.room(key); key += (draw,)
        if self.laid[0] != key:
            # silence added for drawing changes the times, so it is looked at again with it; without, what room() found is still right
            found = build.in_view(self.project, self.app, self.audio.length / 100, self.rows, draw)[0] if draw else self.in_view(key[:-1])[0]
            # the row of card k after screen n, counting only the cards that have something to show
            between = lf.screens(self.rows)[1]; card = lambda n, k: [i for i in between[n] if not self.nothing(self.rows[i])][k]
            self.laid = key, {(n,) if k is None else card(n, k): v for (n, k), v in found.items()}
        out = {}
        for what, (job, has, until) in self.laid[1].items():
            needs = self.measure(job); wrong = "" if needs is None else drawtime.wrong(needs, has, until)
            if wrong and isinstance(what, tuple) and (to := math.floor(self.appears(*what) + (has - needs) * 100)) >= self.start:       # earlier than the song starts, Appears cannot be set
                if what == (0,): to = max(to, self.start + round(self.in_view(key[:-1])[2] * 100))       # from the Title Card's minimum on, the silence does the rest
                wrong = f"Takes {needs:.1f} s to draw. Set Appears to {self.clock(to)} or earlier."
            out[what] = needs, wrong
        return out

    def for_sizes(self, screen):
        """The lines of a screen as sizes.py wants them. screen: their rows."""
        return tuple((lf.marks(self.rows[r][1][0][0][0]), tuple(lf.whole(w) for w in self.rows[r][1])) for r in screen)

    def lines(self, kind, size, what):
        """How many lines a screen (its rows) or a card (its row) has in a version, at this font size, counting how long ones wrap.
        A card's blank lines count, and only the lines that show in this song."""
        if isinstance(what, int): return sizes.count_card_lines(kind, size, lf.fill(self.rows[what][1], self.project.about()))
        return sizes.count_lines(kind, size, self.for_sizes(what))

    def crowded(self, what, kinds=None):
        """What to say when a screen or card has too many lines, or "". what: (number of a screen,) or the row of a card, as in drawn().
        kinds: the versions to look at, by default those that made() gives."""
        kinds = kinds or self.made(); there = what if isinstance(what, int) else lf.screens(self.rows)[0][what[0]]
        over = {k: n for k in kinds if (n := self.lines(k, self.size(k)[0], there)) > sizes.MAXIMUM_LINES[k]}
        if not over: return ""
        worst = max(over, key=over.get); where = "" if len(over) == len(kinds) else f" in the {sizes.NAMES[worst]}"
        return f"Has {over[worst]} lines{where}. The maximum is {sizes.MAXIMUM_LINES[worst]}."

    def misfits(self):
        """{row: "small", "big" or "many"}, in any version that uses these screens."""
        found = [(k, r, v) for k in self.kinds for r, v in self.size(k)[2].items()]
        # too many lines only counts for a version that is made, and gives way to what else is wrong with a line
        return {**{r: v for k, r, v in found if v == "many" and k in self.made()}, **{r: v for _, r, v in found if v != "many"}}

    def made(self):
        """The versions with these screens that Make Karaoke makes, or all with these screens if it makes none of them."""
        return [k for k in self.kinds if self.project["make"] in ("both", k)] or self.kinds

    def biggest(self, n):
        """What to write after the name of the screen that keeps the lyrics from being bigger."""
        for_kinds = [k for k in self.kinds if self.size(k)[1] == n]
        if not for_kinds: return ""
        return " (Biggest)" if len(for_kinds) == len(self.kinds) else f" (Biggest for {sizes.NAMES[for_kinds[0]]})"

    def card_up(self, r):
        """When a card shows. The first one also covers the silence added at the start."""
        first = next((i for i, x in enumerate(self.rows) if x[0] in ("line", "interlude")), None)
        # only a card that is the first thing in the song is up through the added silence, and only if it is the Title Card or starts at 0:00.00
        early = r == first and self.lead and not self.earlier and (self.rows[r][3]["kind"] == "title" or not self.rows[r][2])
        return self.top() if early else self.rows[r][2]

    def nothing(self, row):
        """Is this a card with nothing to show in this song? Its placeholders may all be empty. What's before it stays up."""
        return lf.silent(("", lf.fill(row[1], self.project.about()), 0, row[3]))

    def clock(self, t):
        """A time as it is shown: in the finished video, which starts with the added silence. The files keep the song's own times.
        When the karaoke starts later in the song, it is the song's own time here, too, and all of the added silence is at that start."""
        self.timing()
        return lf.clock(max(t, self.start) if self.start else t + self.lead)

    def typed(self, minutes, seconds):
        """The other way around: a time as it was typed, in the song."""
        self.timing()
        return lf.cs(minutes or 0, seconds) - (0 if self.start else self.lead)

    def early_card(self):
        """Does this card start with the added silence, whatever its own time is?"""
        return self.card_up(self.cur[0]) != self.rows[self.cur[0]][2]

    def count_ins(self):
        """Each screen's count-in: {screen number: ([when each beat or second falls, in hundredths], 'beats' or 'seconds')}.
        The times have the full-song shift added. Screens without a count-in are left out."""
        return self.timing()[0]

    def cut_off(self, n):
        """What to say when the first beats or seconds of screen n's count-in run into the singing before it, or ""."""
        shown = self.count_ins().get(n, ([],))[0]; lost = len(self.lost.get(n, []))
        if not lost: return ""
        s = self.settings(n); first = self.when([lf.screens(self.rows)[0][n][0], 0])
        r, p = [(r, p) for r in lf.screens(self.rows)[0][n - 1] for p, (_, at) in enumerate(self.pieces(r)) if at < first][-1]
        which = f"All {lost} {s['unit']} are" if lost == s["count"] > 1 else f"The first {lost} of {s['count']} {s['unit']} are" if lost > 1 else f"The first of {s['count']} {s['unit']} is" if s["count"] > 1 else "The count-in is"
        check = "check the timing of the words around it" + " and the downbeat" * (s["unit"] == "beats")
        return (f"{which} cut off: {'they come' if lost > 1 else 'it comes'} too soon after '{lf.whole(self.rows[r][1][self.word_of(r, p)[0]])}'. "
                + (f"Ask for {len(shown)} or fewer, or {check}." if shown else f"{lf.capital(check)}."))

    def appears(self, n):
        """When a screen of lyrics comes up."""
        return self.timing()[1][n]

    def settings(self, n):
        """The settings of screen n: its name, when it appears, its count-in, what it is pinned to. lf.PLAIN for a screen nobody changed."""
        i = lf.screen_rows(self.rows).get(n)
        return self.rows[i][1] if i is not None else lf.PLAIN

    def counts_beats(self):
        """Is there a count-in in beats? Only then does the downbeat matter."""
        return any(s["count"] and s["unit"] == "beats" for s in map(self.settings, range(len(lf.screens(self.rows)[0]))))

    def screen_name(self, n, of=None):
        """How a screen is called: its number, after its name if it has one. The number isn't stored, so it's always right."""
        name = self.settings(n)["name"]; number = f"{n + 1}" + (f" of {of}" if of else "")
        return f"{name} ({number})" if name else f"screen {number}"

    def screen_of(self, row):
        """The number of the screen a line is on, counted from 0. None for a row that isn't a line, such as a card."""
        return next((n for n, s in enumerate(lf.screens(self.rows)[0]) if row in s), None)

    def fill_times(self):
        """Give words without a time one, evenly spaced between their neighbors, and put times in order."""
        parts = [p for r in self.rows if r[0] == "line" for w in r[1] for p in w]
        known = [i for i, p in enumerate(parts) if p[1] is not None]
        for i, p in enumerate(parts):
            if p[1] is None:
                a = max((k for k in known if k < i), default=None); b = min((k for k in known if k > i), default=None)
                if a is None and b is None:
                    # with no timed word on one side or on both: 0.4 s for each word or syllable, here and in the two cases below
                    p[1] = i * 40
                elif b is None:
                    p[1] = parts[a][1] + (i - a) * 40
                elif a is None:
                    p[1] = max(0, parts[b][1] - (b - i) * 40)
                else:
                    p[1] = parts[a][1] + (parts[b][1] - parts[a][1]) * (i - a) // (b - a)
        for a, b in zip(parts, parts[1:]):
            b[1] = max(a[1], b[1])

    def pieces(self, r):
        """The words of a line, with the syllables of a split word one by one: [[text, time], ...]"""
        return [p for w in self.rows[r][1] for p in w]

    def piece(self, r, k):
        """Where word k of a line starts among its pieces."""
        return sum(len(w) for w in self.rows[r][1][:k])

    def word_of(self, r, p):
        """(word, syllable) of a piece. Past the end: the last one."""
        for k, w in enumerate(self.rows[r][1]):
            if p < len(w): return k, p
            p -= len(w)
        return k, len(w) - 1

    def breaks(self, r):
        """Does the line have another one below it on its screen? Then it ends in a line break that can be picked."""
        return any(r in s and r != s[-1] for s in lf.screens(self.rows)[0])

    def stops(self):
        """Everything with a time: [row, piece]. An interlude is one stop."""
        return [[i, k] for i, r in enumerate(self.rows) if r[0] in ("line", "interlude") for k in range(len(self.pieces(i)) if r[0] == "line" else 1)]

    def places(self):
        """What Up and Down go through: interludes, screens ([first row, -1]) and lines."""
        tops = {s[0] for s in lf.screens(self.rows)[0]}
        return [[i, k] for i, r in enumerate(self.rows) if r[0] in ("line", "interlude") for k in ((-1, 0) if i in tops else (0,))]

    def when(self, stop):
        """When a stop ([row, piece]) is, in hundredths in the song's own time: when the word or syllable is sung, or the card's own start.
        With -1 as the piece: when the screen that starts at that row comes up. Without the full-song shift: see lights()."""
        r = self.rows[stop[0]]
        if stop[1] == -1: return self.appears(self.screen_of(stop[0]))
        return r[2] if r[0] == "interlude" else self.pieces(stop[0])[stop[1]][1]

    def lights(self, stop):
        """When it lights up or comes up on screen: words follow the full-song shift."""
        return self.when(stop) + (self.lag if stop[1] != -1 and self.rows[stop[0]][0] == "line" else 0)

    def text_of(self, stop):
        """A stop as text, to show it or name it:
        the screen's name, the word or syllable without size characters, or a card's text with its placeholders filled in and its lines joined by ' / '.
        A card without text is called by its kind, such as 'Title Card (no text)'."""
        r = self.rows[stop[0]]
        if stop[1] == -1: return self.screen_name(self.screen_of(stop[0]))
        if r[0] == "line": return self.pieces(stop[0])[stop[1]][0] if stop[1] else lf.bare(self.pieces(stop[0])[0][0])
        text = " / ".join(filter(None, (lf.bare(l) for l in lf.fill(r[1], self.project.about()).split("\n"))))
        return text or f"{lf.KINDS[r[3]['kind']]} ({'empty' if self.nothing(r) else 'no text'})"

    def said(self, r):
        """The words of line r as plain text with spaces between them: no times, no syllable marks, no size characters."""
        return " ".join(map(lf.whole, self.rows[r][1]))

    def sung_at(self, t):
        """The word lit up at t: the last one that has started."""
        best = None
        for s in self.stops():
            # the very first word is taken whatever its time, so there is an answer before anything is sung
            if self.rows[s[0]][0] == "line" and (best is None or self.lights(s) <= t):
                best = s
        return best or [0, 0]

    def showing(self, t):
        """Where things are at t: the word being sung, the interlude that is up, or a screen's own line while it is up but waiting: during its
        count-in, or after an interlude. In the part that is left out: the Title Card, which comes after it."""
        if self.before(t): return next([i, 0] for i, r in enumerate(self.rows) if r[0] == "interlude")
        word = self.sung_at(t)
        cards = [i for i, r in enumerate(self.rows) if r[0] == "interlude" and self.card_up(i) <= t and not self.nothing(r)]
        shown = lf.screens(self.rows)[0]; sung = self.lights(word) <= t
        n = next((n for n, s in enumerate(shown) if self.lights([s[0], 0]) > t), None)     # the next screen: is it up, and waiting?
        # the next screen is waiting if a card came up after the last word sung, if nothing is sung yet, or if it has a count-in
        waited = cards and (not sung or cards[-1] > word[0]) or not sung or n and self.count_ins().get(n, ([],))[0]
        # it is the answer only once it has come up and the screen before it, if there is one, is on its very last word or syllable
        if n is not None and waited and t >= self.appears(n) and (not n or shown[n - 1][-1] == word[0] and word[1] == len(self.pieces(word[0])) - 1):
            return [shown[n][0], -1]
        if not cards and not sung:
            return [shown[0][0], -1]
        if not cards or sung and word[0] > cards[-1]:
            return word
        return [cards[-1], 0]

    def row_at(self, t):
        """The place on screen at t: a whole line, not the word in it."""
        r, k = self.showing(t)
        return [r, min(k, 0)]

    def words(self, start=0, end=None):
        """Every timed thing (syllables and cards) in rows start..end, as [holder, key], so it can be moved."""
        out = []
        for r in range(start, len(self.rows) if end is None else end):
            if self.rows[r][0] == "line":
                out += [(p, 1) for w in self.rows[r][1] for p in w]
            elif self.rows[r][0] == "interlude":
                out.append((r, None))
        return out

    def get(self, h):
        """The time of one thing from words(): a syllable or a card. In hundredths."""
        return self.rows[h[0]][2] if h[1] is None else h[0][1]

    def put(self, h, t):
        """Give one thing from words() a new time, in hundredths. A card's row is a tuple, so it is built again."""
        if h[1] is None:
            self.rows[h[0]] = ("interlude", self.rows[h[0]][1], t, self.rows[h[0]][3])
        else:
            h[0][1] = t

    # ------------------------------------------------- changes, undo and saving

    def state(self):
        """All that undo needs to come back to this point, and what gets saved:
        the text of words.txt, the text of every screens file by name, the Audio Sequences, and the cursor."""
        words, mine = lf.split(self.rows)
        return {"words": words, "screens": {**self.others, self.name: mine}, "cur": list(self.cur), "audio": [s[:2] for s in self.kept], "fades": [s[2:] for s in self.kept]}

    def restore(self, s):
        """Back to an earlier state. Screens files made since then keep their breaks; ones deleted since then stay deleted."""
        new = [lf.whole(x[1]) for x in lf.read_words(s["words"]) if x[0] == "word"]
        def back(name, now):
            """The text of one screens file as it was in that state. now: its text today.
            A file that wasn't there yet keeps today's breaks, laid over the words of then."""
            if name not in s["screens"]: return lf.write_screens(*lf.relay(*lf.read_screens(now), new))
            return s["screens"][name]
        mine = back(self.name, lf.split(self.rows)[1])
        self.others = {n: back(n, t) for n, t in self.others.items()}
        try: self.rows = lf.join(s["words"], mine)
        except lf.Drift: self.rows = lf.join(s["words"], lf.write_screens(*lf.relay(*lf.read_screens(mine), new)))     # from before a repair
        self.words_now = new
        if "audio" in s: self.kept, self.seqs = ([[*x, *f] for x, f in zip(s["audio"], s.get("fades") or [[0, 0]] * len(s["audio"]))] for _ in range(2))      # the history may be from before there were any, or fades
        self.cur = list(s["cur"])
        self.fix_cursor()

    def follow(self, was=None):
        """Take a change to the words over into the other screens files. was: the rows before pinned screens were brought along."""
        words, breaks = lf.layout(self.rows)
        if words != self.words_now:
            lay = lambda t: lf.relay_screens(*lf.read_screens(t), was, self.rows) if was else lf.relay(*lf.read_screens(t), words, breaks)
            self.others = {n: lf.write_screens(*lay(t)) for n, t in self.others.items()}
            self.words_now = words

    def fix_cursor(self):
        """Keep the cursor on something that is there."""
        near = min((i for i, r in enumerate(self.rows) if r[0] in ("line", "interlude")), key=lambda i: abs(i - self.cur[0]))
        k = self.cur[1] if near == self.cur[0] else 0
        # editing a screen or picking the downbeat, the cursor is on a word of a line; only when editing a screen can it be on the screen itself (-1)
        if self.view in ("screen", "one") and self.rows[near][0] == "line" and not (self.view == "screen" and k == -1 and [near, k] in self.places()):
            # one place past the last word is the line break: only when editing a screen, and only on a line with another below it on its screen
            self.cur = [near, max(0, min(k, len(self.pieces(near)) - 1 + (self.view == "screen" and self.breaks(near))))]
        else:
            self.cur = [near, -1 if [near, k] in self.places() and k == -1 else 0]

    def bring(self, rows):
        """Other rows with the same screens and cards: the cursor stays where it was."""
        r, k = self.cur; n = self.screen_of(r); of_cards = lambda x: [i for i, y in enumerate(x) if y[0] == "interlude"]
        at = of_cards(self.rows).index(r) if n is None else lf.screens(self.rows)[0][n].index(r)
        self.rows = rows; there = of_cards(rows) if n is None else lf.screens(rows)[0][n]
        self.cur = [there[min(at, len(there) - 1)], k]; self.fix_cursor()

    def settle(self, before, free):
        """After a change: bring the pinned screens along, in every screens file. free: it was the pinning itself that changed.
        Returns why it cannot be done, or None."""
        # a pinned screen is written with "| pin " in its screens file: with none before the change or after it, there is nothing to do
        if not any("| pin " in t for t in (*before["screens"].values(), *self.state()["screens"].values())): return
        def keep(name, rows):
            """One screens file after the change: (its rows with the pinned screens brought up to date, why the change cannot be done or None). name:
            the file, to compare with its rows before. A pinned screen may only be moved as a whole, unless the pinning itself changed."""
            was = lf.join(before["words"], before["screens"][name])
            return (lf.pinned(rows), lf.lost(was, rows)) if free else lf.keep_pins(was, rows)
        for _ in range(5):                              # the files may divide the words into other screens: what one changes, the rest have to agree with
            again = False
            rows, why = keep(self.name, self.rows)
            if why: return why
            old = self.rows; self.bring(rows); self.follow(old)
            for name in [n for n, t in self.others.items() if "| pin " in t]:
                words = lf.split(self.rows)[0]
                try: theirs = lf.join(words, self.others[name])
                except lf.Drift: return DRIFTED.format(name)
                rows, why = keep(name, theirs)
                if why: return f"In \"{name}\": {why}"
                new, text = lf.split(rows)
                if new != words:                            # the words changed there: here and in the other files, too
                    lay = lambda words, breaks: lf.write_screens(*lf.relay_screens(words, breaks, theirs, rows))
                    self.others = {n: lay(*lf.read_screens(t)) for n, t in self.others.items()}
                    self.bring(lf.join(new, lay(*lf.layout(self.rows)))); self.words_now = lf.layout(self.rows)[0]; again = True
                self.others[name] = text
            if not again: return
        return "The pins in the screens files of this song don't agree about that."

    def change(self, what, act, free=False, more=False):
        """Run act() as one undoable step. act returns False (or a reason) if it cannot be done. free: it may change what's pinned.
        more: this carries on the change before it, so one undo takes back both."""
        before = self.state()
        try: return self.try_change(before, what, act, free, more)
        except Exception:                               # never leave half a step behind: on the way out, what there is gets saved
            self.restore(before); raise

    def try_change(self, before, what, act, free, more):
        """The work of change():
        run act(), write the rows as text and read them back, bring the other screens files and the pinned screens along, then save.
        If any of that cannot be done, all is put back as it was and the message says why. Returns whether it changed."""
        was = lf.dump(self.rows)
        said = act()
        if said is False or isinstance(said, str):
            self.restore(before)
            self.message = said or "Cannot do that here."
            return False
        if not any(r[0] == "line" for r in self.rows):
            self.restore(before)
            self.message = "That would leave no lyrics."
            return False
        # write and read back, so what you see is exactly what is in the file
        lf.tidy_marks(self.rows)
        keep = set(lf.screen_rows(self.rows).values())  # a screen that was joined or deleted has no settings any more
        self.fix_cursor()
        things = lambda rows: [i for i, r in enumerate(rows) if r[0] in ("line", "interlude")]
        # the cursor is kept as the n-th line or card, since row numbers change when the text is read back
        place = things(self.rows).index(self.cur[0]); count = len(things(self.rows))
        text = lf.dump([r for i, r in enumerate(self.rows) if r[0] != "screen" or i in keep])
        if text == was:
            self.restore(before)
            self.message = "Nothing changed."
            return False
        self.rows, problems = lf.parse(text)
        if problems or len(things(self.rows)) != count:
            self.restore(before)
            self.message = "Cannot do that" + (": " + problems[0] if problems else ". A line cannot start with # or [.")
            return False
        self.cur = [things(self.rows)[place], self.cur[1]]
        self.fix_cursor()
        self.follow()
        if why := self.settle(before, free):
            self.restore(before); self.message = why
            return False
        if not more: self.undo.append(before)
        self.undo, self.redo = self.undo[-HISTORY:], []
        self.message = what
        self.moved = True
        start, finish = self.start, self.finish; self.save()
        if self.start != start and what: self.message += f" The song now starts at {self.clock(self.start)}." if self.start else " The song starts at the beginning again."
        if self.finish != finish and what: self.message += f" The song now ends at {self.clock(self.finish)}." if self.finish < self.audio.length else " The song plays to its end again."
        return True

    def step(self, back):
        """Undo the last change (back) or redo the last one that was undone.
        How things are now goes on the other pile, so the step can be taken back in turn. Saved at once."""
        a, b = (self.undo, self.redo) if back else (self.redo, self.undo)
        if not a:
            self.message = "Nothing to undo." if back else "Nothing to redo."
            return
        b.append(self.state())
        self.restore(a.pop())
        self.message = f"{'Undid' if back else 'Redid'} one change. {len(self.undo)} to undo, {len(self.redo)} to redo."
        self.save()

    def sung_words(self):
        """Every word or syllable in the order it is sung: (its text, when it starts)."""
        return [(lf.bare(t), c) for r, row in enumerate(self.rows) if row[0] == "line" for t, c in self.pieces(r)]

    def downbeat_follows(self):
        """The downbeat belongs to the word that was picked: when that word has moved since the last save, by hand, by Shift Everything or by an undo, the downbeat goes along.
        Adding or deleting words doesn't move any, so then it stays, also when it was its own word that was deleted."""
        was, self.sung_then = self.sung_then, self.sung_words()
        if not self.one or len(was) != len(self.sung_then): return
        time = round(self.one["time"] * 100); there = [i for i, (_, c) in enumerate(was) if c == time]
        if not there or self.sung_then[there[0]][1] == time: return
        self.one = {**self.one, "time": self.sung_then[there[0]][1] / 100}; self.project.set(downbeat=self.one)

    def save(self):
        """Write the words, every screens file, the undo history and where the song is paused to disk, then give the sound player its silence and count-in sounds again.
        Nothing happens when only looking."""
        if self.looking: return
        self.downbeat_follows()
        if self.project.sequences() != self.kept:
            self.project.set_tracks(self.kept); self.counted = None, None       # the Pitch Pipe depends on what is quiet at the start
            if self.sequenced: self.listen(True)
        now = self.state()
        self.lyrics.save(now["words"], now["screens"])
        write(self.lyrics.history, json.dumps({"now": now, "at": self.at, "undo": self.undo, "redo": self.redo}, ensure_ascii=False))
        self.with_sound()

    # ----------------------------------------------------------------- moving

    def move(self, pick, by, what, also=None, more=False):
        """Move timed things, no further than their neighbors. also(how far): what else belongs to the same step; it may return why none
        of it can be done. more: see change(). Returns whether they moved."""
        everything = self.words()
        # a syllable is found by being the very same list, as two can have the same text and time; a card by its row number
        same = lambda a, b: a[0] is b[0] if a[1] is not None and b[1] is not None else a == b
        i = next(k for k, h in enumerate(everything) if same(h, pick[0]))
        low = self.get(everything[i - 1]) if i else 0
        high = self.get(everything[i + len(pick)]) if i + len(pick) < len(everything) else self.audio.length
        go = max(min(0, low - self.get(pick[0])), min(max(0, high - self.get(pick[-1])), by))       # never the other way, also when something is past the end of the song
        def act():
            """For change(): move the picked things by as much as their neighbors allow, then do what also() adds. Returns why it cannot be done, or None."""
            if not go: return "It's already right against its neighbor."
            for h in pick:
                self.put(h, self.get(h) + go)
            return also(go) if also else None
        return self.change(f"Moved {what} {abs(go) / 100:.2f} s {'later' if go > 0 else 'earlier'}."
                           + (" That's as far as it can go." if go != by else ""), act, more=more)

    def move_line(self, by):
        """Move the line the cursor is on earlier or later, by hundredths.
        On a pinned screen all its lines move together, so they keep the same distances as in the screen they come from."""
        n = self.screen_of(self.cur[0])
        if self.settings(n)["pin"]:                     # its lines keep the same distances as where they come from
            rows = lf.screens(self.rows)[0][n]; self.move(self.words(rows[0], rows[-1] + 1), by, "the whole screen"); return
        self.move(self.words(self.cur[0], self.cur[0] + 1), by, "the line")

    def move_piece(self, by):
        """Move the picked word or syllable earlier or later, by hundredths.
        The line break at the end of a line has no time, so it only gets a message."""
        r, p = self.cur
        if self.on_break(): self.message = "That's the end of the line. It has no time of its own."; return
        self.move([(self.pieces(r)[p], 1)], by, f"'{self.text_of([r, p])}'")

    # ---------------------------------- Shift Everything: all that comes after the cursor moves

    def shift_start(self):
        """Turn it on, from the card, screen or line the cursor is on. The Title Card stays, as the song starts there: what's after it moves."""
        # the number, from 0, of the first timed thing in the cursor's row or below it: all there are, less those from that row on
        r = self.cur[0]; everything = self.words(); first = len(everything) - len(self.words(r))
        if first == 0 and self.rows[r][0] == "interlude": first = 1
        row = self.stops()[first][0]; n = self.screen_of(row); short = lambda t: t if len(t) <= 28 else t[:25].rstrip() + "..."
        if self.rows[row][0] == "interlude": name = f"[ {short(self.text_of([row, 0]))} ]"
        else: name = short(self.screen_name(n)) if row == lf.screens(self.rows)[0][n][0] else f"'{short(self.said(row))}'"
        times = [self.get(h) for h in everything]
        # low and high: how far it can all go, back to the thing before the first one that moves and ahead until the last one is at the song's end
        self.shifting = {"first": first, "name": name, "base": self.state(), "total": 0, "open": False, "moved": self.moved, "played": False,
                         "low": min(0, (times[first - 1] if first else 0) - times[first]), "high": max(0, self.audio.length - times[-1])}
        self.message = ""

    def shift_row(self):
        """The row of the first thing that moves."""
        return self.stops()[self.shifting["first"]][0]

    def shift_time(self):
        """When the first thing that moves in Shift Everything is right now, in hundredths. Playing starts a little before it."""
        return self.get(self.words()[self.shifting["first"]])

    def shift_all(self, by):
        """One step earlier or later, for everything from the first thing to the end. All the steps together are one change to undo.
        Every step starts again from the song as it was when the mode began, and moves that by the whole amount so far. Step by step,
        things would get lost on the way there and back: an Appears that stops at 0:00.00, a pinned screen that a neighbor holds up."""
        s = self.shifting; total = max(s["low"], min(s["high"], s["total"] + by))
        if total == s["total"]:
            self.message = "It's already right against its neighbor." if by < 0 else "It's already at the end of the song."; return
        now, cur = self.state(), list(self.cur)
        def back(to):
            self.restore(to); self.cur = cur; self.fix_cursor()
        if not s["open"]: self.undo.append(s["base"])
        try:
            back(s["base"])
            # back at no shift at all, the song as it began is already there, and change() would only say that nothing changed
            done = self.change("", lambda: self.shift_by(total), free=True, more=True) if total else True
        except Exception:
            done = False; raise
        finally:
            if not done:                                # refused, or it went wrong: as if the key was never pressed
                why = self.message; back(now); self.message = why
                if not s["open"]: self.undo.pop()
        if not done: return
        s["open"] = True
        if not total: self.redo = []; self.save()
        self.message = "That's as far as it can go." if total != s["total"] + by else ""
        s["total"] = total

    def shift_by(self, total):
        """For change(): move everything from the first thing on by this much. Returns why it cannot be done, or None."""
        s = self.shifting; pick = self.words()[s["first"]:]
        for h in pick:
            self.put(h, self.get(h) + total)
        for r, key in pick:                             # a card's own end
            if key is None and self.rows[r][3]["until"] is not None:
                self.rows[r] = (*self.rows[r][:3], {**self.rows[r][3], "until": self.rows[r][3]["until"] + total})
        if why := lf.shift_settings(self.rows, s["first"], total): return why
        words = lf.split(self.rows)[0]
        for name, text in self.others.items():          # the other screens files have Appears times and pins of their own
            try: rows = lf.join(words, text)
            except lf.Drift: return DRIFTED.format(name)
            was = lf.dump(rows)
            if why := lf.shift_settings(rows, s["first"], total): return f"In \"{name}\": {why}"
            if lf.dump(rows) != was: self.others[name] = lf.split(rows)[1]      # a file with nothing in it to move stays as it is, to the letter

    def shift_key(self, k, low):
        """While it is on, only its own keys work. That way it cannot be left on by accident."""
        s = self.shifting; self.message = ""
        if k in ("?", "/"): self.help = True
        elif k in STEPS: self.shift_all(STEPS[k][0] * (FINE if STEPS[k][1] else NUDGE))
        elif k in (" ", "media play"):
            s["played"] = True
            if self.audio.playing: self.at = self.now(); self.audio.pause()
            else: self.seek(max(self.top(), self.shift_time() - RUN_UP)); self.audio.play()
        # what CTRL+Z comes in as
        elif k == "\x1a":
            if not s["open"]: self.message = "Nothing has been shifted yet."; return
            cur = list(self.cur); self.undo.pop(); self.restore(s["base"]); self.cur = cur; self.fix_cursor()
            s["open"], s["total"] = False, 0
            self.save(); self.message = "Took back the whole shift."
        elif k == "\x1b": self.shift_end()
        else: self.message = "That's for after Shift Everything. ESC ends it."

    def shift_end(self):
        """Turn Shift Everything off, pause the song and say how far it all moved. The whole shift stays one change to undo.
        If it ended up back where it began, there is nothing to undo."""
        s, self.shifting = self.shifting, None; total = s["total"]
        if self.audio.playing: self.at = self.now(); self.audio.pause()
        if s["open"] and not total:                     # back where it began: nothing to undo
            self.undo.pop(); self.save()
        self.moved = True if total or s["played"] else s["moved"]       # nothing happened: SPACE carries on from where it was paused
        self.message = f"Shifted everything from there on {abs(total) / 100:.2f} s {'later' if total > 0 else 'earlier'}. CTRL+Z undoes it." if total else "Nothing was shifted."

    def alarm(self, width):
        """A bar that cannot be overlooked, as wide as the window."""
        return f"{ALARM}{SHIFT_ALARM:^{max(1, width - 1)}}{OFF}"

    # ------------------------------------------------------------ editing text

    def ask(self, question, text, then, lines=False):
        """Ask for something to be typed. text: what is there to start with. then: gets what was typed, after Enter and after ESC alike. lines:
        several lines may be typed, right in the card's settings."""
        self.prompt = [question, text, len(text), then, lines]      # lines: may have several, and is typed in the settings

    @staticmethod
    def tidy(text):
        """Typed text as a list of words. Several | in a row become one, and none stay at the ends of a word. None if any word starts with # or [:
        a line cannot start with those, and in another screens file any word may come first on a line."""
        words = [re.sub(r"\|+", "|", w).strip("|") for w in text.split()]
        words = [w for w in words if w]
        if any(lf.bare(w)[0] in "#[" for w in words):            # any word may come first on a line, in another version
            return None
        return words

    def spread(self, words, start, end):
        """New words from start, at a singing pace, squeezed if there isn't room before end."""
        n = sum(w.count("|") + 1 for w in words)
        # 0.35 s from one syllable to the next is a singing pace; less when they would not all fit before end
        gap = min(35, max(0, end - start) / max(n, 1))
        out, k = [], 0
        for w in words:
            parts = [p for p in w.split("|") if p] or ["|"]
            out.append([[p, int(start + (k + j) * gap)] for j, p in enumerate(parts)])
            k += len(parts)
        return out

    def limits(self, stop):
        """The times of this stop and of the next thing after it."""
        stops = self.stops(); i = stops.index(stop)
        last = self.when(stop)
        return last, self.when(stops[i + 1]) if i + 1 < len(stops) else self.audio.length

    def end_of(self, r):
        """The last stop of a row."""
        return [r, len(self.pieces(r)) - 1 if self.rows[r][0] == "line" else 0]

    def on_break(self):
        """Is the line break at the end of the line picked?"""
        return self.cur[1] >= len(self.pieces(self.cur[0]))

    def whole_word(self):
        """The picked word with all its syllables, as it is typed."""
        return "|".join(t for t, _ in self.rows[self.cur[0]][1][self.word_of(*self.cur)[0]])

    def retype_word(self, text):
        """What was there keeps its times, in order. Anything extra follows at a singing pace."""
        words = self.tidy(text)
        if words is None: self.message = "A word cannot start with # or [."; return
        r = self.cur[0]; k = self.word_of(*self.cur)[0]
        def act():
            """For change(): put the typed words in place of the picked one. The old times are used first, in order.
            Extra syllables follow the word's last one, at most 0.35 s apart and before the next thing. Returns why it cannot be done, or None."""
            if not words: return "Nothing typed. DELETE deletes a word."
            line = self.rows[r][1]; times = [t for _, t in line[k]]; last = self.piece(r, k + 1) - 1
            new = [w.split("|") for w in words]; extra = sum(map(len, new)) - len(times)
            if extra > 0:
                start, end = self.limits([r, last]); gap = min(35, max(0, end - start) / (extra + 1))
                times += [int(start + gap * (i + 1)) for i in range(extra)]
            times = iter(times)
            line[k:k + 1] = [[[p, next(times)] for p in w] for w in new]
            self.cur = [r, self.piece(r, k)]
        self.change("Changed the word.", act)

    def add_words(self, text):
        """Add the typed words after the picked one, in the same line.
        They start 0.35 s after it, or halfway to the next thing if that is sooner, and follow each other at a singing pace."""
        words = self.tidy(text)
        if words is None: self.message = "A word cannot start with # or [."; return
        r = self.cur[0]; k = self.word_of(*self.cur)[0] + 1
        def act():
            """For change(): put the new words into the line after the picked word, and the cursor on the first of them.
            Returns why it cannot be done, or None."""
            if not words: return "Nothing added."
            start, end = self.limits([r, self.piece(r, k) - 1]); start = start + min(35, (end - start) // 2)
            self.rows[r][1][k:k] = self.spread(words, start, end)
            self.cur = [r, self.piece(r, k)]
        self.change("Added. Nudge it into place with , and .", act)

    def before_screen(self):
        """The row to insert after. On a screen's own line: the end of that screen, or when paused there, what's before it."""
        if self.cur[1] != -1: return self.cur[0]
        if self.moved: return next(s[-1] for s in lf.screens(self.rows)[0] if s[0] == self.cur[0])
        return max((s[0] for s in self.stops() if s[0] < self.cur[0]), default=self.cur[0])

    def new_line(self, text, own=None):
        """own: on a screen of its own. None: only after a wait."""
        words = self.tidy(text)
        if words is None: self.message = "A line cannot start with # or [."; return
        r = self.before_screen()
        following = [x for x in self.stops() if x[0] > r]
        if following and not self.moved and self.cur[1] >= 0 and self.when(self.cur) < self.at:         # paused after an interlude came up: go below it
            for x in following:
                if self.rows[x[0]][0] != "interlude" or self.when(x) > self.at: break
                r = x[0]
        intro = self.in_intro()
        def act():
            """For change(): put the new line in. Paused before the first word, it goes in front of the lyrics, but never in front of the Title Card.
            Paused in a gap, it starts right there; otherwise a little after the row before it.
            After a card or a wait of more than 4 seconds it gets a screen of its own, unless own says otherwise."""
            if not words: return "Nothing added."
            if intro:                                   # paused before the first word: the line goes in front
                i = self.intro_row()
                end = self.when(next(s for s in self.stops() if s[0] >= i)); new = ("line", self.spread(words, max(self.start, self.at), end))
                # in front of a screen's settings row the line gets a screen of its own, so those settings stay with their screen
                apart = own or end - self.at > 400 or self.rows[i][0] == "screen"
                self.rows[i:i] = [new, ("blank",)] if apart else [new]
                self.cur = [i, 0]
                return
            last, end = self.limits(self.end_of(r))
            paused = not self.moved and last < self.at < end               # paused in the gap: the line starts right there
            start = self.at if paused else last + min(60, (end - last) // 3)
            new = ("line", self.spread(words, start, end))
            apart = self.rows[r][0] == "interlude" or (start - last > 400 if own is None else own)      # after a wait it gets its own screen
            at = r + 1
            self.rows[at:at] = [("blank",), new] if apart else [new]
            # apart counts as 1 here: the empty row that starts the new screen comes first, then the line
            self.cur = [at + apart, 0]
            if apart and end - start > 400:
                self.rows.insert(at + 2, ("blank",))
        self.change("Added a line." + (" t moves it into place." if self.view == "screen" else " Enter opens it, to put it in place."), act)

    def delete(self):
        """What is highlighted: an interlude, a line, or a screen, which joins the one above."""
        r, k = self.cur
        if k == -1: self.join_screen(); return
        def act():
            """For change(): take the row out. A card leaves an empty row behind, so the screens on either side of it stay apart."""
            if self.rows[r][0] == "interlude": self.rows[r] = ("blank",)
            else: del self.rows[r]
        self.change("Deleted. CTRL+Z brings it back.", act)

    def join_screen(self):
        """Join the screen the cursor is on to the one above it. Its own settings are gone with it.
        Not for the first screen, and not while a card is in between."""
        r = self.cur[0]
        def act():
            """For change(): take out the empty rows between this screen and the line above it, and put the cursor on the line.
            Returns why it cannot be done, or None."""
            i = max((i for i in range(r) if self.rows[i][0] in ("line", "interlude")), default=-1)
            if all(x[0] != "line" for x in self.rows[:r]): return "This is the first screen. There's none above to join."
            if self.rows[i][0] == "interlude": return "There's an Interlude above. Delete that first."
            for j in reversed(range(i + 1, r)):
                if self.rows[j][0] == "blank": del self.rows[j]; self.cur[0] -= 1
            self.cur[1] = 0
        self.change("Joined with the screen above.", act)

    def split_screen(self):
        """The lines below this one become a screen of their own."""
        r = self.cur[0]; own = self.view is None
        def act():
            """For change(): put an empty row after the line, so a new screen starts there.
            In the view of the whole song the cursor goes to that new screen."""
            self.rows.insert(r + 1, ("blank",))
            if own: self.cur = [next(i for i in range(r, len(self.rows)) if i > r and self.rows[i][0] == "line"), -1]
        self.change("A new screen starts after this line.", act)

    def delete_piece(self):
        """The picked word or syllable, or the line break: that joins the next line on."""
        r, p = self.cur
        if self.on_break():
            def act():
                """For change(): join the next line on to this one. The cursor goes to the last word before the join."""
                n = next(i for i in range(r + 1, len(self.rows)) if self.rows[i][0] == "line")
                self.rows[r] = ("line", self.rows[r][1] + self.rows[n][1]); del self.rows[n]
                self.cur = [r, p - 1]
            self.change("Joined with the next line.", act); return
        if len(self.pieces(r)) == 1: self.message = "That's the line's only word. To delete the line, press ESC, then DELETE."; return
        k, j = self.word_of(r, p)
        def act():
            """For change(): take out the picked word or syllable. If it was the first of the line, its size characters go to the word that is first now."""
            word = self.rows[r][1][k]; size = lf.marks(word[0][0]) if not p else ""; del word[j]
            if not word: del self.rows[r][1][k]
            if size: self.rows[r][1][0][0][0] = size + self.rows[r][1][0][0][0]        # the size belongs to the line
            self.cur = [r, min(p, len(self.pieces(r)) - 1)]
        self.change("Deleted. CTRL+Z brings it back.", act)

    def break_line(self):
        """End the line after the picked word. After the last word: a new line."""
        r = self.cur[0]; k = self.word_of(*self.cur)[0] + 1; words = self.rows[r][1]
        if k == len(words):
            self.ask("New line", "", lambda t: self.new_line(t, own=False)); return
        def act():
            """For change(): cut the line in two after the picked word. The cursor goes on the new line break at the end of the first half."""
            self.rows[r:r + 1] = [("line", words[:k]), ("line", words[k:])]
            self.cur = [r, self.piece(r, k)]
        self.change("Split the line.", act)

    def add_interlude(self):
        """Add a card after what the cursor is on, and open its settings. Paused before the first word it is an Intro, at the paused moment.
        Paused in a gap it starts right there; otherwise 4 seconds after what's before it, or halfway to the next thing if that is sooner.
        Says so when the wait is under 5 seconds."""
        intro = self.in_intro(); r = self.before_screen()
        text = "Intro" if intro else "Interlude"
        last, end = self.limits(self.end_of(r))
        def act():
            """For change(): put the new card in, and the cursor on it. In the intro it goes among the cards before the first line, at the paused moment."""
            if intro:
                i = self.intro_row(); self.rows.insert(i, lf.interlude(text, max(self.start, self.at))); self.cur = [i, 0]; return
            t = self.at if not self.moved and last < self.at < end else last + min(lf.CARD_AFTER, (end - last) // 2)
            self.rows.insert(r + 1, lf.interlude(text, t)); self.cur = [r + 1, 0]
        if self.view == "screen": self.close_screen()
        if self.change("Added. Enter changes its text." if intro or end - last >= 500 else
                       f"Added, but the wait is only {(end - last) / 100:.1f} s, so it may flash by or not show.", act):
            self.panel = 0

    def insert_key(self, low):
        """The key pressed in the insert menu: c adds a card, l asks for a new line, s makes a new screen.
        s on a line with more lines below it splits the screen there; otherwise it asks for the first line of the new screen.
        Any other key just closes the menu."""
        self.menu = False; self.message = ""
        if low == "c": self.add_interlude()
        elif low == "l": self.ask("New line", "", self.new_line)
        elif low == "s":
            if self.cur[1] != -1 and self.rows[self.cur[0]][0] == "line" and self.breaks(self.cur[0]): self.split_screen()
            else: self.ask("First line of the new screen", "", lambda t: self.new_line(t, own=True))

    # ------------------------------------------------ interlude and screen settings

    def set_appears(self, t):
        """When the screen the cursor is on comes up. None: leave it to the script."""
        n = self.screen_of(self.cur[0]); now = self.appears(n); late = ""
        if t is not None and now < self.start:
            self.message = f"It has to come up in the added silence, to leave time for {'the MP3+G to draw it' if not n and self.room(self.laid_out()) else 'the count-in'}."; return
        if t is not None and t > now and not n and self.room(self.laid_out()):
            self.message = "It cannot come up any later: the MP3+G needs this time to draw it."; return
        if t is not None:
            last = self.count_ins().get(n, ([],))[0]
            # earliest: 0.1 s after the screen before it comes up, or the start; latest: when its count-in or, without one, its first word lights up
            latest = last[0] if last else self.lights([self.cur[0], 0])
            wanted = t; t = max(self.appears(n - 1) + 10 if n else self.start, min(latest, t))
            if t == latest < wanted: late = self.why_no_later(n, bool(last), latest)
            if t == now: self.message = late and f"{RED}{late}{OFF}" or ("That's as far as it can go." if wanted != t else "Nothing changed."); return
        elif self.settings(n)["appears"] is None: self.message = "Nothing changed."; return
        said, more = "The app picks the time again.", ""
        card = lf.screens(self.rows)[1].get(n - 1, [])
        if t is not None and card and not self.nothing(self.rows[card[-1]]) and t <= self.rows[card[-1]][2]:
            more = " The Interlude before it won't show."
        lead, shows = self.lead, self.clock(now)
        self.set_screen(said, appears=t)
        if t is not None and self.message == said and not n and self.clock(self.appears(n)) == shows and self.lead != lead:
            # it moved in the song, but the Title Card has no time to give away: silence makes up for it, and in the video only the words move
            self.message = (f"{lf.capital(self.screen_name(n))} stays at {shows}, as the Title Card gets its {self.app['minimum_title_card_time']:g} s. "
                            f"{abs(self.lead - lead) / 100:.2f} s of silence was {'added' if self.lead > lead else 'taken away'} instead.")
        elif t is not None and self.message == said:
            up = f"{lf.capital(self.screen_name(n))} appears at {self.clock(self.appears(n))}"      # the added silence may have changed with it
            self.message = f"{RED}{late if last else f'{up} - {late}'}{more and '.' + more}{OFF}" if late else f"{up}.{more} This doesn't move its words. To do that, press t on a line."

    def why_no_later(self, n, counted, latest):
        """What to say when screen n is asked to appear after the latest it can, and what to do about it. counted: it has a count-in, which it can't miss."""
        if counted: return f"{lf.capital(self.screen_name(n))} can't appear after its count-in starts at {self.clock(latest)}. Shorten the count-in or move the first word"
        word = lf.whole(self.rows[self.cur[0]][1][0]); move = "the whole screen" if self.settings(n)["pin"] else f"'{word.lower()}'"
        return f"It can't appear after its first word '{word}' at {self.clock(latest)}. Move {move} first"

    def typed_name(self, text):
        """Give the screen the cursor is on the name that was typed. Empty takes its name away, unless other screens are pinned to it.
        If another screen has the name already, ask whether to take it over."""
        name = " ".join(text.split()); n = self.screen_of(self.cur[0])
        if any(c in name for c in "|[]"): self.message = "A name cannot have | [ or ] in it."; return
        has = next((m for m in range(len(lf.screens(self.rows)[0])) if m != n and name and self.settings(m)["name"].casefold() == name.casefold()), None)
        if has is not None: self.taken = (name, has); return
        if not name and (why := self.followed(n)): self.message = why; return
        self.set_screen(f"This screen is called {name} now." if name else "This screen has no name now, just its number.", name=name)

    def take_name(self, low):
        """Another screen has this name. Taking it over leaves that one without a name."""
        if low not in ("y", "n", "\x1b"): return
        (name, has), self.taken = self.taken, None
        if low == "y": self.set_screen(f"This screen is called {name} now. Screen {has + 1} has no name anymore.", nameless=has, name=name)
        else: self.message = "Nothing changed."
        self.sync()

    def set_screen(self, what, nameless=None, **new):
        """nameless: the screen this one takes its name from. Screens that are pinned to a name go where the name goes."""
        n = self.screen_of(self.cur[0]); was = self.settings(n)["name"].casefold()
        def act():
            """For change(): give the screen its new settings and put the cursor on it. Screens pinned to its old name follow the new one.
            When the name is taken over from another screen, that one loses it and the screens pinned to it are pinned here, with an offset that keeps their times.
            Returns why not, or None."""
            first = lambda m: lf.content(self.rows, m)[0][0][0][1]
            for m, s in lf.pins(self.rows) if new.get("name") else []:
                if nameless is not None and s["pin"].casefold() == new["name"].casefold():
                    if self.settings(n)["pin"]: return f"This screen is pinned itself, and other screens are pinned to {new['name']}. {lf.UNPIN}"
                    if self.shared(n)[0]: return f"Other screens are pinned to {new['name']}, and in another screens file this one is pinned itself."
                    self.unpin_others(m)
                    # the old offset was counted from the screen that had the name; from this one it changes by how far apart their first words are
                    lf.set_screen(self.rows, m, pin=new["name"], offset=s["offset"] + first(nameless) - first(n))
                elif was and s["pin"].casefold() == was: lf.set_screen(self.rows, m, pin=new["name"])
            if nameless is not None: lf.set_screen(self.rows, nameless, name="")
            lf.set_screen(self.rows, n, **new)
            self.cur = [lf.screens(self.rows)[0][n][0], -1]
        self.change(what, act, free=nameless is not None)

    # ------------------------------------------------ screens pinned to another one

    def followed(self, n):
        """Why screen n has to stay as it is: others are pinned to it. "" if none are."""
        name = self.settings(n)["name"]; by = [m + 1 for m, s in lf.pins(self.rows) if name and s["pin"].casefold() == name.casefold()]
        return f"Screen{'s' * (len(by) > 1)} {', '.join(map(str, by))} {'are' if len(by) > 1 else 'is'} pinned to this one." if by else ""

    def pin_choices(self):
        """(names of the screens this one can be pinned to, why there are none)"""
        n = self.screen_of(self.cur[0]); shown = range(len(lf.screens(self.rows)[0]))
        names = [self.settings(m)["name"] for m in shown if m != n and self.settings(m)["name"] and not self.settings(m)["pin"]]
        if why := self.followed(n): return [], why
        return names, "" if names else "No other screen has a name yet."

    def pin_list(self):
        """The names of pin_choices() as the list shows them, those with the same lyrics as this screen first: [(name, are they the same?)].
        A pinned screen shows the words of another one, so then its own from before go by."""
        n = self.screen_of(self.cur[0]); s = self.settings(n); mine = lf.sung(lf.unhide(s["before"]) if s["pin"] and s["before"] else lf.content(self.rows, n))
        same = lambda name: bool(mine) and lf.sung(lf.content(self.rows, lf.named(self.rows, name))) == mine
        return sorted(((name, same(name)) for name in self.pin_choices()[0]), key=lambda x: not x[1])      # sorted() keeps the order of the song within both

    def shared(self, n):
        """Pinned screens in the other screens files that have words of screen n: [(file, its rows, screen, all the same words)]. And whether
        some screen there is pinned to a screen with words of this one."""
        # where the words of screen m are, counted in words from the start of the song: (its first, one past its last)
        def span(rows, m): size = [sum(map(len, lf.content(rows, x))) for x in range(m + 1)]; return sum(size[:-1]), sum(size)
        mine = span(self.rows, n); meets = lambda x: x[0] < mine[1] and mine[0] < x[1]; found, source = [], False
        for name, text in self.others.items():
            if "| pin " not in text: continue
            rows = lf.join(lf.split(self.rows)[0], text)
            found += [(name, rows, m, span(rows, m) == mine) for m, _ in lf.pins(rows) if meets(span(rows, m))]
            # each screen of that file that others are pinned to, once; a pin to a name that no screen has gives None and is left out
            source = source or any(meets(span(rows, m)) for m in {lf.named(rows, s["pin"]) for _, s in lf.pins(rows)} - {None})
        return found, source

    def unpin_others(self, n):
        """The words of screen n are decided here now, not in another screens file."""
        for name, rows, m, _ in reversed(self.shared(n)[0]):
            rows = lf.join(lf.split(self.rows)[0], self.others[name]); lf.set_screen(rows, m, pin="", offset=0, before=""); self.others[name] = lf.split(rows)[1]

    def pin_to(self, name):
        """Take the words and times from the screen with this name. What was here is kept, to go back to. None: ask what to do with the words."""
        n = self.screen_of(self.cur[0]); s = self.settings(n)
        if name is None:
            if s["pin"]: self.leaving = True
            else: self.message = "Nothing changed."
            return
        if name == s["pin"]: self.message = "Nothing changed."; return
        source = lf.named(self.rows, name); theirs, wanted = self.shared(n)
        if wanted: self.message = "In another screens file, screens are pinned to this one."; return
        if self.shared(source)[0]: self.message = f"In another screens file, the words of {name} are pinned to another screen."; return
        # the words from before the pinning, as kept by another screens file that has a pinned screen with exactly these words
        kept = next((lf.screen_rows(rows)[m] and rows[lf.screen_rows(rows)[m]][1]["before"] for _, rows, m, same in theirs if same), "")
        # what was kept at an earlier pinning comes first: the words here now are then those of the screen it was pinned to, not its own
        before = s["before"] or kept or lf.hide(lf.content(self.rows, n))
        def act():
            """For change(): pin the screen to the named one.
            Its own words are kept in its settings, to go back to, and the offset says how much later they are sung than the other screen's.
            Pins on these words in other screens files are let go first."""
            self.unpin_others(n)
            lf.set_screen(self.rows, n, pin=name, before=before, offset=lf.offset(lf.unhide(before), lf.content(self.rows, source)))
            self.cur = [lf.screens(self.rows)[0][n][0], -1]
        self.change(f"The words and timings of {name} are used here now.", act, free=True)
        self.sync()

    def leave_pin(self, low):
        """Not pinned any more: keep a copy of the other screen's words, or go back to what was here."""
        if low not in ("k", "r", "\x1b"): return
        n = self.screen_of(self.cur[0]); s = self.settings(n); old = lf.unhide(s["before"])
        if low == "r" and not old: return               # pinned by hand, in the file
        self.leaving = False
        if low == "\x1b": self.message = f"Still pinned to {s['pin']}."; return
        def act():
            """The change itself: with r the words from before the pinning go back first, then the pin is taken off, here and in the other screens files.
            The cursor ends on the screen itself."""
            self.unpin_others(n)
            if low == "r": self.rows = lf.put_lines(self.rows, {n: old})
            lf.set_screen(self.rows, n, pin="", offset=0, before="")
            self.cur = [lf.screens(self.rows)[0][n][0], -1]
        self.change(f"This screen has its own copy of {s['pin']} now." if low == "k" else "This screen has its own words and timings back.", act, free=True)
        self.sync()

    def count_by(self, by):
        """Counted in: beats, seconds or none."""
        s = self.settings(self.screen_of(self.cur[0])); ways = ["beats", "seconds", "none"]
        way = ways[(ways.index(s["unit"] if s["count"] else "none") + by) % 3]
        if s["count"]: self.count = s["count"]          # to come back to after "none"
        if way == "none": self.set_screen("No count-in.", count=0, unit="beats")
        else: self.set_screen(f"Counted in {way}.", count=s["count"] or self.count, unit=way)

    def sound_by(self, by):
        """The count-in sound: the next one in the list, or the one before, going round at the ends. by: 1 or -1."""
        now = self.settings(self.screen_of(self.cur[0]))["sound"]
        new = lf.SOUNDS[(lf.SOUNDS.index(now) + by) % len(lf.SOUNDS)]
        self.set_screen("The count-in is silent." if new == "none" else f"The count-in sounds like a {new}.", sound=new)

    def typed_count(self, text):
        """How many beats or seconds to count, as it was typed. It has to be a whole number; more than 64 becomes 64."""
        # one or two digits only: a longer number is refused, not turned into 64
        if not re.fullmatch(r"\d{1,2}", text.strip()): self.message = "Type a whole number."; return
        self.set_screen("Changed the count-in.", count=min(64, int(text)))

    def screen_values(self, n):
        """What each setting of screen n shows, in the order of SCREEN_FIELDS.
        An empty one shows as <None>, and some say why they do nothing as things are. The time is video time."""
        s = self.settings(n)
        return [s["name"] or pj.NONE, self.clock(self.appears(n)), f"{RED * bool(self.cut_off(n))}{s['count']} {s['unit']}{OFF}" if s["count"] else pj.NONE,
                pj.NONE if not s["count"] else "beats, landing on the next downbeat" if s["unit"] == "beats" else "seconds, landing on the first word",
                (pj.NONE if s["sound"] == "none" else s["sound"]) + ("" if s["count"] or s["sound"] == "none" else " (but there is no count-in)"),
                s["pin"] or (pj.NONE if self.pin_choices()[0] else f"{DIM}{pj.NONE}   {self.pin_choices()[1]}{OFF}")]

    def typed_appears(self, text):
        """When the screen comes up, as it was typed: minutes:seconds in video time. Empty: the app picks the time again."""
        text = text.strip()
        if not text: self.set_appears(None); return
        # the minutes and the colon may be left out, and the seconds may have a decimal part: 1:23.5, 83.5 and 83 are all fine
        m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text)
        if not m: self.message = "Type a time like 1:23.5"; return
        self.set_appears(self.typed(m[1], m[2]))

    def screen_key(self, k, low):
        """A key while the settings of a screen are open. Up and Down pick a setting, and Down from the last one goes on to the first line.
        Left and Right change it, or , . < > if it is a time. Enter types it or picks from a list, ESC closes the screen."""
        f = self.panel; s = self.settings(self.screen_of(self.cur[0]))
        self.message = ""; k = k.removeprefix("shift+")
        if k in ("\x1a", "\x19"): self.step(k == "\x1a")
        elif k == "\x1b": self.close_screen(); return
        elif k in ("?", "/"): self.help = True
        elif k in (" ", "media play"): self.audio.pause() if self.audio.playing else self.audio.play()
        elif k == "media stop": self.seek(self.audio.region[0])
        elif k == "down" and f == len(SCREEN_FIELDS) - 1: self.go_to([self.cur[0], 0]); return
        elif low == "t": self.panel = 1; self.message = TIMING
        elif k == "up": self.panel = max(0, f - 1)
        elif k == "down": self.panel = f + 1
        elif k in STEPS:
            by, fine = STEPS[k]
            if f == 1: self.set_appears(self.when(self.cur) + by * (FINE if fine else NUDGE))
            else: self.message = "Press t first, for when this screen appears."
        elif k in ("left", "right"):
            by = 1 if k == "right" else -1
            if f == 0: self.message = "Enter to type a name."
            elif f == 1: self.message = TIMING
            elif f == 2: self.set_screen("Changed the count-in.", count=max(0, min(64, s["count"] + by)))
            elif f == 3: self.count_by(by)
            elif f == 4: self.sound_by(by)
            else: self.message = self.pin_choices()[1] or "Enter to pick a screen."
        elif k == "\r":
            if f == 0: self.ask("Name of this screen (empty = just its number)", s["name"], self.typed_name)
            elif f == 1: self.ask("Appears at (minutes:seconds, empty = the app picks)", self.clock(self.when(self.cur)), self.typed_appears)
            elif f == 2: self.ask(f"How many {s['unit']} to count (0 = none)", str(s["count"]), self.typed_count)
            elif f == 3: self.count_by(1)
            elif f == 4: self.sound_by(1)
            elif s["pin"] or self.pin_choices()[0]: self.asked = "pin"
            else: self.message = self.pin_choices()[1]
        self.sync()

    def set(self, what, **settings):
        """Change one interlude: text, time or any of its settings."""
        r = self.cur[0]; stopped = []
        def act():
            """The change itself. A new time is kept between the stop before this card and the next thing after it, and the text is tidied."""
            _, text, was, old = self.rows[r]
            text, asked = settings.pop("text", text), settings.pop("time", None); time = was if asked is None else asked
            stops = self.stops(); i = stops.index([r, 0])
            low = self.limits(stops[i - 1])[0] if i else 0
            high = self.limits([r, 0])[1]
            # the lyrics after the Title Card may have been told when to appear: it doesn't go past that, either
            if not i and asked is not None and self.rows[stops[1][0]][0] == "line" and (up := self.settings(0)["appears"]) is not None: high = max(was, min(high, up))
            time = max(low, min(high, time))
            if asked is not None and time != asked:
                stopped.append(True)
                if time == was: return "That's as far as it can go."
            self.rows[r] = ("interlude", lf.tidy(text), time, {**old, **settings})
        if self.change(what, act) and stopped: self.message = self.message.replace(what, "That's as far as it can go.", 1)

    def picked(self, kind, name):
        """One of the imported graphics, or "none"."""
        self.set(f"{pj.called(name)} is the {sizes.NAMES[kind]} graphic." if name != "none" else f"No graphic for the {sizes.NAMES[kind]}.", **{kind: name})

    def card_preview(self, kind):
        """Show the card with its graphic, as it will be in the finished file. Returns what to say."""
        return cd.show(lambda: build.preview(self.project, self.app, kind, self.card_up(self.cur[0]) / 100, self.audio.length / 100))

    def fields(self):
        """The names of the settings of the card the cursor is on. Only the Title Card has the Pitch Pipe, with its volume and gap once it's on, and only that and the Outro Card have Reset to default."""
        s = self.rows[self.cur[0]][3]; kind = s["kind"]; there = {"Pitch Pipe": kind == "title", **dict.fromkeys(("Pitch Pipe Volume", "Pitch Pipe Gap"), kind == "title" and s["pitch"] is not None), "Reset to default": bool(kind)}
        return [f for f in FIELDS if there.get(f, True)]

    def reset(self):
        """Back to what the App Settings say about this card."""
        standard = self.app[self.rows[self.cur[0]][3]["kind"] + "_card"]
        self.set("Back to the default from the App Settings.", text=standard["text"], mp4=standard["mp4"], mp3g=standard["mp3g"], pitch=None, gap=None, volume=None)

    def set_pitch(self, note, said=""):
        """Set the note of the Pitch Pipe and play it. None turns it off. Turned on, it begins with the usual gap."""
        more = {"gap": None, "volume": None} if note is None else {"gap": PIPE_GAP} if lf.pitch(self.rows) is None else {}
        self.set(said or ("No pitch pipe." if note is None else f"The pitch pipe plays {lf.note_name(pitch.played(note))}."), pitch=note, **more)
        if note is not None: self.audio.hear(note, self.loud())

    def loud(self):
        """The Pitch Pipe Volume, 0 to 100: the project's own, or else the one from the App Settings."""
        own = lf.volume(self.rows); return self.app["default_pitch_pipe_volume"] if own is None else own

    def set_volume(self, volume):
        """Set the Pitch Pipe Volume, 0 to 100. None: back to the one from the App Settings."""
        self.set(f"The pitch pipe plays at {volume:g}%." if volume is not None else f"The pitch pipe plays at {self.app['default_pitch_pipe_volume']:g}%, the default from the App Settings.", volume=volume)

    def typed_volume(self, text):
        """The Pitch Pipe Volume as it was typed."""
        text = text.strip().removesuffix("%").strip().replace(",", ".")
        if re.fullmatch(r"\d+(\.\d*)?|\.\d+", text) and float(text) <= 100: self.set_volume(float(text))
        else: self.message = "Type a number from 0 to 100."

    def set_gap(self, gap):
        """Set the Pitch Pipe Gap, in hundredths. None: the note plays at the very start."""
        if gap is None: self.set("The pitch pipe plays at the very start.", gap=None); return
        gap = max(0, min(WIDEST, gap)); self.set(f"The pitch pipe ends {gap / 100:.2f} s before {self.first_heard()}.", gap=gap)

    def typed_gap(self, text):
        """The Pitch Pipe Gap as it was typed, in seconds. Empty: the note plays at the very start."""
        text = text.strip().removesuffix("s").strip()
        if not text: self.set_gap(None)
        elif not re.fullmatch(r"\d+(\.\d*)?|\.\d+", text): self.message = "Type a number of seconds, like 1.5"
        elif float(text) * 100 > WIDEST: self.message = f"It can be {WIDEST // 100} seconds at most."
        else: self.set_gap(round(float(text) * 100))

    def first_heard(self):
        """What the Pitch Pipe Gap goes up to, in words: see counting.heard()."""
        return "the first click" if self.settings(0)["sound"] != "none" and self.timing()[0].get(0, ([],))[0] else "the first word"

    def suggest_pitch(self):
        """Set the Pitch Pipe to the note of the first word (or its first syllable), as it is heard in the split vocals. If that isn't steady, it may be from a word after it: see pitch.suggest(). If none is heard, it starts at C4."""
        r = next(i for i, x in enumerate(self.rows) if x[0] == "line"); word = lf.whole(self.rows[r][1][0]); vocals = self.project.stem(self.project["split_vocals"])
        sung = self.sung_words(); times = [t / 100 for _, t in sung] + [self.audio.length / 100]; heard = pitch.suggest(vocals, list(zip(times, times[1:]))) if vocals else None; change = "Left and right change it."
        if not vocals: self.set_pitch(60, f"The vocals haven't been split, so the app can't hear the first word. This is just a C4. {change}")
        elif not heard: self.set_pitch(60, f"No clear note was heard in '{word}'. This is just a C4. {change}")
        elif heard[1]: self.set_pitch(heard[0], f"'{word}' is sung on {lf.note_name(heard[0])}. {change}")
        elif heard[2]: self.set_pitch(heard[0], f"Not sure: '{word}' has no steady note, but '{sung[heard[2]][0]}' is sung on {lf.note_name(heard[0])}. {change}")
        else: self.set_pitch(heard[0], f"Not sure: '{word}' may be sung on {lf.note_name(heard[0])}. {change}")

    def values(self):
        """What each setting of the card the cursor is on shows, in the order of fields(). Times are video time. A graphic whose file is gone says so."""
        _, text, _, s = self.rows[self.cur[0]]; note = s["pitch"]
        sung = pj.NONE if note is None else lf.note_name(note) + (f", played as {lf.note_name(pitch.played(note))}" if pitch.played(note) != note else "")
        return [cd.text_value(text, self.nothing(self.rows[self.cur[0]])),
                self.clock(self.card_up(self.cur[0])), lf.capital(self.no_end()) if s["until"] is None and s["kind"] == "outro" else self.no_end() if s["until"] is None else self.clock(s["until"]),
                *(cd.graphic_value(k, s[k]) for k in pj.KINDS), *[sung] * ("Pitch Pipe" in self.fields()),
                *[ui.volume_bar(self.loud())] * ("Pitch Pipe Volume" in self.fields()), *[self.gap_value(s["gap"])] * ("Pitch Pipe Gap" in self.fields()), ""]

    def gap_value(self, gap):
        """What the Pitch Pipe Gap shows."""
        return f"{pj.NONE} (plays at the very start)" if gap is None else f"{gap / 100:.2f} s before {self.first_heard()}"

    def no_end(self):
        """When the card the cursor is on goes away if its end isn't set."""
        return "the end of the song file" if self.rows[self.cur[0]][3]["kind"] == "outro" else "when the next thing starts"

    def panel_key(self, k, low):
        """A key while the settings of a card are open.
        Up and Down pick a setting, Left and Right change it, or , . < > if it is a time. Enter types it or picks from a list, p previews a graphic or plays the note, DELETE turns the Pitch Pipe off, or takes its gap or its own volume away. ESC or SPACE closes them."""
        s = self.rows[self.cur[0]][3]; f = self.panel; name = self.fields()[f]; piped = name == "Pitch Pipe"; gapped = name == "Pitch Pipe Gap"; volume = name == "Pitch Pipe Volume"
        self.message = ""; k = k.removeprefix("shift+")
        if k == "up": self.panel = max(0, f - 1)
        elif k == "down": self.panel = min(len(self.fields()) - 1, f + 1)
        elif k == "\x1a": self.step(True)
        elif k == "\x19": self.step(False)
        elif k in ("?", "/"): self.help = True
        elif k in ("\x1b", " "): self.panel = None
        elif low == "p" and f in (3, 4):
            if s["mp4" if f == 3 else "mp3g"] == "none": self.message = "Pick a graphic first."
            else: self.asked = "preview " + ("mp4" if f == 3 else "mp3g"); self.message = "Making the preview..."
        elif low == "p" and (piped or volume):
            if s["pitch"] is None: self.message = "Pick a note first."
            else: self.audio.hear(s["pitch"], self.loud())
        elif k == "del" and piped:
            if s["pitch"] is not None: self.set_pitch(None)
        elif k == "del" and gapped:
            if s["gap"] is not None: self.set_gap(None)
        elif k == "del" and volume:
            if s["volume"] is not None: self.set_volume(None)
        elif low == "t": self.panel = 1; self.message = TIMING
        elif k in STEPS:
            by, fine = STEPS[k]
            if f == 1 and by < 0 and self.early_card() and not self.rows[self.cur[0]][2]: self.message = STAYS
            elif f == 1: self.set("Moved.", time=self.rows[self.cur[0]][2] + by * (FINE if fine else NUDGE))
            # steps of half a second, or 0.05 s for fine; with no end set, from when the next thing starts; never less than 0.5 s after the card starts
            elif f == 2: self.set("Changed when it ends.", until=max(self.rows[self.cur[0]][2] + 50, (s["until"] or self.limits(self.cur)[1]) + by * (NUDGE if fine else 50)))
            # as for all times: , and < are earlier, so further from the first word or click. Without a gap, the first press gives it the usual one
            elif gapped: self.set_gap(PIPE_GAP if s["gap"] is None else s["gap"] - by * (FINE if fine else NUDGE))
            else: self.message = "Press t first, for when this card appears."
        elif k in ("left", "right"):
            by = 1 if k == "right" else -1
            if f in (1, 2) or gapped: self.message = TIMING
            elif volume: self.set_volume(ui.volume_step(self.loud(), k))
            elif f in (3, 4):
                kind = "mp4" if f == 3 else "mp3g"; self.set("Changed the graphic.", **{kind: cd.next_graphic(self.app, kind, s[kind], by)})
            elif piped and s["pitch"] is None: self.suggest_pitch()
            elif piped: self.set_pitch(max(lf.NOTE_RANGE[0], min(lf.NOTE_RANGE[-1], s["pitch"] + by)))
        elif k == "\r":
            if f == 0: self.ask("Type the text, on as many lines as you like. Empty: just the picture, or what's before it stays up.", self.rows[self.cur[0]][1],
                                 lambda t: self.set("Changed the text.", text=t), lines=True)
            elif f == 1: self.ask("Starts at (minutes:seconds)", self.clock(self.card_up(self.cur[0])), lambda t: self.typed_time(t, "time"))
            elif f == 2: self.ask(f"Ends at (minutes:seconds, empty = {self.no_end()})", self.clock(s["until"]) if s["until"] is not None else "", lambda t: self.typed_time(t, "until"))
            elif f in (3, 4): self.asked = "mp4" if f == 3 else "mp3g"
            elif piped: self.message = "Left and right change the note."
            elif volume: self.ask("How loud the pitch pipe is, 0 to 100", f"{self.loud():g}", self.typed_volume)
            elif gapped: self.ask(f"Seconds from the end of the note to {self.first_heard()} (empty = plays at the very start)", "" if s["gap"] is None else f"{s['gap'] / 100:.2f}", self.typed_gap)
            else: self.reset()
        else: self.message = "ESC closes the settings."
        if self.rows[self.cur[0]][0] != "interlude":    # undone away
            self.panel = None
        elif self.panel is not None: self.panel = self.fields().index("Pitch Pipe") if (gapped or volume) and name not in self.fields() else min(self.panel, len(self.fields()) - 1)      # the note was undone away, and its volume and gap with it

    def typed_time(self, text, which):
        """The start or end of a card, as it was typed: minutes:seconds in video time. which: 'time' for the start, 'until' for the end.
        An empty end means it stays until the next thing starts, or the song ends."""
        text = text.strip()
        if not text and which == "until":
            self.set(f"It ends {'at ' * (self.rows[self.cur[0]][3]['kind'] == 'outro')}{self.no_end()}.", until=None); return
        m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text)
        if not m: self.message = "Type a time like 1:23.5"; return
        t = max(0, self.typed(m[1], m[2]))
        if which == "time" and not t and self.early_card() and not self.rows[self.cur[0]][2]: self.message = STAYS; return
        if which == "until" and t <= self.rows[self.cur[0]][2]: self.message = "That's before it starts."; return
        self.set("Changed the time.", **{which: t})

    # ------------------------------------------------------------------- keys

    def in_intro(self):
        """Paused before the first word, and still there?"""
        first = next(i for i, r in enumerate(self.rows) if r[0] == "line")
        return not self.moved and self.at < self.when([first, 0])

    def intro_row(self):
        """Where something at the paused moment belongs, among the cards before the first line."""
        first = next(i for i, r in enumerate(self.rows) if r[0] == "line")
        while first and self.rows[first - 1][0] == "screen": first -= 1
        return next((i for i in range(first) if self.rows[i][0] == "interlude" and self.rows[i][2] > max(self.start, self.at)), first)

    def play(self):
        """Carry on, or once something else is highlighted, play from just before that."""
        if self.moved: self.seek(max(self.top(), (self.card_up(self.cur[0]) if self.rows[self.cur[0]][0] == "interlude" else self.when(self.cur)) - RUN_UP))
        else: self.seek(self.at, self.earlier)
        self.audio.play()
        self.message = ""

    def pause(self):
        """Stop playing, and put the cursor on the line, card or screen that is up at that moment. Saves, so the place is remembered."""
        self.at = self.now()
        self.audio.pause()
        self.cur = self.row_at(self.at)
        self.message, self.moved = "", False
        self.save()

    def ended(self):
        """The song has played to its end. The cursor only goes where it can be in the view that is open."""
        if self.seq is not None or self.shifting: self.at = self.now(); self.audio.pause()
        elif self.view == "one": self.at = self.now(); self.audio.pause(); self.cur = self.sung_at(self.at)     # only a word can be the downbeat
        else: self.pause()
        self.message = "That's the end of the song."

    def now(self):
        """Where the sound is, in hundredths in the song. Never before the start of the added silence, unless it plays what is left out."""
        return max(0 if self.earlier else self.top(), self.audio.position())

    def key(self, k):
        """One key press, passed on to whatever is open:
        a prompt, the help, a question, the insert menu, a settings panel, Shift Everything, or else the view. CTRL+C counts as ESC.
        + and - change the speed nearly everywhere."""
        if self.prompt:
            return self.type(k)
        if self.help:                                   # "?" goes on to the main help, and Enter or ESC back one page
            a, most = self.reading["a"], self.reading.get("most", 0)
            if k in ("up", "down", "home", "end"): self.reading["a"] = {"up": max(0, a - 1), "down": min(most, a + 1), "home": 0, "end": most}[k]
            elif k in ("?", "/"): self.help, self.reading = "main", {"a": 0}
            elif k in ("\r", "\x1b", "\x03"): self.help, self.reading = self.help == "main", {"a": 0}
            return
        k = {"\x03": "\x1b"}.get(k, k)                  # CTRL+C
        low = k.lower() if len(k) == 1 else k
        if self.taken: return self.take_name(low)
        if self.leaving: return self.leave_pin(low)
        if self.menu:
            return self.insert_key(low)
        if k in ("+", "=", "-"):                        # = is + without SHIFT
            i = SPEEDS.index(self.audio.speed) + (-1 if k == "-" else 1)
            if 0 <= i < len(SPEEDS): self.audio.set_speed(SPEEDS[i])
            self.message = f"Playing at {self.audio.speed}% speed." + (" Only here, not in the finished files." if self.audio.speed < 100 else "")
            self.sync(); return
        if self.seq is not None: return self.seq_key(k, low)
        if k == "\t": self.next_track(); return
        if self.panel is not None:
            return self.screen_key(k, low) if self.cur[1] == -1 else self.panel_key(k, low)
        if self.shifting: return self.shift_key(k, low)
        self.message = ""
        if k in ("?", "/"): self.help = True
        elif k in ("\x1a", "\x19") and self.view != "one": self.undo_key(k == "\x1a")
        elif self.view == "screen": self.line_key(k, low); self.sync()
        elif self.view == "one": self.one_key(k)
        else: self.main_key(k, low)

    # -------------------------------------------------------- the Audio Sequences

    def next_track(self):
        """TAB: from the original song to the Audio Sequences, or back. Only for listening: nothing else changes by it."""
        if not self.kept: self.message = "There are no Audio Sequences yet, so there is only the original song."
        else: self.message = ""; self.listen(not self.sequenced)

    def listen(self, sequenced):
        """Have the player use the Audio Sequences as they are saved, or the original song. A track that is gone plays as the original."""
        p = self.project; marks = [(c, None if name == pj.ORIGINAL else p.track_file(name)) for c, name, *_ in self.kept] or [(0, None)]; self.faded = self.fades()
        try: self.audio.use(marks if sequenced else None, self.faded if sequenced else None)
        except OSError: self.message = "One of the audio tracks cannot be played."; return
        self.sequenced = sequenced; gone = p.lost_tracks()
        if sequenced and gone: self.message = f"{p.stem_name(gone[0])} is gone. You hear the original song there."

    def fades(self):
        """The fades for the sound player: ([(Fade-in, Fade-out) of each sequence], where the finished song starts, where it ends), in hundredths. None: there are none."""
        self.timing()
        return ([tuple(s[2:]) for s in pj.fitted(self.kept, self.start, self.finish)], self.start, self.finish) if any(any(s[2:]) for s in self.kept) else None

    def track_names(self):
        """What can be picked: every split, the music before the vocals, and the original song."""
        return [*sorted(self.project.stems(), key=lambda n: "(vocals)" in n.lower()), pj.ORIGINAL]

    def begun_at(self):
        """When each card, screen and line starts, in the order they are in: [(its place, the time)]. See places()."""
        up = {s[0]: t for s, t in zip(lf.screens(self.rows)[0], self.timing()[1])}
        return [(p, up[p[0]] if p[1] == -1 else self.when(p)) for p in self.places()]

    def points_at(self, c, begun=None):
        """The place that a sequence is shown at: the last card, screen or line that starts at or before it. begun: begun_at(), to work that out only once."""
        begun = begun or self.begun_at()
        return list(next((p for p, t in reversed(begun) if t <= c), begun[0][0]))

    def markers(self):
        """What is in the left margin: {(row, piece): "S2►", or "S3-5►" for several}. The places are as in places()."""
        there = {}; begun = self.begun_at() if self.seqs else None
        for i, (c, *_) in enumerate(self.seqs): there.setdefault(tuple(self.points_at(c, begun)), []).append(i + 1)
        return {p: f"S{n[0]}{f'-{n[-1]}' if len(n) > 1 else ''}►" for p, n in there.items()}

    def seq_clock(self, i):
        """When sequence i begins, as it is shown. The first is always at the very start."""
        c = self.seqs[i][0]; return lf.clock(c) if not i or c < self.start else self.clock(c)

    def seq_values(self):
        """What the open sequence shows: (its name, its value, its number if it can be selected). A fade is shown as long as it can be, see pj.fitted()."""
        self.timing(); i = self.seq; name = self.seqs[i][1]; fades = [f"{f / 100:.2f} s" if f else pj.NONE for f in pj.fitted(self.seqs, self.start, self.finish)[i][2:]]; track = self.project.stem_name(name) if name else pj.NONE
        return [("Sequence", f"S{i + 1}", None), ("Audio Track", track if not name or self.project.track_file(name) else f"{RED}{track} is gone", 0), ("Begins", self.seq_clock(i), 1), ("Fade-in", fades[0], 2),
                ("Fade-out", fades[1], 3), ("Ends", self.seq_clock(i + 1) if i + 1 < len(self.seqs) else "end of song", None)]

    def open_audio(self):
        """The key u: open the first sequence at the highlighted card, screen or line, or else make a new one there.
        It begins when that place does, or exactly where the music is if the cursor hasn't been moved since the song was paused. The very first one is at 0."""
        if self.audio.playing: self.pause()
        self.fix_cursor(); begun = self.begun_at(); mine = [i for i, (c, *_) in enumerate(self.seqs) if self.points_at(c, begun) == self.cur]
        at = max(0, next(t for p, t in begun if p == self.cur) if self.moved else self.at) if self.seqs else 0; self.exact = None if self.moved else self.at
        if not mine:
            near = next((i for i, (c, *_) in enumerate(self.seqs) if abs(c - at) < GAP), None)
            if near is not None: self.message = f"S{near + 1} already begins at {self.seq_clock(near)}. Play the song to where the new one should begin."; return
            if len(self.seqs) == MOST: self.message = f"There can be no more than {MOST} Audio Sequences."; return
            if at > self.audio.length - GAP: self.message = "That's the end of the song."; return
            self.seqs = sorted([*self.seqs, [at, "", 0, 0]]); mine = [self.seqs.index([at, "", 0, 0])]
        self.seq, self.part, self.removing, self.message, self.before_seq = mine[0], 0, False, "", self.sequenced
        self.listen(True); self.cur = self.points_at(self.seqs[self.seq][0])

    def close_seq(self):
        """Back to the whole song. One that never got a track is gone again."""
        if self.audio.playing: self.at = self.now(); self.audio.pause()
        dropped = len(self.seqs) > len(self.kept); self.seqs = [list(s) for s in self.kept]; self.seq, self.removing, self.moved = None, False, True
        if dropped and self.exact == self.at: self.cur, self.moved = self.row_at(self.at), False       # nothing happened: another u begins at the same spot
        self.fix_cursor(); self.listen(self.before_seq and bool(self.kept)); self.seek(max(self.top(), self.at), self.earlier)

    def put_seqs(self, seqs, mine=None):
        """These are the sequences now, in any order. mine: the one that is open. It is one undoable step, and saved, as soon as all have a track."""
        seqs.sort(key=lambda s: s[0])
        if seqs: seqs[0][0] = 0                         # when the first is removed, the next takes its place
        if mine: self.seq = next(i for i, s in enumerate(seqs) if s is mine)
        self.seqs = seqs
        if all(s[1] for s in seqs) and seqs != self.kept:
            self.undo = [*self.undo, self.state()][-HISTORY:]; self.redo = []; self.kept = [list(s) for s in seqs]; self.save()
        if mine: self.cur = self.points_at(mine[0])

    def picked_track(self, name):
        """A track for the open sequence. "": none."""
        seqs = [list(s) for s in self.seqs]; seqs[self.seq][1] = name; self.put_seqs(seqs, seqs[self.seq])

    def begin(self, c, way=0):
        """The open sequence begins here now. It can go past others, and is numbered again. way: -1 or 1 when it is moved step by step, and jumps over one that is in the way."""
        if not self.seq: self.message = "S1 always begins at 0:00.00."; return
        seqs = [list(s) for s in self.seqs]; mine = seqs[self.seq]
        while (near := next((i for i, s in enumerate(seqs) if s is not mine and abs(s[0] - c) < GAP), None)) is not None and seqs[near][0]:
            if not way: self.message = f"S{near + 1} already begins there."; return
            c = seqs[near][0] + way * GAP
        if not GAP <= c <= self.audio.length - GAP: self.message = "That's as far as it can go."; return
        last = seqs[-1]; mine[0] = c; self.new_ends(seqs, last=last); self.put_seqs(seqs, mine)

    def new_ends(self, seqs, first=None, last=None):
        """Put them in order. One that is now the last, but wasn't, has no Fade-out any more: that went to the next one, and would now go to silence. The same for the first and its Fade-in."""
        seqs.sort(key=lambda s: s[0])
        if first and seqs and seqs[0] is not first: seqs[0][2] = 0
        if last and seqs and seqs[-1] is not last: seqs[-1][3] = 0

    def fade(self, length):
        """The selected fade of the open sequence is this long now, in hundredths, or as long as it can be."""
        self.timing(); seqs = [list(s) for s in self.seqs]; mine = seqs[self.seq]; mine[2:] = pj.fitted(seqs, self.start, self.finish)[self.seq][2:]      # what is shown is what changes
        begins = mine[0] if self.seq else self.start; ends = seqs[self.seq + 1][0] if self.seq + 1 < len(seqs) else self.finish
        most = max(0, ends - begins - mine[5 - self.part])        # the other fade needs its part
        if length > most: self.message = "That's as long as it can be."
        mine[self.part] = max(0, min(most, length)); self.put_seqs(seqs, mine)

    def seq_from(self):
        """What SPACE plays from just before: where the open sequence begins, or with its Fade-out selected, where that begins. Without one, that is where the sequence ends."""
        if self.part != 3: return self.seqs[self.seq][0]
        return (self.seqs[self.seq + 1][0] if self.seq + 1 < len(self.seqs) else self.finish) - self.fade_now()

    def typed_fade(self, text):
        """The length of the selected fade, as it was typed, in seconds. Nothing at all is no fade."""
        text = text.strip()
        if not re.fullmatch(r"(\d+\.?\d*|\.\d+)?", text): self.message = "Type a number of seconds like 0.5"
        elif round(float(text or 0) * 100) != self.fade_now(): self.fade(round(float(text or 0) * 100))

    def fade_now(self):
        """How long the selected fade is, as it is shown, in hundredths."""
        self.timing(); return pj.fitted(self.seqs, self.start, self.finish)[self.seq][self.part]

    def typed_begin(self, text):
        """When the open sequence begins, as it was typed: minutes:seconds in video time."""
        m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text.strip())
        if not m: self.message = "Type a time like 1:23.5"
        elif text.strip() != self.seq_clock(self.seq): self.begin(self.typed(m[1], m[2]))

    def seq_key(self, k, low):
        """A key while an Audio Sequence is open. Up and Down pick a setting, Left and Right go to the sequence before or after this one, , . < > change the time or a fade. Enter picks or types it.
        SPACE plays from just before it, or before its Fade-out if that is selected. DELETE removes it, after asking. ESC closes it: without a track, a new one is dropped, and one that was there is removed after asking. So do Left and Right."""
        k = k.removeprefix("shift+"); new = len(self.seqs) > len(self.kept); empty = not self.seqs[self.seq][1]
        if self.removing:
            if low == "y": seqs = [list(s) for s in self.seqs]; ends = seqs[0], seqs[-1]; del seqs[self.seq]; self.new_ends(seqs, *ends); self.put_seqs(seqs); self.close_seq()
            elif low in ("n", "\x1b"): self.removing = False
            return
        self.message = ""
        if k in ("\x1b", "del"):
            if empty and new: self.close_seq()
            elif empty or k == "del": self.removing = True
            else: self.close_seq()
        elif k in ("\x1a", "\x19"):
            many = len(self.seqs); self.step(k == "\x1a"); said = self.message
            if len(self.seqs) != many: self.close_seq()
            else: self.cur = self.points_at(self.seqs[self.seq][0])
            self.message = said
        elif k in (" ", "media play"):
            if self.audio.playing: self.at = self.now(); self.audio.pause()
            else: self.seek(max(self.top(), self.seq_from() - 200)); self.audio.play()
        elif k in ("up", "down"): self.part = max(0, min(3, self.part + (1 if k == "down" else -1)))
        elif low == "t": self.part = 1; self.message = TIMING if self.seq else "S1 always begins at 0:00.00."
        elif k in STEPS:
            way, fine = STEPS[k]
            if self.part > 1: self.fade(self.fade_now() + way * (FINE if fine else NUDGE))
            elif self.part: self.begin(self.seqs[self.seq][0] + way * (FINE if fine else NUDGE), way)
            else: self.message = "Press t first, for when this sequence begins."
        elif k in ("left", "right"):
            to = self.seq + (1 if k == "right" else -1)
            if not 0 <= to < len(self.seqs): self.message = f"This is the {'last' if k == 'right' else 'first'} one."
            elif empty and not new: self.removing = True
            else:
                if self.audio.playing: self.at = self.now(); self.audio.pause()
                if empty: self.seqs = [list(s) for s in self.kept]; to -= k == "right"      # a new one without a track is dropped, and those after it move up
                self.seq = to; self.cur = self.points_at(self.seqs[to][0])
        elif k in ("?", "/"): self.help = True
        elif k == "\r":
            if not self.part: self.asked = "audio"
            elif self.part > 1: self.ask(f"{('Fade-in', 'Fade-out')[self.part - 2]} (seconds)", f"{self.fade_now() / 100:.2f}" if self.fade_now() else "", self.typed_fade)
            elif self.seq: self.ask("Begins at (minutes:seconds)", self.seq_clock(self.seq), self.typed_begin)
            else: self.message = "S1 always begins at 0:00.00."

    def undo_key(self, back):
        """CTRL+Z or CTRL+Y outside the settings. back: undo, otherwise redo. In the whole song it pauses first, so that what changed can be seen."""
        if self.audio.playing and self.view is None: self.pause()
        self.step(back)
        if self.view == "screen":
            self.sync()
        self.fix_cursor(); self.moved = True

    def main_key(self, k, low):
        """A key in the whole song, with nothing open. ESC saves and leaves. The media keys work as SPACE, 0, Left and Right."""
        playing = self.audio.playing
        k = {"media play": " ", "media stop": "0", "media previous": "left", "media next": "right"}.get(k, k)
        if k == "\x1b":
            if playing: self.pause()
            self.save()
            self.done = 0
        elif k == " ": self.pause() if playing else self.play()
        elif k == "0":
            self.seek(self.top())
            if not playing: self.at, self.cur, self.moved = self.top(), self.row_at(self.top()), False; self.message = "Back at the top of the song."
        elif k in ("left", "right"):
            t = self.now() if playing else self.at; back = k == "left"; early = back or self.before(t)
            if back and self.start and not self.before(t): t = max(t, self.start)       # from the added silence, back into the song itself
            t = max(0 if self.start and early else self.top(), min(self.finish + self.tail - 1, t + (-JUMP if back else JUMP)))
            self.seek(t, early)
            if not playing: self.at, self.cur, self.moved = t, self.row_at(t), False
        elif k in ("up", "down"):
            if playing: self.jump(k); return
            self.fix_cursor(); places = self.places(); i = places.index(self.cur) + (1 if k == "down" else -1)
            self.cur, self.moved = places[max(0, min(len(places) - 1, i))], True
        elif k == "del" and playing: self.message = "SPACE to pause first, so you can see what you're deleting."
        elif k in ("\r", "del") or low == "i":
            if playing: self.pause()
            self.fix_cursor()
            if k == "del": self.delete()
            elif low == "i": self.menu = True
            elif self.rows[self.cur[0]][0] == "interlude": self.panel = 0
            else: self.open_screen()
        elif low == "u": self.open_audio()
        elif low == "t": self.message = "Enter opens it first. Then t changes its time."
        elif low == "s":
            if playing: self.pause()
            self.fix_cursor(); self.shift_start()

    def jump(self, k):
        """Up and Down while it plays: from line or card to the next."""
        go = [i for i, r in enumerate(self.rows) if r[0] == "line" or r[0] == "interlude" and not self.nothing(r)]
        def start(i):                                   # a little early between lines, but never back inside a card
            before = go[go.index(i) - 1] if i != go[0] else i
            if self.rows[i][0] == self.rows[before][0] == "line": return max(self.top(), self.when([i, 0]) - 50)
            return self.card_up(i) if self.rows[i][0] == "interlude" else max(self.when([i, 0]), self.lights([i, 0]))
        if k == "down":
            to = next((start(i) for i in go if start(i) > self.audio.position()), None)
            if to is not None: self.seek(self.top() if self.before(self.audio.position()) else to)
            return
        t = self.now()
        if self.before(t): self.seek(0, True); return
        here = self.showing(t)[0]       # like a music player: back to the start of this one, then the one before
        past = [i for i in go if i <= here]
        # less than two seconds into it: go back to the one before instead
        if past and t - (self.card_up(past[-1]) if self.rows[past[-1]][0] == "interlude" else self.lights([past[-1], 0])) < 200: past.pop()
        self.seek(start(past[-1]) if past else self.top())

    # -------------------------------------------- one screen: its settings and its lines

    def open_screen(self):
        """On a line, it starts playing. On the screen itself, its settings are first."""
        # 4 is the count a count-in starts with when it is turned on for a screen that had none
        self.view, self.nudging, self.count = "screen", False, 4
        self.go_to(self.cur)
        if self.cur[1] != -1: self.audio.play()

    def go_to(self, place):
        """Within the screen being edited: a line, or its settings ([first row, -1], from the bottom unless just opened)."""
        opened = self.audio.region is None
        self.cur, self.nudging, self.panel = list(place), False, None if place[1] != -1 else 0 if opened else len(SCREEN_FIELDS) - 1
        self.set_loop(); self.seek(self.audio.region[0])

    def sync(self):
        """After any change: keep the settings, the cursor and what plays together."""
        if self.view != "screen": return
        if self.rows[self.cur[0]][0] != "line": self.close_screen(); return
        self.panel = None if self.cur[1] != -1 else self.panel or 0
        self.set_loop()

    def line_end(self, r):
        """When the last word of a line stops, as far as known."""
        word = self.rows[r][1][-1]; text = lf.whole(word); start = word[0][1]
        # the speech model's timings of this same word within a second of where it is now: (how far off, how long the word lasted)
        known = [(abs(at - start), end - at) for (t, at), end in self.ends.items() if t == text and abs(at - start) <= 100]
        # the nearest of them gives the length; at the least the line ends half a second after its last syllable starts
        return max(word[-1][1] + 50, start + min(known)[1] if known else 0)

    def set_loop(self):
        """Repeat the line, or on the settings the whole screen, with a little music around it."""
        r, k = self.cur
        if k == -1:
            n = self.screen_of(r); a, b = self.appears(n), self.line_end(lf.screens(self.rows)[0][n][-1])
        else: a, b = self.when([r, 0]), self.line_end(r)
        around = round(AROUND * (self.audio.speed / 100) ** 2)      # half as long at half speed is a quarter of the song
        self.audio.loop(max(self.top(), a - around), min(self.finish + self.tail, b + around))

    def close_screen(self):
        """Back from one screen to the whole song: paused at the line or screen the cursor was on, nothing on repeat any more, and saved."""
        self.audio.pause(); self.audio.loop(None)
        self.view, self.panel, self.nudging, self.cur, self.moved = None, None, False, [self.cur[0], min(self.cur[1], 0)], True
        self.at = self.when(self.cur); self.seek(self.at)
        self.save()

    def line_key(self, k, low):
        """A key on a line of the screen being edited: pick, move, retype, add or delete a word, split the line, or go to another line.
        Up from the first line goes to the settings. ESC ends the line timing first, then closes the screen."""
        r, p = self.cur; plain = k.removeprefix("shift+")
        if k == "\x1b":
            if self.nudging: self.nudging = False
            else: self.close_screen()
            return
        if k in (" ", "media play"): self.audio.pause() if self.audio.playing else self.audio.play()
        elif k in ("0", "media stop"): self.seek(self.audio.region[0])
        elif k in ("up", "down"):
            rows = next(s for s in lf.screens(self.rows)[0] if r in s); i = rows.index(r) + (1 if k == "down" else -1)
            if i < len(rows): self.go_to([rows[i], 0] if i >= 0 else [r, -1])
        elif self.nudging and k in STEPS: self.move_line(STEPS[k][0] * (FINE if STEPS[k][1] else NUDGE))
        elif self.nudging and plain in ("left", "right"): self.message = TIMING
        elif low == "t" or self.nudging and k == "\r": self.nudging = not self.nudging
        elif plain in ("left", "right"): self.cur[1] = max(0, min(len(self.pieces(r)) - 1 + self.breaks(r), p + (1 if plain == "right" else -1)))
        elif k in STEPS: self.move_piece(STEPS[k][0] * (FINE if STEPS[k][1] else NUDGE))
        elif k == "\r":
            if self.on_break(): self.message = "That's the end of the line. Pick a word first."
            else: self.ask("Word (a space makes two words, | splits it into syllables)", self.whole_word(), self.retype_word)
        elif low == "a": self.ask("Add after this word", "", self.add_words)
        elif k == "del": self.delete_piece()
        elif k == BREAK: self.break_line()
        elif low == "i": self.menu = True

    # ------------------------------------------------------------ the downbeat, for Select Downbeat

    def mark_downbeat(self):
        """Start on the word that is marked, or the first one."""
        sung = [s for s in self.stops() if self.rows[s[0]][0] == "line"]; self.view = "one"
        self.cur = min(sung, key=lambda s: abs(self.when(s) - self.one["time"] * 100)) if self.one else sung[0]

    def one_key(self, k):
        """Pick the word that lands on the downbeat."""
        if k in (" ", "media play") and not self.audio.playing: self.seek(max(self.top(), self.lights(self.cur) - RUN_UP)); self.audio.play(); return
        if self.audio.playing:                          # any key stops it, on the word that was being sung
            t = self.now(); self.audio.pause(); self.at, self.cur = t, self.sung_at(t)
            if k != "\x1b": return
        sung = [s for s in self.stops() if self.rows[s[0]][0] == "line"]; i = sung.index(self.cur)
        if k == "left": self.cur = sung[max(0, i - 1)]
        elif k == "right": self.cur = sung[min(len(sung) - 1, i + 1)]
        elif k in ("up", "down"):
            rows = sorted({s[0] for s in sung}); j = rows.index(self.cur[0]) + (1 if k == "down" else -1)
            if 0 <= j < len(rows): self.cur = [rows[j], min(self.cur[1], len(self.pieces(rows[j])) - 1)]
        elif k == "\r":
            self.one = {"word": lf.whole(self.rows[self.cur[0]][1][self.word_of(*self.cur)[0]]), "time": self.when(self.cur) / 100}
            self.project.set(downbeat=self.one); self.done = 0
        elif k == "\x1b": self.done = 0

    def type(self, k):
        """A key while something is being typed. Enter and ESC both finish and keep what was typed.
        In a text of several lines Enter starts a new line, so only ESC finishes."""
        p = self.prompt
        if p[4] and k not in ("\x1b", "\x03"):          # several lines: Enter starts one, so ESC finishes, and keeps what was typed
            p[1], p[2] = ui.type_key(p[1], p[2], k); return
        if k in ("\r", "\x1b", "\x03"):                 # ESC keeps what was typed, too
            self.prompt = None; row = self.cur[0]; p[3](p[1])
            if self.view == "screen":
                self.sync()
                if self.cur[0] != row: self.seek(self.audio.region[0])
        elif k == "\b":
            if p[2]: p[1] = p[1][:p[2] - 1] + p[1][p[2]:]; p[2] -= 1
        elif k == "del": p[1] = p[1][:p[2]] + p[1][p[2] + 1:]
        elif k == "left": p[2] = max(0, p[2] - 1)
        elif k == "right": p[2] = min(len(p[1]), p[2] + 1)
        elif k == "home": p[2] = 0
        elif k == "end": p[2] = len(p[1])
        elif len(k) == 1 and k.isprintable(): p[1] = p[1][:p[2]] + k + p[1][p[2]:]; p[2] += 1

    # ---------------------------------------------------------------- picture

    def draw(self, width, height):
        """The whole window as lines of text:
        the title and the time at the top, the screens and cards from the one that is up, and the message and keys at the bottom.
        In a small window the part around the cursor is kept."""
        t = self.now() if self.audio.playing else self.at
        if self.view == "screen": t = self.now()
        cur = self.showing(t) if self.audio.playing and self.view != "screen" and self.seq is None else self.cur
        orig, seq = (YELLOW * on for on in (not self.sequenced, self.sequenced))
        version = " and ".join(sizes.NAMES[k] for k in self.kinds)
        out = [""]                                      # the title and the time, on as many rows as they need
        for part in (f"{BOLD}{self.project['title']}{OFF}", version, f"{lf.clock(t) if self.before(t) else self.clock(t)} / {self.clock(self.finish + self.tail)}", f"{orig}Orig{OFF}/{seq}Seq{OFF}", f"{GREEN}PLAYING{OFF}" if self.audio.playing else f"{YELLOW}PAUSED{OFF}",
                     f"{YELLOW}{BOLD}{self.audio.speed}% SPEED{OFF}" if self.audio.speed < 100 else "", f"{DIM}{'this screen' if self.cur[1] == -1 else 'this line'}, on repeat{OFF}" if self.view == "screen" else ""):
            if part and out[-1] and ui.seen(out[-1] + part) + 3 < width: out[-1] += "   " + part
            elif part: out[-1:] = [*filter(None, out[-1:]), *ui.fold(part, width)]
        top = len(out); out.append("")
        if not self.one and self.counts_beats(): out.insert(top, f"{YELLOW}Downbeat not set{OFF}")
        if not self.kept and self.view != "one": out.insert(top, f"{RED}Audio not set - press 'u'{OFF}")
        if self.shifting: out.insert(top, self.alarm(width))
        if self.help == "main":
            text = [l.rstrip() for l in ui.wrapped(ui.HELP["Main"], min(width, ui.TEXT_WIDTH))]
            return fit(ui.page(width, height, "Help: Main", ui.centered([f"{INVERT} OK {OFF}"], width), [], ui.centered(text, width), view=self.reading), width, height)
        if self.help:
            rows = SHIFT_HELP if self.shifting else SEQUENCE_HELP if self.seq is not None else SCREEN_HELP if self.view == "screen" else DOWNBEAT_HELP if self.view == "one" else CARD_HELP if self.panel is not None else HELP
            wide = min(width, ui.TEXT_WIDTH); lines = [l for k, v in rows for l in (ui.fold(f"  {YELLOW}{k:14}{OFF} {v}", wide, 17) if k else ui.fold(f" {BOLD}{v}{OFF}", wide, 1))] + ["", f"  {INVERT} OK {OFF}"]
            room = max(1, height - len(out) - 1); shown, a = ui.cut(lines, room, self.reading["a"]); self.reading = {"a": a, "most": max(0, len(lines) - room)}
            if a: out[-1] = ui.more(width, True)
            return fit([*out, *shown, *[ui.more(width, False)] * (a + room < len(lines))], width, height)
        markers = self.markers(); full, margin = width, max(map(len, markers.values()), default=0); width -= margin       # everything below the title moves over for the markers
        tag = lambda r, k=0: f"\0{markers[r, k]}\0" if (r, k) in markers else ""        # goes in front of the place that a marker points at. k: -1 for a screen
        def sequence(r, k=0):
            """The settings of the Audio Sequence that is open, right above the card, screen or line that it points at."""
            if self.seq is None or [r, k] != self.cur: return
            if k == 0 or body and body[-1]: body.append("")
            for name, value, part in self.seq_values(): body.extend(ui.beside(f"      {BLUE}{INVERT if part == self.part else ''} {name:18}{OFF}  ", f"{BLUE}{value}{OFF}", 27, width))
            body.append("")
        point = self.shift_row() if self.shifting else None
        red_line = lambda r: [f"  {RED}{BOLD}{SHIFT_LINE}{OFF}"] * (r == point)       # Shift Everything: above the first thing that moves
        editing = self.view == "screen"
        shown, cards = lf.screens(self.rows)
        on = next((n for n, s in enumerate(shown) if cur[0] in s), None)
        if on is None:                                  # the cursor is on an interlude
            on = max((n for n, s in enumerate(shown) if s[0] < cur[0]), default=0)
        ahead = on if self.seq is not None and on and cur[1] == -1 else None        # an open sequence points at this screen: the one before it is shown, too
        if ahead: on -= 1
        while self.audio.playing and not editing and self.seq is None and on + 1 < len(shown) and t > self.appears(on + 1):
            on += 1                                     # the next screen appears early, as in the video
        if self.seq is not None: lit = None
        elif editing: lit = [cur[0], None] if self.nudging else cur
        elif self.audio.playing: lit = cur if self.lights(cur) <= t else None       # never a word that is still to come
        else: lit = cur if self.view == "one" or cur[1] == -1 else [cur[0], None]   # paused: the whole line
        counts = self.count_ins()
        gone = any(self.card_up(i) <= t and not self.nothing(self.rows[i]) for i in cards.get(on, []))       # a card took its place
        gray = not editing and (t < self.appears(on) or gone) and (self.audio.playing or cur[0] not in shown[on])         # not on screen, nor being edited
        def diamonds(ticks, unit, lost):
            """The marks of a count-in: a diamond for each beat, or the seconds counting down to 1.
            Those that have passed are in the color of sung words. ticks: when each one falls. lost: the same, for the ones before
            them that are cut off. The finished files don't have those; here they are red."""
            ticks = lost + ticks
            names = ["♦"] * len(ticks) if unit == "beats" else [str(len(ticks) - j) for j in range(len(ticks))]
            return " ".join((RED if j < len(lost) else DIM if gray else self.sung if x <= t else self.unsung) + n + OFF for j, (n, x) in enumerate(zip(names, ticks)))
        body, quiet, drawn = [], self.silences(), self.drawn()
        def drawing(what):                              # one more line under the settings
            many = [f"       {RED}{l}{OFF}" for m in [self.crowded(what), isinstance(what, tuple) and self.cut_off(what[0])] if m for l in ui.wrapped(m, width - 8)]
            if what not in drawn: return many
            needs, wrong = drawn[what]; said = wrong or ("..." if needs is None else f"{needs:.1f} s")
            return [*many, f"       {'MP3+G Drawing Time':18}   {RED * bool(wrong)}{said}{OFF}"]
        def silence(where, dim, after="", inside=False):
            """Add the line about a long silence after this place, if there is one.
            While the song is in it, it stands out and says how many seconds are left. inside: within a screen, so further in."""
            if where in quiet:
                a, b = quiet[where]
                now = a <= t < b and not dim
                # rounded up to whole seconds, so it counts down to 1 and never says 0 to go
                left = f", {(b - t + 99) // 100} to go" if now and t > a else ""
                body.extend(["", f"  {'  ' * inside}{WHITE + BOLD if now else DIM}~ {round((b - a) / 100)} s of silence{after}{left} ~{OFF}"])
        def screen(n, dim):
            """Add screen n: its count-in, its lines with any silences in them, then the cards that come after it. dim:
            it is one of the screens still to come."""
            if n in counts and (counts[n][0] or self.lost[n]) and not dim:
                body.append("    " + diamonds(*counts[n], self.lost[n]))
            for r in shown[n]:
                if r != shown[n][0]: body.extend(red_line(r))
                sequence(r); first, *rest = self.line(r, t, lit, dim or gray and n == on, width - 6, marks=editing); body.extend([tag(r) + first, *rest])
                for k in range(len(self.pieces(r))):
                    inside = k < len(self.pieces(r)) - 1
                    silence((r, k), dim, f" after '{self.text_of([r, k])}'" if inside else "", inside or r != shown[n][-1])
                    if (r, k) in quiet and (inside or r != shown[n][-1]):
                        body.append("")
            between(range(shown[n][-1] + 1, shown[n + 1][0] if n + 1 < len(shown) else len(self.rows)), dim)
        def between(rows, dim):
            """Add the cards in these rows: one line each with its text and time, or all its settings when they are open.
            In red if it has too many lines or the MP3+G cannot draw it in time."""
            for r in rows:
                x = self.rows[r]
                if x[0] == "interlude":
                    here = cur[0] == r and self.seq is None
                    mark = INVERT if here else DIM if t < self.card_up(r) or dim else self.sung
                    st = x[3]; wrong = [w for w in (self.crowded(r), drawn.get(r, (0, ""))[1]) if w]
                    if wrong: mark = INVERT * here + RED
                    if self.panel is not None and here:
                        body.extend(["", f"{tag(r)}  {BOLD}{lf.KINDS[st['kind']]}{OFF}"])
                        typed = self.prompt[1:3] if self.prompt and self.prompt[4] else None        # typed right here
                        body.extend(" " * 6 + l for l in cd.lines(self.fields(), self.values(), self.panel, width - 6, typed))
                        body.extend(drawing(r))
                        silence((r, 0), dim)
                        continue
                    body.extend(["", *red_line(r)]); sequence(r)
                    body.extend([f"{tag(r)}  {mark}[ {self.text_of([r, 0])}  {self.clock(self.card_up(r))} ]{OFF}"] + [f"    {RED}{w}{OFF}" for w in wrong])
                    silence((r, 0), dim)
        if on == 0 and not editing:
            silence(None, False)
            between(range(shown[0][0]), False)
            body.append("")
        misfits = self.misfits()
        if on == len(shown) - 1 and t >= self.finish and self.tail: body.append(f"  {DIM}~ {self.tail / 100:.1f} s of silence, added so the Outro Card stays up long enough ~{OFF}")
        # these two are about the start of the song: only above its first screen, and not above another one that the cursor has moved to
        if self.before(t) and not on: body.insert(0, f"  {DIM}~ Not in the finished song, which starts at {self.clock(self.start)} with the Title Card ~{OFF}")
        elif t < self.start and self.lead and not on:
            # what it is made of, with a ~ on both sides of every line
            parts = counting.tenths(self.lead / 100, self.made_of(self.why[0])); names = max((len(what) for what, _ in parts), default=0)
            lines = [f"   {what.ljust(names)}  {s:>5} s " for what, s in parts]; wide = max([30, *map(len, lines)])
            body[:0] = [f"  {DIM}{l}{OFF}" for l in (f" {self.lead / 100:.1f} s of silence ".center(wide + 2, "~"), *(f"~{l.ljust(wide)}~" for l in lines))]
        def header(n):
            """Add the line that names screen n: its name, pin, when it appears and its count-in, and in red what is wrong with it.
            On the screen being edited, its settings follow."""
            here = lit == [shown[n][0], -1] and not editing; count = self.settings(n)
            count = f", counts {count['count']} {count['unit']}" if count["count"] else ""
            name, pin = self.settings(n)["name"], self.settings(n)["pin"]; number = f"{n + 1}" + f" of {len(shown)}" * (n == on)
            called = name or pin and f"{pin}*"          # a screen without a name of its own goes by the one it is pinned to, with a *
            rest = (f" ({number})" if called else f"screen {number}") + f", pinned to {pin}" * bool(name and pin) + f" [{self.clock(self.appears(n))}]{count} ---{self.biggest(n)}"
            gone = self.timing()[2].get(n, [])
            unfit = {misfits[r] for r in shown[n] if r in misfits}
            # each word once and in order, even when several of its syllables are cut off
            gone = " ".join(lf.whole(self.rows[r][1][k]) for r, k in dict.fromkeys((r, self.word_of(r, p)[0]) for r, p in gone))
            gone = gone if len(gone) < 50 else "..." + gone[-47:]
            # drawn() knows a screen as (its number,) and a card as its row; nothing known about it means nothing wrong
            wrong = [w for w in (self.crowded((n,)), self.cut_off(n), drawn.get((n,), (0, ""))[1]) if w]
            body.extend(red_line(shown[n][0])); sequence(shown[n][0], -1)
            # the name is yellow, except on a line that is all red or highlighted
            text = f"{INVERT * here + RED * bool(wrong)}--- {called}{rest}{OFF}" if wrong or here else f"{DIM}--- {OFF}{YELLOW}{called}{OFF}{DIM}{rest}{OFF}"
            body.append(f"{tag(shown[n][0], -1)}  {text}" + (f"  {RED}cuts off: {gone}{OFF}" if gone else "")
                        + (f"  {RED}too small to read{OFF}" if "small" in unfit else "") + (f"  {RED}too big to fit{OFF}" if "big" in unfit else ""))
            if editing and n == on:
                body.append("")
                body.extend(l for j, (name, value) in enumerate(zip(SCREEN_FIELDS, self.screen_values(n))) for l in ui.beside(f"      {INVERT if j == self.panel else ''} {name:18}{OFF}  ", value, 27, width))
                body.extend(drawing((n,)))
                body.append("")
            else: body.extend(f"    {RED}{l}{OFF}" for w in wrong for l in ui.wrapped(w, width - 5))
        header(on); screen(on, False); body.append("")
        foot = ["", *(l for row in self.foot(full) for l in ui.fold(row, full, 0))]
        room = height - len(out) - len(foot); last = on
        for n in range(on + 1, min(on + 2, len(shown)) if editing else len(shown)):       # as much of what comes next as fits; just one when editing
            if len(body) + len(shown[n]) + 1 > room and n != ahead: break
            header(n); screen(n, True); body.append(""); last = n
        while body and not body[-1]: body.pop()
        marks = [SHIFT_LINE] * bool(self.shifting and not self.audio.playing) + [INVERT]         # Shift Everything: the red line counts for more than the cursor
        mark = next((j for m in marks for j, l in enumerate(body) if m in l), 0)
        pointed = next((j for j, l in enumerate(body) if j > mark and l.startswith("\0")), mark) if self.seq is not None else mark       # what the open sequence points at, below its settings
        def margins(l):
            """One line as the rows it takes, with its marker in the margin."""
            marker, l = l[1:].split("\0", 1) if l.startswith("\0") else ("", l); first, *rest = ui.fold(l, width)
            return [f"{BLUE}{marker.rjust(margin)}{OFF}{first}" if marker else " " * margin * bool(first) + first, *(" " * margin + x for x in rest)]
        body = list(map(margins, body))
        # in a small window the cursor stays in view. An arrow says that there is more, also when that is another screen that the arrow keys go to
        mark, pointed = (sum(map(len, body[:j])) for j in (mark, pointed)); body = [l for rows in body for l in rows]; long = len(body)
        above = t < self.start and self.lead and not on and mark < room         # what the added silence is made of is above the first thing the cursor can go to: show it too
        body, a = ui.cut(body, max(1, room), 0 if above else max(mark - room // 2, min(mark - 1, pointed - room + 2)))       # + 2: an arrow may take the last row
        if a or on and not editing: out[-1] = ui.more(full, True)
        if a + len(body) < long or last < len(shown) - 1 and not editing: foot[0] = ui.more(full, False)
        return fit(out + body + [""] * (room - len(body)) + foot, full, height)

    def foot(self, width):
        """The message and the keys that work right now."""
        keys = lambda *pairs: key_list(width, *pairs)
        player = lambda *more: ("Player", ("SPACE", "play/pause"), ("+ -", "speed"), *more, ("TAB", "track")); about = ("?", "help"); restart = []
        if self.prompt and self.prompt[4]:
            return [self.prompt[0], *keys(("Enter", "new line"), ("arrows", "move around"), ("ESC", "done"))]
        if self.prompt:
            q, text, at, _, _ = self.prompt
            # a text too long for the window scrolls so that the cursor stays in view; the added space is what the cursor stands on at the end of the text
            room = max(10, width - 6); start = max(0, at - room + 1); text = (text + " ")[start:start + room]; at -= start
            return [f"{YELLOW}{q}{OFF}", f"  > {text[:at]}{INVERT}{text[at:at + 1]}{OFF}{text[at + 1:]}"]
        if self.taken:
            return [f"{YELLOW}Screen {self.taken[1] + 1} is already called {self.settings(self.taken[1])['name']}. Use that name here instead? Screen {self.taken[1] + 1} goes back to having none.{OFF}", *keys(("y", "yes"), ("n", "no"))]
        if self.leaving:
            s = self.settings(self.screen_of(self.cur[0])); name = s["pin"]
            return [f"{YELLOW}Removing {name} pin. Replace with:{OFF}", *keys(("k", f"a copy of {name}"), *[("r", "the pre-pin timing and words")] * bool(s["before"]), ("ESC", "cancel, stay pinned"))]
        if self.seq is not None:
            name = f"S{self.seq + 1}"; next_one = f" S{self.seq + 2} then begins at 0:00.00, and becomes S1." * (not self.seq and len(self.seqs) > 1)
            if self.removing: return [f"{YELLOW}Remove {name}?{next_one}{OFF}", *keys(("y", "yes"), ("n", "no"))]
            return [self.message, *key_groups(width, ("Player", ("SPACE", "play/pause"), ("+ -", "speed")),
                                              ("Sequence", *([("Enter", "pick track")] if not self.part else [("Enter", "type it"), (", .", "adjust timing"), ("< >", "fine adjust")] if self.seq or self.part > 1 else []),
                                               *[("t", "timing")] * bool(self.seq and self.part != 1), *[("left/right", "previous/next")] * (len(self.seqs) > 1), ("DELETE", "remove"), ("ESC", "done"), about))]
        if self.menu:
            return [f"{BOLD}Insert after this:{OFF}", *keys(("l", "line"), ("s", "screen"), ("c", "card (an Interlude)"), ("ESC", "nothing"))]
        if self.shifting:
            s = self.shifting; moved = s["total"]
            so_far = f"{abs(moved) / 100:.2f} s {'later' if moved > 0 else 'earlier'} than it was" if moved else "not moved yet"
            return [self.alarm(width), f"{BOLD}From {s['name']}{OFF}: {so_far}.", *(ui.wrapped(self.message, width) if self.message else [""]),
                    *key_groups(width, player(*restart), ("Shift", (", .", "adjust timing"), ("< >", "fine adjust"), ("CTRL+Z", "revert changes"), about))]
        if self.panel is not None and self.view == "screen":
            return [*ui.fold(self.message, width, 0), *key_groups(width, player(*restart), ("Screen", ("t", "screen appearance time"), about))]
        if self.panel is not None:
            return [*ui.wrapped(self.message, width), *keys(("t", "card appearance time"), *[("p", "preview")] * (self.panel in (3, 4)), *[("p", "play the note"), ("DELETE", "turn it off")] * (self.fields()[self.panel] == "Pitch Pipe" and lf.pitch(self.rows) is not None),
                                                      *[("left/right", "volume"), ("p", "play the note")] * (self.fields()[self.panel] == "Pitch Pipe Volume"), *[("DELETE", "use the default")] * (self.fields()[self.panel] == "Pitch Pipe Volume" and lf.volume(self.rows) is not None),
                                                      *[(", .", "adjust timing"), ("< >", "fine adjust")] * (self.fields()[self.panel] == "Pitch Pipe Gap"), *[("DELETE", "no gap")] * (self.fields()[self.panel] == "Pitch Pipe Gap" and lf.gap(self.rows) is not None), about)]
        if self.view == "one":
            off = counting.away(self.beats, self.when(self.cur) / 100) if self.beats and not self.audio.playing else None; note = []
            if off is not None and off >= 0.25:         # closer than that is how people sing
                far = "half a beat" if off > 0.42 else "a third of a beat" if off > 0.29 else "a quarter of a beat"
                note = ui.wrapped(f"'{lf.whole(self.rows[self.cur[0]][1][self.word_of(*self.cur)[0]])}' is about {far} away from the beats the app hears. That's fine if you count it that way.", width)
            return [*note, f"{BOLD}Which word lands on the downbeat?{OFF}   '{lf.whole(self.rows[self.cur[0]][1][self.word_of(*self.cur)[0]])}' at {self.clock(self.when(self.cur))}",
                    *(keys(("SPACE", "pause, on the word being sung"), ("TAB", "track"), about) if self.audio.playing else keys(("SPACE", "play from here"), ("+ -", "speed"), ("TAB", "track"), ("arrows", "pick a word"), ("Enter", "this one"), ("ESC", "cancel"), about))]
        if self.view == "screen":
            restart = [("0", "restart line")]
            if self.nudging:
                return [f"{BOLD}Timing: the whole {'screen' if self.settings(self.screen_of(self.cur[0]))['pin'] else 'line'}{OFF} starts at {self.clock(self.when([self.cur[0], 0]))}   {self.message}",
                        *key_groups(width, player(*restart), ("Line", (", .", "adjust timing"), ("< >", "fine adjust"), ("t or ESC", "done"), about))]
            r = self.cur[0]
            if self.on_break(): info = f"{BOLD}{BREAK}{OFF} the end of the line. DELETE joins the next line on."
            else:
                stops = self.stops(); i = stops.index(self.cur); gap = lambda a, b: f"{(self.when(b) - self.when(a)) / 100:.2f}"
                info = f"{BOLD}{self.text_of(self.cur)}{OFF} at {self.clock(self.when(self.cur))}" + (f"   {gap(stops[i - 1], stops[i])} s after the one before" if i else "")
                info += f", {gap(stops[i], stops[i + 1])} s before the next" if i + 1 < len(stops) else ""
            return [info, self.message,
                    *key_groups(width, player(*restart), ("Lyric", (", .", "adjust timing"), ("< >", "fine adjust"), ("Enter", "edit"), ("a", "add word"), ("DELETE", "delete word")),
                                ("Line", ("t", "line timing"), (BREAK, "split line"), ("i", "insert after"), about))]
        r, k = self.cur; info = ""
        if not self.audio.playing:
            info = f"{BOLD}{self.said(r) if self.rows[r][0] == 'line' and k != -1 else self.text_of(self.cur)}{OFF} at {self.clock(self.card_up(r) if self.rows[r][0] == 'interlude' else self.when(self.cur))}"
            if k == -1:
                n = self.screen_of(r)
                info = f"{BOLD}{lf.capital(self.screen_name(n))}{OFF} appears at {self.clock(self.appears(n))}, {(self.lights([r, 0]) - self.appears(n)) / 100:.2f} s before its first word"
        return [info, self.message,
                *key_groups(width, player(("left/right", "10 s"), ("0", "restart")), ("Lyrics", ("Enter", "edit"), ("i", "insert"), ("DELETE", "delete"), ("s", "shift everything"), ("u", "audio"), about))]

    def line(self, r, t, cur, dim, width, marks=False):
        """cur: [row, piece] to mark, or [row, None] for the whole line. marks: a picked word keeps the color of sung or not."""
        rows, now, used, p = [], "", 0, 0
        cut = {c for v in self.timing()[2].values() for c in v}
        whole = not dim and cur == [r, None]; unfit = r in self.misfits()
        for w in self.rows[r][1]:
            word = ""
            for j, (text, at) in enumerate(w):
                here = whole or not dim and cur == [r, p]; sung = at + self.lag <= t
                # red if cut off, on a line too small or too big, or on a screen with too many lines, else dim, else the sung or unsung color, inverted when picked or the whole line is marked
                n = 0 if dim or j or rows or used else cd.sizing(text)          # the size characters, on the first word only
                style = (INVERT * here + RED if (r, p) in cut or unfit and not dim else DIM if dim else INVERT + (self.unsung if marks and not sung else self.sung) if here and not (whole and not sung) else INVERT * whole + (self.sung if sung else self.unsung))
                word += (INVERT * here + YELLOW + text[:n] + OFF if n else "") + style + text[n:]
                word += ("" if j == len(w) - 1 else OFF + INVERT * whole + DIM + "|") + OFF
                p += 1
            size = sum(len(x) for x, _ in w) + len(w) - 1
            if used and used + size + 1 > width:
                rows.append("   " + now); now, used = "    ", 4
            # with the whole line marked, the space before each word is marked too, except at the very start of the line
            now += (INVERT * (whole and bool(used)) + " " + OFF * whole) + word; used += size + 1
        if self.breaks(r):                              # the end of the line, when there's another below it
            now += " " + (INVERT if not dim and cur == [r, p] else DIM) + BREAK + OFF
        return rows + ["   " + now]


# ----------------------------------------------------------------------- sound

def find_device(name):
    """The number of a sound device, or None for whatever the system uses. There is no falling back to another one."""
    import sounddevice as sd
    if not name: return None
    found = [i for i, d in enumerate(sd.query_devices()) if d["name"] == name and i in outputs()]
    if not found: raise Stopped(f"The audio device \"{name}\" isn't connected. Connect it, or pick another one in the App Settings.")
    return found[0]


def outputs():
    """The devices that can play, each once. Windows lists them once for every sound system it has; DirectSound's names are whole."""
    import sounddevice as sd
    apis = sd.query_hostapis(); api = next((a for a in apis if "DirectSound" in a["name"]), apis[sd.default.hostapi] if apis else None)
    return [i for i in api["devices"] if sd.query_devices(i)["max_output_channels"] > 1] if api else []


class Audio:
    """Plays the song. Times are hundredths of a second in the song itself; the silence added at the start lies before 0."""
    def __init__(self, path, device="", volume=100, others=()):
        """Reads the whole song into memory with ffmpeg, as stereo at RATE. Nothing plays yet. device:
        the name of a sound device, empty for the one the system uses. volume: percent.
        others: the files that use() may be asked for. If any of them, or the song, is louder than the speakers can take, all are turned
        down by the same amount, so that nothing is cut off and they can still be compared."""
        import numpy as np, sounddevice as sd
        self.np = np
        with ThreadPoolExecutor(4) as pool: peak = max(pool.map(self.loudest, [path, *others]))
        self.gain = 0.99 / peak if peak > 1 else 1      # a hair below the most there is
        self.song = self.data = self.read(path)
        self.tracks = {None: self.song}                 # every track that was played so far, see use(). None: the song itself
        self.length = len(self.data) * 100 // RATE
        self.lead, self.extra = 0, None                 # frames of silence before the song; what else was added
        self.swap, self.earlier = None, False           # see extras() and seek()
        self.frame, self.playing, self.mark = 0, False, None
        self.speed, self.volume, self.device = 100, volume / 100, find_device(device)
        self.region, self.round = None, False      # region: the part to repeat; round: it has started over
        self.sd = sd
        self.stream = None

    def decoded(self, path, kind, *more):
        """The command that turns a file into plain sound: stereo at RATE."""
        return ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", kind, "-ac", "2", "-ar", str(RATE), *more, "-"]

    def loudest(self, path):
        """The highest peak in a file. 1 is as loud as the speakers can take; splits and MP3s can go over it. 0 if it cannot be read.
        A piece at a time, so it takes next to no memory."""
        most = 0.0
        with subprocess.Popen(self.decoded(path, "f32le"), stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as p:
            while piece := p.stdout.read(1 << 20):
                x = self.np.frombuffer(piece, "f4"); most = max(most, float(x.max()), -float(x.min()))
        return most

    def read(self, path):
        """The sound in a file, as stereo at RATE, turned down by gain."""
        quieter = ("-af", f"aresample={RATE},volume={self.gain:.6f}:precision=float") if self.gain < 1 else ()
        raw = subprocess.run(self.decoded(path, "s16le", *quieter), stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, check=True).stdout
        return self.np.frombuffer(raw, dtype="int16").reshape(-1, 2)

    def use(self, path, fades=None):
        """Play this file in the place of the song, such as its vocals. None: the song again. A list of (hundredths, file): each of them from that moment on.
        fades: of the files in that list, see Editor.fades().
        It goes on at the same spot, with the same silence and count-in sounds. OSError if a file cannot be read, and then nothing changes."""
        from . import sounds
        marks = path if isinstance(path, list) else [(0, path)]
        for _, file in marks: self.load(file)
        each, start, end = fades or ([(0, 0)] * len(marks), 0, None)
        self.song = self.tracks[marks[0][1]] if len(marks) == 1 and not fades else sounds.join([(c / 100, file, a / 100, b / 100) for (c, file), (a, b) in zip(marks, each)], self.tracks.__getitem__, RATE, start / 100, end and end / 100)
        self.data, self.swap = self.mixed(*self.extra) if self.extra else (self.song, None)      # while it plays: it is as long as what it replaces

    def load(self, path):
        """Read a file for use(). After the first time it's kept."""
        if path not in self.tracks:
            try: sound = self.read(path)
            except subprocess.CalledProcessError as e: raise OSError(f"{path} cannot be read") from e
            long = len(self.tracks[None]); sound = sound[:long]      # exactly as long as the song, so that every time stays where it is
            self.tracks[path] = self.np.concatenate([sound, self.np.zeros((long - len(sound), 2), "int16")]) if len(sound) < long else sound

    def at(self, c):
        """Hundredths in the song -> frame."""
        return c * RATE // 100 + self.lead

    def extras(self, lead, tail, hits, start=0, end=None):
        """Add silence before and after the song, in hundredths, and the sounds of the count-ins: [(seconds, name)].
        start: where the karaoke starts in the song. The silence is right before that, instead of what the song has there: see seek().
        end: where it ends in the song, with the silence after it. None: at the end of the song."""
        if self.extra == (lead, tail, hits, start, end): return
        again, now = self.playing, self.position()
        self.pause()
        self.extra = (lead, tail, hits, start, end); self.data, self.swap = self.mixed(*self.extra); self.lead = max(0, lead - start) * RATE // 100
        self.frame = max(0, min(len(self.data) - 1, self.at(now)))
        if again: self.play()

    def mixed(self, lead, tail, hits, start, end=None):
        """The song with all that extras() adds, and what seek() needs to swap the silence for what the song has there."""
        from . import sounds
        np = self.np; quiet = lambda c: np.zeros((c * RATE // 100, 2), "int16")
        front = max(0, lead - start)                    # as much of the silence as is before the song's own beginning
        song = self.song if end is None or end >= self.length else sounds.cut(self.song, end * RATE // 100, RATE)
        data = np.concatenate([quiet(front), song, quiet(tail)]) if lead or tail or hits else song
        begin, end = ((front + c) * RATE // 100 for c in (start - lead, start)); real = data[begin:end].copy()
        if lead: data[begin:end] = 0
        for at, name in hits:                           # only the bits with a sound in them
            # scaled to 16 bit and made a column, so it goes to both channels; a: its first frame; what would go past the end of the data is cut off
            hit = (sounds.make(name, RATE) * 32767 * self.gain)[:, None]; a = max(0, round(at * RATE) + front * RATE // 100); hit = hit[:max(0, len(data) - a)]
            data[a:a + len(hit)] = np.clip(data[a:a + len(hit)] + hit, -32768, 32767)
        swap = (begin, end, data[begin:end].copy(), real)
        if self.earlier and lead: data[begin:end] = real
        return data, swap

    def loop(self, a, b=None):
        """Repeat from a to b (hundredths), fading in and out. None: play on as usual."""
        self.region = None if a is None else (a, max(a + 10, b))
        if a is None: self.round = False
        elif not self.playing and not self.at(a) <= self.frame < self.at(b): self.frame = self.at(a)

    def take(self, a, n):
        """n frames for the speakers from song frame a on. Slowed, it reads between the frames, so the pitch drops but the timing is exact."""
        if self.speed == 100: return self.data[int(a):int(a) + n]
        # where in the song each frame for the speakers is read, less than a frame apart; the last frame is left out, as each needs the next one
        at = a + self.np.arange(n) * self.speed / 100; at = at[at < len(self.data) - 1]
        i = at.astype(int); part = (at - i)[:, None]
        return (self.data[i] * (1 - part) + self.data[i + 1] * part).astype("int16")

    def fill(self, out, n, when, status):
        """Called by the sound device each time it wants n more frames in out.
        It notes when the first of them reaches the speakers, which is how heard() knows where the song is. Past the end it gives silence."""
        if self.region: return self.fill_loop(out, n, when)
        a = self.frame
        piece = self.take(a, n)
        out[:len(piece)] = piece * self.volume
        out[len(piece):] = 0
        if len(piece):                                  # after the last sound, let the clock run on to the end
            self.mark = (when.outputBufferDacTime, a)   # this frame reaches the speakers at this moment
        self.frame = a + len(piece) * self.speed / 100

    def fill_loop(self, out, n, when):
        """The same while a part is on repeat: at its end it starts over at once, fading out before and in after."""
        step = self.speed / 100
        first, last = (min(len(self.data) - 1, self.at(x)) for x in self.region)
        first = max(0, min(first, last - RATE // 10))   # a line past the end of the song
        # the fade is as long as the music set_loop adds on each side, but at most half the part, so fading in and out never overlap
        fade = max(1, min(AROUND * RATE // 100 * step * step, (last - first) / 2)); done = 0
        if not first <= self.frame < last: self.frame, self.round = first, True
        self.mark = (when.outputBufferDacTime, self.frame)
        while done < n:
            a = self.frame; many = min(n - done, max(1, int((last - a) / step)))
            piece = self.take(a, many); at = a + self.np.arange(len(piece)) * step
            # quieter the nearer to either end of the part: from nothing up to full volume over the length of the fade
            gain = self.np.clip(self.np.minimum(at - first, last - at) / fade, 0, 1) * self.volume
            out[done:done + many] = 0
            out[done:done + len(piece)] = piece * gain[:, None]
            done += many; self.frame = a + many * step
            if self.frame > last - step: self.frame, self.round = first, True

    def set_speed(self, percent):
        """Play at this percent of the real speed, from where it is now. It goes on playing if it was."""
        again = self.playing
        self.pause()
        self.speed = percent
        if again: self.play()

    def position(self):
        """What is being heard now, in hundredths in the song. Negative in the silence added at the start."""
        return int((self.heard() - self.lead) * 100 // RATE)

    def heard(self):
        """The frame that is coming out of the speakers."""
        mark = self.mark
        if not self.playing or mark is None:
            return self.start if self.playing else self.frame
        f = mark[1] + (self.stream.time - mark[0]) * RATE * self.speed / 100
        if self.region:
            first, last = (self.at(x) for x in self.region)
            # the clock runs straight on while the part repeats, so once it has started over the frame is folded back into the part
            return first + (f - first) % (last - first) if self.round or f >= last else max(self.start, f)
        return max(self.start, min(f, len(self.data)))

    def ended(self):
        """Has it played to the end, the added silence included? Never while a part is on repeat."""
        # RATE // 50 is two hundredths of a second: that close to the end counts as the end
        return self.playing and not self.region and self.heard() >= len(self.data) - RATE // 50

    def play(self):
        """Start playing from where it is, on a new stream to the sound device."""
        self.sd.stop()                                  # a note that hear() started
        self.start, self.mark, self.round = self.frame, None, False
        self.stream = self.sd.OutputStream(RATE, device=self.device, channels=2, dtype="int16", latency="low", callback=self.fill)
        self.playing = True
        self.stream.start()

    def pause(self):
        """Stop at once, and stay at what was last heard, not at what had already been sent to the device."""
        if self.playing:
            f = self.heard()
            self.stream.abort(); self.stream.close()
            self.playing, self.frame = False, f

    def hear(self, note, volume=100):
        """Play this note of the Pitch Pipe by itself, as loud as in the song. volume: the Pitch Pipe Volume."""
        x = pitch.sound(note, RATE) * volume / 100 * self.gain * self.volume
        self.sd.play(x.astype("f4")[:, None].repeat(2, 1), RATE, device=self.device)

    def seek(self, c, earlier=False):
        """Go to a time in the song, in hundredths, kept within what there is to play. It goes on playing from there if it was.
        earlier: right before the start of the karaoke, play what the song has there. Otherwise that is the added silence."""
        again = self.playing
        self.pause()
        if self.swap and earlier != self.earlier:
            a, b, silent, real = self.swap
            if a < b: self.data[a:b] = real if earlier else silent
        self.earlier = earlier
        self.frame = max(0, min(len(self.data) - 1, self.at(c)))
        if again: self.play()


def loop(ed, keys):
    """Runs the editor until it is done:
    passes on the keys, shows the lists and the card preview it asks for, notices the end of the song, and draws the window again many times a second."""
    while ed.done is None:
        ed.with_sound()                                 # a drawing time that has just been measured may add silence at the start
        while (k := keys.get()) is not None and ed.done is None:
            if k: ed.key(k)
            if ed.asked == "audio":
                ed.asked = None; names = ["", *ed.track_names()]; now = ed.seqs[ed.seq][1]
                i = ui.drop_down(keys, f"Audio Track of S{ed.seq + 1}", [ed.project.stem_name(n) if n else pj.NONE for n in names], names.index(now) if now in names else 0)
                if i is not None: ed.picked_track(names[i])
            elif ed.asked == "pin":
                ed.asked = None; found = ed.pin_list(); names = [None, *(name for name, _ in found)]; now = ed.settings(ed.screen_of(ed.cur[0]))["pin"]
                # it starts on the screen it is pinned to, or else on the first one with the same lyrics, so that Enter picks that
                i = ui.drop_down(keys, "Pin Lyrics To", [pj.NONE, *((name, f"{ui.GREEN}same lyrics{ui.OFF}" * same) for name, same in found)], names.index(now) if now in names else int(not now and any(same for _, same in found)))
                if i is not None: ed.pin_to(names[i])
            elif ed.asked and ed.asked.startswith("preview"):
                kind, ed.asked = ed.asked.split()[1], None
                size = shutil.get_terminal_size(); keys.draw(ed.draw(size.columns, size.lines)); ed.message = ed.card_preview(kind)
            elif ed.asked:
                kind, ed.asked = ed.asked, None
                name = cd.pick_graphic(keys, ed.app, kind, ed.rows[ed.cur[0]][3][kind], lambda file: ui.view(file) or ui.fail(keys, "Cannot view image"),
                                       head="" if pj.graphics(kind) else "No graphics have been imported yet. You can do that in the Graphics Importer, on the Main Menu.")
                if name is not None: ed.picked(kind, name)
        if ed.audio.ended(): ed.ended()
        size = shutil.get_terminal_size()
        keys.draw(ed.draw(size.columns, size.lines))
        time.sleep(0.015)


def preview(keys, project, kind, settings, downbeat=False):
    """The Karaoke Editor, until ESC. downbeat: only to pick the word it's on."""
    ui.busy(keys, "Loading the song...")
    ed = Editor(project, kind, Audio(project.song, settings["audio_device"], settings["master_volume"], others=[project.stem(n) for n in project.stems()]), settings, look=downbeat)
    if downbeat: ed.mark_downbeat()
    try:
        loop(ed, keys)
    finally:
        if ed.audio.playing: ed.pause()
        ed.save(); ed.helper.close()


class Quiet:
    """Stands in for the sound when nothing has to play."""
    playing, region, speed = False, None, 100
    def __init__(self, length):
        """length: of the song, in hundredths of a second."""
        self.length = length
    def extras(self, *_):
        """Nothing plays, so there is no silence or count-in sound to add."""
    def hear(self, note, volume=100):
        """Nothing plays, so this note doesn't either."""
    def seek(self, c, earlier=False):
        """Nothing plays, so there is nowhere to go."""
    def use(self, path, fades=None):
        """Nothing plays, so there is nothing to replace."""


def problems(project, kind, settings, length):
    """What isn't right about a version, for the last look before building: ([text], silence at the start, silence at the end, in seconds, what the first is made of, what the second is made of)"""
    ed = Editor(project, kind, Quiet(round(length * 100)), settings, look=True, measure=drawtime.measure); out = ["No Audio set - using original audio"] * (not project.tracks())
    # called: a screen's name without 'screen ' in front, which the sentences say themselves; where: the screens that these rows are on
    _, _, cut, _ = ed.timing(); size, _, misfits = ed.size(kind); shown, _ = lf.screens(ed.rows); called = lambda n: ed.screen_name(n).removeprefix("screen "); where = lambda rows: ", ".join(called(n) for n, s in enumerate(shown) if set(s) & set(rows))
    gone = [n for n, v in cut.items() if v]
    if gone: out.append(f"Words are gone before they're sung, before screen {', '.join(called(n) for n in gone)}.")
    small, big = ([r for r, v in misfits.items() if v == what] for what in ("small", "big"))
    if small: out.append(f"{len(small)} line{'s are' if len(small) > 1 else ' is'} hard to read at {size} pixels, on screen {where(small)}.")
    if big: out.append(f"Lines that don't fit at {size} pixels, on screen {where(big)}.")
    for n in range(len(shown)):
        if many := ed.crowded((n,), [kind]): out.append(f"{lf.capital(ed.screen_name(n))} {many[0].lower()}{many[1:]}")
        if lost := ed.cut_off(n): out.append(f"{lf.capital(ed.screen_name(n))}: {lost[0].lower()}{lost[1:]}")
    for r, row in enumerate(ed.rows):       # by its kind and time: all of its text would fill the page
        if row[0] == "interlude" and (many := ed.crowded(r, [kind])): out.append(f"The {lf.KINDS[row[3]['kind']]} at {ed.clock(ed.card_up(r))} {many[0].lower()}{many[1:]}")
    late = {n: [w for r in s for w in ed.rows[r][1] if w[0][1] + ed.lag >= ed.audio.length] for n, s in enumerate(shown)}
    if words := sum(map(len, late.values())):
        out.append(f"{words} word{'s are' if words > 1 else ' is'} timed after the end of the song, on screen {', '.join(called(n) for n, w in late.items() if w)}.")
    for what, (_, wrong) in (ed.drawn() if kind == "mp3g" else {}).items():
        if wrong: out.append((lf.capital(ed.screen_name(*what)) if isinstance(what, tuple) else f"The card \"{ed.text_of([what, 0])}\"") + " " + wrong[0].lower() + wrong[1:])
    for r in ed.rows:
        if r[0] == "interlude":
            if r[3][kind] != "none" and not pj.graphic(kind, r[3][kind]): out.append(f"The graphic {pj.called(r[3][kind])} is gone.")
            if r[3]["kind"] == "outro" and not lf.fill(r[1], project.about()).strip(): out.append("The Outro Card is empty. Fill in the writers and label in the Project Settings.")
    if ed.counts_beats():
        if not project.beats: out.append("The beats of this song aren't known, so there are no count-ins in beats.")
        elif not project["downbeat"]: out.append("The downbeat isn't set, so count-ins may land on the wrong beat. This only works for songs that are in 4/4. Either set it with Select Downbeat, or switch to time-based count-ins.")
    return out, ed.lead / 100, ed.tail / 100, *map(ed.made_of, ed.why)
