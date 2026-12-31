"""settings.yml: its schema version, and the settings that a newer version put in it."""
from ez_karaoke import project as pj, work
import pytest

NEW = "something: [1, 2]\ntitle_card: {text: Hi, mp4: none, mp3g: none, blink: 3}\ncolors: {background: 1 2 3, unsung: 4 5 6, sung: 7 8 9, glow: 5}\n"


@pytest.fixture
def file(tmp_path, monkeypatch):
    monkeypatch.setattr(work.log, "LOG", tmp_path / "log.txt")
    f = tmp_path / "settings.yml"; f.write_text("schema_version: 1\nmaster_volume: 30\n" + NEW, encoding="utf-8"); return f


@pytest.fixture
def newer_app(monkeypatch):
    """This app is at 3. Both steps change a setting that was there already."""
    def one(data): data["master_volume"] += 1
    def two(data): assert data["schema_version"] == 2; data["master_volume"] *= 2
    monkeypatch.setattr(pj, "SETTINGS_SCHEMA", 3); monkeypatch.setattr(pj, "SETTINGS_UPGRADES", {1: one, 2: two}); monkeypatch.setitem(pj.DEFAULTS, "schema_version", 3)


def test_there_is_a_step_for_every_version(): assert sorted(pj.SETTINGS_UPGRADES) == list(range(1, pj.SETTINGS_SCHEMA))


def test_unknown_settings_are_ignored_and_kept(file):
    s = pj.Settings(file); assert "something" not in s and set(s["title_card"]) == {"text", "mp4", "mp3g"} and set(s.colors) == {"background", "unsung", "sung"}
    s.set(master_volume=5, title_card={**s["title_card"], "text": "Ho"}, colors={**s["colors"], "sung": "1 1 1"}); there = pj.load(file)
    assert there["something"] == [1, 2] and there["title_card"] == {"text": "Ho", "mp4": "none", "mp3g": "none", "blink": 3} and there["colors"] == {"background": "1 2 3", "unsung": "4 5 6", "sung": "1 1 1", "glow": 5}
    assert there["master_volume"] == 5 and pj.Settings(file) == s


@pytest.mark.parametrize("numbered", [True, False])
def test_an_older_file_is_copied_and_upgraded(file, newer_app, numbered):
    """One without a number is from before there was one, which is the same as 1."""
    if not numbered: file.write_text(file.read_text(encoding="utf-8").replace("schema_version: 1\n", ""), encoding="utf-8")
    was = file.read_bytes(); other = file.with_name("settings before upgrading.yml"); other.write_text("from another time")
    assert pj.Settings(file)["master_volume"] == 62
    there = pj.load(file); assert (there["schema_version"], there["master_volume"], there["something"]) == (3, 62, [1, 2])
    pj.Settings(file)                                   # upgraded once
    assert file.with_name("settings before upgrading 2.yml").read_bytes() == was and other.read_text() == "from another time" and len(list(file.parent.glob("*.yml"))) == 3


def test_an_upgrade_that_fails_changes_nothing(file, newer_app, monkeypatch):
    def broken(data): data.clear(); raise ValueError("no good")
    monkeypatch.setitem(pj.SETTINGS_UPGRADES, 2, broken); was = file.read_bytes()
    with pytest.raises(work.Stopped, match="left as they were: no good"): pj.Settings(file)
    assert file.read_bytes() == was and len(list(file.parent.glob("*.yml"))) == 1


def test_a_newer_file_stops_the_app(file):
    file.write_text(file.read_text(encoding="utf-8").replace("version: 1", "version: 2"), encoding="utf-8"); was = file.read_bytes()
    with pytest.raises(work.Stopped, match="cannot be run - the app has already been upgraded to a newer version"): pj.Settings(file)
    assert file.read_bytes() == was
