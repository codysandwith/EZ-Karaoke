"""The lyrics database lrc.red, with a pretend website."""
import io
import json
import urllib.error
import urllib.parse

from ez_karaoke import lrcred
import pytest
from ez_karaoke import paths, work


def file(timing, *parts):
    """A file of the site. parts: the lines of each verse, as they are in it."""
    return (f'<tt xmlns="http://www.w3.org/ns/ttml" xmlns:lrc="http://lrc.red/lyric-ttml-internal" xmlns:ttm="http://www.w3.org/ns/ttml#metadata" lrc:timing="{timing}"><head><metadata><ttm:agent type="person"/></metadata></head><body>'
            + "".join(f"<div>{''.join(p)}</div>" for p in parts) + "</body></tt>").encode()


def line(begin, end, inside): return f'<p begin="{begin}" end="{end}">{inside}</p>'
def word(begin, end, text): return f'<span begin="{begin}" end="{end}">{text}</span>'


def plain(text): return file("None", [f"<p>{text}</p>"])


@pytest.fixture
def site(monkeypatch):
    """site.hits: what each search gives, in order. site.files: {isrc: its file}. site.asked: every search. site.agents: who the app said it was."""
    class Site: hits, files, asked, agents = [], {}, [], set()
    def urlopen(request, timeout):
        url = urllib.parse.urlsplit(request.full_url); Site.agents.add(request.get_header("User-agent")); assert url.netloc == "lrc.red"
        if url.path == "/search.json":
            Site.asked.append(dict(urllib.parse.parse_qsl(url.query))["q"]); answer = Site.hits.pop(0) if Site.hits else []
            if isinstance(answer, Exception): raise answer
            return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps({"hits": answer, "next": None}).encode())
        isrc = url.path.removeprefix("/s/").removesuffix(".ttml")
        if isrc not in Site.files: raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
        return io.BytesIO(Site.files[isrc])
    Site.hits, Site.files, Site.asked, Site.agents = [], {}, [], set()
    monkeypatch.setattr(lrcred.urllib.request, "urlopen", urlopen); return Site


def hit(isrc, title="Made Up", artist="Nobody", album="", length=200): return {"isrc": isrc, "title": title, "artist": artist, "album": album, "duration": length}


def test_the_same_recording_comes_first(site):
    site.hits = [[hit("LONG", length=260), hit("LIVE", "Made Up (Live)"), hit("OTHER", album="Other"), hit("RIGHT", album="Al"), hit("NOPE", "Something Else"), hit("WHO", artist="Xyzzy")]]
    site.files = {n: plain(n) for n in ("LONG", "LIVE", "OTHER", "RIGHT", "NOPE", "WHO")}
    assert [e["id"] for e in lrcred.search("Made Up", "Nobody", 200, "Al")] == ["RIGHT", "OTHER", "LIVE", "LONG"]
    assert site.asked == ["Made Up Nobody"]


def test_it_says_who_asks(site):
    """The site wants a name, a link and an address. The address is the one GitHub made, which is on the commits too."""
    lrcred.search("Made Up", "Nobody", 200)
    assert site.agents == {f"EZ-Karaoke/{paths.VERSION} (https://github.com/codysandwith/EZ-Karaoke; 375812355+codysandwith@users.noreply.github.com)"}


def test_a_name_that_is_written_differently_there(site):
    site.hits = [[], [], [hit("A", "Delilah", "Florence + the Machine"), hit("B", "Delilah", "Florence Foster")]]; site.files = {"A": plain("one"), "B": plain("two")}
    assert next(e["id"] for e in lrcred.search("Delilah", "Florence and The Machine", 200)) == "A"
    assert site.asked == ["Delilah Florence and The Machine", "delilah florence and the machine", "delilah florence"]


def test_without_the_apostrophe(site):
    site.hits = [[], [hit("A", "We’re in This Together")]]; site.files = {"A": plain("one")}
    assert len(lrcred.search("We're In This Together", "Nobody", 200)) == 1 and site.asked[1] == "were in this together nobody"


def test_nothing_found(site):
    site.hits = [[hit("A", "Something Else")]]
    assert lrcred.search("Made Up", "Nobody", 200) == []


def test_only_the_closest_are_looked_at_and_the_same_lyrics_show_once(site):
    site.hits = [[hit(f"N{n}", length=200 + n) for n in range(20)]]; site.files = {f"N{n}": plain("same" if n < 3 else f"song {n}") for n in range(1, 20)}
    assert [e["id"] for e in lrcred.search("Made Up", "Nobody", 200)] == ["N1", "N3", "N4", "N5", "N6", "N7"]        # N0 has no lyrics, and N8 and on are too far down


@pytest.mark.parametrize("wrong", [urllib.error.URLError("no internet"), TimeoutError("too slow"), urllib.error.HTTPError("x", 429, "Too Many Requests", {}, None), b"<html>not what was asked</html>"], ids=["no internet", "too slow", "too many requests", "no answer"])
def test_a_website_that_does_not_answer(site, wrong):
    site.hits = [wrong]
    with pytest.raises(work.Stopped) as e: lrcred.search("Made Up", "Nobody", 200)
    assert "cannot be reached" in str(e.value)


def test_word_times():
    """Syllables become one word. An empty line is the end of a verse."""
    one = line("0:01.000", "0:03.500", word("0:01.000", "0:01.400", "Hey,") + " " + word("0:01.500", "0:02.000", "De") + word("0:02.000", "0:02.500", "li") + word("0:02.500", "0:03.500", "lah"))
    two = line("1:02.345", "1:03.000", word("1:02.345", "1:03.000", "24"))
    timed, text, found = lrcred.read(file("Word", [one], [two]))
    assert timed and text == "[0:01.00]Hey, Delilah\n[0:03.50]\n[1:02.34]24"
    assert found["lines"] == [[1.0, ["Hey,", "Delilah"]], [3.5, []], [62.345, ["24"]]]
    assert found["words"] == [{"line": 0, "text": "Hey,", "start": 1.0, "end": 1.4}, {"line": 0, "text": "Delilah", "start": 1.5, "end": 3.5}, {"line": 2, "text": "24", "start": 62.345, "end": 63.0}]


@pytest.mark.parametrize("echo", [("(so", "wrong)"), ("so", "wrong")], ids=["in brackets", "without"])
def test_backing_vocals_are_in_the_text_but_get_no_times(echo):
    """Like with the Auto-timer, which leaves out what is in round brackets."""
    a, b = echo; back = f'<span ttm:role="x-bg">{word(2, 3, a)} {word(3, 4, b)}</span>'
    _, text, found = lrcred.read(file("Word", [line(1, 4, word(1, 2, "wrong") + " " + back + " " + word(4, 5, "yes"))]))
    assert text == "[0:01.00]wrong (so wrong) yes" and [w["text"] for w in found["words"]] == ["wrong", "yes"]


def test_a_line_without_word_times_among_others():
    _, _, found = lrcred.read(file("Word", [line(1, 2, word(1, 2, "one")), line(4, 8, "two three")]))
    assert [(w["text"], w["start"], w["end"]) for w in found["words"]] == [("one", 1, 2), ("two", 4, 6), ("three", 6, 8)]


def test_line_times_and_no_times():
    assert lrcred.read(file("Line", [line("00:17.317", "00:20.000", "one  two")])) == (True, "[0:17.32]one two", None)
    assert lrcred.read(file("None", ["<p>one two</p>", "<p>three</p>"], ["<p>four</p>"])) == (False, "one two\nthree\n\nfour", None)
    assert lrcred.read(file("None")) == (False, "", None)


def test_a_file_that_cannot_be_read():
    with pytest.raises(work.Stopped): lrcred.read(b"<tt><body>")
