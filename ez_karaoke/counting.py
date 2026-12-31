"""Count-ins: when each beat or second before a line falls. All times in seconds."""
import bisect

MEASURE = 4
LEAD = 1.0                  # a screen appears this long before its first word
# what added silence can be made of, as it is shown
TITLE, LYRICS, DRAWING, COUNT, PIPE, GAP = "Title Card configured minimum", "Showing the first lyrics", "Drawing the first lyrics (MP3+G)", "Count-in", "Pitch Pipe", "Pitch Pipe Gap"
OUTRO, ENDS, INTRO, ENDING, SHIFT, LAST = "Outro Card configured minimum", "Outro Card set to end after the song", "Covered by the song's own intro", "Covered by the end of the song", "Full-song Shift", "Waiting for the last word"
ROOM = 0.8                  # a count-in starts at least this long after the last word before it started


def line_up(beats, one):
    """Move all the beats by the same amount, so that the nearest one falls exactly on `one`: the time of the word that was picked as the downbeat.
    Where a beat is counted is for the person who picks it to say, not for the drums. Returns (beats, index of that beat)."""
    k = min(range(len(beats)), key=lambda i: abs(beats[i] - one))
    return [b + one - beats[k] for b in beats], k


def beats_before(beats, one, word, count):
    """The beats to count before a word. one: index of any beat that is a one, or None if unknown.

    With a known one, the count ends at the one of the measure the line belongs to. Words sung early, before that one, are a pickup:
    the count goes on in the singer's head, but only the beats before the first word are given here, and always as many as asked."""
    step = (beats[-1] - beats[0]) / (len(beats) - 1)
    at = lambda i: beats[0] + i * step if i < 0 else beats[-1] + (i - len(beats) + 1) * step if i >= len(beats) else beats[i]
    i = bisect.bisect_right(beats, word + 0.2 * step) - 1       # the beat the word is on or after
    end = i if abs(at(i) - word) <= 0.2 * step else i + 1       # the first beat that isn't before the word
    if one is not None:
        place = (i - one) % MEASURE + max(0, (word - at(i)) / step)
        end = min(end, i - (i - one) % MEASURE + (MEASURE if place >= MEASURE / 2 else 0))
    return [at(k) for k in range(end - count, end)]


def last_sung(times, first):
    """The start of the last word before a screen, for count_in() and appears(). first: that screen's first word. Words of a pinned screen
    that didn't fit have that same time; they're cut off, so nothing waits for them."""
    return next((t for t in reversed(times) if t < first), None)


def appears(first, count, sung, before, asked=None, shift=0, floor=0, draw=0):
    """When a screen of lyrics comes up. first: its first word. count: the diamonds above it. sung: the start of the last word
    before it. before: when the screen before it came up. asked: the time the user set, which may cut that screen short.
    shift: how much later the words and diamonds light up than they are sung. The screen itself stays put, unless that would hide some.
    floor: the earliest there is, below 0 when silence is added at the start.
    draw: seconds the screen takes to draw, if it has to be finished before anything on it lights up. See silence()."""
    s = first - LEAD
    if sung is not None:                                # let the last word of the screen before be seen
        s = max(s, min(sung + 0.5, (sung + first) / 2))
    if count:
        s = min(s, count[0] - 0.3)
    if asked is not None:
        s = min(asked, count[0] if count else first)
    if shift:
        lights = (count[0] if count else first) + shift
        s = min(s, lights - (0.1 if asked is None else 0))
        if asked is None and sung is not None:
            s = max(s, min(sung + shift + 0.1, (sung + first) / 2 + shift))
    if draw:
        s = min(s, (count[0] if count else first) + shift - draw)
    return max(s, floor if before is None else before + 0.1)


def away(beats, time):
    """How far a time is from the nearest beat, in beats: 0 to 0.5. None if it's before the first beat or after the last."""
    k = bisect.bisect_right(beats, time)
    if not 0 < k < len(beats): return None
    return min(time - beats[k - 1], beats[k] - time) / (beats[k] - beats[k - 1])


def cut_off(settings, beats, one, word, sung):
    """The beats or seconds that were asked for, but come too soon after the singing before them: count_in() leaves them out.
    Always the first ones, as it counts back from the word."""
    return [] if sung is None else [t for t in ticks(settings, beats, one, word) if t <= sung + ROOM]


def ticks(settings, beats, one, word):
    """When each beat or second falls that was asked for, whether there is room for it or not."""
    count, unit = settings["count"], settings["unit"]
    if not count or unit == "beats" and not beats: return []
    return [word - n for n in range(count, 0, -1)] if unit == "seconds" else beats_before(beats, one, word, count)


def count_in(settings, beats, one, word, sung):
    """When each beat or second of the count-in to a screen falls. All of it shows above that screen's lyrics.
    word: the screen's first word. sung: when the last word before it started, or None."""
    return [t for t in ticks(settings, beats, one, word) if t < word - 0.05 and (sung is None or t > sung + ROOM)]       # only what fits between the singing


def heard(settings, beats, one, word):
    """When the first screen is first heard: at the first click of its count-in, or at its first word if there is no count-in or that has no sound.
    settings: of that screen. The Pitch Pipe Gap goes up to here. The rest is as for count_in()."""
    return min([word] + count_in(settings, beats, one, word, None)[:1] * (settings["sound"] != "none"))


def add_up(total, parts, covered, more):
    """The parts of some silence, so that they add up to it: [(part, seconds)]. What the song itself has room for is a part below 0, called covered.
    more: what to call it if the parts come to less than the total. None at all if there is no silence."""
    if total < 0.005: return []
    left = total - sum(s for _, s in parts)
    return [(what, s) for what, s in [*parts, (covered if left < 0 else more, left)] if abs(s) >= 0.005]


def tenths(total, parts):
    """What some silence is made of, as it is shown: ((part, "1.2"), ...). Rounded so that it still adds up to the total as that is shown:
    what is left over goes to the parts that were rounded the most."""
    out = [round(s * 10) for _, s in parts]; left = round(float(f"{total:.1f}") * 10) - sum(out); by = 1 if left > 0 else -1
    for i in sorted(range(len(out)), key=lambda i: -by * (parts[i][1] * 10 - out[i]))[:abs(left)]: out[i] += by
    return tuple((what, f"{n / 10:.1f}") for (what, _), n in zip(parts, out) if n)


def silence(first, count, asked, shift, cards, minimum, draw=0):
    """How much silence to add at the start, in seconds, so the Title Card is up for its minimum and the count-in fits: (seconds, what it is made of, as add_up() gives it).
    first, count, asked, shift: of the first screen, as for appears(). cards: [(start, is it the Title Card?)] before the lyrics.
    draw: seconds the MP3+G takes to draw the first screen, when the song starts too soon for that: see drawtime.room()."""
    up = appears(first, count, None, None, asked, shift, float("-inf"))
    k = next((k for k, c in enumerate(cards) if c[1]), None)
    after = min([up] + [c[0] for c in cards[k + 1:]]) if k is not None else up      # what comes up right after the Title Card
    if k is None:
        pad = max(0.0, -up) if count else 0.0
    else:
        pad = max(0.0, minimum - after)
    # the screen comes up this much earlier in the song, and just as late as before in the video
    earlier = max(0.0, up - appears(first, count, None, None, asked, shift, float("-inf"), draw)) if draw else 0.0
    begins = count[0] if count else first; lyrics = pad > 0 and after == up         # lyrics: is it the first screen that has too little time?
    parts = [(TITLE, minimum)] * (pad > 0 and k is not None) + ([(DRAWING, draw)] if earlier else [(LYRICS, begins - up)] * lyrics) + [(COUNT, first - begins)] * lyrics
    pad += earlier
    return pad, add_up(pad, parts, INTRO, SHIFT)


def title_up(at, end, minimum):
    """When the Title Card comes up: earlier than asked if it would be too short."""
    return max(0.0, min(at, end - minimum))
