"""What is known about a song: its tags, and a pretend musicbrainz.org."""
import io
import json
import threading
import urllib.error
import urllib.parse

import pytest
from ez_karaoke import songinfo


@pytest.fixture
def site(monkeypatch):
    """site.answers: what the website gives, one answer after the other. site.asked: (what, how) of each question. There is no waiting."""
    class Site: answers, asked = [], []
    def urlopen(request, timeout):
        parts = urllib.parse.urlsplit(request.full_url)
        Site.asked.append((parts.path.removeprefix("/ws/2/"), dict(urllib.parse.parse_qsl(parts.query))))
        answer = Site.answers.pop(0)
        if isinstance(answer, Exception): raise answer
        return io.StringIO(json.dumps(answer))
    Site.answers, Site.asked = [], []
    monkeypatch.setattr(songinfo.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(songinfo, "_last", float("-inf"))
    monkeypatch.setattr(songinfo, "time", type("Clock", (), {"now": 0, "monotonic": classmethod(lambda c: setattr(c, "now", c.now + 2) or c.now)}))
    return Site


def http(code): return urllib.error.HTTPError("https://musicbrainz.org", code, "no", {}, io.BytesIO())
def release(title, date="1982-04-08", kind="Album", more=(), status="Official"): return {"title": title, "status": status, "date": date, "release-group": {"id": title, "title": title, "primary-type": kind, "secondary-types": list(more)}}
def recording(title, length, *releases, artist="Nobody", **more): return {"id": f"{title}-{length}", "title": title, "length": length * 1000, "releases": list(releases), "artist-credit": [{"name": artist}, " & "], **more}
def album(found): return found and found[1]["title"]


# ---- the tags
def test_tags():
    assert songinfo.from_tags({}) == dict.fromkeys(songinfo.TAGS, "")
    found = songinfo.from_tags({"title": " Made Up ", "album_artist": "Nobody", "composer": "One;Two ; Three", "publisher": "Pub", "date": "2001", "year": "1999"})
    assert found == {"title": "Made Up", "artist": "Nobody", "writers": "One, Two, Three", "label": "Pub", "album": "", "released": "2001"}


def test_names_are_compared_without_signs_and_capitals():
    assert songinfo.plain("Don't Stop (feat. Somebody) [Live]") == songinfo.plain("DONT STOP") == "dontstop"
    assert songinfo.plain("?!") == "?!" and songinfo.plain(None) == ""


# ---- which of the found ones is the song
def test_the_album_it_first_came_out_on():
    found = [recording("Made Up", 266, release("Hits", "1980", more=["Compilation"])), recording("Made Up", 295, release("Hits", "1980", more=["Compilation"]), release("First", "1982"), release("Again", "1990")), recording("Made Down", 295, release("No", "1970"))]
    assert album(songinfo.best(found, "Made Up (Remastered)", "NOBODY", "", 295)) == "First"
    assert album(songinfo.best(found, "Made Up", "Nobody", "again", 295)) == "Again"
    assert songinfo.best(found, "Other", "Nobody", "", 1) is None and songinfo.best(found, "Made Up", "Somebody", "", 295) is None


def test_albums_come_before_singles_and_bootlegs():
    assert album(songinfo.best([recording("Made Up", 200, release("Single", kind="Single"), release("Album", "1999"))], "Made Up", "Nobody", "", 200)) == "Album"
    assert album(songinfo.best([recording("Made Up", 200, release("Bootleg", "1970", status="Bootleg"), release("Real", "1999"))], "Made Up", "Nobody", "", 200)) == "Real"
    assert album(songinfo.best([recording("Made Up", 200, release("Stage", "1970"), disambiguation="live, 1970"), recording("Made Up", 200, release("Studio", "1999"))], "Made Up", "Nobody", "", 200)) == "Studio"


# ---- looking a song up
def test_look_up(site):
    works = {"relations": [{"type": "performance", "work": {"relations": [{"type": "composer", "artist": {"name": "One"}}, {"type": "lyricist", "artist": {"name": "Two"}}, {"type": "writer", "artist": {"name": "One"}}, {"type": "publishing", "artist": {"name": "Pub"}}]}}]}
    prints = {"releases": [{"status": "Official", "date": "1990", "label-info": [{"label": {"name": "Later"}}]}, {"status": "Official", "date": "1982", "label-info": [{"label": {"name": "[no label]"}}, {"label": None}, {"label": {"name": "First Label"}}], "release-group": {"first-release-date": "1982-03-01"}},
                           {"status": "Bootleg", "date": "1970", "label-info": [{"label": {"name": "Bootleg Label"}}]}]}
    site.answers = [{"recordings": [recording("Made Up", 200, release("First"))]}, works, prints]; told = []
    assert songinfo.look_up("Made Up (feat. Somebody)", "Nobody", length=200, tell=told.append) == {"album": "First", "released": "1982-03-01", "writers": "One, Two", "label": "First Label"}
    assert [sorted(t) for t in told] == [["album", "released"], ["album", "released", "writers"], ["album", "label", "released", "writers"]]
    what, how = site.asked[0]
    assert what == "recording" and how["query"] == 'recording:"Made Up" AND artist:"Nobody" AND status:official AND primarytype:album AND dur:[192000 TO 208000]'
    assert [w for w, _ in site.asked[1:]] == ["recording/Made Up-200", "release"]


def test_the_search_gets_wider(site):
    site.answers = [{"recordings": []}] * 4
    assert songinfo.look_up('Made "Up"', "Nobody", "First", 200) == {}
    asked = [how["query"] for _, how in site.asked]
    assert 'release:"First"' in asked[0] and "primarytype" in asked[1] and "primarytype" not in asked[2] and "dur:" in asked[2] and asked[3] == 'recording:"Made \\"Up\\"" AND artist:"Nobody"'


def test_a_busy_server_is_asked_again(site):
    site.answers = [http(503), http(503), {"recordings": []}]
    assert songinfo.get("recording", 1000, threading.Event()) == {"recordings": []} and len(site.asked) == 3


def test_a_server_that_stays_busy(site):
    site.answers = [http(503)] * 100
    with pytest.raises(songinfo.Busy) as e:
        songinfo.look_up("Made Up", "Nobody")
    assert str(e.value) == "musicbrainz.org is too busy." and len(site.asked) < 40


@pytest.mark.parametrize(("wrong", "says"), [(http(400), "cannot be asked"), (urllib.error.URLError("no internet"), "cannot be reached")])
def test_a_server_that_does_not_answer(site, wrong, says):
    site.answers = [wrong]
    with pytest.raises(songinfo.Busy) as e:
        songinfo.look_up("Made Up", "Nobody")
    assert says in str(e.value)


def test_canceled(site):
    stop = threading.Event()
    stop.set()
    with pytest.raises(KeyboardInterrupt):
        songinfo.look_up("Made Up", "Nobody", stop=stop)
    assert not site.asked
