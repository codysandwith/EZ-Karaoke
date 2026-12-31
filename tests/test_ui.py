"""The parts every screen is made of, without the app around them."""
import re
import select
import subprocess
import sys
from types import SimpleNamespace

import package
import pytest
from ez_karaoke import ui

ESC, CR = "\x1b", "\r"
plain = lambda lines: re.sub(r"\x1b\[[\d;]+m", "", "\n".join(lines))


class Presses:
    """Presses these keys, one after the other, in a window of 80 by 24 or another size. pages: what was on screen at each."""
    def __init__(s, *keys, size=(80, 24)): s.keys, s.size, s.pages = list(keys), size, []
    def wait(s, draw): s.pages.append(plain(draw(*s.size))); return s.keys.pop(0)


ROWS = [ui.Row("One"), ui.Row("Two", "2"), ui.Row("just text", fixed=True), ui.Row("Three", error="Not yet"), ui.Row("Four", done=True)]


# ---- text on the page
def test_a_line_is_cut_at_the_edge_and_its_colors_are_not():
    assert ui.fit([f"{ui.RED}abcdef{ui.OFF}ghi"], 6, 5) == [f"{ui.RED}abcde{ui.OFF}{ui.OFF}"]
    assert len(ui.fit(["x"] * 30, 80, 24)) == 24


def test_keys_go_on_the_next_row_when_they_do_not_fit():
    pairs = [("up/down", "pick"), ("Enter", "select"), ("ESC", "back")]
    assert [plain([r]) for r in ui.key_list(80, *pairs)] == ["up/down pick   Enter select   ESC back"]
    assert [plain([r]) for r in ui.key_list(28, *pairs)] == ["up/down pick   Enter select", "ESC back"]
    assert [plain([r]) for r in ui.key_list(5, *pairs)] == ["up/down pick", "Enter select", "ESC back"]


def test_help_is_at_the_bottom_right():
    pairs = [("t", "time"), ("?", "help"), ("p", "preview")]
    assert plain(ui.key_list(40, *pairs)) == "t time   p preview".ljust(33) + "? help"
    assert plain(ui.key_list(28, *pairs)) == "t time   p preview   ? help" and [plain([r]) for r in ui.key_list(27, *pairs)] == ["t time   p preview", " " * 20 + "? help"]
    assert plain(ui.key_list(40, ("?", "help"))) == " " * 33 + "? help" and ui.key_list(40) == [""]


def test_keys_in_groups():
    groups = ("Player", ("SPACE", "play"), ("0", "restart")), ("Line", ("t", "time"), ("?", "help"))
    rows = lambda width: [plain([r]) for r in ui.key_groups(width, *groups)]
    assert rows(40) == ["Player: SPACE play   0 restart", "Line: t time".ljust(33) + "? help"]
    assert rows(25) == ["Player: SPACE play", "        0 restart", "Line: t time      ? help"]


def test_only_the_main_menu_explains_the_keys_that_work_everywhere():
    keys = lambda screen: (k := Presses(ESC), ui.pick(k, "List", ROWS, more=[("x", "extra")], screen=screen)) and k.pages[0].split("\n")[-1]
    assert keys("Main") == "arrows change selection   Enter select   x extra   ESC back".ljust(73) + "? help"
    assert keys("App Settings") == "x extra".ljust(73) + "? help" and keys("") == "x extra"


def test_wrapped_keeps_words_and_line_ends():
    assert ui.wrapped("one two\n\nthree-four", 80) == ["one two", "", "three-four"]
    assert ui.wrapped("aaaaaaaaaa bbbbbbbbbb-cccccccccc", 24) == ["aaaaaaaaaa", "bbbbbbbbbb-cccccccccc"]


def test_paint():
    assert ui.paint("x", (15, 0, 1)) == "\x1b[38;2;255;0;17mx\x1b[0m" and ui.paint("", (0, 0, 0), (1, 1, 1)).endswith("\x1b[48;2;17;17;17m")


# ---- where things go in the window
@pytest.mark.parametrize("size", [(80, 24), (81, 25), (200, 60), (40, 12)])
def test_the_title_and_the_rows_are_centered_and_the_keys_are_at_the_bottom_left(size):
    k = Presses(ESC, size=size)
    ui.pick(k, "The Title", [ui.Row("abcd"), ui.Row("ab")], more=[("x", "extra")])
    lines = k.pages[0].split("\n"); width, height = size
    middle = lambda n, text: abs(lines[n].index(text) * 2 + len(text) - width) <= 1
    first = next(n for n, l in enumerate(lines) if "abcd" in l)
    assert len(lines) == height and middle(1, "The Title") and middle(first, " abcd ") and abs(first * 2 + 2 - height) <= 1
    assert lines[first].index("ab") == lines[first + 1].index("ab") and lines[-1] == "x extra"


def test_text_is_never_wider_than_80_and_is_centered():
    k = Presses(ESC, size=(200, 40))
    ui.tell(k, "Title", "some words " * 40)
    lines = [l for l in k.pages[0].split("\n") if "some words" in l]
    assert len(lines) > 4 and max(len(l.strip()) for l in lines) <= 80 and all(55 < len(l) - len(l.lstrip()) < 75 for l in lines)


def test_a_message_and_a_changing_value_do_not_move_the_rows():
    value = iter(["first", "a long value", "short", "short", "short"])
    k = Presses("x", CR, "x", ESC)
    ui.pick(k, "List", lambda: [ui.Row("Row", next(value), error="Not yet")])
    at = [next((n, l.index("Row")) for n, l in enumerate(p.split("\n")) if "Row" in l) for p in k.pages]
    assert len(set(at)) == 1 and "Error: Not yet" in k.pages[2]


@pytest.mark.parametrize("size", [(24, 8), (30, 10), (10, 3)])
def test_a_tiny_window_still_shows_the_cursor(size):
    k = Presses("down", "down", ESC, size=size)
    ui.pick(k, "List", [ui.Row(f"R{n}") for n in range(9)])
    assert len(k.pages) == 3 and (size[1] < 8 or "R2" in k.pages[2])


def test_busy(monkeypatch):
    pages = []
    monkeypatch.setattr(ui.shutil, "get_terminal_size", lambda: (80, 24))
    ui.busy(SimpleNamespace(draw=pages.append), "Searching...", ("ESC", "cancel"))
    lines = plain(pages[0]).split("\n")
    assert len(lines) == 24 and lines[11].strip() == "Searching..." and lines[11].index("S") == 34 and lines[-1] == "ESC cancel"


# ---- too wide: it goes on below
def test_a_line_goes_on_below_with_its_colors():
    assert ui.fold("  one two", 20) == ["  one two"] and ui.fold("  one two three", 15) == ["  one two", "    three"]
    assert ui.fold(f"{ui.RED}one two{ui.OFF} three", 6, 0) == [f"{ui.RED}one{ui.OFF}", f"{ui.RED}two{ui.OFF}", "three"]
    assert ui.fold("abcdefghij", 5, 0) == ["abcd", "efgh", "ij"] and ui.wrapped("x" * 50, 33) == ["x" * 30, "x" * 20]       # nowhere to break: at the edge
    assert plain(ui.fold(f"aaa{ui.INVERT} {ui.OFF}bbb", 4, 0)) == "aaa\n bb\nb"      # the cursor on a space stays


@pytest.mark.parametrize("width", range(3, 30))
def test_nothing_is_lost_and_nothing_is_too_wide(width):
    text = "     Name        C:/a long path/with/several-folders/and some spaces in it"
    for indent in (None, 0, 17): rows = ui.fold(text, width, indent); assert max(map(len, rows)) < width and "".join("".join(rows).split()) == "".join(text.split())


def test_a_long_value_goes_on_under_itself_or_below_its_name():
    k = Presses(ESC, size=(59, 22)); ui.pick(k, "List", [ui.Row("Folder", "x" * 80), ui.Row("Next", "y")])
    lines = [l for l in k.pages[0].split("\n") if l.strip()]; assert lines[1].index("x") == lines[2].index("x") == lines[3].index("y") and (lines[1] + lines[2]).count("x") == 80
    k = Presses(ESC, size=(59, 22)); ui.pick(k, "List", [ui.Row("A long name " * 4, "x" * 30)])
    lines = [l for l in k.pages[0].split("\n") if l.strip()]; assert lines[2].strip() == "x" * 30


# ---- too tall: the arrows scroll
TEXT = "\n".join(f"line {n}." for n in range(40))
first = lambda page: next(l.strip() for l in page.split("\n") if "line" in l)


def test_a_text_to_read_scrolls_from_the_top_to_ok():
    k = Presses("up", "down", "down", "up", "end", "down", "home", *["down"] * 60, CR, size=(59, 22)); ui.tell(k, "Title", TEXT)
    assert [first(p) for p in k.pages[:5]] == ["line 0.", "line 0.", "line 1.", "line 2.", "line 1."]
    assert "▲" not in k.pages[0] and "▼" in k.pages[0] and "▲" in k.pages[5] and "▼" not in k.pages[5] and " OK " in k.pages[5] and k.pages[6] == k.pages[5] and k.pages[7] == k.pages[0]
    assert k.pages[-1] == k.pages[5] and all(len(p.split("\n")) == 22 and "Title" in p for p in k.pages)


def test_enter_works_before_the_end_of_a_text():
    assert ui.pick(Presses(CR, size=(59, 22)), "Title", [ui.Row("OK")], head=TEXT) == (CR, 0)


def test_up_on_the_first_option_goes_into_the_text_and_down_comes_back():
    k = Presses("down", "up", "up", "up", "down", "down", "down", CR, size=(59, 22))
    assert ui.pick(k, "Title", [ui.Row("One"), ui.Row("Two")], head=TEXT) == (CR, 1)
    at = [first(p) for p in k.pages]; assert at[0] == at[1] == at[2] == at[6] == at[7] and at[3] == at[5] and int(at[4][5:-1]) == int(at[0][5:-1]) - 2 and "Two" in k.pages[0], at
    k = Presses(*["up"] * 60, "x", ESC, size=(59, 22)); assert ui.pick(k, "Title", [ui.Row("One"), ui.Row("Two")], head=TEXT) == (ESC, 0) and first(k.pages[-3]) == "line 0."


def test_when_everything_fits_there_are_no_arrows_and_up_goes_around():
    k = Presses("up", CR, size=(59, 22)); assert ui.pick(k, "Title", [ui.Row("One"), ui.Row("Two")], head="short") == (CR, 1) and "▲" not in k.pages[0] and "▼" not in k.pages[0]


def test_a_long_list_says_that_there_is_more():
    k = Presses("end", ESC, size=(59, 22)); ui.pick(k, "List", [ui.Row(f"Row {n}.") for n in range(50)])
    assert "▼" in k.pages[0] and "▲" not in k.pages[0] and "▲" in k.pages[1] and "▼" not in k.pages[1]


# ---- a list to pick from
@pytest.mark.parametrize(("keys", "row"), [([CR], 0), (["down", CR], 1), (["down", "down", "down", CR], 4), (["up", CR], 4), (["up", "down", CR], 0), (["end", CR], 4), (["end", "home", CR], 0), (["x", CR], 0)])
def test_moving_through_a_list(keys, row):
    rows = [ui.Row(r.label, fixed=r.fixed) for r in ROWS]
    assert ui.pick(Presses(*keys), "List", rows) == (CR, row)


def test_the_cursor_starts_where_it_is_told_and_never_on_text():
    assert ui.pick(Presses(CR), "List", ROWS, at=4) == (CR, 4) and ui.pick(Presses(CR), "List", ROWS, at=2) == (CR, 1) and ui.pick(Presses(CR), "List", ROWS, at=99) == (CR, 4)


def test_an_option_that_cannot_be_used_yet():
    k = Presses("down", "down", CR, "up", "x", ESC)
    assert ui.pick(k, "List", ROWS) == (ESC, 1) and "Error: Not yet" in k.pages[3] and "Error: Not yet" in k.pages[4] and "Not yet" not in k.pages[5]


def test_numbers_pick():
    assert ui.pick(Presses("2"), "List", ROWS, numbers=True) == (CR, 1) and ui.pick(Presses("9", "0", ESC), "List", ROWS, numbers=True) == (ESC, 0) and ui.pick(Presses("2", ESC), "List", ROWS) == (ESC, 0)


def test_extra_keys_are_only_for_who_asks():
    assert ui.pick(Presses("down", "del", CR), "List", ROWS) == (CR, 1) and ui.pick(Presses("down", "del", CR), "List", ROWS, use=("del",)) == ("del", 1)


def test_help():
    k = Presses("?", CR, "/", ESC, ESC)
    assert ui.pick(k, "List", ROWS, screen="Main") == (ESC, 0) and "Help: Main" in k.pages[1] and "Help: Main" in k.pages[3] and "? help" in k.pages[0]
    k = Presses("?", ESC)
    assert ui.pick(k, "List", ROWS) == (ESC, 0) and "help" not in k.pages[0]


def test_help_on_a_help_page_is_the_main_help():
    """And Enter or ESC goes back one page. On the main help it does nothing. A help page has no keys at the bottom."""
    k = Presses("?", "?", "?", CR, "/", ESC, ESC, ESC)
    assert ui.pick(k, "List", ROWS, screen="App Settings") == (ESC, 0)
    at = [next((w for w in ("Help: Main", "Help: App Settings") if w in p), "List") for p in k.pages]
    assert at == ["List", "Help: App Settings", "Help: Main", "Help: Main", "Help: App Settings", "Help: Main", "Help: App Settings", "List"]
    assert all(not p.split("\n")[-1].strip() for p, w in zip(k.pages, at) if w != "List")


# ---- headers that open and close
GROUPS = [ui.Row("Fruit", header=True), ui.Row("Apple", "red"), ui.Row("Pear", error="Not ripe"), ui.Row("Tools", header=True), ui.Row("Saw", "sharp")]


def test_headers_start_closed_and_enter_opens_and_closes_them():
    k = Presses("x", CR, CR, ESC)
    assert ui.pick(k, "List", GROUPS) == (ESC, 0)
    assert "Fruit ►" in k.pages[0] and "Tools ►" in k.pages[0] and "Apple" not in k.pages[0] and "Saw" not in k.pages[0]
    assert "Fruit ▼" in k.pages[2] and "Apple" in k.pages[2] and "Tools ►" in k.pages[2] and "Saw" not in k.pages[2] and k.pages[3] == k.pages[0]


def test_rows_under_a_header_are_indented_and_opening_does_not_move_the_list_sideways():
    k = Presses(CR, ESC)
    ui.pick(k, "List", GROUPS)
    left = lambda page, word: next(l.index(word) for l in page.split("\n") if word in l)
    assert left(k.pages[1], "Apple") == left(k.pages[1], "Fruit") + 3 and left(k.pages[0], "Fruit") == left(k.pages[1], "Fruit")


@pytest.mark.parametrize(("keys", "row"), [
    ([CR, "down", CR], 1), (["down", CR, "down", CR], 4), ([CR, "down", "down", "down", CR, "down", CR], 4), (["up", CR, "down", CR], 4),
    ([CR, "end", CR, "end", CR], 4), ([CR, "down", "home", "down", CR], 1)])
def test_the_cursor_skips_what_is_under_a_closed_header(keys, row):
    assert ui.pick(Presses(*keys), "List", GROUPS) == (CR, row)


def test_a_header_only_knows_enter_and_escape():
    k = Presses("del", CR, "down", "del")
    assert ui.pick(k, "List", GROUPS, use=("del",)) == ("del", 1)


def test_an_option_under_a_header_that_cannot_be_used_yet():
    k = Presses(CR, "down", "down", CR, ESC)
    assert ui.pick(k, "List", GROUPS) == (ESC, 2) and "Error: Not ripe" in k.pages[-1]


def test_open_headers_stay_open_for_who_keeps_them():
    opened = set()
    ui.pick(Presses(CR, "down", CR), "List", GROUPS, opened=opened)
    k = Presses(ESC)
    assert opened == {"Fruit"} and ui.pick(k, "List", GROUPS, at=1, opened=opened) == (ESC, 1) and "Apple" in k.pages[0]
    k = Presses(ESC)
    assert ui.pick(k, "List", GROUPS, at=1) == (ESC, 0) and "Apple" not in k.pages[0]      # closed again: the cursor is on the header


def test_a_long_list_with_headers_keeps_the_cursor_in_view():
    rows = [ui.Row("First", header=True), *(ui.Row(f"Row {n}.") for n in range(50)), ui.Row("Second", header=True), *(ui.Row(f"Line {n}.") for n in range(50))]
    k = Presses("down", CR, *["down"] * 30, ESC, size=(80, 14))
    assert ui.pick(k, "List", rows) == (ESC, 81) and "Line 29." in k.pages[-1] and "Row 0." not in k.pages[-1]


def test_a_long_list_shows_the_part_around_the_cursor():
    rows = [ui.Row(f"Row {n}.") for n in range(100)]
    k = Presses(*["down"] * 50, "end", ESC, size=(80, 20))
    ui.pick(k, "List", rows, more=[("x", "extra")])
    assert "Row 0." in k.pages[0] and "Row 50." not in k.pages[0] and "Row 50." in k.pages[50] and "Row 0." not in k.pages[50] and "Row 99." in k.pages[51]
    assert all(p.count("\n") < 20 and "x extra" in p for p in k.pages)


def test_rows_and_text_that_change_by_themselves():
    n = iter(range(100))
    k = Presses("x", ESC)
    ui.pick(k, "List", lambda: [ui.Row("Row", str(next(n)))], head=lambda: "still going", more=lambda at: [("del", f"deletes {at}")])
    assert k.pages[0] != k.pages[1] and "still going" in k.pages[0] and "del deletes 0" in k.pages[0]


def test_drop_down_and_sure():
    assert ui.drop_down(Presses("down", CR), "Pick", ["a", ("b", "note")]) == 1 and ui.drop_down(Presses(ESC), "Pick", ["a"]) is None
    assert ui.sure(Presses("down", CR), "Sure?", "Really?", "Yes") and not ui.sure(Presses(CR), "Sure?", "Really?", "Yes") and not ui.sure(Presses("down", ESC), "Sure?", "Really?", "Yes")


# ---- text fields
@pytest.mark.parametrize(("keys", "text"), [
    ([CR], "abc"), ([ESC], "abc"), (["d", CR], "abcd"), (["\b", CR], "ab"), (["home", "\b", "del", CR], "bc"), (["left", "x", CR], "abxc"), (["home", "right", "x", "end", "y", CR], "axbcy"),
    (["right", "del", "left", "left", "left", "left", "x", CR], "xabc"), (["up", "\t", CR], "abc"), ([" ", " ", CR], "abc")])
def test_type_text(keys, text):
    assert ui.type_text(Presses(*keys), "Name", "What is it called?", "abc") == text


def test_a_text_that_is_longer_than_the_window():
    k = Presses("home", CR, size=(30, 24))
    ui.type_text(k, "Name", "What?", "start" + "x" * 50 + "end")
    assert "end" in k.pages[0] and "start" not in k.pages[0] and "start" in k.pages[1] and max(map(len, "\n".join(k.pages).split("\n"))) < 30


@pytest.mark.parametrize(("keys", "text"), [
    ([], "one\nthree"), ([CR, "x"], "one\nthree\nx"), (["up", "x"], "onex\nthree"), (["home", "\b"], "onethree"), (["home", "up", "end", "del"], "onethree"),
    (["up", "up", "home", "down", "x"], "one\nxthree"), (["home", "right", "right", "up", "x", "down", "y"], "onxe\nthryee"), (["down", "left", "del"], "one\nthre")])
def test_a_text_of_several_lines(keys, text):
    now = "one\nthree", 9
    for k in keys: now = ui.type_key(*now, k)
    assert now[0] == text


def test_a_text_field_without_a_question():
    k = Presses(CR)
    ui.type_text(k, "Name", "", "abc")
    assert [l.strip() for l in k.pages[0].split("\n") if l.strip()] == ["Name", "> abc"]


# ---- files and folders
def test_a_path_from_the_systems_picker(monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "system_picker", lambda title, kind, start: str(tmp_path))
    assert ui.pick_path(None, "Folder", "folder") == tmp_path
    monkeypatch.setattr(ui, "system_picker", lambda title, kind, start: "")
    assert ui.pick_path(None, "Folder", "folder") is None


def test_a_path_that_is_typed(monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "system_picker", lambda title, kind, start: None)
    file = tmp_path / "a.txt"
    file.write_text("x")
    typed = lambda kind, text, *more: ui.pick_path(Presses(*text, CR, *more), "File", kind)
    assert typed(ui.TEXTS, f'"{file}"') == file and typed("folder", str(tmp_path)) == tmp_path and typed(ui.TEXTS, "") is None
    k = Presses(*str(file), CR, CR)
    assert ui.pick_path(k, "Folder", "folder") is None and "There is no such folder" in k.pages[-1]
    assert typed(ui.TEXTS, str(tmp_path), CR) is None


@pytest.mark.parametrize(("outcome", "worked"), [(0, True), (1, False), (subprocess.TimeoutExpired("open", 3), True), (OSError("no such program"), False)])
def test_view_on_a_mac(monkeypatch, tmp_path, outcome, worked):
    def program(cmd, **more):
        if isinstance(outcome, OSError): raise outcome
        def wait(seconds):
            if isinstance(outcome, Exception): raise outcome
            return outcome
        return SimpleNamespace(wait=wait)
    monkeypatch.setattr(ui, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(ui.subprocess, "Popen", program)
    assert ui.view(tmp_path / "a.png") == worked


# ---- the window and the keyboard
@pytest.mark.parametrize(("size", "small"), [((59, 22), False), ((58, 22), True), ((59, 21), True), ((8, 2), True), ((120, 30), False)])
def test_a_window_that_is_too_small(monkeypatch, capsys, size, small):
    """It only says so, in red in the middle, and no key does anything."""
    monkeypatch.setattr(ui.shutil, "get_terminal_size", lambda: ui.os.terminal_size(size))
    k = ui.Keys(); k.shown = None; monkeypatch.setattr(k, "read", lambda: "x"); k.draw(["the page"]); out = capsys.readouterr().out
    assert k.get() == ("" if small else "x") and ("the page" in out) != small and (ui.RED in out) == small
    if size == (58, 22): lines = plain([out]).replace("\x1b[H", "").replace("\x1b[K", "").split("\r\n"); assert "TOO SMALL" in lines[10] and lines[10].index("T") == 24


def test_a_page_is_only_written_when_it_is_new(monkeypatch, capsys):
    k = ui.Keys()
    k.shown = None
    k.draw(["one"])
    assert "one" in capsys.readouterr().out
    k.draw(["one"])
    assert capsys.readouterr().out == ""
    k.draw(["two"])
    assert "two" in capsys.readouterr().out


def test_wait_draws_until_a_key_comes_and_ctrl_c_is_escape(monkeypatch, capsys):
    k = ui.Keys()
    k.shown, keys, pages = None, [None, None, "\x03"], []
    monkeypatch.setattr(k, "get", lambda: keys.pop(0))
    assert k.wait(lambda w, h: pages.append((w, h)) or ["page"]) == ESC and len(pages) == 3


@pytest.mark.parametrize(("typed", "keys"), [("a", ["a"]), ("\x1b[A", ["up"]), ("\x1b[1;2D", ["shift+left"]), ("\x1b", [ESC]), ("\x7f", ["\b"]), ("ab\n", ["a", "b", CR]), ("\x1b[999~", [""]), ("é", ["é"])])
def test_keys_on_a_mac(monkeypatch, typed, keys):
    left = [typed.encode()]
    monkeypatch.setattr(ui, "os", SimpleNamespace(name="posix", read=lambda file, size: left.pop(0)))
    monkeypatch.setattr(select, "select", lambda *a: ([0] if left else [], [], []))
    k = ui.Keys()
    k.waiting, got = [], []
    while (key := k.get()) is not None: got.append(key)
    assert got == keys


@pytest.mark.skipif(sys.platform != "win32", reason="the console of Windows")
def test_keys_on_windows(monkeypatch):
    """What the console says, for: a, shift and the left arrow, a key that goes up again, b held for two, and something that is no key."""
    events = [(1, 1, 1, 65, "a", 0), (1, 1, 1, 0x25, "\0", 0x10), (1, 0, 1, 65, "a", 0), (1, 1, 2, 66, "b", 0), (2, 0, 0, 0, "\0", 0)]
    k = ui.Keys()
    def count(handle, n): n.value = len(events)
    def read(handle, e, size, n): e.kind, e.down, e.repeat, e.code, e.char, e.shift = events.pop(0)
    k.c = SimpleNamespace(c_ulong=lambda: SimpleNamespace(value=0), byref=lambda x: x)
    k.k, k.hin, k.Key, k.waiting = SimpleNamespace(GetNumberOfConsoleInputEvents=count, ReadConsoleInputW=read), 0, SimpleNamespace, []
    got = []
    while (key := k.get()) is not None: got.append(key)
    assert got == ["a", "shift+left", "b", "b"]


@pytest.mark.skipif(sys.platform != "win32", reason="the console of Windows")
@pytest.mark.parametrize(("char", "held", "key"), [("\x1a", 0x8, "\x1a"), ("\x1a", 0x18, "\x19"), ("\x1a", 0x14, "\x19"), ("\0", 0x18, "\x19"), ("\x1a", 0x98, "\x19"), ("Z", 0x10, "Z"), ("z", 0, "z")])
def test_ctrl_shift_z_comes_in_as_ctrl_y(char, held, key):
    """So it is Redo everywhere. held: 0x10 is SHIFT, 0x8 and 0x4 are the two CTRL keys, 0x80 is Caps Lock."""
    k, events = ui.Keys(), [(1, 1, 1, 0x5A, char, held)]
    def count(handle, n): n.value = len(events)
    def read(handle, e, size, n): e.kind, e.down, e.repeat, e.code, e.char, e.shift = events.pop()
    k.c = SimpleNamespace(c_ulong=lambda: SimpleNamespace(value=0), byref=lambda x: x)
    k.k, k.hin, k.Key, k.waiting = SimpleNamespace(GetNumberOfConsoleInputEvents=count, ReadConsoleInputW=read), 0, SimpleNamespace, []
    assert k.get() == key


def test_the_main_help_shows_the_keys_for_redo():
    """A Mac terminal sends the same for CTRL+Z with and without SHIFT, so there it isn't offered."""
    assert ("CTRL+Y or CTRL+SHIFT+Z: Redo" if sys.platform == "win32" else "CTRL+Y: Redo") in ui.HELP["Main"]


def test_a_blank_line_has_no_number():
    """The numbers go on after it, and the keys go by them."""
    rows = [ui.Row("One"), ui.Row("Two"), ui.Row("", fixed=True), ui.Row("Three")]; k = Presses("3")
    assert ui.pick(k, "List", rows, numbers=True) == (CR, 3) and ui.pick(Presses("4", ESC), "List", rows, numbers=True) == (ESC, 0)


def test_only_characters_that_the_window_can_show():
    """The font of the window that EZ-Karaoke.exe opens, Consolas, has no ▶ and no ◆: they can turn into a box. ► and ♦ are in it. The finished files draw their own ◆."""
    for name in ("ui.py", "app.py", "editor.py"): assert not set("▶◆") & set((package.ROOT / "ez_karaoke" / name).read_text(encoding="utf-8")), name
