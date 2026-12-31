"""Searching for album art, with a pretend musicbrainz.org and coverartarchive.org."""
import http.client
import io
import threading
import time
import urllib.error

import pytest
from ez_karaoke import covers, songinfo


def group(title, date="", kind="Album", more=(), score=100, artist=("Pearl Jam", "")):
    return {"id": title.lower(), "title": title, "primary-type": kind, "secondary-types": list(more), "first-release-date": date, "score": score, "artist-credit": [{"name": artist[0], "joinphrase": artist[1]}]}


@pytest.fixture
def site(monkeypatch):
    """site.answers: what musicbrainz.org finds, one list after the other. site.asked: the searches."""
    class Site: answers, asked = [], []
    def get(what, end, stop, query, limit): Site.asked.append(query); assert (" AND release:" in f" AND {query}") == (what == "release"); return {what + "s": Site.answers.pop(0) if Site.answers else []}
    Site.answers, Site.asked = [], []; monkeypatch.setattr(songinfo, "get", get); return Site


def test_by_artist_and_album(site):
    site.answers = [[group("Ten Live", "1992", more=["Live"], score=90), group("Ten", "1992-08", kind="Single"), group("Ten", "1991-08-27")]]
    found = covers.search(" Pearl Jam", 'Ten "x" ')
    assert site.asked == [f'artist:"Pearl Jam" AND {what}:"Ten \\"x\\""' for what in ("releasegroup", "release")]
    assert [(a.title, a.note) for a in found] == [("Ten", "Pearl Jam, 1991"), ("Ten", "Pearl Jam, 1992, Single"), ("Ten Live", "Pearl Jam, 1992, Live")]


def test_every_word_when_the_exact_name_is_not_there(site):
    site.answers = [[], [], [group("Rearviewmirror: Greatest Hits")]]
    assert len(covers.search("", "Hits Greatest")) == 1 and site.asked == ['releasegroup:"Hits Greatest"', 'release:"Hits Greatest"', '(releasegroup:"Hits" OR releasegroup:"Greatest")']
    site.answers, site.asked = [[]], []
    assert covers.search("", "Ten") == [] and site.asked == ['releasegroup:"Ten"', 'release:"Ten"']      # one word is the same search both times


def test_an_edition_of_an_album(site):
    """No album has this name, but an edition does: it comes first, and then the album itself."""
    edition = {"id": "plus", "title": "Ten Plus", "date": "2009-03-24", "country": "US", "score": 100, "artist-credit": [{"name": "Pearl Jam"}], "release-group": {"id": "ten", "title": "Ten", "primary-type": "Album"}}
    site.answers = [[], [edition, {**edition, "id": "plus2", "country": "XW"}]]; found = covers.search("Pearl Jam", "Ten Plus")
    assert site.asked[1] == 'artist:"Pearl Jam" AND release:"Ten Plus"' and [(a.id, a.title, a.note, a.what) for a in found] == [("plus", "Ten Plus", "Pearl Jam, 2009", "release"), ("ten", "Ten", "Pearl Jam", "release-group")]


def test_the_editions_of_an_album_that_is_there(site):
    """They come after it, each once, and only if they are called something else. Without an answer about them, the album is enough."""
    release = lambda id, title, **more: {"id": id, "title": title, "date": "2009", "artist-credit": [{"name": "Pearl Jam"}], "release-group": {"id": "ten", "title": "Ten"}, **more}
    site.answers = [[group("Ten", "1991")], [release("a", "Ten"), release("b", "Ten Plus"), release("c", "TEN"), release("d", "Ten: Plus"), release("e", "Ten Plus", disambiguation="box")]]
    assert [(a.id, a.note, a.others) for a in covers.search("Pearl Jam", "Ten")] == [("ten", "Pearl Jam, 1991", ()), ("b", "Pearl Jam, 2009", ("d",)), ("e", "Pearl Jam, 2009, box", ())]


def test_the_albums_are_enough_when_the_website_gets_busy(monkeypatch):
    def get(what, *_, **__):
        if what == "release": waits.append(_[0] - time.monotonic()); raise songinfo.Busy("busy")
        return {"release-groups": found}
    monkeypatch.setattr(songinfo, "get", get); found, waits = [group("Ten")], []; assert len(covers.search("Pearl Jam", "Ten")) == 1 and waits[0] <= 10
    found = []
    with pytest.raises(songinfo.Busy): covers.search("Pearl Jam", "Ten")


def test_another_release_when_the_first_has_no_cover(monkeypatch):
    asked = []; monkeypatch.setattr(covers, "download", lambda what, id, stop: asked.append((what, id)) or (b"x", ".jpg") * (id == "b"))
    assert covers.cover(covers.Album("a", "Ten", "", "", "release", ("b", "c"))) == (b"x", ".jpg") and asked == [("release", "a"), ("release", "b")]


def test_only_some_of_the_words(site):
    """The last resort, still by this artist only."""
    site.answers = [[], [], [group("Ten", "1991")]]
    assert [a.title for a in covers.search("Pearl Jam", 'Ten "Remastered"')] == ["Ten"] and site.asked[-1] == 'artist:"Pearl" AND artist:"Jam" AND (releasegroup:"Ten" OR releasegroup:"\\"Remastered\\"")'


def test_all_albums_of_an_artist(site):
    """The studio albums first, by year, whatever the website thinks fits best."""
    site.answers = [[group("Single", "1990", kind="Single"), group("Hits", "2004", more=["Compilation"]), group("Undated", score=50), group("Second", "1993", score=60), group("First", "1991", score=70)]]
    assert [a.title for a in covers.search("Pearl Jam", "")] == ["First", "Second", "Undated", "Single", "Hits"]
    assert site.asked == ['artist:"Pearl Jam" AND primarytype:album AND status:official']
    site.answers, site.asked = [[], [group("Demo")]], []
    assert [a.title for a in covers.search("Pearl Jam", "")] == ["Demo"] and site.asked[1] == 'artist:"Pearl Jam"'


ONE = covers.Album("a/b", "Ten", "Pearl Jam", "")

@pytest.fixture
def archive(monkeypatch):
    """archive(answer, kind): what coverartarchive.org gives."""
    def set_up(answer, kind="image/jpeg"):
        def urlopen(request, timeout):
            assert request.full_url == "https://coverartarchive.org/release-group/a%2Fb/front"
            if isinstance(answer, Exception): raise answer
            out = io.BytesIO(answer); out.headers = {"Content-Type": kind}; return out
        monkeypatch.setattr(covers.urllib.request, "urlopen", urlopen)
    return set_up


def test_download_a_cover(archive):
    archive(b"x" * 200_000); assert covers.cover(ONE) == (b"x" * 200_000, ".jpg")
    archive(b"y", "image/png"); assert covers.cover(ONE) == (b"y", ".png")
    archive(urllib.error.HTTPError("https://coverartarchive.org", 404, "no", {}, io.BytesIO())); assert covers.cover(ONE) is None


def test_downloads_that_go_wrong(archive, monkeypatch):
    for wrong, says in ((urllib.error.HTTPError("https://coverartarchive.org", 500, "no", {}, io.BytesIO()), "cannot be asked"), (OSError("offline"), "cannot be reached"), (http.client.IncompleteRead(b""), "cannot be reached")):
        archive(wrong)
        with pytest.raises(songinfo.Busy, match=says): covers.cover(ONE)
    archive(b"x" * 100); monkeypatch.setattr(covers, "MOST", 50)
    with pytest.raises(songinfo.Busy, match="too big"): covers.cover(ONE)
    stop = threading.Event(); stop.set()
    with pytest.raises(KeyboardInterrupt): covers.cover(ONE, stop)
