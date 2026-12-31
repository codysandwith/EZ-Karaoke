"""From raw lyrics to screens, and what the programs that do the work are asked."""
import importlib.util
import threading
from types import SimpleNamespace

from ez_karaoke import lyricfile as lf
import pytest
from ez_karaoke import timing


def result(*lines, gap=2.0, step=.3):
    """What the speech model gives for these lines: one every two seconds. An empty one is a blank line in the lyrics; a number is a wait in seconds."""
    words, all_lines, at = [], [], 1.0
    for text in lines:
        if isinstance(text, (int, float)): at += text; continue
        if text: words += [dict(line=len(all_lines), text=w, start=at + i * step, end=at + i * step + .2) for i, w in enumerate(text.split())]; at += gap
        all_lines.append([at, text.split()])
    return {"words": words, "lines": all_lines}


def screens(*lines, **more):
    """The first word of every line, by screen."""
    out = [[]]
    for r in timing.rows(result(*lines, **more)):
        if r[0] == "blank": out.append([])
        else: out[-1].append(r[1][0][0][0])
    return out


def test_a_blank_line_starts_a_screen():
    assert screens("a one", "b two", "", "c three", "d four") == [["a", "b"], ["c", "d"]]


def test_a_long_wait_starts_a_screen():
    assert screens("a one", "b two", 10, "c three", "d four") == [["a", "b"], ["c", "d"]]


def test_no_more_than_four_lines_on_a_screen():
    shown = screens(*(f"{c} {n}" for c, n in zip("abcdefghij", ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))))
    assert [w for s in shown for w in s] == list("abcdefghij") and max(map(len, shown)) == 4 and min(map(len, shown)) >= 2


def test_a_chorus_is_cut_the_same_way_each_time():
    chorus = ["sing it out loud", "every night again", "till the morning comes", "we are not done", "never going home"]
    shown = screens("first verse here", *chorus, "second verse now", "with another line", *chorus)
    first, second = ([i for i, s in enumerate(shown) if "sing" in s][n] for n in (0, 1))
    assert shown[first][0] == "sing" == shown[second][0] and [len(s) for s in shown[first:first + 2]] == [len(s) for s in shown[second:second + 2]] and sum(len(s) for s in shown[first:first + 2]) == 5


def test_repeated_sections():
    lines = ["one", "aaaa bbbb", "cccc dddd", "eeee ffff", "two", "aaaa bbbb", "cccc dddd", "eeee ffff"]
    assert timing.repeated_sections(lines) == [(3, [1, 5])] and timing.repeated_sections(lines[:5]) == []


def test_words_never_go_back_in_time_and_have_no_signs_of_the_files():
    found = result("#one [two t|ree a@b")
    found["words"][2]["start"] = 0.5
    rows = timing.rows(found)
    times = [w[0][1] for w in rows[0][1]]
    assert times == sorted(times) and lf.parse(lf.dump(rows)) == (rows, []), rows


def test_what_the_programs_are_asked(monkeypatch, tmp_path):
    asked = []
    def run(*cmd, **more): asked.append((cmd, more)); return SimpleNamespace(stdout=SimpleNamespace(read=lambda: "something\nSCORE 83.25\n"))
    monkeypatch.setattr(timing, "run", run)
    out, stop = tmp_path / "timing.json", threading.Event()
    out.write_text('{"words": []}', encoding="utf-8")
    assert timing.time_words("vocals.wav", "raw.txt", out) == {"words": []} and timing.score("vocals.wav", "raw.txt", stop) == pytest.approx(83.25)
    timing.find_beats("song.wav", out)
    align, score, beats = asked
    assert align[0][3:] == ("vocals.wav", "raw.txt", out) and score[0][-1] == "--score" and score[1]["stop"] is stop and beats[0][3:] == ("song.wav", out)
    assert all(importlib.util.find_spec(cmd[2]) for cmd, _ in asked), "every program has to be where it is looked for"
