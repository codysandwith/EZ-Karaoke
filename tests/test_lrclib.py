"""The lyrics database, with a pretend website."""
import io
import json
import urllib.error
import urllib.parse

from ez_karaoke import lrclib
import pytest
from ez_karaoke import work


@pytest.fixture
def site(monkeypatch):
    """site.answers: what the website gives, one answer after the other. site.asked: what it was asked."""
    class Site: answers, asked = [], []
    def urlopen(request, timeout):
        Site.asked.append(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query)))
        answer = Site.answers.pop(0)
        if isinstance(answer, Exception): raise answer
        return io.StringIO(answer if isinstance(answer, str) else json.dumps(answer))
    Site.answers, Site.asked = [], []
    monkeypatch.setattr(lrclib.urllib.request, "urlopen", urlopen)
    return Site


def entry(n, title="Made Up", artist="Nobody", length=200, timed="", plain=""):
    return {"id": n, "trackName": title, "artistName": artist, "albumName": None, "duration": length, "syncedLyrics": timed or None, "plainLyrics": plain or None}


def test_the_closest_comes_first(site):
    site.answers = [[entry(1, length=260, timed="[00:01.00]a"), entry(2, title="Something Else", timed="[00:01.00]b"), entry(3, length=201, plain="c"), entry(4, length=201, timed="[00:01.00]d"), entry(5, title="Made Up (Live)", artist="NOBODY", length=203, timed="[00:01.00]e")]]
    found = lrclib.search("Made Up", "Nobody", 200)
    assert [e["id"] for e in found] == [4, 5, 3, 2, 1]
    assert found[0] == {"id": 4, "title": "Made Up", "artist": "Nobody", "album": "", "length": 201, "timed": True, "text": "[00:01.00]d"} and not found[2]["timed"]
    assert site.asked == [{"track_name": "Made Up", "artist_name": "Nobody"}]


def test_without_a_match_any_text_is_searched(site):
    site.answers = [[], [entry(1, plain="a")]]
    assert len(lrclib.search("Made Up", "Nobody", 200)) == 1 and site.asked[1] == {"q": "Nobody Made Up"}


def test_the_same_lyrics_and_empty_ones_are_left_out(site):
    site.answers = [[entry(1, plain="one\r\ntwo"), entry(2, plain="one\ntwo"), entry(3)]]
    assert [e["text"] for e in lrclib.search("Made Up", "Nobody", 0)] == ["one\ntwo"]


@pytest.mark.parametrize("album, kept", [("Right One", 3), ("right one ", 3), ("Not There", 1), ("", 1), (None, 1)])
def test_the_copy_from_the_album_is_kept(site, album, kept):
    """The same lyrics under several albums show once: from the song's own album, or else the first."""
    site.answers = [[{**entry(n, plain="a"), "albumName": name} for n, name in enumerate(("Right One (Live)", None, "Right One", "Right One"), 1)]]
    assert [e["id"] for e in lrclib.search("Made Up", "Nobody", 200, album)] == [kept]


@pytest.mark.parametrize("wrong", [urllib.error.URLError("no internet"), TimeoutError("too slow"), "<html>not what was asked</html>"])
def test_a_website_that_does_not_answer(site, wrong):
    site.answers = [wrong]
    with pytest.raises(work.Stopped) as e:
        lrclib.search("Made Up", "Nobody", 200)
    assert "cannot be reached" in str(e.value)
