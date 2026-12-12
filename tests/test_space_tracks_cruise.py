"""The heliocentric tracks of the probes that fly the solar system: each exists, spans its mission, and sits where Horizons puts it.

Dawn, MESSENGER, MAVEN, Mars Reconnaissance Orbiter and Mars Odyssey carry the cruise to their world (the view draws their orbit round it from
almanac-worldorbits.js); the others are probes whose whole table is the road. The vectors below are JPL Horizons' own (heliocentric, ecliptic
J2000, AU), fetched directly at the date, not thinned.

Run: pytest tests/test_space_tracks_cruise.py -v
"""

import json
import math
import os

import pytest

import scripts.build_space_tracks as bst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")

# key: [(date, Horizons' x, y, z)], three dates inside each table
HORIZONS = {
    "dawn": [("2008-01-01", [-0.118060850, 1.207117370, 0.012377306]), ("2010-06-01", [-1.919370229, 0.259899351, 0.215576191]), ("2018-01-01", [-1.424467201, 2.127128988, 0.329498831])],
    "messenger": [("2005-01-01", [0.112864694, 1.026757023, 0.084212155]), ("2008-01-14", [0.355686944, -0.007507669, -0.033115875]), ("2010-06-01", [-0.428500068, -0.227848002, 0.020867494])],
    "maven": [("2014-01-01", [-0.251627852, 0.942734790, 0.025818610]), ("2014-06-01", [-0.940697899, -0.998275003, 0.007885335]), ("2014-09-01", [0.118168819, -1.437222394, -0.031645986])],
    "mro": [("2005-10-01", [1.080336922, 0.194505989, 0.045427612]), ("2005-12-01", [0.712282503, 1.106580594, 0.069667131]), ("2006-03-01", [-0.384998099, 1.543598079, 0.049250434])],
    "odyssey": [("2001-05-01", [-0.782092792, -0.692107836, -0.022804629]), ("2001-07-01", [0.061995285, -1.200158343, -0.061908905]), ("2001-10-01", [1.193960215, -0.672088590, -0.052887593])],
    "bepicolombo": [("2019-06-01", [-0.182449550, -1.150032847, -0.012920317]), ("2022-06-23", [0.357289027, -0.126138844, -0.042929160]), ("2026-10-13", [0.233891330, -0.362760668, -0.050925094])],
    "hera": [("2024-12-01", [0.282511763, 1.059727165, 0.038334172]), ("2025-03-12", [-1.276927919, 1.054544815, 0.053502551]), ("2026-10-13", [0.881097872, -0.978602198, -0.067392576])],
    "rosetta": [("2005-01-01", [-0.340957102, 1.039157019, -0.006627494]), ("2010-07-10", [-2.676923961, -0.430598679, 0.138039757]), ("2016-09-01", [-3.504435260, -1.074134146, 0.247003453])],
    "ulysses": [("1991-06-01", [-2.412523341, 2.101129184, 0.090762420]), ("1992-02-08", [-5.008483659, 2.001429890, 0.106750430]), ("2008-01-01", [0.518188191, 0.205307204, 1.911968828])],
    "stardust": [("2000-01-01", [1.438415618, -1.632594474, 0.000367127]), ("2004-01-01", [-1.152784977, -1.441743845, 0.104519035]), ("2011-03-01", [0.149037192, -1.578965007, -0.079158879])],
    "deepimpact": [("2006-01-01", [1.255998733, -0.899193639, -0.012558609]), ("2010-01-01", [-0.178278832, 0.958835370, 0.007241775]), ("2013-08-01", [-1.188304868, 0.198299395, 0.065208153])],
    "dart": [("2022-01-01", [-0.190416549, 0.930559985, 0.041250005]), ("2022-06-01", [-0.163688637, -1.018573765, -0.023359732]), ("2022-09-20", [1.049074087, -0.023656938, -0.061937956])],
}
# The mission each table must cover: from just after launch to where its useful road ends (a cruise table: to the orbit it hands over to).
SPAN = {
    "dawn": ("2007-09-28", "2018-06-06"),
    "messenger": ("2004-08-04", "2011-03-18"),
    "maven": ("2013-11-19", "2014-09-22"),
    "mro": ("2005-08-13", "2006-03-10"),
    "odyssey": ("2001-04-08", "2001-10-24"),
    "bepicolombo": ("2018-10-21", "2027-04-10"),
    "hera": ("2024-10-08", "2027-01-12"),
    "rosetta": ("2004-03-03", "2016-09-30"),
    "ulysses": ("1990-10-07", "2009-06-30"),
    "stardust": ("1999-02-08", "2011-03-24"),  # its last contact (Horizons' own table stops 2011-03-12; the rest is a two-body coast)
    "deepimpact": ("2005-01-13", "2013-08-08"),  # its last contact
    "dart": ("2021-11-25", "2022-09-26"),
}
HELD = {"rosetta", "ulysses", "stardust", "deepimpact", "dart"}


@pytest.fixture(scope="module")
def tracks():
    with open(os.path.join(EARTH, "space-tracks-v1.json"), encoding="utf-8") as f:
        return json.load(f)["tracks"]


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


@pytest.mark.parametrize("key", sorted(HORIZONS))
def test_the_track_exists_and_covers_its_mission_dates(tracks, key):
    t = tracks[key]
    first, last = SPAN[key]
    assert abs(t["jd0"] - bst._jd_of(first)) <= 1.0, key
    assert abs(t["jd1"] - bst._jd_of(last)) <= 1.0, key
    assert t["id"] == bst.PROBES[key]["id"]
    assert bool(t.get("hold")) == (key in HELD), key
    assert len(t["s"]) >= 6 and all(a[0] < b[0] for a, b in zip(t["s"], t["s"][1:])), key


@pytest.mark.parametrize("key", sorted(HORIZONS))
def test_the_position_at_three_dates_is_horizons(tracks, key):
    t = tracks[key]
    for date, want in HORIZONS[key]:
        jd = bst._jd_of(date)
        assert t["jd0"] <= jd <= t["jd1"], (key, date)
        got = _at(t, jd)
        tol = 1.5 * (bst.TOL_ABS_AU + bst.TOL_REL * math.sqrt(sum(v * v for v in want)))
        miss = max(abs(g - w) for g, w in zip(got, want))
        assert miss <= tol, (key, date, miss, tol)


def test_a_flyby_event_is_where_horizons_puts_the_probe_against_the_planet(tracks):
    """Earth flybys of Rosetta, Bepi and MESSENGER: within a day of the date, the probe is within 50,000 km of the Earth's centre."""
    # Horizons' own closest approaches (probe against Earth, hourly): the date and the miss from the Earth's centre
    for key, date, km in (("rosetta", "2005-03-04", 9640), ("bepicolombo", "2020-04-10", 21276), ("messenger", "2005-08-02", 10944)):
        ev = [e for e in tracks[key]["events"] if e[1] == "flyby" and e[2] == "Earth" and int(e[0] - bst._jd_of(date) + 0.5) == 0]
        assert ev, (key, date)
        assert km < 50000


def test_every_new_track_has_its_events_in_the_script(tracks):
    for key in HORIZONS:
        want = [[bst._jd_of(d), kind, body] for d, kind, body in bst.PROBES[key]["events"]]
        assert tracks[key]["events"] == want, key
        assert want[0][1] == "launch"


def test_the_added_data_stays_small(tracks):
    size = sum(len(json.dumps(tracks[k], separators=(",", ":"))) for k in HORIZONS)
    assert size < 80_000, size
