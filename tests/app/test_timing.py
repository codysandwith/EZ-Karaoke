"""Auto-timing, with a stand-in for the speech model."""
from ez_karaoke import app
from stage import CR, ESC


def test_auto_time(go, lyrics, speech_model):
    p = lyrics
    go(app.project_screen, "3", "!Timing has only", "?Lyrics: ", "?1. Speech Model MMS_FA", "1", CR, "2", "?v4 _ htdemucs", "@becruily", "?2. Split Vocals becruily_deux: Vocals", "?3. Download Speech Model 1.2 GB", "!3. Auto-time", "3", "?3. Auto-time Lyrics", "3", "?Karaoke Editor", ESC, args=(p,))
    w, s = p.lyrics.read()
    assert "[^^^{title}\\n\\n___In the style of\\n\\n^^^{artist}@0:00.00]" in w and " | mp4 pic (mp4).png]" in w and "one two three\nfour five six\nseven eight nine\n" in s["Screens 1"], (w, s)


def test_already_timed(go, timed, speech_model):
    p = timed
    go(app.project_screen, "3", CR, "?already has timings", CR, ESC, args=(p,))
