"""The App Settings."""
from ez_karaoke import app, editor, project as pj
import pytest
from ez_karaoke import speech, ui, work
from stage import CR, ESC, plain, tone


def test_no_settings_file(room):
    """Settings."""
    with pytest.raises(work.Stopped) as e:
        pj.Settings(room / "none.yml")
    assert "missing" in str(e.value)


def test_folders_next_to_the_app():
    assert pj.Settings.folder("<here>/Projects") == pj.ROOT / "Projects" and pj.Settings.shown(pj.ROOT / "Projects") == "<here>/Projects"


def test_change_settings(go, reload):
    go(app.app_settings, "@Audio ▶", "right@Master Volume", *["left"] * 3, "?85%", "@Master Volume", "=42", "?42%", "left", "?35%", "@Master Volume", "=300", "?Type a number", CR, "?35%",
        "@Default Project", "@Title Format", "?You can use {DiscID}, {Artist}", "={Titel}", "?There is no {Titel}", CR, "@Title Format", "=same", "?the same file name", CR, "?{DiscID} - {Artist} - {Title}", "@Title Format", "={title} by {artist}", "?{title} by {artist}", "@Default DiscID", "!new projects", "=1234", "@Edit Title Card", "@Minimum Time", "?added to the front of them", "=3.5", "?(s) 3.5", ESC,
        "@Edit Outro Card", "@Minimum Time", "?added to the end of them", "=2", "?(s) 2", "@Minimum Time", "=61", "?Type a number from 0 to 60", CR, "?(s) 2", ESC, ESC)
    s = reload()
    assert (s["master_volume"], s["title_format"], s["default_disc_id"], s["minimum_title_card_time"], s["minimum_outro_card_time"]) == (35, "{title} by {artist}", "1234", 3.5, 2), s


def test_an_empty_title_format_is_the_standard_one(settings, go):
    settings.set(title_format="{Title}")
    go(app.app_settings, "@Default Project", "@Title Format", "=", ESC)
    assert settings["title_format"] == "{DiscID} - {Artist} - {Title}"


@pytest.mark.parametrize(("there", "read"), [("DiscID - Artist - Title", "{DiscID} - {Artist} - {Title}"), ("Title - Artist DiscID", "{Title} - {Artist} {DiscID}"), ("Title Only", "{Title}"), ("''", "{DiscID} - {Artist} - {Title}"), ("'{artist}'", "{artist}")])
def test_a_title_format_from_before_is_still_read(room, there, read):
    file = room / "old.yml"; file.write_text(f"title_format: {there}\n", encoding="utf-8")
    assert pj.Settings(file)["title_format"] == read


@pytest.mark.parametrize("wrong", ["'{Titel}'", "mine"])
def test_a_title_format_that_cannot_be(room, wrong):
    file = room / "wrong.yml"; file.write_text(f"title_format: {wrong}\n", encoding="utf-8")
    with pytest.raises(work.Stopped) as e: pj.Settings(file)
    assert "title_format" in str(e.value) and "{Title}" in str(e.value)


def test_the_headers(go, settings):
    """They are all closed every time the screen opens, and stay open while it is. What is under them, in order."""
    closed = ("?Directories ▶", "?Audio ▶", "?Default Project Settings ▶", "?Default Models ▶", "!Projects Directory", "!Master Volume", "!Colors", "!Speech Model", "!Graphics", "!Preferred")
    go(app.app_settings, *closed, "@Directories", "@Audio ▶", "@Audio Device", ESC, "?Directories ▼", "?Audio ▼", "?Default Models ▶", ESC)
    go(app.app_settings, *closed, ESC)
    class Reader:
        """Opens every header, from the last to the first, and keeps the page."""
        def __init__(s): s.steps = ["end", CR, "home", "down", "down", CR, "home", "down", CR, "home", CR, ESC]
        def wait(s, draw): s.page = plain(draw(140, 60)); return s.steps.pop(0)
    settings.set(projects_directory="<here>/Projects")       # a long one would take two lines
    k = Reader(); app.app_settings(k, settings)
    names = ["Directories ▼", "Projects Directory", "Finished Karaoke Directory", "Audio ▼", "Audio Device", "Master Volume", "Default Project Settings ▼", "Colors", "Edit Title Card", "Edit Outro Card",
             "Title Format", "Default DiscID", "Default Build Format", "Default Pitch Pipe Volume", "Default Models ▼", "Full Vocal Split Model", "Backing Vocal Split Model", "Speech Model"]
    lines = [l.strip() for l in k.page.split("\n") if l.strip()][1:-1]
    assert len(lines) == len(names) and all(l.startswith(n) for l, n in zip(lines, names)), lines
    assert "Edit Title Card" in lines and "Edit Outro Card" in lines, lines      # nothing next to them


def test_default_pitch_pipe_volume(settings, reload, go):
    """The same control as Master Volume, and neither changes the other."""
    assert settings["default_pitch_pipe_volume"] == 100
    go(app.app_settings, "@Default Project", "right@Default Pitch Pipe Volume", "?100%", "left", "left", "?left/right volume", "?90%", "@Default Pitch Pipe Volume", "=42", "?42%", "left", "?35%", "@Default Pitch Pipe Volume", "=101", "?Type a number from 0 to 100", CR, ESC)
    s = reload(); assert (s["default_pitch_pipe_volume"], s["master_volume"]) == (35, 100)


def test_volume_bar():
    assert [ui.volume_bar(v) for v in (100, 60, 0)] == ["-" * 20 + "[] 100%", "-" * 12 + "[]" + "-" * 8 + " 60%", "[]" + "-" * 20 + " 0%"]


def test_folders(room, settings, go, reload, picks):
    picks(room / "Done", room / "Other")
    (room / "Done").mkdir()
    (room / "Other").mkdir()
    go(app.app_settings, "@Directories", "?<Projects Directory>", "@Finished Karaoke Directory", "@Pick a folder", "@Projects Directory", "?stay where they are", CR, ESC)
    assert reload()["finished_karaoke_directory"] == str(room / "Done") and settings.projects == room / "Other"
    settings.set(projects_directory=str(room / "Projects"))
    go(app.app_settings, "@Directories", "@Finished Karaoke Directory", "@<Projects Directory>", ESC)
    assert settings["finished_karaoke_directory"] == ""


def test_default_speech_model(settings, go):
    go(app.app_settings, "@Default Models", "?Speech Model MMS_FA", "@Speech Model", "?not downloaded", "@MMS_FA", ESC)
    assert settings["preferred_speech_model"] == "MMS_FA" and not speech.FOLDER.exists()


def test_a_downloaded_speech_model_is_green_and_another_yellow(monkeypatch):
    for there, words in ((True, f"{ui.GREEN}downloaded{ui.OFF}"), (False, f"{ui.YELLOW}not downloaded, 1.2 GB{ui.OFF}")):
        monkeypatch.setattr(speech, "downloaded", lambda name: there); pages = []
        class Reader:
            def wait(s, draw): pages.append("\n".join(draw(80, 24))); return ESC
        assert app.pick_speech_model(Reader(), "Speech Model", "MMS_FA") == "MMS_FA" and words in pages[0], pages


def test_audio_device(settings, go):
    go(app.app_settings, "@Audio ▶", "@Audio Device", "?<System Default>", ESC, ESC)
    settings.set(audio_device="Gone")
    with pytest.raises(work.Stopped) as e:
        editor.find_device("Gone")
    assert "isn't connected" in str(e.value)
    go(app.app_settings, "@Audio ▶", "@Audio Device", "?not connected", "@<System Default>", ESC)
    assert settings["audio_device"] == ""


def test_the_chosen_option_is_highlighted():
    assert plain([ui.either(("Copy", "Move"), 1)]) == "Copy / Move" and f"{ui.CHOSEN}Move{ui.OFF}" in ui.either(("Copy", "Move"), True) and f"{ui.CHOSEN}Copy{ui.OFF}" in ui.either(("Copy", "Move"), False)


def test_colors(settings, go, reload, made):
    """Colors: the app's, a project's own, and in the finished files."""
    p = made
    go(app.app_settings, "@Default Project", "@Colors", "?Preview", "/", "?Help: Colors", CR, "right", "right", "left", "left", "left", "?  0 ", "down", "\t", "left", "\t", *["left"] * 12, CR, "!type a number", "!From 0 to 15", ESC, ESC)
    assert reload().colors == {"background": (0, 0, 0), "unsung": (15, 14, 3), "sung": (4, 7, 12)}, reload().colors
    assert p.colors(settings) == settings.colors and p["colors"] == {}


def test_moving_around_in_colors_changes_nothing(settings, go, reload):
    before = settings.colors
    go(app.app_settings, "@Default Project", "@Colors", *["down", "\t"] * 9, *["up", "\t"] * 4, CR, ESC, ESC)
    assert reload().colors == before


def test_colors_that_are_none():
    for bad in ("1 2", "1 2 16", "red", "-1 0 0"):
        with pytest.raises(work.Stopped) as e:
            pj.rgb(bad, "x")
        assert "0 to 15" in str(e.value)


def test_text_of_the_outro_card(settings, go):
    go(app.app_settings, "@Default Project", "@Edit Outro Card", "@Text", *["left"] * 80, "\r", *["right"] * 80, "\r", "\r", ESC, "?<Blank Line>\n", ESC, ESC)
    assert (t := settings["outro_card"]["text"]).startswith("\n_") and t.endswith("Copyright\n{label}\n\n"), t


def test_default_build_format(settings, reload, go, room):
    """The last of the Default Project Settings. New projects start with it, and the ones that are there keep theirs."""
    old = pj.Project.make(room / "Projects" / "old", song="a.wav", title="Old", artist="Me")
    assert settings["default_build_format"] == "both"
    go(app.app_settings, "@Default Project", "?Default Build Format MP4 / MP3+G / Both\n Default Pitch Pipe Volume", "left@Default Build Format", ESC); assert reload()["default_build_format"] == "mp3g"
    go(app.app_settings, "@Default Project", "left@Default Build Format", "left", ESC); assert reload()["default_build_format"] == "mp4"
    song = tone(room / "new.wav")
    go(app.new_project, "@Title", "=New", "@Artist", "=Me", "@Continue", ESC, args=(song,))
    made = {p["title"]: p["make"] for p in pj.projects(settings)}
    assert made == {"New": "mp4", "Old": "both"} and pj.Project(old.folder)["make"] == "both", made
    settings.set(default_build_format="cassette"); assert reload()["default_build_format"] == "both"
