"""EZ Karaoke's screens, from the main menu on. Started by the launcher in the main folder, after setup.py.

    python -m ez_karaoke [SONG]       with a song file, it goes straight to New Project
"""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, traceback
from pathlib import Path

from . import cards, cdg, counting, covers, images, log, lyricfile as lf, memory, paths, project as pj, sizes, songinfo, speech, ui, update
from .browse import LYRIC_SORTS, Place, browse, choose, plain
from .paths import BANNER, LAST, VERSION
from .project import KINDS, Project, Settings
from .speech import SPEECH_MODELS
from .ui import DIM, GREEN, OFF, RED, YELLOW, Row, drop_down, fail, pick, sure, tell, type_text
from .work import clock, Stopped, probe, run, safe, write

FORMATS = {"mp4": "MP4", "mp3g": "MP3+G", "both": "Both"}
WARNING = "All existing work on it will be lost. This cannot be undone."


def went_wrong(e):
    """What to say about an error that nothing else has caught."""
    if isinstance(e, MemoryError) and os.name != "nt": return "This needed more memory than the computer had left."       # only Windows has the limit
    if isinstance(e, MemoryError): return f"This needed more than the {memory.half() / memory.GB:.0f} GB of memory that EZ Karaoke may use."
    return f"Something went wrong: {type(e).__name__}: {e}"


def guard(keys, act, *args):
    """Run part of the app. If it cannot go on, say why and come back."""
    try:
        return act(*args)
    except Stopped as e:
        log.write(f"stopped: {e}"); fail(keys, str(e))
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log.write("crashed\n" + traceback.format_exc())
        fail(keys, f"{went_wrong(e)}\nYour work up to here is saved. The details are in {log.LOG}")


def task(keys, title, act, *args, stopped="You stopped it. Nothing was changed."):
    """Something that takes a while and prints what it does. CTRL+C stops it."""
    with keys.away():
        print(f"\n{title}\n{DIM}CTRL+C stops it.{OFF}\n", flush=True)
        try: return act(*args)
        except KeyboardInterrupt: raise Stopped(stopped)


def quote(value, empty=pj.NONE):
    """How a value is shown in a row: as it is, or as <None> when it is empty or only spaces."""
    return str(value) if str(value).strip() else empty


# ------------------------------------------------------------------------ Main

LETTERS, SHADOW = ui.paint("", (2, 15, 2)), "\x1b[38;5;22m"       # a bright and a dark green. Always these: the Colors in the settings may be too dark to read here


def banner():
    """The lines at the top of the main menu: what is in banner.txt, with the version right below it, at its right end. The solid blocks are the letters, and
    everything else is their shadow. Nothing if that file can't be read: then there is a plain title."""
    try: lines = [l.rstrip() for l in BANNER.read_text(encoding="utf-8").strip("\r\n").splitlines()]
    except (OSError, ValueError): return []
    if not any(lines): return []
    painted = [re.sub(r"█+|[^█\s]+", lambda m: f"{LETTERS if m[0][0] == '█' else SHADOW}{m[0]}{ui.OFF}", l) for l in lines]
    return [*painted, " " * (max(map(len, lines)) - len(VERSION)) + ui.YELLOW + VERSION + ui.OFF]


def main_menu(keys, settings, check=None):
    """The first screen: create a project, continue one, the graphics, the settings, or quit. And above those the update, from the moment that check finds one: see update.Check.
    The cursor starts on the update, or on Continue when there is a project to carry on with, and goes there after one is made."""
    does = {"Create new project": new_project, "Continue existing project": project_selector, "Graphics Importer": graphics, "Settings": app_settings, "Quit": None}; shown = []
    def rows():
        """The options now. shown keeps them, to know which one was picked."""
        found = check and check.found
        shown[:] = [*([Row(f"Update to {found.version}", color=YELLOW)] if found else []), *(Row(name) for name in does)]; return shown[:]
    touched = False; at = 0 if len(rows()) > len(does) else 1 if pj.projects(settings) else 0               # carry on where you were, if there is something to carry on with
    while True:
        k, at = pick(keys, f"EZ Karaoke {VERSION}", rows, at, numbers=True, screen="Main", banner=banner(), touched=touched); touched = True; name = shown[at].label; before = len(shown)
        if k == "\x1b" or name == "Quit": return
        if name in does: guard(keys, does[name], keys, settings)
        else: guard(keys, update_screen, keys, check.found)
        at += len(rows()) - before              # one may have come in meanwhile
        if name == "Create new project" and pj.projects(settings): at += 1


def update_screen(keys, new):
    """What the new version is, and downloading it. When that worked the app ends, and the launcher starts the new version."""
    megabytes = lambda n: f"{n / 2 ** 20:.1f}"; notes = []
    for version, text in new.notes:
        notes += [Row(f"{ui.BOLD}{version}{OFF}", fixed=True)] * (len(new.notes) > 1) + [Row(l, fixed=True) for line in (text or "There are no notes about this version.").split("\n") for l in ui.wrapped(line, ui.TEXT_WIDTH - 4)] + [Row("", fixed=True)]
    top = [Row(t, fixed=True) for t in (f"You have        {VERSION}", f"New version     {new.version}", f"Download size   {megabytes(new.size)} MB", "")]; opened = set(); at = len(top)
    while True:
        k, at = pick(keys, "Update EZ Karaoke", [*top, Row("What's new", header=True), *notes, Row("Download Now", outside=True)], at, screen="Update EZ Karaoke", opened=opened)
        if k == "\x1b": return
        got = [0]
        def progress():
            """What the page says while it is at work."""
            part = min(1, got[0] / new.size); full = int(40 * part)
            return f"Checking version {new.version}..." if part == 1 else f"Downloading version {new.version}...\n\n{'█' * full}{'░' * (40 - full)}  {100 * part:3.0f}%   {megabytes(got[0])} of {megabytes(new.size)} MB"
        log.write(f"updating to {new.version}")
        if waiting(keys, progress, lambda stop: update.fetch(new, lambda n: got.__setitem__(0, n), stop)) is None: log.write("stopped the update"); continue
        log.write("the update is ready"); raise SystemExit(update.SWAP)


# --------------------------------------------------------------- App Settings

COLORS = [("background", "Background"), ("unsung", "Unsung"), ("sung", "Sung")]

# the row that opens each default card, its name, and the App Settings with its contents and its minimum time
CARDS = [("Edit Title Card", "Title Card", "title_card", "minimum_title_card_time"), ("Edit Outro Card", "Outro Card", "outro_card", "minimum_outro_card_time")]
CARD_TIME = "Minimum Time (s)"
VOLUMES = {"Master Volume": ("master_volume", "How loud the app plays, 0 to 100. It never changes the finished files."),
           "Default Pitch Pipe Volume": ("default_pitch_pipe_volume", "Default Pitch Pipe Volume, 0 to 100")}

IN_PROJECT = "<Project Folder>"                         # a Finished Karaoke Directory that isn't set

SPLIT_MODELS = [("Full Vocal Split Model", "preferred_full_vocal_split_model"), ("Backing Vocal Split Model", "preferred_backing_vocal_split_model")]


def set_folder(settings):
    """The Finished Karaoke Directory that is set, for the picker to open at. None: not set, or written in a way that cannot be read."""
    try: return settings.folder(settings["finished_karaoke_directory"]) if settings["finished_karaoke_directory"] else None
    except RuntimeError: return None                    # "~name" for a name this computer doesn't know


def app_settings(keys, settings):
    """The App Settings screen: what goes for the whole app, and what new projects start with. Every change is saved at once.
    Left and right on a volume move it in steps of 5."""
    at, opened = 0, set()
    while True:
        rows = [Row("Directories", header=True), Row("Data Directory", str(settings.data)), Row("Finished Karaoke Directory", str(set_folder(settings) or IN_PROJECT)),
                Row("Audio", header=True), Row("Audio Device", settings["audio_device"] or "<System Default>"), Row("Master Volume", ui.volume_bar(settings["master_volume"])),
                Row("Default Project Settings", header=True), Row("Colors", swatches(settings.colors)),
                *(Row(name) for name, *_ in CARDS),
                Row("Title Format", settings["title_format"]), Row("Default DiscID", quote(settings["default_disc_id"])),
                format_row("Default Build Format", settings["default_build_format"]), Row("Default Pitch Pipe Volume", ui.volume_bar(settings["default_pitch_pipe_volume"])),
                Row("Default Models", header=True), *(Row(name, settings[key] or pj.NONE) for name, key in SPLIT_MODELS), Row("Speech Model", settings["preferred_speech_model"])]
        k, at = pick(keys, "App Settings", rows, at, more=lambda at: (("left/right", "volume"),) if rows[at].label in VOLUMES else (), use=("left", "right"), screen="App Settings", opened=opened)
        if k == "\x1b": return
        name = rows[at].label
        if name == "Default Build Format": settings.set(default_build_format=next_format(settings["default_build_format"], k))
        elif k in ("left", "right"):
            if name in VOLUMES: settings.set(**{VOLUMES[name][0]: ui.volume_step(settings[VOLUMES[name][0]], k)})
        elif name == "Data Directory": guard(keys, data_directory, keys, settings)
        elif name == "Finished Karaoke Directory":
            i = drop_down(keys, "Finished Karaoke Directory", [(IN_PROJECT, "each song's files stay in its own project"), ("Pick a folder", "all finished files go there, without subfolders")],
                          bool(settings["finished_karaoke_directory"]))
            if i == 0: settings.set(finished_karaoke_directory="")
            elif i == 1 and (folder := ui.pick_path(keys, "Finished Karaoke Directory", "folder", set_folder(settings))): settings.set(finished_karaoke_directory=settings.written(folder))
        elif name == "Audio Device": guard(keys, audio_device, keys, settings)
        elif name in VOLUMES: key, question = VOLUMES[name]; settings.set(**{key: number(keys, name, question, settings[key], 0, 100)})
        elif name in dict(SPLIT_MODELS): guard(keys, preferred_model, keys, settings, name, dict(SPLIT_MODELS)[name])
        elif name == "Speech Model": settings.set(preferred_speech_model=pick_speech_model(keys, "Speech Model", settings["preferred_speech_model"]))
        elif name == "Title Format": guard(keys, change_title_format, keys, settings)
        elif name == "Default DiscID": settings.set(default_disc_id=type_text(keys, "Default DiscID", "", settings["default_disc_id"]))
        elif card := next((c for c in CARDS if c[0] == name), None): default_card(keys, settings, *card[1:])
        else: colors(keys, settings.colors, lambda new: settings.set(colors=new))


def data_directory(keys, settings):
    """Pick another Data Directory. When there is something in the old one, it can all be moved there, unless the new one has the same folders already."""
    old = settings.data; to = ui.pick_path(keys, "Data Directory", "folder", old if old.is_dir() else None)
    if not to or to.resolve() == old.resolve(): return
    names, there = pj.holds(old), pj.holds(to); both = [n for n in names if n in there]
    if names:
        listed = lambda of: " and ".join(filter(None, [", ".join(of[:-1]), of[-1]]))
        leave = ("Use the new folder, move nothing", f"everything in {old} stays there")
        head = f"There are {listed(both)} in both folders, so they cannot be moved:\n{old}\n{to}" if both else f"Your {listed(names)} are in:\n{old}\n\nThe new folder is:\n{to}"
        i = drop_down(keys, "Data Directory", [leave] if both else [("Move everything", "to the new folder"), leave], head=head)
        if i is None: return
        if i == 0 and not both:
            shown = lambda percent: ui.busy(keys, f"Moving everything to {to}...  {percent}%"); ui.busy(keys, f"Moving everything to {to}...")
            if left := pj.move_data(settings, to, shown): tell(keys, "Data Directory", "Everything is in the new folder. These couldn't be removed from the old one:\n" + "\n".join(map(str, left)))
            return
    pj.use_data(settings, to)


def change_title_format(keys, settings):
    """Ask how the finished files are named. Left empty, it goes back to the standard one. Stops if it has a placeholder that doesn't exist, or none at all."""
    text = type_text(keys, "Title Format", f"How the finished files are named. You can use {pj.placeholders()}. / can be used to make folders, such as {{Artist}}/{{Title}}.", settings["title_format"]) or pj.DEFAULTS["title_format"]
    pj.check_format(text); settings.set(title_format=text)


def swatches(c):
    """The three colors as text for one row: each name with a block painted in its color."""
    return "   ".join(f"{name} {ui.paint('███', c[key])}" for key, name in COLORS)


def colors(keys, now, save, screen="Colors"):
    """The three colors, each as red, green and blue. save(them, as text) after every change."""
    row = part = 0
    def draw(width, height):
        """The Colors screen as lines:
        a number for each red, green and blue with the chosen one highlighted, a preview of sung and unsung words on the background, and the keys."""
        out = [f"{'':12}{'Red':>8}{'Green':>8}{'Blue':>8}"]
        for r, (key, name) in enumerate(COLORS):
            cells = "".join(" " * (5 if i == 0 else 4) + (ui.INVERT if (r, i) == (row, part) else "") + f" {n:>2} " + OFF for i, n in enumerate(now[key]))
            out.append(f"{name:<12}{cells}    {ui.paint('███', now[key])}")
        text = lambda t, key: ui.paint(t, now[key], now["background"])
        blank = text(" " * 46, "sung"); words = text("  These words are sung", "sung") + text(" and these are not yet  ", "unsung")
        out += ["", f"{'Preview':<12}{blank}", f"{'':12}{words}", f"{'':12}{blank}"]
        return ui.page(width, height, "Colors", ui.centered(out, width),
                       [("TAB", "red, green, blue"), ("left/right", "less/more"), ("?", "help")], at=row + 1)
    while True:
        k = keys.wait(draw); key = COLORS[row][0]; n = now[key][part]
        if k == "\x1b": return
        if k in ("?", "/"): ui.show_help(keys, screen); continue
        if k in ("up", "down"): row = (row + (1 if k == "down" else -1)) % 3
        elif k == "\t": part = (part + 1) % 3; continue     # n is still the number it came from
        elif k in ("left", "right"): n = max(0, min(15, n + (1 if k == "right" else -1)))
        if n != now[key][part]:
            now = {**now, key: tuple(n if i == part else x for i, x in enumerate(now[key]))}
            save({c: " ".join(map(str, v)) for c, v in now.items()})


def pick_speech_model(keys, title, now):
    """Picking one doesn't download it."""
    names = list(SPEECH_MODELS); i = drop_down(keys, title, [(n, f"{GREEN}downloaded{OFF}" if speech.downloaded(n) else f"{YELLOW}not downloaded, {SPEECH_MODELS[n]['size']}{OFF}") for n in names], names.index(now))
    return now if i is None else names[i]


def number(keys, title, question, now, low, high):
    """Ask for a number from low to high. A comma counts as a decimal point. For anything else it shows an error and returns now, the old value.
    A whole number comes back without a decimal part."""
    # the "%s " is not a format but the characters cut off the end, so "80%" and "5 s" are read as numbers
    text = type_text(keys, title, question, f"{now:g}").replace(",", ".").rstrip("%s ")
    try: value = float(text)
    except ValueError: value = None
    if value is None or not low <= value <= high:
        fail(keys, f"Type a number from {low} to {high}."); return now
    return int(value) if value == int(value) else value


def audio_device(keys, settings):
    """Pick where the app plays sound: the system default, or one of the outputs connected right now.
    A chosen device that has been unplugged stays in the list, marked as not connected."""
    import sounddevice as sd
    from .editor import outputs
    sd._terminate(); sd._initialize()                   # what is connected right now
    names = [sd.query_devices(i)["name"] for i in outputs()]; now = settings["audio_device"]
    gone = [now] if now and now not in names else []
    options = ["<System Default>"] + names + [(n, "not connected") for n in gone]
    i = drop_down(keys, "Audio Device", options, (names + gone).index(now) + 1 if now else 0)
    if i is not None: settings.set(audio_device=(names + gone)[i - 1] if i else "")


def default_card(keys, settings, title, which, least):
    """The screen for the Title Card or Outro Card that new projects start with: its text, and a graphic for each format, set as in the
    Karaoke Editor, and its minimum time, which goes for every project. title, which and least: see CARDS."""
    from . import build
    names = ["Text"] + [f"Graphic for {sizes.NAMES[kd]}" for kd in KINDS] + [CARD_TIME]; at, message, typed = 0, "", None        # typed: [text, place of the cursor], while the text is typed
    def draw(width, height):
        """The page. While the text is typed, what can be in it is explained above it."""
        card = settings[which]; values = [cards.text_value(card["text"], lf.silent(("", card["text"], 0, card)))] + [cards.graphic_value(kd, card[kd]) for kd in KINDS] + [f"{settings[least]:g}"]
        body = ui.centered(cards.lines(names, values, at, width, typed), width, ui.FIELD_WIDTH + cards.NAME)
        head = "{title}, {artist}, {writers}, {label}, {album} and {released} are filled in for each song. Blank lines at the top or bottom of the card will shift the text down or up respectively. Each line's relative font size can be affected by prepending one or more _ or ^ to make the line smaller or bigger respectively." if typed else f"Default {title} layout.\nThe text and graphics do not affect existing projects."
        head = [re.sub(r"(?<!\S)[_^](?!\S)", lambda m: YELLOW + m[0] + OFF, l) for l in ui.wrapped(head, min(width, ui.TEXT_WIDTH))]
        use = (("Enter", "new line"), ("arrows", "move around"), ("ESC", "done")) if typed else (*[("p", "preview")] * (0 < at <= len(KINDS)), ("?", "help"))
        on = next(i for i, l in enumerate(body) if ui.INVERT in l)      # the cursor in the text, or the setting that is picked
        return ui.page(width, height, title, body, use, ui.centered(head, width), ui.centered(ui.wrapped(message, min(width, ui.TEXT_WIDTH)), width) if message else [], at=on)
    while True:
        k = keys.wait(draw); message = ""; card = settings[which]; kind = KINDS[at - 1] if 0 < at <= len(KINDS) else None       # None: not on a graphic
        change = lambda **new: settings.set(**{which: {**card, **new}})
        if typed:
            if k == "\x1b": change(text=lf.tidy(typed[0])); typed = None
            else: typed[:] = ui.type_key(*typed, k)
        elif k == "\x1b": return
        elif k in ("?", "/"): ui.show_help(keys, screen="Title Card and Outro Card")
        elif k == "up": at = max(0, at - 1)
        elif k == "down": at = min(len(names) - 1, at + 1)
        elif k == "\r" and not at: typed = [card["text"], len(card["text"])]
        elif k == "\r" and not kind:
            short = "Songs whose lyrics start too soon will have silence added to the front of them" if which == "title_card" else "Songs whose music track ends too soon will have silence added to the end of them"
            settings.set(**{least: number(keys, CARD_TIME, f"The minimum time to display the {title}. {short} to accommodate this minimum time setting. Value is in seconds.", settings[least], 0, 60)})
        elif k == "\r":
            if name := cards.pick_graphic(keys, settings, kind, card[kind], lambda file: guard(keys, view, file)): change(**{kind: name})
        elif k in ("left", "right") and kind: change(**{kind: cards.next_graphic(settings, kind, card[kind], 1 if k == "right" else -1)})
        elif k in ("p", "P") and kind:
            if card[kind] == "none": message = "Pick a graphic first."; continue
            ui.busy(keys, "Making the preview...")
            message = cards.show(lambda: build.example(kind, lf.fill(card["text"], cards.EXAMPLE), card[kind], settings.colors))


def import_image(keys, background, artist="", album="", web=False):
    """Pick a picture, or album art from the web, and make it fit one or both formats. background: the color to show behind it in a preview. artist and album: what to fill in to search for.
    web: start there, on the search, instead of on picking a file."""
    typed, source, made, at, message = {"artist": str(artist or ""), "album": str(album or "")}, None, set(), 3 if web else 1, ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:         # for the covers. An image viewer may still have one open
        while True:
            rows = [("source", Row("Source", ui.either(("File", "Web"), web)))]
            if web: rows += [("artist", Row("Artist", quote(typed["artist"]))), ("album", Row("Album", quote(typed["album"]))),
                             ("search", Row("Search Album Art", source.name if source else "", error="" if any(typed.values()) else "Type an artist or an album first."))]
            else: rows += [("file", Row("Select File", source.name if source else pj.NONE))]
            error = "" if source else "Search for album art first." if web else "Select a file first."; first = len(rows) + 1
            rows += [("", Row("", fixed=True))]
            rows += [(kd, Row(f"Import for {sizes.NAMES[kd]}", f"{images.SHAPE[kd]}, such as {'x'.join(map(str, images.AREA[kd]))}", done=kd in made, error=error)) for kd in KINDS] + [("back", Row("Go Back"))]
            k, at = pick(keys, "Import New Graphic", [r for _, r in rows], at, message=message, use=("left", "right"), screen="Import New Graphic"); message = ""; key = rows[at][0]
            if k == "\x1b": return
            if key == "source":
                was, web = web, not web if k == "\r" else k == "right"
                if web != was: source, made = None, set()
            elif k != "\r": continue
            elif key == "back": return
            elif key in typed: typed[key] = type_text(keys, "Import New Graphic", f"{key.capitalize()}:", typed[key]).strip()
            elif key in ("file", "search"):
                if new := guard(keys, album_art, keys, typed["artist"], typed["album"], Path(folder)) if web else ui.pick_path(keys, "Select File", ui.PICTURES): source, made, at = new, set(), first
            elif name := guard(keys, import_as, keys, key, source, background):
                made.add(key); message = f"{GREEN}Imported{OFF} {pj.called(name)}."
                if key == "mp3g": message += f" It takes about {max(1, round(cdg.drawing_time(pj.graphic(key, name))))} s to appear."


def album_art(keys, artist, album, folder):
    """Search the web for albums and pick one, for its cover. p shows the cover. Returns its file, in a folder of its own in folder, or None if it was called off."""
    wanted = " - ".join(filter(None, (artist, album)))
    try: found = waiting(keys, f"Searching for {wanted}...", lambda stop: covers.search(artist, album, stop))
    except songinfo.Busy as e: raise Stopped(str(e))
    if not found: return None
    if not found[0]: raise Stopped(f"No album was found for {wanted}.")
    albums, files, place = found[0], {}, Place()
    def fetch(a):
        """The file of its cover, downloaded the first time it is asked for. None: ESC."""
        if a.id not in files:
            try: got = waiting(keys, f"Downloading the cover of {a.title}...", lambda stop: covers.cover(a, stop))
            except songinfo.Busy as e: raise Stopped(str(e))
            if not got: return None
            if not got[0]: raise Stopped(f"There is no cover for {a.title}. Try another one.")
            data, ending = got[0]; file = folder / safe(a.id) / (safe(f"{a.artist} - {a.title}"[:120]) + ending)
            file.parent.mkdir(exist_ok=True); file.write_bytes(data); files[a.id] = file
        return files[a.id]
    while True:
        k, i = browse(keys, "Album Art", [a.title for a in albums], [0] * len(albums), None, None, place, notes=[a.note for a in albums],
                      more=lambda i: (("p", "preview"),) if i is not None else (), use=("p", "P"))
        if k == "\x1b": return None
        if i is None or not (file := guard(keys, fetch, albums[i])): continue
        if k == "\r": return file
        guard(keys, view, file)


def import_as(keys, kind, source, background):
    """One picture for one format. What has to be decided about its shape and size is asked, and p shows what each answer gives. Returns the name of the graphic, or None if it was called off."""
    art = images.load(source); name = images.name_for(source, kind)
    if pj.graphic(kind, name) and not sure(keys, f"Replace {pj.called(name)}?", "There already is a graphic with this name. Cards that use it, in any project, will show the new one.", "Yes, replace it"): return None
    def ask(wrong, ways, seen):
        """See images.fit()."""
        at, message = 0, ""
        while True:
            k, at = pick(keys, f"{YELLOW}Warning{OFF}", [Row(w) for w in ways], at, wrong, message, more=(("p", "preview"),), use=("p", "P"))
            if k in ("\r", "\x1b"): return at if k == "\r" else None
            ui.busy(keys, "Making the preview...")
            message = cards.show(lambda: images.example(seen(at), kind, background))
    art = images.fit(art, kind, ask)
    if art is None: return None
    images.save(source, name, images.recolored(art) if kind == "mp3g" else art)
    return name


def view(file):
    """Open a picture in whatever this computer uses for that. Stops with an error if it didn't work."""
    if not ui.view(file): raise Stopped("Cannot view image")


def graphics(keys, settings):
    """The Graphics Importer: every imported graphic, and a row to import another. Enter shows one.
    DELETE removes it, and takes it off the default cards that use it."""
    place = Place()
    while True:
        items = [(kd, n) for n, kd in sorted(((n, kd) for kd in KINDS for n in pj.graphics(kd)), key=lambda x: (images.base(x[0]).lower(), KINDS.index(x[1])))]
        k, at = browse(keys, "Graphics Importer", [pj.called(n) for _, n in items], [pj.imported(n) for _, n in items], settings, "graphics_sort", place, ["Import New Graphic"], high=True,
                       more=lambda at: (("Enter", "preview"), ("DELETE", "delete")) if at else (), use=("del",), screen="Graphics Importer")
        if k == "\x1b": return
        if at is None: continue
        if at == 0:
            if k == "\r": import_image(keys, settings.colors["background"])
            continue
        kind, name = items[at - 1]
        if k == "\r": guard(keys, view, pj.graphic(kind, name))
        elif sure(keys, f"Delete {pj.called(name)}?", "Cards that use it, in any project, will show without it. Karaoke files that have already been built are unaffected.", "Yes, delete it"):
            images.delete(name)
            for c in ("title_card", "outro_card"):
                if settings[c][kind] == name: settings.set(**{c: {**settings[c], kind: "none"}})


# ----------------------------------------------- New Project, Selector, Importer

def names_form(keys, title, about, go="Continue"):
    """The title and artist, to check or fill in, whether to copy or move, and for a new project the song file and what else is known about it.
    Returns whether to go on."""
    new = "song" in about; message = ""
    fields = [("song", "Song File")] * new + [("title", "Title"), ("artist", "Artist"), *(songinfo.MORE if new else []), ("move", "Bring file into project" if "song" in about else "Copy or Move")]
    def shown(key):
        return ui.either(("Copy", "Move"), about["move"]) if key == "move" else quote(about[key] or "")
    if new: fields[1:1] = [("look up", "Look up Meta Info Online"), ("", "")]
    fields.append(("go", go)); go_on = len(fields) - 1
    def missing(): return next((i for i, (key, _) in enumerate(fields) if key in ("song", "title", "artist") and not str(about[key] or "").strip()), None)
    at = go_on if missing() is None else missing()
    while True:
        i = missing(); error = "" if i is None else "Pick a song file first." if fields[i][0] == "song" else "It needs a title and an artist first."
        k, at = pick(keys, title, [Row(name, error=error) if key in ("look up", "go") else Row(name, shown(key)) if key else Row("", fixed=True) for key, name in fields], at,
                     ("Pick the song. " if "song" in about else "") + "Check the title and artist. They are used to look up the lyrics and to name the files.",
                     message=message, use=("left", "right"), screen="New Project" if "song" in about else "Project Importer")
        message = ""
        if k == "\x1b": return False
        key, name = fields[at]
        if key == "move": about["move"] = not about["move"] if k == "\r" else k == "right"; continue
        if k != "\r": continue
        if key == "go": return True
        if key == "look up": message = look_up(keys, about); continue
        if key == "song":
            if not guard(keys, pick_song, keys, about): continue
        else: about[key] = type_text(keys, title, name, about[key])
        if key in ("song", "title", "artist"): at = go_on if missing() is None else missing()


def waiting(keys, said, act):
    """Run act(stop) on a thread of its own, so that ESC still works, with this text on the page and how long it has been. said can be a function, for a text that changes: then the time isn't added. stop: an Event that is set when it should stop.
    Returns [what act returned], or None if ESC stopped it. If act fails, so does this."""
    stop, done, wrong = threading.Event(), [], []
    def run_it():
        """act, with what comes of it kept for the thread that waits."""
        try: done.append(act(stop))
        except BaseException as e: wrong.append(e)
    hand = threading.Thread(target=run_it, daemon=True); hand.start(); began = time.monotonic()
    while hand.is_alive():
        ui.busy(keys, said() if callable(said) else f"{said}  {minutes(time.monotonic() - began)}", ("ESC", "cancel"))
        if keys.get() in ("\x1b", "\x03"): stop.set(); return None
        time.sleep(.05)
    if wrong: raise wrong[0]
    return done


def look_up(keys, about):
    """Fill in what musicbrainz.org knows. Anything that would replace something else is asked first. Takes a minute at most, and ESC stops it. Returns what to say about it."""
    so_far, trouble = {}, []
    act = lambda stop: songinfo.look_up(about["title"], about["artist"], about["album"], probe(about["song"])[0], stop, so_far.update)
    try:
        if waiting(keys, f"Looking up {about['artist']} - {about['title']}...", act) is None: return "Canceled. Nothing was changed."
    except songinfo.Busy as e: trouble.append(str(e))
    except Exception as e: log.write("the lookup failed\n" + traceback.format_exc()); trouble.append(f"The lookup failed: {e}")
    names = [name for key, name in songinfo.MORE if so_far.get(key) and not about[key]]
    other = [(key, name) for key, name in songinfo.MORE if so_far.get(key) and about[key] and about[key].strip() != so_far[key]]
    for key, _ in songinfo.MORE: about[key] = about[key] or so_far.get(key, "")
    if other:
        changes = "\n".join(f'{name}: "{about[key]}" -> "{so_far[key]}"' for key, name in other)
        if sure(keys, "Overwrite?", changes, "Yes, overwrite"):
            for key, _ in other: about[key] = so_far[key]
            names = [name for key, name in songinfo.MORE if name in names or (key, name) in other]
    said = f"Filled in: {', '.join(names)}." if names else "" if trouble else "Nothing was changed." if other else "Nothing new was found." if so_far else "This song wasn't found."
    return " ".join(filter(None, (*(f"{RED}Error:{OFF} {t}" for t in trouble), said)))


def pick_song(keys, about):
    """Ask for the song file. Returns whether one was picked."""
    start = about["song"].parent if about["song"] else LAST.read_text(encoding="utf-8") if LAST.exists() else Path.home() / "Music"
    song = ui.pick_path(keys, "Song File", ui.SONGS, start)
    if not song: return False
    use_song(about, song); write(LAST, str(song.parent))
    return True


def use_song(about, song):
    """Take over what the song's tags say. What was typed by hand stays."""
    song = Path(song).resolve(); _, tags = probe(song)
    found = songinfo.from_tags(tags)
    for key, value in found.items():
        # empty, or still what the last song's tags put there: nobody typed it, so the new song's tag takes over
        if about[key] in ("", about["tags"].get(key)): about[key] = value
    about.update(song=song, tags=found)


def settle(keys, settings, title, about):
    """The title and artist, and what to do if there already is a project like that. Returns (go on?, the project to replace, the project to open)"""
    while names_form(keys, title, about):
        there = pj.find(settings, about["artist"], about["title"])
        if not there: return True, None, None
        k, i = pick(keys, "That project already exists", [Row("Open the existing one"), Row("Go back and change the title or artist"), Row("Overwrite it")], head=there.name)
        if k == "\r" and i == 0: return False, None, there
        if k == "\r" and i == 2 and sure(keys, "Overwrite this project?", f"{there.name}\n\nThis will reset your project. {WARNING}", "Yes, overwrite it"): return True, there, None
    return False, None, None


def new_project(keys, settings, song=None):
    """Make a project around a song file and open it. song: one that is already known, such as the file the app was started with.
    If there already is a project with that title and artist, it can be opened or overwritten instead."""
    about = {"song": None, "tags": {}, **dict.fromkeys(songinfo.TAGS, ""), "move": False}
    if song: use_song(about, song)
    go, instead_of, there = settle(keys, settings, "New project", about)
    if there: return project_screen(keys, settings, there)
    if not go: return
    song, move = about.pop("song"), about.pop("move"); del about["tags"]
    ui.busy(keys, "Making the project...")
    p = pj.new(settings, song, move, about, instead_of); log.write(f"made {p.name}")
    project_screen(keys, settings, p)


def project_selector(keys, settings):
    """The list of projects to continue. DELETE deletes one, and i imports one from another folder."""
    place, last = Place(), None
    while True:
        found = sorted(pj.projects(settings), key=lambda p: plain(p.name))
        if last: place = Place(next((i for i, p in enumerate(found) if p.folder == last.folder), None)); last = None       # back on the project that was open
        k, at = browse(keys, "Continue existing project", [p.name for p in found], [p.worked_on for p in found], settings, "projects_sort", place,
                       empty=Row("There are no projects yet", error="Create a new project first, or press i to import one."),
                       more=((("DELETE", "delete the project"),) * bool(found) + (("i", "import a project"),)), use=("del", "i", "I"), screen="Project Selector")
        if k == "\x1b": return
        if k in ("i", "I"): guard(keys, project_importer, keys, settings); place = Place(None)
        elif at is None: continue
        elif k == "del":
            if sure(keys, "Delete this project?", f"{found[at].name}\n{found[at].folder}\n\nThe whole folder goes, with the song in it. {WARNING}", "Yes, delete it"): guard(keys, pj.delete, settings, found[at])
        else: last = found[at]; guard(keys, project_screen, keys, settings, last)


def project_importer(keys, settings):
    """Bring a project in from another folder, by copying or moving it, and open it. One that is already in the Data Directory is just opened.
    Stops if the folder isn't an EZ Karaoke project."""
    folder = ui.pick_path(keys, "Pick a project folder", "folder")
    if not folder: return
    folder = folder.resolve()
    if not Project.there(folder): raise Stopped(f"That isn't an EZ Karaoke project. A project's folder has a {Project.FILE} in it.\n{folder}")
    p = Project(folder); pj.check_schema(p)
    if folder.parent == settings.projects.resolve(): return project_screen(keys, settings, p)       # it's already here
    about = {"title": p["title"], "artist": p["artist"], "move": False}
    go, instead_of, there = settle(keys, settings, "Import a project", about)
    if there: return project_screen(keys, settings, there)
    if not go: return
    move = about.pop("move")
    ui.busy(keys, "Bringing in the project...")
    project_screen(keys, settings, pj.bring_in(settings, p, move, about, instead_of))


# --------------------------------------------------------------------- Project

def project_screen(keys, settings, p):
    """A project's own screen: the steps from splitting the vocals to making the karaoke, and the Project Settings.
    Opening it puts the project first in the list. An older project is upgraded first, and a newer one isn't opened.
    The cursor starts on the first step that isn't done yet, and moves on after a step that finishes."""
    if p.schema < pj.SCHEMA: ui.busy(keys, "Upgrading the project...")
    p = pj.current(p)
    os.utime(p.folder / p.FILE); log.write(f"opened {p.name}")      # the most recently worked on is listed first
    check_drift(keys, p)
    at = None
    while True:
        split, lyrics = p.stem(p["split_vocals"]), p.lyrics; timed = bool(lyrics and lyrics.timed)
        not_timed = "" if timed else "There are no timed lyrics yet. Auto-time them first."
        needs = [n for n, there in (("split the vocals", split), ("import lyrics", lyrics)) if not there]
        rows = [Row("Split Vocals", done=bool(split)), Row("Import Lyrics", done=bool(lyrics)),
                Row("Auto-time Lyrics", done=timed, error=f"First {' and '.join(needs)}." if needs else ""),
                Row("Select Downbeat (Optional)", done=bool(p["downbeat"]), error=not_timed), Row("Download Album Art (Optional)"),
                Row("Karaoke Editor", error=not_timed), Row("Project Settings"), Row("", fixed=True),
                Row("Make Karaoke", error=not_timed)]
        if at is None: at = next((i for i, r in enumerate(rows[:3]) if not r.done), 5)      # the optional steps are skipped, so it never starts there
        k, at = pick(keys, p.name, rows, at, numbers=True, screen="Project", use=("del",), more=lambda at: (("DELETE", "clear it"),) if at == 3 and p["downbeat"] else ())
        if k == "\x1b": return
        if k == "del":
            if at == 3: p.set(downbeat=None)
            continue
        after = guard(keys, (vocal_splitter, lyric_importer, auto_timer, pick_downbeat, download_art, karaoke_editor, project_settings, None, project_builder)[at], keys, settings, p)
        if after == "next": at = None


def download_art(keys, settings, p):
    """Import New Graphic, ready to search for the cover of this project's album."""
    import_image(keys, p.colors(settings)["background"], p["artist"], p["album"], web=True)


def check_drift(keys, p):
    """Do the words in every screens file match words.txt? Offers to repair the ones that don't."""
    for l in p.all_lyrics():
        for name, e in l.drift().items():
            i = drop_down(keys, f"{RED}Error{OFF}", ["Repair it", "Leave it, to fix by hand"], head=f"\"{name}\" doesn't match the words in \"{l.name}\".\n{e}\n\nRepairing takes the words from words.txt, and keeps every break that can still be placed.\n{l.file(name)}")
            if i == 0: l.repair(name)


def drifted(p, kinds=KINDS):
    """Stop if a screens file that's about to be used doesn't match the words."""
    bad = p.lyrics.drift()
    for kind in kinds:
        if p.screens(kind) in bad: raise Stopped(f"\"{p.screens(kind)}\" doesn't match the words. {bad[p.screens(kind)]}\nOpen the project again to repair it, or fix it by hand:\n{p.lyrics.file(p.screens(kind))}")


# ------------------------------------------------------------- Vocal Splitter

METHODS = {"VR Arc": "vr", "MDX-Net": "mdx", "Demucs": "demucs"}       # the kinds of models that can split a song


def uvr_models():
    """The models Ultimate Vocal Remover has, as [(method, model)], read from what UVR_CLI list-models prints.
    Only the kinds of models that can split a song are kept."""
    out, method = [], None
    for l in run("UVR_CLI", "list-models", capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines():
        if m := re.fullmatch(r"(\S.*?) \(\d+\):", l): method = METHODS.get(m[1])
        elif l.startswith("  ") and method: out.append((method, re.sub(r"\s+\[\w+\]$", "", l.strip())))
    return out


def ask_models(keys, settings):
    """[(method, model)] by name, from UVR. A preferred model that is no longer there is taken out of the App Settings."""
    ui.busy(keys, "Checking Ultimate Vocal Remover...")
    models = sorted(uvr_models(), key=lambda m: m[1].casefold())
    if not models: raise Stopped("Ultimate Vocal Remover has no models installed. Open it, and download one in its Download Center.")
    if gone := {key: "" for _, key in SPLIT_MODELS if settings[key] and settings[key] not in [m for _, m in models]}: settings.set(**gone)
    return models


def preferred_model(keys, settings, name, key):
    """One of the two App Settings for the Vocal Splitter."""
    names = [m for _, m in ask_models(keys, settings)]; now = settings[key]
    i = choose(keys, name, names, names.index(now) + 1 if now else 0, [pj.NONE])
    if i is not None: settings.set(**{key: names[i - 1] if i else ""})


def vocal_splitter(keys, settings, p):
    """The Split Vocals screen:
    pick the model, and a second one if the music should keep the backing vocals, then run them with Ultimate Vocal Remover.
    Also lists the splits that are already there, with DELETE to remove one. Returns 'next' once a split is in use."""
    models = ask_models(keys, settings); names = [m for _, m in models]
    full, backing = (names.index(settings[key]) if settings[key] else 0 for _, key in SPLIT_MODELS)
    include, at = False, 2                              # on Split Vocals: everything has a default
    while True:
        done = p.splits(); line = lambda text="": ("", Row(text, fixed=True))
        rows = [("full", Row("Full Vocal Split Model", names[full])), ("include", Row("Include Backing Vocal Split", ui.either(("Yes", "No"), not include)))]
        rows += [("backing", Row("Backing Vocal Split Model", names[backing]))] * include + [("go", Row("Split Vocals")), line(), line(f"{ui.BOLD}Existing Splits{OFF}")]
        for title, kept in (("Without Backing Vocals:", False), ("With Backing Vocals:", True)):
            rows += [line(), line(title)] + ([(d, Row(next((n for n in names if safe(n) == d), d))) for d in done if done[d] == kept] or [line(" " + pj.NONE)])
        k, at = pick(keys, "Split Vocals", [r for _, r in rows], at,
                     more=lambda at: (("DELETE", "delete it"),) if rows[at][0] in done else (), use=("left", "right", "del"), screen="Vocal Splitter")
        if k == "\x1b": return
        what = rows[at][0]
        if what in done:
            if k == "del": guard(keys, delete_split, keys, p, what, rows[at][1].label)
            continue
        if what == "include": include = not include if k == "\r" else k == "left"
        if what == "include" or k != "\r": continue
        if what in ("full", "backing"):
            i = choose(keys, rows[at][1].label, names, full if what == "full" else backing, notes=["already run" if safe(n) in done else "" for n in names])
            if i is not None: full, backing = (i, backing) if what == "full" else (full, i)
            continue
        jobs = list(dict.fromkeys([full] + [backing] * include)); again = []
        for i in jobs:
            if safe(names[i]) not in done: again.append(i); continue
            answer = drop_down(keys, "This model has already been run on this song", ["Use that result", "Run it again"], head=names[i])
            if answer is None: break
            if answer: again.append(i)
        # this else belongs to the for: it runs when no question was called off, and the splitting starts; after ESC the screen shows again
        else: break
    missing = []
    for n, i in enumerate(jobs):                        # the full split is in use as soon as it's there, also if the other one is stopped
        method, model = models[i]; folder = p.folder / "stems" / safe(model)
        if i in again:
            task(keys, f"Splitting {p.name} with {model}. This can take a few minutes." + (f" ({again.index(i) + 1} of {len(again)})" if len(again) > 1 else ""), split, p, method, model, folder,
                 stopped="You stopped it. The full vocal split is done, and is kept." if n else "You stopped it. Nothing was changed.")
        (folder / "done").write_text("" if i == full else p.BACKING)
        mine = [n for n in p.stems() if n.startswith(folder.name + "/")]
        part = lambda *names: next((n for name in names for n in mine if f"({name})".casefold() in n.casefold()), "")
        vocals, music = part("Vocals"), part("Instrumental", "No Vocals")
        if i == full: p.set(split_vocals=vocals or p["split_vocals"])       # the words are always timed against all the vocals
        lost = [what for what, there in (("a vocals track", vocals or i != full), ("an instrumental track", music)) if not there]
        if lost: missing.append(f"{model} didn't make {' or '.join(lost)}.")
    if missing: tell(keys, "Split Vocals", "\n".join(missing) + "\nPick what to use in the Project Settings.")
    return "next"


def delete_split(keys, p, folder, model):
    """Delete one split, after asking.
    If the project uses it for the split vocals or in an Audio Sequence, the question says so. The split vocals are cleared; a sequence shows that its track is gone. folder:
    the split's folder in stems. model: its name as shown."""
    timing, heard = p["split_vocals"].startswith(folder + "/"), any(n.startswith(folder + "/") for _, n in p.tracks()); used = ["split vocals"] * timing + ["Audio Sequences"] * heard
    if not sure(keys, "Delete this split?", model + (f"\n\nThis project uses it for the {' and the '.join(used)}. You'll have to pick another one{' in the Project Settings' * timing}{' and' * (timing and heard)}{' in the Karaoke Editor' * heard}, or split again." if used else ""), "Yes, delete it"): return
    p.delete_split(folder)
    if timing: p.set(split_vocals="")


def split(p, method, model, folder):
    """Run Ultimate Vocal Remover on the song with one model, and put its WAV files in folder.
    They are made in a temporary folder first, so a split that is stopped leaves nothing behind.
    Drums, bass and so on are added up into one instrumental track."""
    temp = folder.with_name(".new"); shutil.rmtree(temp, ignore_errors=True); temp.mkdir(parents=True)
    try:
        with clock("Splitting..."):
            run("UVR_CLI", "separate", "--method", method, "--model", model, "--defaults", "--format", "WAV", "--set", "wav_type_set=32-bit Float", "--output", temp, p.song.resolve(), stdout=subprocess.DEVNULL, quiet=True)      # it warns about harmless things
        parts = {f.stem.rpartition("(")[2].rstrip(")").casefold(): f for f in temp.glob("*.wav")}
        if not parts: raise Stopped("Ultimate Vocal Remover finished, but wrote no files.")
        if "vocals" in parts and not {"instrumental", "no vocals"} & set(parts) and len(parts) > 2:     # drums, bass and so on: together they are the music
            import soundfile as sf
            rest = [sf.read(f, dtype="float32", always_2d=True) for n, f in parts.items() if n != "vocals"]
            sf.write(temp / f"{p.song.stem}_(Instrumental).wav", sum(x for x, _ in rest), rest[0][1], subtype="FLOAT")
        (temp / "done").touch()
        if folder.exists(): shutil.rmtree(folder)
        for wait in (0, .2, 1, 3):                      # a virus scanner may still be looking at the new files
            time.sleep(wait)
            try: return os.replace(temp, folder)
            except PermissionError: pass
        os.replace(temp, folder)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


# ------------------------------------------------------------- Lyric Importer

DATABASES = ["lrc.red", "lrclib.net"]                   # the first one is where it starts: it has the time of every word for many songs


def lyric_importer(keys, settings, p):
    """The Import Lyrics screen: from one of the databases on the web, or from a text file. Returns 'next' once lyrics are in the project."""
    web, database, file, at = True, 0, None, 2
    while True:
        k, at = pick(keys, "Import Lyrics", [Row("Source", ui.either(("Web", "File"), not web)), Row("Database", DATABASES[database]) if web else Row("File", file.name if file else pj.NONE),
                                             Row("Import Lyrics", error="" if web or file else "Pick a file first.")], at,
                     use=("left", "right"), screen="Lyric Importer")
        if k == "\x1b": return
        if at == 0: web = not web if k == "\r" else k == "left"
        elif k != "\r": continue
        elif at == 1 and web:
            i = drop_down(keys, "Database", DATABASES, database); database = database if i is None else i
        elif at == 1:
            if picked := ui.pick_path(keys, "Lyrics File", ui.TEXTS, file.parent if file else p.folder): file, at = picked, 2
        elif guard(keys, search, keys, settings, p, DATABASES[database]) if web else guard(keys, open_lyrics, p, file): return "next"


def open_lyrics(p, source):
    """Take a text file as the project's lyrics. It is read as UTF-8, UTF-16 or Windows-1252, whichever fits.
    Stops if it has no words in it or isn't text."""
    data = source.read_bytes()
    for coding in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
        try: text = data.decode(coding); break
        except UnicodeDecodeError: text = ""
    if "\0" in text or not re.search(r"\w", text): raise Stopped(f"There are no lyrics in {source}")
    p.add_lyrics(source.stem, text.replace("\r\n", "\n"))
    return "next"


SCORES = {}                                             # {(the vocals and when they were made, the lyrics): how well they match}
minutes = lambda s: f"{int(s) // 60}:{int(s) % 60:02}"


def score_key(p, text):
    """What a tested accuracy is remembered under in SCORES: the vocals file, when it was made, and the lyrics.
    So splitting again means testing again."""
    vocals = p.stem(p["split_vocals"])
    return (str(vocals), vocals and vocals.stat().st_mtime, text)


def search(keys, settings, p, database):
    """Search one of the DATABASES for this song's lyrics and list what it finds, the closest matches first unless the user sorts them.
    The row on top searches for another title and artist. Returns 'next' once lyrics are used."""
    from . import lrclib, lrcred
    site = {"lrc.red": lrcred, "lrclib.net": lrclib}[database]
    title, artist, length = p["title"], p["artist"], probe(p.song)[0]
    place, found, have = None, None, {l.raw.read_text(encoding="utf-8") for l in p.all_lyrics()}
    while True:
        if found is None:
            ui.busy(keys, f"Searching {database}..."); found = site.search(title, artist, length, p["album"])
            label = lambda e: f"{e['artist']} - {e['title']}" + (f" ({e['album']})" if e["album"] else "")
            near = {e["id"]: -n for n, e in enumerate(found)}; found.sort(key=lambda e: plain(label(e))); place = Place(1 + next((i for i, e in enumerate(found) if not near[e["id"]]), -1))      # on the closest one
        def about(e):
            """What is said next to one result:
            its length, and how far that is from the song's if it is 2 s or more, whether it has times for the words or the lines, its tested accuracy if there is one,
            and whether the project already has it."""
            off = e["length"] - length; score = SCORES.get(score_key(p, e["text"]))
            return "   ".join(filter(None, (minutes(e["length"]) + ("" if abs(off) < 2 else f" ({abs(off):.0f} s {'longer' if off > 0 else 'shorter'})"), "with word times" if e.get("words") else "with line times" if e["timed"] else "no line times",
                                            "" if score is None else f"accuracy {score:.1f}%", f"{GREEN}downloaded{OFF}" if e["text"] in have else "")))
        k, at = browse(keys, "Lyrics in the database", [label(e) for e in found], [near[e["id"]] for e in found], settings, "lyrics_sort", place, ["Search for something else"],
                       screen="Lyrics in the Database", head=f"This song is {minutes(length)} long. These lyrics are from https://{database}" if found else f"Nothing found on {database}." + (" Another database may have it: go back, and change Database." if database == DATABASES[0] else ""), sorts=LYRIC_SORTS, notes=[about(e) for e in found])
        if k == "\x1b": return
        if at is None: continue
        if at == 0:
            title, artist = type_text(keys, "Search", "Title", title), type_text(keys, "Search", "Artist", artist); found = None
        elif found_lyrics(keys, settings, p, found[at - 1], database): return "next"


class SpeechModel:
    """The speech model options of a screen: which one, and downloading it. Work runs while the screen stays as it is; leaving the screen ends it."""
    def __init__(self, settings):
        """Starts on the Speech Model of the App Settings, with nothing running."""
        self.name, self.percent, self.failed, self.doing, self.hand, self.stop = settings["preferred_speech_model"], 0, "", None, None, threading.Event()
    def __enter__(self):
        """Used with 'with', so that leaving the screen always ends the work."""
        return self
    def __exit__(self, *_):
        """Tell the work that is running to stop, and wait until it has."""
        self.stop.set()
        if self.hand: self.hand.join()

    @property
    def there(self):
        """Is the chosen model downloaded?"""
        return speech.downloaded(self.name)
    @property
    def busy(self):
        """The work that is running now, as the function that was started, or None."""
        return self.doing if self.hand and self.hand.is_alive() else None

    def start(self, act):
        """Run act on a thread of its own, so the screen keeps working. Clears the last error."""
        self.doing, self.failed = act, ""; self.hand = threading.Thread(target=act, name="speech", daemon=True); self.hand.start()

    def row(self):
        """The row that shows which model is chosen."""
        return Row("Speech Model", self.name)

    def action(self, row, why=""):
        """This row, or downloading the model while it isn't there. why: what to say behind the name of that, such as " (Optional)"."""
        size = SPEECH_MODELS[self.name]["size"]
        return row if self.there else Row(f"Download Speech Model{why}", f"{self.percent}% of {size}" if self.busy else f"{RED}Error:{OFF} {self.failed}" if self.failed else size)

    def choose(self, keys):
        """Pick another model. Does nothing while work is running."""
        if not self.busy: self.name = pick_speech_model(keys, "Speech Model", self.name)

    def download(self):
        """Download the chosen model, keeping percent up to date for the screen. Meant for start().
        If it fails, the reason goes in failed and the details in the log."""
        def tell(percent): self.percent = percent
        self.percent = 0
        try: speech.download(self.name, tell, self.stop)
        except KeyboardInterrupt: pass
        except Exception as x: log.write("the download failed\n" + traceback.format_exc()); self.failed = str(x)


def lyrics_name(e):
    """What lyrics from the database are called: "Artist - Title (Album)"."""
    return (f"{e['artist']} - {e['title']}" + (f" ({e['album']})" if e["album"] and e["album"] != e["title"] else ""))[:80].strip()


def found_lyrics(keys, settings, p, e, database):
    """One result from one of the DATABASES: read it, test it, use it. If every word has a time, using it also times the lyrics. Returns whether the lyrics are used."""
    from . import timing
    vocals, key = p.stem(p["split_vocals"]), score_key(p, e["text"])
    words = [re.sub(r"\[[\d:.]+\]", "", l).strip() for l in e["text"].splitlines()]; preview = "\n".join([w for w in words if w][:12]) + "\n..."
    began, error, at = 0, "", 2 if e.get("words") else 1      # with word times the speech model isn't needed, so the cursor isn't on it
    def test():
        """Measure how well these lyrics match the split vocals, and keep the result in SCORES.
        Meant for the model's start(); leaving the screen stops it. If it fails, error says why."""
        nonlocal error
        try:
            raw = p.folder / "build" / "test.txt"; raw.parent.mkdir(exist_ok=True); raw.write_text(e["text"], encoding="utf-8")
            SCORES[key] = timing.score(vocals, raw, model.stop)
        except KeyboardInterrupt: pass
        except Exception as x: log.write("the accuracy test failed\n" + traceback.format_exc()); error = str(x)
    def head():
        """The text above the rows: the first lines of the lyrics, and the accuracy.
        That is a percentage, Unknown with the last error if there was one, or how long the test has been running."""
        if model.busy == test: said = f"Testing... {minutes(time.monotonic() - began)}"
        else: said = f"{GREEN}{SCORES[key]:.1f}%{OFF}" if key in SCORES else "Unknown" + (f"   {RED}Error:{OFF} {error}" if error else "")
        return f"{preview}\n\nFrom        https://{database}\nAccuracy    {said}"
    with SpeechModel(settings) as model:
        rows = lambda: [model.row(), model.action(Row("Test Accuracy", error="" if vocals else "Split the vocals first."), " (Optional)" if e.get("words") else " (Optional, Recommended)"), Row("Use these lyrics")]
        while True:
            k, at = pick(keys, f"{e['artist']} - {e['title']}", rows, at, head, numbers=True, screen="Lyrics Found")
            if k == "\x1b": return False
            if at == 2:
                p.add_lyrics(lyrics_name(e), e["text"])
                if e.get("words") and not p.lyrics.timed: use_times(keys, settings, p, e["words"])       # work that was done on them before is kept
                return True
            if at == 0: model.choose(keys)
            elif model.busy: continue
            elif not model.there: model.start(model.download)
            else: error, began = "", time.monotonic(); SCORES.pop(key, None); model.start(test)


def use_times(keys, settings, p, found):
    """The lyrics in use came with the time of every word: move those to where this copy of the song has them, and they are timed.
    Says so if that may not have worked. found: as timing.time_words() gives it."""
    by, fits = task(keys, f"Fitting the word times to {p.name}", fit_times, settings, p, found, stopped="You stopped it. The lyrics are in the project, but aren't timed yet.")
    if fits: return
    why = "The word times may not fit your copy of the song. It could be another version, or a part could be missing." if p.stem(p["split_vocals"]) else "The vocals haven't been split yet, so the app couldn't check if the word times fit your copy of the song."
    tell(keys, "Check the timing", f"{why}\n\n" + (f"All words were moved {abs(by):.2f} s {'later' if by > 0 else 'earlier'}, which is the best guess. " if by else "")
         + "Listen to it in the Karaoke Editor. If everything is off by the same amount, go to the first word and press s to shift it all. Otherwise, use Auto-time Lyrics to time the words again.")


def fit_times(settings, p, found):
    """Move the words to where the split vocals have them, and lay them out. Returns (the seconds they moved, is that sure?): not at all and not sure without split vocals."""
    from . import fit
    vocals = p.stem(p["split_vocals"]); by, fits = fit.find(vocals, [(w["start"], w["end"]) for w in found["words"]]) if vocals else (0, False)
    move = lambda s: max(0, s + by)
    found = {"shift": by, "lines": [[move(s), ws] for s, ws in found["lines"]], "words": [{**w, "start": move(w["start"]), "end": move(w["end"])} for w in found["words"]]}
    lay_out(settings, p, p.lyrics, found)
    write(p.lyrics.timing, json.dumps(found, ensure_ascii=False, indent=1)); return by, fits


# --------------------------------------------------------- Lyric Auto-timer

def auto_timer(keys, settings, p):
    """The Auto-time Lyrics screen: pick the speech model and which split vocals to listen to, then time every word.
    Asks first if these lyrics already have timings, because they are replaced. Returns 'next' once they are timed."""
    lyrics = p.lyrics; stems = p.stems()
    vocals = {n.partition("/")[0]: n for n in reversed(stems) if "(vocals)" in n.casefold()}
    if p["split_vocals"] in stems: vocals[p["split_vocals"].partition("/")[0]] = p["split_vocals"]
    names = [vocals[m] for m in sorted(vocals)]
    use, at = names.index(p["split_vocals"]), 2
    with SpeechModel(settings) as model:
        rows = lambda: [model.row(), Row("Split Vocals", p.stem_name(names[use])), model.action(Row("Auto-time Lyrics"))]
        while True:
            k, at = pick(keys, "Auto-time Lyrics", rows, at, f"Lyrics: {lyrics.name}", numbers=True, screen="Lyric Auto-timer")
            if k == "\x1b": return
            if at == 0: model.choose(keys)
            elif at == 1:
                i = drop_down(keys, "Split Vocals", [p.stem_name(n) for n in names], use); use = use if i is None else i
            elif model.busy: continue
            elif not model.there: model.start(model.download)
            else: break
    if lyrics.words.exists() and not sure(keys, "Time these lyrics again?", f"\"{lyrics.name}\" already has timings. They will be replaced, with everything you changed by hand: words, timings, screens and cards. This cannot be undone.", "Yes, start over"): return
    task(keys, f"Timing the words of {p.name}", time_it, settings, p, lyrics, p.stem(names[use]))
    return "next"


def time_it(settings, p, lyrics, vocals):
    """Time the words with the speech model, and lay them out."""
    from . import timing
    lay_out(settings, p, lyrics, timing.time_words(vocals, lyrics.raw, lyrics.folder / "timing.new"))
    os.replace(lyrics.folder / "timing.new", lyrics.timing)


def lay_out(settings, p, lyrics, found):
    """Timed words -> screens: find the beat if that hasn't been done yet, and add the cards.
    What these lyrics had before is replaced: words, timings, every screens file and the history. Both formats then use 'Screens 1'."""
    from . import timing
    if not p.found_beats:
        print("   Finding the beat")
        timing.find_beats(p.music or p.song, p.folder / "beats.json")
    rows = lf.place_cards(timing.rows(found), settings["title_card"], settings["outro_card"], round(probe(p.song)[0] * 100))
    words, screens = lf.split(rows)
    for name in lyrics.screens(): lyrics.file(name).unlink()
    lyrics.history.unlink(missing_ok=True)
    lyrics.save(words, {"Screens 1": screens})
    p.use_screens(mp4="Screens 1", mp3g="Screens 1")


# -------------------------------------------- the Karaoke Editor and Project Builder

def karaoke_editor(keys, settings, p):
    """Open the Karaoke Editor, where the timing and the screens are edited.
    If the two formats have screens of their own, it asks which one to work on first. Stops if that screens file doesn't match the words."""
    from . import editor
    kind = "mp4"
    if p.screens("mp4") != p.screens("mp3g"):
        i = drop_down(keys, "Karaoke Editor", [(sizes.NAMES[kd], p.screens(kd)) for kd in KINDS], head="The two versions have screens of their own. Which one do you want to work on?")
        if i is None: return
        kind = KINDS[i]
    drifted(p, [kind]); editor.preview(keys, p, kind, settings)


def project_builder(keys, settings, p):
    """The Make Karaoke screen:
    a last look at the format, DiscID and file name, with what is worth a look and any silence that will be added, and then making the files.
    Asks before overwriting finished files."""
    from . import build, editor
    at = 99                                             # the last one: Make Karaoke
    while True:
        drifted(p, [kd for kd in KINDS if p["make"] in ("both", kd)]); ui.busy(keys, "Checking the song...")
        files = p.files(settings); length = build.length(p)
        looked = {kd: editor.problems(p, kd, settings, length) for kd in files}
        said = {}
        for kd, (texts, *_) in looked.items():
            for t in texts: said.setdefault(t, []).append(kd)
        notes = [("" if len(kds) == len(files) else sizes.NAMES[kds[0]] + ": ") + t for t, kds in said.items()]
        quiet = {}
        for kd, (_, *silence, start, end) in looked.items():
            for s, where, parts in zip(silence, ("start", "end"), (start, end)):
                if s: quiet.setdefault((where, f"{s:.1f}", counting.tenths(s, parts)), []).append(kd)
        rows = [format_row("Format", p["make"]), Row("DiscID", quote(p["disc_id"])), Row("File name", p.base(settings))]
        line = lambda text="": Row(text, fixed=True); names = max((len(what) for *_, parts in quiet for what, _ in parts), default=0)
        for (where, s, parts), kds in quiet.items():
            rows += [line(), line(f"Adding {s} s of silence at the {where}" + ("" if len(kds) == len(files) else f" of the {sizes.NAMES[kds[0]]}"))]
            rows += [line(f"   {what.ljust(names)}  {part:>5} s") for what, part in parts]
        rows += [line()] * bool(quiet) + [Row("Make Karaoke")]
        k, at = pick(keys, f"Make Karaoke: {p.name}", rows, at, (f"{YELLOW}Worth a look:{OFF}\n" + "\n".join("- " + n for n in notes)) if notes else "",
                     use=("left", "right"), screen="Project Builder")
        if k == "\x1b": return
        if at == 0: p.set(make=next_format(p["make"], k))
        elif k != "\r": continue
        elif at == 1: p.set(disc_id=type_text(keys, "DiscID", "", p["disc_id"]))
        elif at == 2: guard(keys, change_file_name, keys, settings, p)
        else:
            there = [f for f in files.values() if f.exists()]
            if there and not sure(keys, "Overwrite these files?", "\n".join(f"{f}   (made {time.strftime('%b %d, %H:%M', time.localtime(f.stat().st_mtime))})" for f in there), "Yes, overwrite"): continue
            def retry(file):
                """A finished file cannot be overwritten: ask whether to try again.
                The build is printing in the ordinary terminal then, so this takes the keys back for the question and gives them up again after it."""
                keys.__enter__()
                try: return drop_down(keys, f"Cannot overwrite {file.name}", ["Try again", "Leave the old one"], head="Is it open in a player? Close it first.") == 0
                finally: keys.__exit__(); ui.clean_page()
            made = task(keys, "", build.make, p, settings, retry)
            k, i = pick(keys, f"{GREEN}Done{OFF}", [Row("OK"), Row("Open the folder")], head="\n".join(map(str, made)))
            if (k, i) == ("\r", 1): show_folder(made[0])
            return


def show_folder(file):
    """Open the folder a finished file is in, in the computer's own file manager. On Windows and macOS the file is selected too."""
    if os.name == "nt": subprocess.Popen(f'explorer /select,"{file}"')
    else: subprocess.Popen(["open", "-R", str(file)] if sys.platform == "darwin" else ["xdg-open", str(file.parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def format_row(name, now):
    """A row with MP4, MP3+G and Both side by side, the chosen one highlighted. now: mp4, mp3g or both."""
    return Row(name, ui.either(FORMATS.values(), list(FORMATS).index(now)))


def next_format(now, k):
    """What a key on that row changes it to: Enter goes round, left and right stop at the ends."""
    at = list(FORMATS).index(now); last = len(FORMATS) - 1
    return list(FORMATS)[(at + 1) % (last + 1) if k == "\r" else max(0, at - 1) if k == "left" else min(last, at + 1)]


def change_stem(keys, p, key, title):
    """Pick which of the project's stems to use for key, such as 'split_vocals'. Stops if nothing has been split yet."""
    names = p.stems()
    if not names: raise Stopped("The vocals haven't been split yet.")
    i = drop_down(keys, title, [p.stem_name(n) for n in names], names.index(p[key]) if p[key] in names else 0)
    if i is not None: p.set(**{key: names[i]})


def change_file_name(keys, settings, p):
    """Ask what the finished files are called. Left empty, or the same as the Title Format, it follows the Title Format. Stops if it has a placeholder that doesn't exist."""
    name = type_text(keys, "File name", f"Without .mp4 or .zip. You can use {pj.placeholders()}. / can be used to make folders, such as {{Artist}}/{{Title}}. Leave it empty to use the Title Format from the App Settings.", p["file_name"] or settings["title_format"])
    pj.check_name(name); p.set(file_name="" if name == settings["title_format"] else name)


# ------------------------------------------------------------ Project Settings

LAG = 10                    # seconds: the furthest the full-song shift goes


def typed_shift(keys, p):
    """Ask for the full-song shift in seconds: how much later the words light up, negative for earlier.
    It is kept within 10 seconds either way and rounded to a hundredth. Stops if it isn't a number."""
    text = type_text(keys, "Full-song Shift", "Typically used to cause all words to highlight slightly before they should be sung - meaning a negative value\n\nLight up the words how many seconds later? (-0.5 = half a second earlier)", f"{p['full_song_shift']:.2f}")
    try: p.set(full_song_shift=max(-LAG, min(LAG, round(float(text.replace(",", ".")), 2))))
    except (ValueError, OverflowError): raise Stopped("That isn't a number of seconds.")


def typed_bpm(keys, p):
    """Ask how many beats per minute the song has. Left as it was, nothing changes; left empty, it is what the app found. Stops if it isn't a number that could be."""
    known = p["bpm"] or p.found_bpm; now = f"{known:g}" if known else ""
    text = type_text(keys, "BPM", "Beats per minute. Count-ins that count beats go by it." + (f" The app found {p.found_bpm:g}. Leave it empty to use that." if p.found_bpm else ""), now)
    if text == now: return
    try: bpm = float(text.replace(",", ".")) if text else None
    except ValueError: bpm = 0
    if bpm is not None and not pj.BPM[0] <= bpm <= pj.BPM[1]: raise Stopped(f"Type a number from {pj.BPM[0]} to {pj.BPM[1]}.")
    p.set(bpm=bpm)


def pick_downbeat(keys, settings, p):
    """Open the Karaoke Editor only to pick the word the downbeat is on. It shows the MP4's screens, and stops if they don't match the words."""
    from . import editor
    drifted(p, ["mp4"]); editor.preview(keys, p, "mp4", settings, downbeat=True)


SONG_INFO = [("title", "Title"), ("artist", "Artist"), ("album", "Album"), ("released", "Released"), ("writers", "Writers"), ("label", "Label")]


def project_settings(keys, settings, p):
    """The Project Settings screen, under three headers: what is known about the song; the colors, stems, lyrics, screens and shift; and the files that are made.
    Changing the title or artist can rename the project's folder too."""
    at, message, opened = 0, "", set()
    stems, info = {"Split Vocals": "split_vocals"}, {name: key for key, name in SONG_INFO}
    screens, fonts = ({f"{sizes.NAMES[kd]} {what}": kd for kd in KINDS} for what in ("Screens", "font size"))
    more = {"Full-song Shift": ((", .", "adjust timing"), ("< >", "fine adjust"))}
    while True:
        l = p.lyrics; timed = bool(l and l.timed); not_yet = "" if timed else "There are no timed lyrics yet."
        size = {kd: str(p["font_size"][kd]) if p["font_size"][kd] == "automatic" else f"{p['font_size'][kd]} pixels" for kd in KINDS}; shift = p["full_song_shift"]
        rows = [Row("Song Info", header=True), *(Row(name, quote(p[key])) for name, key in info.items()), Row("Look up Meta Info Online"),
                Row("Karaoke Settings", header=True), Row("Colors", swatches(p.colors(settings)) if p["colors"] else "<App Default>"),
                *(Row(name, p.stem_name(p[key]) if p.stem(p[key]) else pj.NONE, error="" if p.stems() else "The vocals haven't been split yet.") for name, key in stems.items()),
                Row("Raw Lyric File", l.name if l else pj.NONE, error="" if p.all_lyrics() else "No lyrics have been imported yet."),
                *(Row(name, p.screens(kd) if timed else pj.NONE, error=not_yet) for name, kd in screens.items()),
                Row("Full-song Shift", f"{abs(shift):.2f} s {'later' if shift > 0 else 'earlier'} than sung" if shift else pj.NONE),
                Row("BPM", f"{p['bpm']:g}" + (f"   the app found {p.found_bpm:g}" if p.found_bpm else "") if p["bpm"] else f"{p.found_bpm:g}" if p.found_bpm else pj.NONE),
                Row("Build Settings", header=True), Row("DiscID", quote(p["disc_id"])), Row("File name", p["file_name"] or settings["title_format"]), format_row("Build Format", p["make"]),
                *(Row(name, size[kd]) for name, kd in fonts.items())]
        more["Colors"] = (("DELETE", "back to the App Default"),) * bool(p["colors"]); more["BPM"] = (("DELETE", "back to what the app found"),) * bool(p["bpm"])
        k, at = pick(keys, f"Project Settings: {p.name}", rows, at, message=message, screen="Project Settings", use=("left", "right", ",", ".", "<", ">", "del"), more=lambda at: more.get(rows[at].label, ()), opened=opened); message = ""
        if k == "\x1b": return
        name = rows[at].label
        if name == "Full-song Shift" and k in (",", ".", "<", ">"):
            p.set(full_song_shift=max(-LAG, min(LAG, round(shift + (.01 if k in "<>" else .05) * (1 if k in ".>" else -1), 2))))
        elif name == "Colors" and k == "del": p.set(colors={})
        elif name == "BPM" and k == "del": p.set(bpm=None)
        elif name == "Build Format" and k in ("\r", "left", "right"): p.set(make=next_format(p["make"], k))
        if k != "\r" or name == "Build Format": continue
        if name == "Look up Meta Info Online":
            known = {"song": p.song, **{key: p[key] for key in info.values()}}; before = dict(known); message = guard(keys, look_up, keys, known) or ""
            if known != before: p.set(**{key: known[key] for key, _ in songinfo.MORE})
        elif name in info:
            key = info[name]; new = type_text(keys, name, name, p[key])
            if key in ("title", "artist") and new != p[key]: guard(keys, rename, keys, settings, p, key, new)
            else: p.set(**{key: new})
        elif name == "DiscID": p.set(disc_id=type_text(keys, "DiscID", "", p["disc_id"]))
        elif name == "File name": guard(keys, change_file_name, keys, settings, p)
        elif name == "Raw Lyric File": guard(keys, pick_lyrics, keys, p)
        elif name in stems: guard(keys, change_stem, keys, p, stems[name], name)
        elif name in screens: guard(keys, pick_screens, keys, p, screens[name])
        elif name in fonts: guard(keys, font_size, keys, p, fonts[name])
        elif name == "Full-song Shift": guard(keys, typed_shift, keys, p)
        elif name == "BPM": guard(keys, typed_bpm, keys, p)
        else: colors(keys, p.colors(settings), lambda new: p.set(colors=new))


def rename(keys, settings, p, key, new):
    """Change the project's title or artist; key says which. Stops if it would be empty, or if another project already has that title and artist.
    Then offers to rename the project's folder to match. Without keys it doesn't ask, and the folder keeps its name."""
    if not new: raise Stopped(f"A project needs {'a title' if key == 'title' else 'an artist'}.")
    names = {"title": p["title"], "artist": p["artist"], key: new}; other = pj.find(settings, names["artist"], names["title"])
    if other and other.folder.resolve() != p.folder.resolve(): raise Stopped(f"There already is a project called {other.name}.")
    p.set(**{key: new})
    wanted = safe(p.name)
    if p.folder.name == wanted or not (keys and drop_down(keys, "Rename the project's folder too?", ["Yes", "No"], head=f"{p.folder.name}\n-> {wanted}") == 0): return
    target = p.folder.with_name(wanted)
    if target.exists() and target.resolve() != p.folder.resolve(): raise Stopped(f"There already is a folder called {wanted}. The project's own folder keeps its name.")
    try: os.rename(p.folder, target)
    except OSError as e: raise Stopped(f"The folder cannot be renamed. Is something in it open?\n{e}")
    p.folder = target


def pick_lyrics(keys, p):
    """The Raw Lyric Files, with DELETE to get rid of one."""
    at = None
    while True:
        items = p.all_lyrics()
        if not items: return
        if at is None: at = next((i for i, l in enumerate(items) if l.name == p["raw_lyric_file"]), 0)
        k, at = pick(keys, "Raw Lyric File", [Row(l.name, "timed" if l.timed else "not timed yet") for l in items], at, more=(("DELETE", "delete it"),), use=("del",), screen="Project Settings")
        if k == "\x1b": return
        l = items[at]
        if k == "\r": p.set(raw_lyric_file=l.name); return
        if sure(keys, f"Delete \"{l.name}\"?", f"Its timings and screens go with it. {WARNING}" if l.words.exists() else "Are you sure?", "Yes, delete it"):
            shutil.rmtree(l.folder); kept = {n: v for n, v in p["screens"].items() if n != l.name}
            left = p.all_lyrics(); p.set(screens=kept, raw_lyric_file=p["raw_lyric_file"] if p["raw_lyric_file"] != l.name else left[0].name if left else ""); at = 0


def pick_screens(keys, p, kind):
    """Pick which screens file a format uses, or make a copy of the one it uses now and use that. DELETE removes one that neither format uses."""
    l, at = p.lyrics, None
    while True:
        names = l.screens(); now = {kd: p.screens(kd) for kd in KINDS}
        if at is None: at = names.index(now[kind])
        k, at = pick(keys, f"{sizes.NAMES[kind]} Screens", [Row(n, "used by the " + " and the ".join(sizes.NAMES[kd] for kd in KINDS if now[kd] == n) if n in now.values() else "") for n in names] + [Row("Make a copy", f"of {now[kind]}, and use that")], at,
                     "Where the lines and screens end. The words and their timings are the same in all of them.", more=(("DELETE", "delete it"),), use=("del",), screen="Project Settings")
        if k == "\x1b": return
        if at == len(names):
            if k == "\r": p.use_screens(**{kind: l.copy_screens(now[kind])}); return
        elif k == "\r": p.use_screens(**{kind: names[at]}); return
        elif names[at] in now.values(): fail(keys, f"\"{names[at]}\" is in use, so it cannot be deleted.")
        elif sure(keys, f"Delete \"{names[at]}\"?", f"Its screens and lines are gone after that. {WARNING}", "Yes, delete it"): l.file(names[at]).unlink()


def font_size(keys, p, kind):
    """Ask for a format's font size in pixels, a whole number from 6 to 200.
    Empty or 'automatic' has the app work out the largest size that fits every screen. Stops on anything else."""
    now = p["font_size"][kind]; low = sizes.LIMIT[kind]
    text = type_text(keys, f"{sizes.NAMES[kind]} font size", f"In pixels. Leave it empty to have the app work out the largest size that fits every screen. Under {low} is hard to read. Lines that are too small, or don't fit, turn red in the Karaoke Editor.", "" if now == "automatic" else str(now))
    if not text or text.casefold() == "automatic": value = "automatic"
    elif text.isdecimal() and 6 <= int(text) <= 200: value = int(text)
    else: raise Stopped("Type a whole number from 6 to 200.")
    p.set(font_size={**p["font_size"], kind: value})


# ----------------------------------------------------------------------- start

def main():
    """Start the app: load the settings and show the main menu. With a song file on the command line it goes to New Project first.
    Exits if it isn't run in a terminal window."""
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty(): sys.exit("EZ Karaoke needs a terminal window.")
    paths.started(); settings = Settings(); paths.use(settings.data)
    check = update.Check()
    with ui.Keys() as keys:
        if len(sys.argv) > 1: guard(keys, new_project, keys, settings, Path(sys.argv[1]))
        main_menu(keys, settings, check)
    log.write("quit")


def start():
    """Start the app, and if it cannot go on, say why. Returns the exit code."""
    log.write(f"started EZ Karaoke {VERSION}")
    if not memory.limit(): log.write("no limit on the memory")          # before anything else is started
    try:
        main()
    except Stopped as e:
        log.write(f"stopped: {e}"); wait = str(e)
    except KeyboardInterrupt:
        wait = ""
    except Exception as e:
        log.write("crashed\n" + traceback.format_exc())
        wait = f"{went_wrong(e)}\nThe details are in {log.LOG}"
    else: wait = ""
    if wait:                                            # don't let the window close before this can be read
        input(f"\n{wait}\n\nPress Enter to close. ")
    return int(bool(wait))
