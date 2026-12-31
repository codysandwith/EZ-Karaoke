"""Splitting the vocals, with a stand-in for UVR."""
from ez_karaoke import app
from stage import CR, ESC


def test_the_models_uvr_has(uvr):
    assert app.uvr_models() == [("vr", "Old One"), ("mdx", "other.ckpt"), ("mdx", "becruily_deux.ckpt"), ("demucs", "v4 | htdemucs")]


def test_split_vocals(go, uvr, made):
    p, asked = made, uvr
    go(app.project_screen, "1", "!Not This", CR, "?done", "!Yes", ESC, args=(p,))
    assert p["split_vocals"] == "becruily_deux.ckpt/song_(Vocals).wav" and p.stem_name(p.music.relative_to(p.folder / "stems").as_posix()) == "becruily_deux: Instrumental" and p.tracks() == [], p.data
    go(app.project_screen, "1", "?Split Vocals", CR, "?already been run", "@Use that result", ESC, args=(p,))
    assert len(asked) == 1
    go(app.project_screen, "1", "@Full Vocal Split Model", "?already run", "@v4", "@Split Vocals", ESC, args=(p,))
    assert p.music.parent.name == "v4 _ htdemucs" and len(p.stems()) == 6 and not (p.folder / "stems" / ".new").exists()
    assert p["split_vocals"].startswith("v4") and p.tracks() == []


def test_split_with_the_backing_vocals(go, reload, uvr, split):
    """With a backing split: the words keep the full split's vocals, the music comes from the other one."""
    p, asked = split, uvr
    go(app.project_screen, "1", "!Backing Vocal Split Model", "right@Include", "!Backing Vocal Split Model", "left", "?Backing Vocal Split Model", "?Yes / No", "?Existing Splits\n\n  Without Backing Vocals:\n   becruily_deux.ckpt \n   v4 | htdemucs \n\n  With Backing Vocals:\n   <None>", "@Backing Vocal Split Model", "@other.ckpt", "@Split Vocals", "?becruily_deux.ckpt", "@Use that result", ESC, args=(p,))
    assert p["split_vocals"].startswith("becruily") and p.tracks() == [] and len(asked) == 1, (p.data, asked)
    assert reload()["preferred_backing_vocal_split_model"] == "" and reload()["preferred_full_vocal_split_model"] == "becruily_deux.ckpt"      # not installed: taken out
    go(app.project_screen, "1", "?With Backing Vocals:\n   other.ckpt \n", "!DELETE", "down", "?DELETE", CR, "end", "del", "?other.ckpt", CR, "?other.ckpt", ESC, ESC, args=(p,))


def test_delete_splits(go, uvr, backed):
    p = backed
    go(app.project_screen, "1", "end", "del", "@Yes, delete it", "?With Backing Vocals:\n   <None>", "?DELETE", "end", "del", "?v4 | htdemucs", "!This project uses", "@Yes, delete it", "end", "del", "?becruily", "?for the split vocals.", "@Yes, delete it", "?Without Backing Vocals:\n   <None>", "!DELETE", "down", "?Full", ESC, "!done", ESC, args=(p,))
    assert not p.stems() and p["split_vocals"] == "" and not list((p.folder / "stems").iterdir())


def test_canceled_halfway(go, uvr, backed):
    p, asked = backed, uvr
    def stop(*a, **k): raise KeyboardInterrupt
    split = app.run
    app.run = lambda *cmd, **kw: stop() if "Old One" in cmd else split(*cmd, **kw)
    p.set(split_vocals="", karaoke_audio="")
    go(app.project_screen, "1", "@Include", "@Backing Vocal Split Model", "@Old One", "@Split Vocals", "@Run it again", "?full vocal split is done", CR, ESC, args=(p,))
    assert p["split_vocals"].startswith("becruily") and p.tracks() == [] and len(asked) == 1


def test_default_models(go, reload, uvr, backed):
    p = backed
    go(app.app_settings, "@Default Models", "@Full Vocal", "@other.ckpt", "?<None>", "@Backing Vocal", "@other.ckpt", "!<None>", "@Backing Vocal", "@<None>", "?<None>", ESC)
    s = reload()
    assert (s["preferred_full_vocal_split_model"], s["preferred_backing_vocal_split_model"]) == ("other.ckpt", "")
    go(app.project_screen, "1", "?Full Vocal Split Model         other.ckpt", "@Include", "?Backing Vocal Split Model      becruily_deux.ckpt", ESC, ESC, args=(p,))


def test_a_deleted_split_that_is_still_heard(go, uvr, backed):
    """The question says where it is used. Its Audio Sequences stay, so splitting again brings them back."""
    p = backed; p.set_tracks([[0, "becruily_deux.ckpt/song_(Instrumental).wav"], [900, "other.ckpt/song_(Vocals).wav"]]); before = p.tracks()
    go(app.project_screen, "1", "end", "del", "?This project uses it for the Audio Sequences. You'll have to pick another one in the Karaoke Editor, or split again.", CR,
       "up", "up", "del", "?becruily", "?split vocals and the Audio Sequences", "@Yes, delete it", ESC, ESC, args=(p,))
    assert p.tracks() == before and p.lost_tracks() == [before[0][1]] and not p["split_vocals"]
