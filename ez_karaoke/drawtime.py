"""How long the MP3+G takes to draw what you can see being drawn: a card with a graphic, and whatever comes right after it.

Everything else is drawn out of sight and appears at once. The real drawing code (cdg.py) does the measuring, so it's exact.
It takes up to half a second: too long to do while a song plays, so the Karaoke Editor has a second program do it.
"""
import json, math, subprocess, sys, threading
from functools import lru_cache

from .project import graphic
from .work import ENV, part

LONG = 20                   # seconds a screen gets in the measurement. The busiest picture takes about 11


def seen(shown, who, graphics, size, colors):
    """What lay_out() returns -> {who: (what to measure, seconds it has, until what)}"""
    out, before = {}, None
    for (a, b, lines), name in sorted(zip(shown, who), key=lambda x: x[0][0]):
        file = next((graphic("mp3g", g) for x, y, g in graphics if x * 100 <= (a + b) / 2 < y * 100), None)
        now = [[[scale, [[[t, c is not None] for t, c in w] for w in words]] for scale, words in lines], file and [str(file), file.stat().st_mtime_ns]]
        if file or before and before[1]:
            lit = [c for _, words in lines for w in words for _, c in w if c is not None]
            out[name[0]] = (json.dumps([before, now, size, colors]), (min(lit) - a if lit else b - a) / 100, "count" if name[1] else "word" if lit else "end")
        before = now
    return out


def short(needs, has):
    """Is there too little time to draw it? A twentieth of a second over doesn't show."""
    return needs > has + 0.05


def room(has, up, needs, least=0):
    """Seconds to give the first lyrics for being drawn, by adding silence at the start. 0: no need for that, or not known yet.
    has: the seconds they get as it is. up: when they come up, in the song. needs: the seconds it takes, or None.
    least: the minimum of the Title Card, if the lyrics come right after it.
    Only when Appears cannot fix it: they would have to come up before the song starts, or the Title Card has no more than its minimum already, so that
    an earlier Appears only adds silence too. Otherwise it is the user's call.
    In whole hundredths and with one to spare, as every time in the finished file is rounded to those."""
    if needs is None or not short(needs, has): return 0
    if up <= least + 0.001: return math.ceil(needs * 100 + 1) / 100
    fits = math.floor(round(up * 100) + (has - needs) * 100) >= 0    # the Appears that would do, in hundredths: asked the same way as Editor.drawn() does for its hint
    return 0 if fits else math.ceil(needs * 100 + 1) / 100


def wrong(needs, has, until):
    """What to say when there isn't enough time, or nothing."""
    if not short(needs, has): return ""
    has = f"{max(0, math.floor(has * 10) / 10):.1f}"
    return f"Takes {math.ceil(needs * 10) / 10:.1f} s to draw, but " + {"count": f"the count-in starts after {has}.", "word": f"the first word is sung after {has}.", "end": f"is only up for {has}."}[until]


@lru_cache(None)
def measure(job):
    """Seconds, or None if it cannot be drawn at all."""
    from . import cdg
    before, now, size, colors = json.loads(job); shown, graphics = [], []
    for lines, file in filter(None, (before, now)):
        at = len(shown) * LONG
        shown.append([at * 100, (at + LONG) * 100, [[scale, [[[t, 10 ** 8 if timed else None] for t, timed in w] for w in words]] for scale, words in lines]])     # nothing lights up meanwhile
        if file: graphics.append((at, at + LONG, file[0]))
    try: _, disc = cdg.compose(shown, size, graphics, at + LONG, colors)
    except SystemExit: return None                      # too much text; that is reported elsewhere
    last = first = at * cdg.PPS
    for i in range(first, first + LONG * cdg.PPS):
        if disc.packets[i][0]: last = i + 1
        elif i - last > 15: break
    return (last - first) / cdg.PPS


class Helper:
    """Measures in a program of its own, started when there is something to measure."""
    def __init__(self):
        """Nothing measured yet, and no program: get() starts it the first time it has something to ask."""
        self.known, self.program = {}, None

    def get(self, job):
        """Seconds, or None: not known yet, or it cannot be drawn."""
        if job not in self.known:
            self.known[job] = None
            if not self.program:
                self.program = subprocess.Popen(part("drawtime"), env=ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                threading.Thread(target=self.listen, args=(self.program,), daemon=True).start()
            try: self.program.stdin.write(json.dumps(job) + "\n"); self.program.stdin.flush()
            except OSError: pass                        # it stopped; the last look before building measures again
        return self.known[job]

    def listen(self, program):
        """Runs in a thread of its own: takes the answers as the program prints them, one line each, and keeps them for get().
        Ends when the program does."""
        for line in program.stdout:
            job, seconds = json.loads(line); self.known[job] = seconds

    def close(self):
        """Stop the program, if it was started. What it has measured so far is kept."""
        program, self.program = self.program, None
        if not program: return
        program.kill(); program.wait()
        try: program.stdin.close()
        except OSError: pass                            # it was stopped before it had read everything


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8"); out = sys.stdout; out.reconfigure(encoding="utf-8"); sys.stdout = sys.stderr      # cdg.py may print
    for line in sys.stdin:
        job = json.loads(line); print(json.dumps([job, measure(job)]), file=out, flush=True)
