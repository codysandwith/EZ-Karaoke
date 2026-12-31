"""The lists that can get long, such as those of projects and imported graphics: in pages, sorted the way the user likes, and with a search."""
import unicodedata
from dataclasses import dataclass

from . import ui
from .ui import INVERT, OFF, Row, pick

PER_PAGE = 10               # how many items are on one page. Above about 10, the page needs a window of more than 24 rows
SORTS = {"recent": "Most recent", "alphabetical": "Alphabetical"}      # how it is in the settings file: how it is shown. TAB goes through them in this order
LYRIC_SORTS = {"closest": "Closest match", "alphabetical": "Alphabetical"}      # the same for lyrics from the database
NOTHING = Row("Nothing found", error="Press / to change the search, or ESC to clear it.")


@dataclass
class Place:
    """Where the user is in a list. The screen keeps it while it shows its list again, so a search and a page last until the screen is left.
    now: the row to go to first, as browse() numbers them: by the alphabet, however they are sorted. None: stay where it was, at first the top of the list."""
    now: int | None = None
    page: int = 0
    row: int = 0            # on this page, counting the rows on top
    search: str = ""


def plain(text):
    """For searching: without capitals and accents, and with straight quotes."""
    text = unicodedata.normalize("NFKD", text.replace("’", "'").replace("‘", "'"))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def matches(name, search):
    """Is every word of the search somewhere in this name? In any order, and parts of words count."""
    name = plain(name); return all(w in name for w in plain(search).split())


def arranged(times, sort):
    """The numbers of the items in the order to show them. times: when each was last worked on or imported, or any other number that is highest for
    what comes first, with the items in alphabetical order."""
    return list(range(len(times))) if sort == "alphabetical" else sorted(range(len(times)), key=lambda i: -times[i])


def browse(keys, title, names, times, settings, which, place, top=(), empty=None, more=(), use=(), screen="", head="", sorts=SORTS, notes=(), high=False):
    """A list in pages of PER_PAGE. TAB changes how it is sorted, "/" searches all pages, and Left and Right go to another page.
    names: the items in alphabetical order. times: see arranged(). which: the setting that remembers how this list is sorted, as one of sorts.
    None: it is always in alphabetical order. notes: what to say next to each item, if anything.
    top: rows that stay above the items on every page, whatever is searched for. high: put them above the sort and the search, too. empty: the row to show when there are no items at all.
    more, use, screen and head: as for pick(), but more gets the same number as this returns.
    Returns (key, number), as pick() does. The rows on top come first in the numbering and then the items, in the order they were given: 0 is the first row on top.
    The number is None on a row that is neither. ESC clears the search first, if there is one."""
    # as wide as the longest item, so that another page or search doesn't move the list sideways
    column = max(map(len, [*top, *names]), default=0); long = max(map(ui.seen, notes), default=0)
    wide = max(ui.FIELD_WIDTH, column + (long + 5 if long else 2)); notes = notes or [""] * len(names); sort = lambda: settings[which] if which else "alphabetical"
    typed = None                                                             # where the cursor is in the search, while it is being typed
    while True:
        order = [i for i in arranged(times, sort()) if matches(names[i], place.search)]
        if place.now is not None:
            i = place.now - len(top)
            place.page, place.row = (order.index(i) // PER_PAGE, len(top) + order.index(i) % PER_PAGE) if i in order else (0, max(0, min(place.now, len(top) - 1)))
            place.now = None
        pages = max(1, -(-len(order) // PER_PAGE)); place.page = min(place.page, pages - 1)
        here = order[place.page * PER_PAGE:(place.page + 1) * PER_PAGE]
        numbers = [*range(len(top)), *(len(top) + i for i in here)]; rows = [Row(n) for n in top] + [Row(names[i], notes[i]) for i in here]
        if not here and (names or empty): numbers.append(None); rows.append(NOTHING if names else empty)
        place.row = min(place.row, len(rows) - 1); above, keys_shown = [], (); split = len(top) if high else 0       # split: how many rows are above the sort and the search
        if names:
            field = place.search if typed is None else f"{place.search[:typed]}{INVERT}{(place.search + ' ')[typed]}{OFF}{place.search[typed + 1:]}"
            above = [Row(f"Sort: {ui.either(sorts.values(), list(sorts).index(sort()))}", fixed=True)] * bool(which) + [Row(f"Search: {field}", fixed=True), Row("", fixed=True)]
            # as many rows as a full page, so that nothing moves up or down on a shorter one
            below = [Row("", fixed=True)] * (len(top) + min(PER_PAGE, len(names)) - len(rows))
            if len(names) > PER_PAGE: below += [Row("", fixed=True), Row(f"Page {place.page + 1} of {pages}".center(wide) if pages > 1 else "", fixed=True)]
            if high: above.insert(0, Row("", fixed=True))
            rows = [*rows[:split], *above, *rows[split:], *below]
            keys_shown = (*((("TAB", "sort"),) if which else ()), ("/", "search"), *((("left/right", "page"),) if pages > 1 else ()))

        if typed is not None:
            def draw(width, height):
                """The same page, with the cursor in the search instead of on a row."""
                lines = [ui.beside(f" {r.label.ljust(column + 4) if r.value else r.label}", r.value, column + 5, width) for r in rows]; at = sum(map(len, lines[:split + len(above) - 2]))
                lines = ui.centered([l.rstrip() for r in lines for l in r], width, wide)
                return ui.page(width, height, title, lines, (("Enter", "go to the results"), ("ESC", "clear the search")), ui.centered(ui.wrapped(head, min(width, ui.TEXT_WIDTH)), width) if head else (), at=at)
            k = keys.wait(draw)
            if k in ("\r", "\x1b"):
                typed = None
                if k == "\x1b": place.search = ""
            else: place.search, typed = ui.type_key(place.search, typed, k)
            place.page, place.row = 0, len(top); continue

        row = lambda at: at - len(above) * (at >= split); number = lambda at: numbers[row(at)]
        k, at = pick(keys, title, rows, place.row + len(above) * (place.row >= split), head, more=lambda at: (*keys_shown, *(more(number(at)) if callable(more) else more)),
                     use=("\t", "/", "left", "right", *use) if names else use, screen=screen, wide=wide, column=column)
        place.row = row(at)
        if names and k == "\t":
            if not which: continue
            order = list(sorts); settings.set(**{which: order[(order.index(sort()) + 1) % len(order)]})
            place.page, place.row = 0, len(top)
        elif names and k == "/": typed = len(place.search)
        elif names and k in ("left", "right"):
            if pages > 1: place.page = (place.page + (1 if k == "right" else -1)) % pages; place.row = len(top)
        elif k == "\x1b" and place.search: place.search = ""; place.now = number(at)       # the cursor stays on what was found
        else: return k, number(at)


def choose(keys, title, names, now, top=(), notes=()):
    """Pick one from a list that can get long: a drop-down with pages and a search. names: in alphabetical order. now: the one to start on.
    Returns its number, with the rows on top counted first, or None: ESC changes nothing."""
    place = Place(now)
    while True:
        k, i = browse(keys, title, names, [0] * len(names), None, None, place, top, notes=notes)
        if k == "\x1b": return None
        if i is not None: return i
