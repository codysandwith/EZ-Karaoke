"""Importing lyrics: the database and a text file."""
from ez_karaoke import app, speech, timing, work
from stage import CR, ESC


def test_search_test_and_import(room, go, backed, database):
    p = backed
    class Then(str):                                        # a step that does something by itself, and presses a key that means nothing
        act = None
    go_on = Then("~")
    go_on.act = lambda: (room / "far.bin").write_bytes(b"x" * 3_000_000)
    go(app.project_screen, "2", "?Web / File", "?Database lrclib.net", "@Database", "@lrclib.net", "@Import Lyrics", "?66 s longer", "?Nobody - Made Up (First)", "@Nobody - Made Up", "?...\n\n Accuracy Unknown\n", "?1. Speech Model MMS_FA", "?2. Download Speech Model (Optional, Recommended) 1.2 GB", "1", "?not downloaded, 1.2 GB", CR, "2", "?Error: The speech model cannot be downloaded", "!Test Accuracy", go_on, "2", "?2. Test Accuracy", "?Accuracy Unknown", "2", "?Accuracy 83.2%", "?3. Use these lyrics", "1", "?MMS_FA downloaded", CR, ESC, "?accuracy 83.2%", "@Nobody - Made Up (live)", "@Use these lyrics", "?Auto-time", "2", "@Import Lyrics", "?downloaded", CR, "?Accuracy 83.2%", "3", "2", "@Import Lyrics", "@Search for", "=Nope", "=x", "?Nothing found", ESC, "?Web / File", ESC, ESC, args=(p,))
    assert [l.name for l in p.all_lyrics()] == ["Nobody - Made Up (First)", "Nobody - Made Up (live)"] and p["raw_lyric_file"] == "Nobody - Made Up (First)"


def test_a_test_that_fails(go, backed, database):
    p = backed
    speech.folder().mkdir(parents=True)
    (speech.folder() / "model.pt").write_bytes(b"x")
    def broken(*a): raise work.Stopped("no good")
    fine, timing.score = timing.score, broken
    app.SCORES.clear()
    go(app.project_screen, "2", CR, CR, "2", "?Accuracy Unknown Error: no good", ESC, ESC, ESC, ESC, args=(p,))
    timing.score = fine


def test_from_a_text_file(room, go, picks, picture, backed, database):
    p = backed
    mine = room / "mine.txt"
    mine.write_bytes("caf\xe9 one\r\ntwo".encode("cp1252"))
    picks("", mine, picture)
    go(app.project_screen, "2", "right@Source", "!left/right", "!Database", "?File <None>", "@Import Lyrics", "?Error: Pick a file first", "@File  ", "?<None>", "@File  ", "?mine.txt", CR, "2", "@Source", "@File  ", CR, "?no lyrics in", CR, "?pic.png", "left@Source", "?Database", ESC, ESC, args=(p,))
    assert p["raw_lyric_file"] == "mine" and p.lyrics.raw.read_text(encoding="utf-8") == "café one\ntwo"


def test_sort_and_search_the_matches(go, reload, backed, database):
    """The closest match first, with the cursor on it, and the search for another song on top."""
    go(app.project_screen, "2", "@Import Lyrics", "?Sort: Closest match / Alphabetical", "?with line times", "/", *"live", "!(First)", "?no line times", CR, "\t", "?(live)", ESC, "?(First)",
       "@Search for something else", "=Nope", "=Nobody", "?Nothing found.", "!Sort:", ESC, ESC, ESC, args=(backed,))
    assert reload()["lyrics_sort"] == "alphabetical"
