"""scripts/release_status.py: a version is out only when every place has it, and a place that cannot be read counts as behind."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("release_status", os.path.join(ROOT, "scripts", "release_status.py"))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)


def _down(_v):
    raise OSError("no network")


def test_out_everywhere_only_when_every_place_has_it(capsys):
    assert rs.main(["v9.9.9"], (("a", lambda v: v), ("b", lambda v: v))) == 0
    assert "Out everywhere." in capsys.readouterr().out


def test_an_older_version_nothing_at_all_and_no_answer_are_all_behind(capsys):
    places = (("docker", lambda v: v), ("feed", lambda v: "9.9.8"), ("release", lambda v: None), ("snap", _down))
    assert rs.main(["v9.9.9"], places) == 1
    out = capsys.readouterr().out
    assert "NOT released: 3 of 4 places are behind." in out
    assert "9.9.8" in out and "nothing" in out and "could not be read" in out


def test_a_version_nobody_can_say_is_not_out_everywhere(capsys, monkeypatch):
    monkeypatch.setattr(rs, "main_version", lambda: None)
    assert rs.main([], (("a", lambda v: None),)) == 1
    assert "Out everywhere." not in capsys.readouterr().out


def test_the_places_are_the_ones_a_release_goes_to():
    names = " ".join(n for n, _ in rs.PLACES)
    for place in ("Docker", "GitHub release", "PyPI zimi", "PyPI zimi-mcp", "Apple", "Intel", "Windows", "Homebrew", "Snap"):
        assert place in names, place
