"""The events a probe's card reads ("Flew past Venus") ship in space-tracks-v1.json and are written from scripts/build_space_tracks.py.

Run: pytest tests/test_space_track_events.py -v
"""

import json
import os

import scripts.build_space_tracks as bst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
KINDS_FILE = os.path.join(ROOT, "zimi", "static", "i18n", "almanac", "en.json")


def _tracks():
    with open(os.path.join(EARTH, "space-tracks-v1.json"), encoding="utf-8") as f:
        return json.load(f)["tracks"]


def test_shipped_events_are_the_scripts_events():
    tracks = _tracks()
    for key, spec in bst.PROBES.items():
        want = [[bst._jd_of(d), kind, body] for d, kind, body in spec["events"]]
        assert tracks[key]["events"] == want, key


def test_events_run_in_date_order_from_the_launch_and_every_kind_has_words():
    with open(KINDS_FILE, encoding="utf-8") as f:
        words = json.load(f)
    for key, tr in _tracks().items():
        ev = tr["events"]
        assert [e[0] for e in ev] == sorted(e[0] for e in ev), key
        if ev:
            assert ev[0][1] == "launch", key
        for jd, kind, _body in ev:
            assert "alm_probe_ev_" + kind in words, (key, kind)
            assert tr["jd0"] - 2 <= jd <= tr["jd1"] + 1, (key, jd)


def test_a_planet_flyby_names_a_planet_the_script_can_fetch_a_window_for():
    for key, spec in bst.PROBES.items():
        for _d, kind, body in spec["events"]:
            if kind == "flyby" and body in ("Venus", "Earth", "Mars", "Jupiter"):
                assert body in bst.ENCOUNTER_BODIES, (key, body)


def test_the_flybys_added_for_the_cards_are_there():
    ev = {k: [(e[1], e[2]) for e in t["events"]] for k, t in _tracks().items()}
    assert ev["parker"].count(("flyby", "Venus")) == 7
    assert ("flyby", "Gaspra") in ev["galileo"] and ("flyby", "Ida") in ev["galileo"]
    assert ("flyby", "Dinkinesh") in ev["lucy"]
    assert ("arrive", "Bennu") in ev["osirisapex"]
    assert ("arrive", "Ryugu") in ev["hayabusa2"]
