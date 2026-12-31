"""Looking up what the tags of a song don't say."""
from ez_karaoke import app, project as pj, songinfo
from stage import ESC, LONG, Script


def test_fill_in_and_overwrite(go, both):
    def known(title, artist, album, length, stop, tell): assert (title, artist, album, round(length)) == ("From Tags", "Tagger", "Al", LONG); tell({"writers": "Else"}); tell({"writers": "Else", "released": "2001", "label": "pub"})
    songinfo.look_up = known
    form = ("?Writers One, Two\n", "?Label Pub\n", "?Album Al\n", "?Released <None>")
    go(app.new_project, *form, "@Look up Meta", "?Overwrite?", '?Writers: "One, Two" -> "Else"\n', "!Released:", '?Label: "Pub" -> "pub"', "@No", "?Filled in: Released.", "?One, Two", "?Released 2001", "@Look up Meta", ESC, "?Nothing was changed", "?One, Two",
        "@Released", "=1998", "@Look up Meta", '?Released: "1998" -> "2001"', "@Yes", "?Filled in: Writers, Label, Released.", "?Writers Else", "?Released 2001", "@Look up Meta", "?Nothing new was found", ESC, args=(both,))


def test_the_server_is_busy(settings, go, both, made):
    def busy(*a): a[-1]({"released": "2001"}); raise songinfo.Busy("too busy")
    songinfo.look_up = busy
    go(app.new_project, "@Look up Meta", "?Error: too busy Filled in: Released.", ESC, args=(both,))
    q = pj.projects(settings)[0]
    go(app.project_settings, "@Song Info", "@Label", "=Mine", "@Look up Meta", "?Error: too busy Filled in: Released.", "?Released 2001", "@Build Settings", "@DiscID", "!file name.", "=9999", ESC, args=(q,))
    assert [pj.Project(q.folder)[x] for x in ("released", "label")] == ["2001", "Mine"]
    q.set(released="", label="")


def test_cancel(settings, both):
    def slow(*a): a[-1]({"released": "2001"}); a[-2].wait(20); raise KeyboardInterrupt
    songinfo.look_up = slow
    k = Script("@Look up Meta", "?Canceled", "?Released <None>", ESC)
    k.get = lambda: ESC
    app.new_project(k, settings, both)
    assert not k.steps


def test_not_found(go, both):
    songinfo.look_up = lambda *a: None
    go(app.new_project, "@Look up Meta", "?This song wasn't found", ESC, args=(both,))
