"""The parts every screen is made of: keys, lists, text fields and file pickers."""
import itertools, os, re, shutil, subprocess, sys, textwrap, time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .helps import HELP

RED, GREEN, WHITE, YELLOW, DIM, INVERT, BOLD, OFF = "\x1b[91m", "\x1b[92m", "\x1b[97m", "\x1b[93m", "\x1b[90m", "\x1b[7m", "\x1b[1m", "\x1b[0m"
CHOSEN = "\x1b[30;103m"      # black on yellow
ALARM = "\x1b[1;97;41m"      # bold white on red: only for a warning that must not be missed
TEXT_WIDTH = 80              # text to read is never wider than this, however wide the window is
FIELD_WIDTH = 40             # a text field takes at least this much room, so it stays in place while you type
SMALLEST = 59, 22            # the smallest window that everything has to work in, in columns and rows. The main menu fills all of it
INDENT = "   "               # in front of the rows under a header


def clean_page():
    """An empty page to print on, apart from the ordinary window: that still has whatever was printed there before."""
    sys.stdout.write("\x1b[?1049h\x1b[2J\x1b[H"); sys.stdout.flush()


def paint(text, color, back=None):
    """Text in a color of 0 to 15 for red, green and blue."""
    # times 17 turns a level of 0 to 15 into 0 to 255; 38;2 sets the color of the text, 48;2 the one behind it
    return "\x1b[38;2;{};{};{}m".format(*(17 * n for n in color)) + ("\x1b[48;2;{};{};{}m".format(*(17 * n for n in back)) if back else "") + (text + OFF if text else "")


def fit(lines, width, height):
    """Cut every line to the window, not counting color codes."""
    out = []
    for l in lines[:height]:
        n, cut = 0, ""
        for part in re.split(r"(\x1b\[[\d;]+m)", l):
            if part.startswith("\x1b"): cut += part
            else:
                cut += part[:max(0, width - 1 - n)]; n += len(part)
        out.append(cut + OFF)
    return out


def seen(line):
    """How many characters of a line show: all but its color codes."""
    return len(re.sub(r"\x1b\[[\d;]+m", "", line))


def fold(line, width, indent=None):
    """One line as the rows it takes in a window this wide, with its colors: broken at a space, or anywhere if there is none, as in the path of a folder.
    indent: where the next rows start, such as right under the value of a setting. None: a bit further in than the line itself."""
    if seen(line) < width: return [line]
    chars, style = [], ""                               # each character with the color codes that are on there
    for part in re.split(r"(\x1b\[[\d;]+m)", line):
        if part.startswith("\x1b"): style = "" if part == OFF else style + part
        else: chars += [(style, c) for c in part]
    first = next((i for i, (_, c) in enumerate(chars) if c != " "), 0)
    indent = min(first + 2 if indent is None else indent, max(0, width - 10))
    out, low = [], max(first, indent)                   # not broken at a space before low: that is what lines the first row up
    while chars:
        end = len(chars) if len(chars) < width else next((i for i in range(width - 1, low, -1) if chars[i][1] == " "), width - 1)
        row, chars = chars[:end], chars[end:]
        while chars and chars[0][1] == " " and INVERT not in chars[0][0]: chars.pop(0)       # but the cursor stays, on a space too
        out.append("".join(f"{s}{''.join(c for _, c in run)}{OFF if s else ''}" for s, run in itertools.groupby(row, key=lambda x: x[0])))
        if chars: chars = [("", " ")] * indent + chars; low = indent
    return out


def beside(name, value, column, width):
    """A name with its value next to it, as rows. column: where the value starts in name, which is as long as that already.
    A value that doesn't fit goes on right under itself, or if there is little room there, all of it goes below the name."""
    if not value or seen(name + value) < width: return [name + value]
    if width - column > 20: return fold(name + value, width, column)
    return [*fold(name.rstrip(" "), width), *fold(" " * (len(INDENT) + 1) + value, width, len(INDENT) + 1)]


def cut(lines, room, a):
    """The part of these lines that fits in this many rows, from line a on or as near to that as there are lines for. Returns (that part, where it starts)."""
    a = max(0, min(a, len(lines) - room)); return lines[a:a + room], a


def more(width, up):
    """The row that says there is more above or below."""
    return centered([f"{DIM}{'▲' if up else '▼'}{OFF}"], width)[0]


def small(size):
    """Is this window too small to work in?"""
    return size[0] < SMALLEST[0] or size[1] < SMALLEST[1]


def key_list(width, *pairs):
    """The keys at the bottom, on as many rows as the window needs, never cutting one off. "? help" goes at the right end of the last row."""
    rows, used = [[]], 0
    for k, v in pairs:
        if k == "?": continue
        size = len(k) + 1 + len(v) + 3
        # size has the 3 spaces to the next key in it, which the last key on a row doesn't need: hence - 3
        if rows[-1] and used + size - 3 > width - 1: rows.append([]); used = 0
        rows[-1].append(f"{YELLOW}{k}{OFF} {v}"); used += size
    out = ["   ".join(r) for r in rows]
    for k, v in pairs:
        if k != "?": continue
        left = width - 1 - len(k) - 1 - len(v)              # where it starts
        if used > left: out.append(""); used = 0            # no room for it on the last row
        out[-1] += " " * (left - max(0, used - 3)) + f"{YELLOW}{k}{OFF} {v}"
    return out


def key_groups(width, *groups):
    """The keys at the bottom in groups, each on a row of its own with its name in front. groups: (name, *pairs for key_list()). What doesn't fit goes on below, in line with the first key."""
    out = []
    for name, *pairs in groups:
        first, *more = key_list(width - len(name) - 2, *pairs)
        out += [f"{BOLD}{name}:{OFF} {first}", *(" " * (len(name) + 2) + row for row in more)]
    return out


def centered(lines, width, least=0):
    """These lines in the middle of a window this wide, as one block: they keep their left edges in line. least: how wide the block is at least."""
    wide = max([least, *map(seen, lines)])
    left = " " * ((width - wide) // 2)          # nothing when it is wider than the window
    return [left + l if l else l for l in lines]


def page(width, height, title, body, keys, head=(), message=(), at=0, banner=(), view=None):
    """A whole page, as high as the window: the title at the top, the head and the body in the middle, and the keys at the bottom left.
    All but the title is lines that are in place from left to right already, see centered(). keys: pairs for key_list().
    at: the line of the body that has the cursor. When not all of the head and the body fits, it shows the lines around that one, and an arrow where there is more.
    view: a dict that this page keeps from one time to the next. "a": the line to show first, or None to follow the cursor. The page puts in "shown", the line
    that is first now, "follow", the one that would be if it followed the cursor, "head" and "room", how many lines the head takes and how many show, and "most", the last one that can be: 0 when everything fits.
    The message goes right below the body, which doesn't move for it unless there is no room.
    banner: lines to show instead of the title, in a window that has room for all of them and the rest of the page."""
    top = ["", *(l for row in fold(f"{BOLD}{title}{OFF}", width, 0) for l in centered([row], width)), ""]; foot = ["", *key_list(width, *keys)]
    head = [*head, ""] if head else []; message = ["", *message] if message else []
    if banner and max(map(seen, banner)) < width and len(banner) + 2 + len(head) + len(body) + len(message) + len(foot) <= height:
        top = ["", *centered(banner, width), ""]
    # the cursor stays in the middle until the start or end shows
    lines = [*head, *body]; room = max(1, height - len(top) - len(message) - len(foot)); _, follow = cut(lines, room, len(head) + at - room // 2)
    view = {} if view is None else view; middle, a = cut(lines, room, follow if view.get("a") is None else view["a"])
    view.update(head=len(head), room=room, shown=a, follow=follow, most=max(0, len(lines) - room))
    if a: top[-1] = more(width, True)
    if a < view["most"]: (message or foot)[0] = more(width, False)      # in the empty row that is there already
    start = (height - len(middle)) // 2; middle += message
    start = max(len(top), min(start, height - len(foot) - len(middle)))
    return top + [""] * (start - len(top)) + middle + [""] * (height - start - len(middle) - len(foot)) + foot


def volume_bar(volume):
    """The volume, 0 to 100, as a slider drawn in text: 20 places, one for each step of the arrow keys, with the percentage after it."""
    left = round(volume / 5)            # one step of the arrow keys is one place
    return "-" * left + "[]" + "-" * (20 - left) + f" {volume:g}%"


def volume_step(volume, k):
    """The volume after left or right: the next step of 5 down or up."""
    return max(0, min(100, 5 * round(volume / 5) + (5 if k == "right" else -5)))


def busy(keys, text, *pairs):
    """Show this in the middle of the window while the app is at work. pairs: the keys that do something meanwhile."""
    width, height = shutil.get_terminal_size()
    keys.draw(fit(page(width, height, "", centered(wrapped(text, min(width, TEXT_WIDTH)), width), pairs), width, height))


class Keys:
    """One key at a time without waiting. Arrow keys and such come back as names."""
    WIN = {0x26: "up", 0x28: "down", 0x25: "left", 0x27: "right", 0x24: "home", 0x23: "end", 0x2E: "del",
           0xB0: "media next", 0xB1: "media previous", 0xB2: "media stop", 0xB3: "media play"}
    SEQ = {"[A": "up", "[B": "down", "[D": "left", "[C": "right", "[H": "home", "[F": "end", "[3~": "del", "[1;2D": "shift+left", "[1;2C": "shift+right"}

    def __enter__(self):
        """Take over the keyboard and the window: keys come one at a time and CTRL+C is a key like any other, on a page of its own with no cursor.
        On Windows the keys are read straight from the console. __exit__ puts it all back."""
        if os.name == "nt":
            # Straight from the console: msvcrt splits arrow keys in two and cannot tell the first half from a typed "à"
            import ctypes as c
            class Key(c.Structure):
                """One event from the Windows console, laid out as Windows gives it. kind 1 is a key:
                whether it went down, how often it repeated, which key, the character it types, and whether shift and such were held."""
                _fields_ = [("kind", c.c_ushort), ("down", c.c_int), ("repeat", c.c_ushort), ("code", c.c_ushort),
                            ("scan", c.c_ushort), ("char", c.c_wchar), ("shift", c.c_uint)]
            self.c, self.Key, self.k, self.waiting = c, Key, c.WinDLL("kernel32"), []
            self.k.GetStdHandle.restype = c.c_void_p
            # the console's input and output: Windows knows them as -10 and -11
            self.hin, hout = c.c_void_p(self.k.GetStdHandle(-10)), c.c_void_p(self.k.GetStdHandle(-11))
            self.mode, mode = c.c_ulong(), c.c_ulong()
            self.k.GetConsoleMode(self.hin, c.byref(self.mode))
            self.k.SetConsoleMode(self.hin, self.mode.value & ~0x0201)       # CTRL+C is a key; arrows are not codes
            if self.k.GetConsoleMode(hout, c.byref(mode)): self.k.SetConsoleMode(hout, mode.value | 4)     # colors in old consoles
        else:
            import termios, tty
            self.old, self.waiting = termios.tcgetattr(0), []; tty.setraw(0)
        sys.stdout.write("\x1b[?1049h\x1b[?25l"); sys.stdout.flush()        # own page, no cursor
        self.shown = None
        return self

    def __exit__(self, *_):
        """Give the keyboard and the window back as they were: the cursor, the ordinary page and the old key settings."""
        sys.stdout.write("\x1b[?25h\x1b[?1049l"); sys.stdout.flush()
        if os.name == "nt":
            self.k.SetConsoleMode(self.hin, self.mode)
        else:
            import termios
            termios.tcsetattr(0, termios.TCSADRAIN, self.old)

    @contextmanager
    def away(self):
        """An empty page and ordinary keys, for programs that print what they are doing."""
        self.__exit__(); clean_page()
        try: yield
        finally:
            self.__enter__()
            while self.get() is not None: pass          # keys pressed while nothing was listening

    def draw(self, lines):
        """Put these lines in the window, if they are new."""
        size = shutil.get_terminal_size()
        if small(size): lines = fit([""] * ((size.lines - 1) // 2) + centered([f"{RED}{BOLD}TOO SMALL{OFF}"], size.columns), size.columns, size.lines)
        if (lines, size) != self.shown:
            # written over the old page from the top left: [K wipes the rest of each row, and [J everything below the last.
            # No line end after the last one: in the bottom row that would move the whole page up
            sys.stdout.write("\x1b[H" + "\r\n".join(l + "\x1b[K" for l in lines) + "\x1b[J"); sys.stdout.flush()
            self.shown = (lines, size)

    def wait(self, draw):
        """The next key. draw(width, height) gives the page to show until then."""
        while True:
            size = shutil.get_terminal_size()
            self.draw(fit(draw(size.columns, size.lines), size.columns, size.lines))
            k = self.get()
            if k: return {"\x03": "\x1b"}.get(k, k)
            time.sleep(0.015)

    def get(self):
        """The next key that was pressed, without waiting: None if there is none. Arrow keys and such come back as names like 'up' or 'shift+left'.
        An empty text stands for something to be skipped: a key it doesn't know, or any key while the window is too small to see what it does."""
        k = self.read(); return "" if k and small(shutil.get_terminal_size()) else k

    def read(self):
        """get(), whatever the size of the window."""
        if os.name == "nt":
            n = self.c.c_ulong()
            while not self.waiting:
                self.k.GetNumberOfConsoleInputEvents(self.hin, self.c.byref(n))
                if not n.value: return None
                e = self.Key()
                self.k.ReadConsoleInputW(self.hin, self.c.byref(e), 1, self.c.byref(n))
                if e.kind == 1 and (e.down or e.code == 0x12 and e.char != "\0"):        # 0x12: Alt+number characters
                    name = self.WIN.get(e.code) if e.char == "\0" else e.char
                    if e.shift & 0x10 and name in ("left", "right"): name = "shift+" + name
                    if e.code == 0x5A and e.shift & 0x10 and e.shift & 0xC: name = "\x19"       # CTRL+SHIFT+Z is another CTRL+Y: Redo
                    self.waiting += [name] * max(1, e.repeat) if name else []
            return self.waiting.pop(0)
        import select
        if not self.waiting:
            if not select.select([0], [], [], 0)[0]: return None
            s = os.read(0, 1024).decode("utf-8", "ignore")      # more than one key when something is pasted
            if len(s) > 1 and s[0] == "\x1b": return self.SEQ.get(s[1:], "")
            self.waiting += [{"\x7f": "\b", "\n": "\r"}.get(c, c) for c in s]
        return self.waiting.pop(0) if self.waiting else ""


# --------------------------------------------------------------------- screens

@dataclass
class Row:
    """One option of a list. error: why it cannot be used yet; it is gray, and says so when selected. fixed: just a line of text, which the cursor skips.
    header: the rows below it, up to the next header or the next one that is outside, only show while it is open. Enter opens and closes it. color: of the label."""
    label: str
    value: str = ""
    error: str = ""
    done: bool = False
    fixed: bool = False
    header: bool = False
    outside: bool = False
    color: str = ""


def wrapped(text, width):
    """Text as lines that fit a window this wide, with room for the margin. Its own line breaks stay, and no word is broken, not even at a hyphen,
    unless it is wider than the window by itself, such as the path of a folder."""
    return [l for part in str(text).split("\n") for l in (textwrap.wrap(part, max(20, width - 3), break_on_hyphens=False) or [""])]


def pick(keys, title, rows, at=0, head="", message="", numbers=False, more=(), use=(), screen="", opened=None, wide=0, column=0, banner=(), touched=False):
    """A list to pick from. Returns (key, which): the key is "\\r" (picked), "\\x1b" (one step back), or one from use, such as "del" or "left".
    head: text above the list, or a function that gives it, for text that changes by itself. rows can be a function too. It may put new ones on top later: the cursor goes to the first of those if no key was pressed yet, and else stays where it was. touched: a key was pressed before, on this same list. more: what to say about the extra keys; a function if it depends on where the cursor is.
    screen: which text of helps.py "?" shows; without one, there is no "?". "/" does the same, unless it is in use.
    wide: how much room the rows take at least, for a list whose rows change. column: the same for the names alone, so that the values next to them stay in line.
    banner: lines to show instead of the title when there is room, see page().
    opened: for a list with headers, a set that keeps the names of the open ones. A screen that shows its list again after every change makes one when it starts, so that they stay open until it is left. pick() opens and closes headers itself and never returns one."""
    opened = set() if opened is None else opened
    live = rows if callable(rows) else None
    if live: rows = live()
    counted = [i for i, r in enumerate(rows) if not r.fixed]                # the rows that get a number: a line of text has none
    view = {"a": 0 if len(counted) == 1 else None}        # one option: it's a text to read, from the start
    def over(i):
        """The header that this row is under, or None. A header is under nothing."""
        if rows[i].header or rows[i].outside: return None
        above = next((r for r in reversed(rows[:i]) if r.header or r.outside), None); return above if above and above.header else None
    def hidden(i):
        """Whether this row is under a closed header."""
        return bool(over(i)) and over(i).label not in opened
    def land(at, by):
        """The row the cursor ends up on from here: this one, or the next one in the direction of by (1 or -1) that shows and isn't just a line of text.
        Goes around at the ends."""
        while rows[at].fixed or hidden(at): at = (at + by) % len(rows)
        return at
    at = land(max(0, min(at, len(rows) - 1)), -1)
    widest = [0, wide]
    def draw(width, height):
        """The page: title, head, the rows with the cursor's one highlighted, the message and the keys.
        Rows from a function are asked for again each time."""
        nonlocal rows, at, counted
        if live:
            new = live(); more_rows = len(new) - len(rows); rows = new
            if more_rows: at = at + more_rows if touched else 0; counted = [i for i, r in enumerate(rows) if not r.fixed]
        room = max(column, *(len(r.label) for r in rows if not r.fixed and not r.header), 0) + 3
        text = lambda t: centered([l.rstrip() for l in wrapped(t, min(width, TEXT_WIDTH))], width) if t else []
        body = []
        for i, r in enumerate(rows):
            inside = INDENT if over(i) else ""
            if r.fixed: body.append(fold(f"{inside} {r.label}".rstrip(), width)); continue
            if r.header: body.append(fold(f"{INVERT if i == at else ''} {BOLD}{r.label} {'▼' if r.label in opened else '►'} {OFF}", width)); continue
            mark = r.color + (INVERT if i == at else DIM if r.error else "")
            number = f"{counted.index(i) + 1}. " if numbers else ""
            body.append(beside(f"{inside}{mark} {number}{r.label} {OFF}{' ' * (room - len(r.label)) if r.value or r.done else ''}",
                               (f"{GREEN}done{OFF}   " if r.done else "") + (f"{DIM if r.error else ''}{r.value}{OFF}" if r.value else ""), len(f"{inside} {number} ") + room, width))
        # the widest the rows have been in this window, those under a closed header too: a value that changes, or a header that opens, doesn't move the list from side to side
        widest[:] = width, max([wide, widest[1] * (widest[0] == width), *(seen(l) for r in body for l in r)])
        shows = [i for i in range(len(rows)) if not hidden(i)]; starts = {i: sum(len(body[j]) for j in shows if j < i) for i in shows}; line = starts[at]; view["starts"] = starts; body = [l for i in shows for l in body[i]]
        # only the Main Menu explains the keys that work the same everywhere
        main = screen == "Main"
        pairs = [*((("arrows", "change selection"), ("Enter", "select")) if main else ()), *(more(at) if callable(more) else more), *((("ESC", "back"),) if main else ()), *((("?", "help"),) if screen else ())]
        return page(width, height, title, centered(body, width, widest[1]), pairs, text(head() if callable(head) else head), text(message), line, banner, view)
    def scroll(k):
        """The text and the options are one long page. Did this key only move that? With one option all of them do. With more, Up on the first one goes on
        into the text above it, if some of that is hidden, and Down comes back."""
        a, most = view.get("shown", 0), view.get("most", 0); options = [i for i, r in enumerate(rows) if not r.fixed and not hidden(i)]
        if len(options) == 1: view["a"] = {"up": max(0, a - 1), "down": min(most, a + 1), "home": 0, "end": most}[k]; return True
        to = next((i for i in (options if k == "down" else options[::-1]) if (i > at if k == "down" else i < at)), None) if k in ("up", "down") else None
        if to is not None and any(rows[i].fixed and not hidden(i) for i in range(min(at, to) + 1, max(at, to))):       # text between two options: go through it before the cursor jumps over it
            line = view["starts"][to] + view["head"]
            if not a <= line < a + view["room"]: view["a"] = a + (1 if k == "down" else -1); return True
            view["a"] = None; return False
        if k == "up" and at == options[0] and (a or view["a"] is not None): view["a"] = max(0, a - 1); return True
        if k == "down" and view["a"] is not None: view["a"] = a + 1 if a + 1 < view["follow"] else None; return True
        view["a"] = None; return False
    while True:
        k = keys.wait(draw); touched = True; message = message if k in ("up", "down") else ""
        if k in ("up", "down", "home", "end") and scroll(k): continue
        if k == "up": at = land((at - 1) % len(rows), -1)
        elif k == "down": at = land((at + 1) % len(rows), 1)
        elif k == "home": at = land(0, 1)
        elif k == "end": at = land(len(rows) - 1, -1)
        elif numbers and k.isdecimal() and 0 < int(k) <= len(counted): at = counted[int(k) - 1]; k = "\r"
        if screen and k in ("?", "/") and k not in use: show_help(keys, screen); continue
        if rows[at].header and k != "\x1b":
            if k == "\r": opened ^= {rows[at].label}
            continue
        if k == "\r" and rows[at].error: message = f"{RED}Error:{OFF} {rows[at].error}"
        elif k in ("\r", "\x1b") or k in use: return k, at


def either(options, chosen):
    """The value of an option with two or three choices: all side by side, the chosen one highlighted. Not in the cursor's color, so the two cannot be mixed up."""
    return " / ".join(f"{CHOSEN}{o}{OFF}" if i == chosen else o for i, o in enumerate(options))


def drop_down(keys, title, options, now=None, head="", screen=""):
    """Pick one of these. Returns its number, or None: ESC changes nothing. options: text, or (text, note)."""
    rows = [Row(o) if isinstance(o, str) else Row(*o) for o in options]
    k, i = pick(keys, title, rows, now or 0, head, screen=screen)
    return i if k == "\r" else None


def tell(keys, title, text, message=""):
    """Something to read."""
    pick(keys, title, [Row("OK")], head=text, message=message)


def show_help(keys, screen):
    """The help page of a screen, until Enter or ESC. "?" on it opens the main help, which comes back here."""
    while pick(keys, f"Help: {screen}", [Row("OK")], head=HELP[screen], use=("?", "/"))[0] in ("?", "/"):
        if screen != "Main": show_help(keys, "Main")


def fail(keys, text):
    """Something went wrong: the text to read, under a red Error."""
    tell(keys, f"{RED}Error{OFF}", text)


def sure(keys, title, text, yes, no="No, go back"):
    """Are you sure? No comes first."""
    return pick(keys, f"{RED}{title}{OFF}", [Row(no), Row(yes)], head=text) == ("\r", 1)


def type_text(keys, title, question, text=""):
    """A text field. Enter and ESC both keep what is there."""
    at = len(text)
    def draw(width, height):
        """The page: title, question, and the text with the cursor on it. Text too long for the window slides along so the cursor stays in view."""
        room = max(10, width - 8); start = max(0, at - room + 1); shown = (text + " ")[start:start + room]; a = at - start
        above = [*wrapped(question, min(width, TEXT_WIDTH)), ""] if question else []
        return page(width, height, title, centered([*above, f"> {shown[:a]}{INVERT}{shown[a:a + 1]}{OFF}{shown[a + 1:]}"], width, FIELD_WIDTH), [], at=len(above))
    while True:
        k = keys.wait(draw)
        if k in ("\r", "\x1b"): return text.strip()
        if k == "\b":
            if at: text = text[:at - 1] + text[at:]; at -= 1
        elif k == "del": text = text[:at] + text[at + 1:]
        elif k == "left": at = max(0, at - 1)
        elif k == "right": at = min(len(text), at + 1)
        elif k == "home": at = 0
        elif k == "end": at = len(text)
        elif len(k) == 1 and k.isprintable(): text = text[:at] + k + text[at:]; at += 1


def special_lines(text, special, at=None):
    """The lines of a text, for on the page. special: how many characters at the start of a line mean something, which makes them yellow. at: where the cursor is, if there is one."""
    out, start = [], 0
    for line in text.split("\n"):
        here = -1 if at is None else at - start; start += len(line) + 1; n = special(line)
        out.append("".join(f"{INVERT if i == here else ''}{YELLOW if i < n else ''}{c}{OFF}" if i == here or i < n else c for i, c in enumerate(line + " " * (here == len(line)))))
    return out


def type_key(text, at, k):
    """One key in a text of several lines, with the cursor at this place in it. Enter starts a new line. Returns (text, at)."""
    a = text.rfind("\n", 0, at) + 1; b = text.find("\n", at); b = len(text) if b < 0 else b        # where the line with the cursor starts and ends
    if k == "\r": k = "\n"
    if k == "\b": return (text[:at - 1] + text[at:], at - 1) if at else (text, at)
    if k == "del": return text[:at] + text[at + 1:], at
    if k == "left": return text, max(0, at - 1)
    if k == "right": return text, min(len(text), at + 1)
    if k == "home": return text, a
    if k == "end": return text, b
    if k == "up": return text, min(text.rfind("\n", 0, a - 1) + 1 + at - a, a - 1) if a else at       # the same column, or the end of that line if it is shorter
    if k == "down":
        if b == len(text): return text, at
        end = text.find("\n", b + 1); return text, min(b + 1 + at - a, len(text) if end < 0 else end)
    return (text[:at] + k + text[at:], at + 1) if k == "\n" or len(k) == 1 and k.isprintable() else (text, at)


# --------------------------------------------------------------------- pickers

SONGS = ("Songs", "*.flac *.mp3 *.wav *.m4a *.ogg *.opus *.aac *.wma *.aiff")
PICTURES = ("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp")
TEXTS = ("Text files", "*.txt *.lrc")


def view(file):
    """Open a picture in whatever this computer uses for that. Did it work?"""
    try:
        if os.name == "nt": os.startfile(file); return True
        shown = subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try: return not shown.wait(3)
        except subprocess.TimeoutExpired: return True       # it's still open
    except OSError: return False


def system_picker(title, kind, start):
    """The system's own picker. "" if nothing was picked, None if there isn't one. kind: "folder", or (name, patterns)."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
    except Exception:                                   # no tkinter, or no screen
        return None
    try:
        root.withdraw(); root.attributes("-topmost", True)      # otherwise it can open behind the terminal
        start = str(start) if start and Path(start).is_dir() else None
        if kind == "folder": return filedialog.askdirectory(parent=root, title=title, initialdir=start) or ""
        return filedialog.askopenfilename(parent=root, title=title, initialdir=start, filetypes=[kind, ("All files", "*.*")]) or ""
    finally:
        root.destroy()


def pick_path(keys, title, kind, start=None):
    """A file or folder, or None. Without a system picker, the path is typed."""
    name = system_picker(title, kind, start)
    if name is None:
        name = type_text(keys, title, "Type or paste the full path. Leave it empty to go back.").strip("\"' ")
        if name and not (Path(name).expanduser().is_dir() if kind == "folder" else Path(name).expanduser().is_file()):
            fail(keys, f"There is no such {'folder' if kind == 'folder' else 'file'}:\n{name}"); return None
    return Path(name).expanduser() if name else None
