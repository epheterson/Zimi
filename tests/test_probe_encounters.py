"""The meetings with comets and with Mercury that the probes' cards name: each is an event on the probe's table, and the shipped table puts the probe
where Horizons puts the body at the stated minute.

The vectors in tests/fixtures/probe-encounters.json are JPL Horizons' own (heliocentric, ecliptic J2000, AU) for the body and for the probe at the
minute of each encounter, written by `python3 scripts/build_space_tracks.py --encounters-only`. The comets are at the apparition nearest the day
(Wild 2: the 2006 solution, fitted with Stardust's own tracking). The miss below is the shipped table's distance from that body, and it is the
comet's own ephemeris that sets most of it: Horizons' probe is itself that far from Horizons' comet.

Run: pytest tests/test_probe_encounters.py -v
"""

import json
import math
import os

import pytest

import scripts.build_space_tracks as bst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
AU_KM = 149597870.7

# (probe, body, the date the card's event carries, event kind, the miss it is held to in km)
# measured with the shipped tables: Wild 2 1,198 km; Tempel 1 (Deep Impact) 6,198; Hartley 2 1,652; Tempel 1 (Stardust-NExT) 2,097;
# 67P at arrival 1,467 and at Philae's landing 1,195; Mercury at BepiColombo's orbit insertion 2,887 (a 480 km periapsis over a 2,440 km radius)
ENCOUNTERS = [
    ("stardust", "Wild 2", "2004-01-02", "flyby", 2_000),
    ("deepimpact", "Tempel 1", "2005-07-04", "flyby", 7_000),
    ("deepimpact", "Hartley 2", "2010-11-04", "flyby", 2_500),
    ("stardust", "Tempel 1", "2011-02-15", "flyby", 3_000),
    ("rosetta", "67P", "2014-08-06", "arrive", 2_500),
    ("rosetta", "67P", "2014-11-12", "lander", 2_000),
    ("bepicolombo", "Mercury", "2026-11-21", "orbit", 4_000),
]
TRACK_VS_HORIZONS_KM = 750  # the thinned table against Horizons' own probe at that minute (the encounter windows are held to 750 km near a comet)


@pytest.fixture(scope="module")
def tracks():
    with open(os.path.join(EARTH, "space-tracks-v1.json"), encoding="utf-8") as f:
        return json.load(f)["tracks"]


@pytest.fixture(scope="module")
def reference():
    with open(os.path.join(ROOT, "tests", "fixtures", "probe-encounters.json"), encoding="utf-8") as f:
        return json.load(f)["encounters"]


def _at(track, jd):
    s = track["s"]
    lo, hi = 0, len(s) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if s[mid][0] <= jd:
            lo = mid
        else:
            hi = mid
    return bst.hermite(s[lo], s[hi], jd)


@pytest.mark.parametrize("probe,body,date,kind,limit_km", ENCOUNTERS)
def test_the_encounter_is_an_event_on_the_probes_card_on_its_date(tracks, probe, body, date, kind, limit_km):
    want = bst._jd_of(date)
    ev = [e for e in tracks[probe]["events"] if e[1] == kind and e[2] == body]
    assert [e[0] for e in ev] == [want], (probe, body, ev)
    assert tracks[probe]["jd0"] <= want <= tracks[probe]["jd1"]


@pytest.mark.parametrize("probe,body,date,kind,limit_km", ENCOUNTERS)
def test_the_shipped_table_has_the_probe_within_its_miss_distance_of_the_body(tracks, reference, probe, body, date, kind, limit_km):
    row = [r for r in reference if r["probe"] == probe and r["body"] == body and r["time"].startswith(date)]
    assert len(row) == 1, (probe, body, date)
    row = row[0]
    got = _at(tracks[probe], row["jd"])
    miss_km = math.dist(got, row["body_xyz"]) * AU_KM
    assert miss_km <= limit_km, (probe, body, round(miss_km))
    # and it is Horizons' probe that it follows, not just some track near the body
    assert math.dist(got, row["probe_xyz"]) * AU_KM <= TRACK_VS_HORIZONS_KM, (probe, body)


def test_every_reference_row_is_an_encounter_the_tests_and_the_script_agree_on():
    assert {(p, b, d) for p, b, d, _k, _m in ENCOUNTERS} == {(p, b, t[:10]) for p, b, t, _w in bst.REF_ENCOUNTERS}


def test_the_new_kind_of_event_has_its_words_in_every_language():
    for lang in ("ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh"):
        with open(os.path.join(ROOT, "zimi", "static", "i18n", "almanac", lang + ".json"), encoding="utf-8") as f:
            words = json.load(f)
        assert "{body}" in words["alm_probe_ev_lander"], lang


def test_each_probe_ends_on_its_last_contact_and_a_retired_row_says_so(tracks):
    """Stardust's last transmission was 2011-03-24 (NASA/JPL), Deep Impact's last contact 2013-08-08 (NASA/JPL); Rosetta's was 2016-09-30 (ESA)."""
    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        rows = {o["id"]: o for o in json.load(f)["objects"]}
    for key, last in (("stardust", "2011-03-24"), ("deepimpact", "2013-08-08"), ("rosetta", "2016-09-30"), ("ulysses", "2009-06-30")):
        end = [e for e in tracks[key]["events"] if e[1] == "end"]
        assert [e[0] for e in end] == [bst._jd_of(last)], key
        assert rows[key]["where"]["last"] == last, key
        assert abs(tracks[key]["jd1"] - bst._jd_of(last)) <= 1.0, key


def test_the_masses_are_the_published_launch_masses():
    """kg in the Sent rows: ESA/NASA fact sheets (Rosetta 3,000 with Philae, Ulysses 371, Stardust 385, Deep Impact 973 with the impactor,
    DART 610, BepiColombo 4,100, Hera 1,128)."""
    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        rows = {o["id"]: o for o in json.load(f)["objects"]}
    want = {"rosetta": 3000, "ulysses": 371, "stardust": 385, "deepimpact": 973, "dart": 610, "bepicolombo": 4100, "hera": 1128}
    assert {k: rows[k]["kg"] for k in want} == want
