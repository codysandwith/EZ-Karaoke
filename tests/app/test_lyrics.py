"""Importing lyrics: the database and a text file."""
import json

from ez_karaoke import app, fit, lyricfile as lf, speech, timing, work
from stage import CR, ESC


def test_search_test_and_import(room, go, backed, database):
    p = backed
    class Then(str):                                        # a step that does something by itself, and presses a key that means nothing
        act = None
    go_on = Then("~")
    go_on.act = lambda: (room / "far.bin").write_bytes(b"x" * 3_000_000)
    go(app.project_screen, "2", "?Web / File", "?Database lrc.red", "@Database", "@lrclib.net", "?Database lrclib.net", "@Import Lyrics", "?These lyrics are from https://lrclib.net", "?66 s longer", "?Nobody - Made Up (First)", "@Nobody - Made Up", "?...\n\n From https://lrclib.net\n Accuracy Unknown\n", "?1. Speech Model MMS_FA", "?2. Download Speech Model (Optional, Recommended) 1.2 GB", "1", "?not downloaded, 1.2 GB", CR, "2", "?Error: The speech model cannot be downloaded", "!Test Accuracy", go_on, "2", "?2. Test Accuracy", "?Accuracy Unknown", "2", "?Accuracy 83.2%", "?3. Use these lyrics", "1", "?MMS_FA downloaded", CR, ESC, "?accuracy 83.2%", "@Nobody - Made Up (live)", "@Use these lyrics", "?Auto-time", "2", "@Database", "@lrclib.net", "@Import Lyrics", "?downloaded", CR, "?Accuracy 83.2%", "3", "2", "@Database", "@lrclib.net", "@Import Lyrics", "@Search for", "=Nope", "=x", "?Nothing found on lrclib.net.", "!Another database", ESC, "?Web / File", ESC, ESC, args=(p,))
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
    go(app.project_screen, "2", "@Database", "@lrclib.net", "@Import Lyrics", "?Sort: Closest match / Alphabetical", "?with line times", "/", *"live", "!(First)", "?no line times", CR, "\t", "?(live)", ESC, "?(First)",
       "@Search for something else", "=Nope", "=Nobody", "?Nothing found on lrclib.net.", "!Sort:", ESC, ESC, ESC, args=(backed,))
    assert reload()["lyrics_sort"] == "alphabetical"


def words_of(p): return [(w[0][0], w[0][1]) for row in lf.join(p.lyrics.words.read_text(encoding="utf-8"), p.lyrics.file("Screens 1").read_text(encoding="utf-8")) if row[0] == "line" for w in row[1]]


def test_word_times_are_used_right_away(go, backed, database, speech_model):
    """Every word has a time: using the lyrics also times them, without the speech model. They can still be timed again."""
    p, asked = backed, []
    fit.find = lambda vocals, words: asked.append((vocals, words)) or (.5, True)
    def no(*a): raise AssertionError("the speech model isn't needed")
    timing.time_words = timing.score = no
    go(app.project_screen, "2", "?Database lrc.red", "@Import Lyrics", "?These lyrics are from https://lrc.red", "?with word times", "?with line times", "@Nobody - Made Up (Red)", "?From https://lrc.red", "?(Optional) 1.2 GB", "!Recommended", CR, "?Auto-time Lyrics done", "!Check the timing", "3", "?Auto-time Lyrics", ESC, ESC, args=(p,))
    assert asked == [(p.stem(p["split_vocals"]), [(1, 1.4), (1.5, 2), (4, 5)])]
    assert words_of(p) == [("one", 150), ("two", 200), ("three", 450)] and p.lyrics.timed and p.found_beats
    found = json.loads(p.lyrics.timing.read_text(encoding="utf-8")); assert found["shift"] == .5 and found["words"][0]["end"] == 1.9
    assert p.lyrics.screens() == ["Screens 1"] and "title" in p.lyrics.words.read_text(encoding="utf-8")


def test_work_on_the_same_lyrics_is_kept(go, backed, database, speech_model):
    fit.find = lambda vocals, words: (0, True)
    use = ("2", "@Import Lyrics", "@Nobody - Made Up (Red)", "@Use these lyrics")
    go(app.project_screen, *use, ESC, args=(backed,))
    new = backed.lyrics.words.read_text(encoding="utf-8").replace("one@", "won@"); backed.lyrics.words.write_text(new, encoding="utf-8")
    file = backed.lyrics.file("Screens 1"); file.write_text(file.read_text(encoding="utf-8").replace("one", "won"), encoding="utf-8")
    go(app.project_screen, *use, ESC, args=(backed,))
    assert backed.lyrics.words.read_text(encoding="utf-8") == new


def test_it_says_when_word_times_may_not_fit(go, backed, database, speech_model):
    """Moved before the start of the song, a word is at the very start."""
    fit.find = lambda vocals, words: (-1.25, False)
    go(app.project_screen, "2", "@Import Lyrics", "@Nobody - Made Up (Red)", "@Use these lyrics", "?Check the timing", "?another version", "?1.25 s earlier", CR, "?Auto-time Lyrics done", ESC, args=(backed,))
    assert words_of(backed) == [("one", 0), ("two", 25), ("three", 275)]


def test_word_times_without_split_vocals(go, made, database, speech_model):
    go(app.project_screen, "2", "@Import Lyrics", "@Nobody - Made Up (Red)", "@Use these lyrics", "?haven't been split yet", "!All words were moved", CR, ESC, args=(made,))
    assert words_of(made) == [("one", 100), ("two", 150), ("three", 400)]


def test_line_times_still_need_the_auto_timer(go, backed, database):
    go(app.project_screen, "2", "@Import Lyrics", "@Nobody - Made Up (demo)", "?(Optional, Recommended)", "@Use these lyrics", "?Auto-time Lyrics", ESC, args=(backed,))
    assert backed.lyrics and not backed.lyrics.timed


def test_a_song_that_lrc_red_does_not_have(go, backed, database):
    go(app.project_screen, "2", "@Import Lyrics", "@Search for", "=Nope", "=x", "?Nothing found on lrc.red. Another database may have it", ESC, ESC, ESC, args=(backed,))
