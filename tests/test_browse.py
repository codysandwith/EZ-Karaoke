"""The lists in pages, with a search and two ways to sort."""
import re

import pytest
from ez_karaoke import browse, ui
from ez_karaoke.browse import PER_PAGE, Place

ESC, CR = "\x1b", "\r"


class Presses:
    """Presses these keys, one after the other. pages: what was on screen at each."""
    def __init__(s, *keys, size): s.keys, s.size, s.pages = list(keys), size, []
    def wait(s, draw): s.pages.append(re.sub(r"\x1b\[[\d;]+m", "", "\n".join(ui.fit(draw(*s.size), *s.size)))); return s.keys.pop(0)


class Settings(dict):
    def set(s, **new): s.update(new)


NAMES = [f"Song {n:02}" for n in range(PER_PAGE * 2 + 3)]      # three pages, the last one with 3
OLDEST_LAST = [100 - n for n in range(len(NAMES))]
TOP = ["None", "Import"]


def show(*keys, names=NAMES, times=None, sort="alphabetical", place=None, size=(80, 24), **more):
    """Press these keys. Returns (what browse() gave, the pages, the settings)."""
    k, settings = Presses(*keys, size=size), Settings(sort=sort)
    got = browse.browse(k, "List", names, times or OLDEST_LAST[:len(names)], settings, "sort", place or Place(), **more)
    assert not k.keys; return got, k.pages, settings


def test_a_page_has_ten_and_the_arrows_go_through_the_pages():
    got, pages, _ = show("right", "right", "right", "left", CR)
    assert got == (CR, PER_PAGE * 2) and "Song 00" in pages[0] and "Song 09" in pages[0] and "Song 10" not in pages[0] and "Page 1 of 3" in pages[0]
    assert "Song 10" in pages[1] and "Page 3 of 3" in pages[2] and "Song 22" in pages[2] and "Page 1 of 3" in pages[3] and "Page 3 of 3" in pages[4]


def test_the_page_size_is_a_setting_in_the_code(monkeypatch):
    monkeypatch.setattr(browse, "PER_PAGE", 5)
    got, pages, _ = show("right", CR)
    assert got == (CR, 5) and "Page 1 of 5" in pages[0] and "Song 05" not in pages[0]


def test_up_and_down_stay_on_the_page():
    assert show("up", CR)[0] == (CR, PER_PAGE - 1) and show("right", "up", "down", CR)[0] == (CR, PER_PAGE)
    assert show("right", "up", CR, top=TOP)[0] == (CR, 1)          # the rows on top are part of every page


def test_nothing_moves_from_page_to_page():
    _, pages, _ = show("right", "right", "/", *"22", CR, ESC, ESC)
    where = {(n, l.index("Sort:")) for p in pages for n, l in enumerate(p.split("\n")) if "Sort:" in l}
    first = {n for p in pages for n, l in enumerate(p.split("\n")) if "Song" in l and "Song" not in p.split("\n")[n - 1]}
    assert len(where) == 1 and len(first) == 1, (where, first)


def test_everything_fits_in_80_by_24():
    _, pages, _ = show(ESC, top=TOP, more=(("Enter", "preview"), ("DELETE", "delete")))
    for text in ("Sort: Most recent / Alphabetical", "Search:", "None", "Song 09", "Page 1 of 3", "TAB sort", "/ search", "left/right page", "DELETE delete"): assert text in pages[0], (text, pages[0])


def test_tab_changes_the_order_and_goes_to_the_top():
    got, pages, settings = show("right", "\t", CR, times=[*range(len(NAMES))])
    assert got == (CR, len(NAMES) - 1) and settings["sort"] == "recent" and "Song 22" in pages[2] and "Page 1 of 3" in pages[2]
    assert show("\t", "\t", CR)[2]["sort"] == "alphabetical"


def test_a_search_goes_through_all_pages():
    got, pages, _ = show("/", *"22", CR, CR)
    assert got == (CR, 22) and "Search: 22" in pages[-1] and "Song 22" in pages[-1] and "Song 00" not in pages[-1] and "Page" not in pages[-1]
    assert "Enter go to the results" in pages[1] and "ESC clear the search" in pages[1]


@pytest.mark.parametrize(("search", "found"), [("pilots REDECORATE", True), ("beyonce", False), ("deco", True), ("", True), ("pilots fall", False)])
def test_what_a_search_finds(search, found):
    assert browse.matches("Twenty One Pilots - Redecorate", search) == found


def test_accents_and_curly_quotes_do_not_matter():
    assert browse.matches("Beyoncé - Halo", "beyonce") and browse.matches("NIN - We’re In This", "we're") and browse.matches("NIN - We're In This", "we’re")


def test_keys_are_text_during_a_search():
    got, pages, _ = show("/", *"?/iP", "\b", CR, ESC, ESC, names=["One", "Two"], use=("i",), screen="Project Selector")
    assert got == (ESC, 0) and "Search: ?/iP" in pages[5] and "Search: ?/i" in pages[6]


def test_escape_clears_the_search_and_stays_on_what_was_found():
    got, pages, _ = show("/", *"15", CR, ESC, CR)
    assert got == (CR, 15) and "Page 2 of 3" in pages[-1]
    assert show("/", *"15", ESC, CR)[0] == (CR, 0)                 # while it is typed too


def test_notes_stay_next_to_their_names():
    """In one column on every page, and during a search."""
    names = [*NAMES[:-1], "Z, a much longer name"]
    _, pages, _ = show("right", "right", "/", *"song", CR, ESC, ESC, names=names, notes=[f"note {n}" for n in range(len(names))])
    assert len({l.index("note") for p in pages for l in p.split("\n") if "note" in l}) == 1 and "note 22" in pages[2]


def test_other_ways_to_sort_or_none():
    k = Presses("\t", CR, size=(80, 24)); settings = Settings(sort="closest")
    assert browse.browse(k, "List", ["A", "B"], [-1, 0], settings, "sort", Place(1), sorts=browse.LYRIC_SORTS) == (CR, 0) and settings["sort"] == "alphabetical"
    first, second = (p.split("\n") for p in k.pages); rows = lambda page: [l.strip() for l in page if l.strip() in ("A", "B")]
    assert rows(first) == ["B", "A"] and rows(second) == ["A", "B"] and "Closest match / Alphabetical" in k.pages[0]


def test_choose():
    k = Presses("\t", "/", *"9", CR, CR, size=(80, 24))
    assert browse.choose(k, "Model", NAMES[:12], 3, ["None"]) == 10 and "Sort:" not in k.pages[0] and "TAB" not in k.pages[0] and "Search:" in k.pages[0]
    assert browse.choose(Presses(CR, size=(80, 24)), "Model", NAMES, 15) == 15 and browse.choose(Presses(ESC, size=(80, 24)), "Model", NAMES, 0) is None
    assert browse.choose(Presses("/", "z", CR, "del", ESC, ESC, size=(80, 24)), "Model", NAMES, 0) is None


def test_nothing_found():
    got, pages, _ = show("/", *"zz", CR, CR, "del", names=["One", "Two"], use=("del",))
    assert got == ("del", None) and "Nothing found" in pages[-1] and "Press / to change the search" in pages[-1]
    assert show("/", *"zz", CR, "up", CR, top=TOP)[0] == (CR, 1)   # the rows on top are still there


def test_the_cursor_starts_on_the_page_of_what_is_picked_now():
    assert show(CR, place=Place(len(TOP) + 15), top=TOP)[0] == (CR, len(TOP) + 15) and show(CR, place=Place(1), top=TOP)[0] == (CR, 1)


def test_the_place_is_kept_when_the_list_gets_shorter():
    place = Place(PER_PAGE * 2)
    assert show("del", place=place, use=("del",))[0] == ("del", PER_PAGE * 2)
    assert show(CR, names=NAMES[:PER_PAGE * 2], place=place)[0] == (CR, PER_PAGE)


def test_question_mark_is_still_help_and_slash_is_not():
    _, pages, _ = show("?", ESC, "/", ESC, ESC, screen="Project Selector")
    assert "Help: Project Selector" in pages[1] and not any("Help:" in p for p in pages[2:])


def test_a_list_without_items():
    got, pages, _ = show("\t", "/", "left", ESC, names=[], empty=ui.Row("Nothing here"))
    assert got == (ESC, None) and "Nothing here" in pages[0] and "Sort:" not in pages[0] and "TAB" not in pages[0]
    assert show(CR, names=[], top=TOP)[0] == (CR, 0)


@pytest.mark.parametrize("size", [(24, 8), (30, 10), (200, 60)])
def test_the_cursor_shows_in_every_window(size):
    _, pages, _ = show(*["down"] * 9, "/", "x", ESC, ESC, size=size)
    assert "Song 09" in pages[9] and "Search: x" in pages[11]


def test_it_starts_on_the_first_one_that_is_shown():
    """Not on the first one in the alphabet, which can be anywhere in the list, even on another page."""
    names = [f"Song {i:02}" for i in range(PER_PAGE + 5)]; newest_last = list(range(len(names)))
    assert show(CR, names=names, sort="recent", times=newest_last)[0] == (CR, len(names) - 1)
    assert show(CR, names=names, sort="recent", times=newest_last, top=TOP)[0] == (CR, 0)          # the rows on top still come first


def test_after_a_search_that_found_nothing_it_is_on_the_first_one_too():
    names = [f"Song {i:02}" for i in range(PER_PAGE + 5)]
    assert show("/", *"zzz", CR, ESC, CR, names=names, sort="recent", times=list(range(len(names))))[0] == (CR, len(names) - 1)


def test_a_row_above_the_sort_and_the_search():
    """high: the rows on top come above them, on every page and during a search, and the numbers stay the same."""
    lines = lambda page: [l.strip() for l in page.split("\n") if l.strip()]
    got, pages, _ = show("down", "right", "/", "1", "2", CR, CR, top=["Import"], high=True)
    assert all(lines(p)[1:3] == ["Import", "Sort: Most recent / Alphabetical"] and lines(p)[3].startswith("Search:") for p in pages), pages[0]
    assert "Song 10" in pages[2] and "Song 12" in pages[-1] and "Song 10" not in pages[-1] and got == (CR, 13), got
    assert show(CR, top=["Import"], high=True)[0] == (CR, 0) and show("down", CR, top=["Import"], high=True)[0] == (CR, 1) and show("up", CR, top=["Import"], high=True)[0] == (CR, PER_PAGE)
    assert show(CR, top=["Import"], high=True, place=Place(12))[0] == (CR, 12) and show(CR, names=[], top=["Import"], high=True)[0] == (CR, 0)
    small = show(*"/abc", ESC, ESC, top=["Import"], high=True, size=(59, 22))[1]
    assert all("Search:" in p and "Import" in p for p in small), small
