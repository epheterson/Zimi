"""The 3D view names what is under you: the country or the sea, and the nearest town, from files that ship with it.

- three known points: a land point names its country and a town near it, an ocean point names the ocean and no town, the Atlantic is the Atlantic
- the station's follow, the UFO over the Earth and a walk each say it in the info corner, and the station's line follows it as it moves
- no fetch beyond the shipped places file, the landmarks and their names; nothing is asked of the server once they are in

Run: pytest tests/test_almanac_place_under_browser.py -v
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_places_browser import GL_ARGS, no_map  # noqa: E402,F401  (no_map is a fixture)
from tests.kit_almanac_ux3d_browser import _open, _open_3d  # noqa: E402

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
WAIT_MS = 60_000

LOAD = """() => { _aePlaceUnder({ lat: 0, lon: 0 }, 'load', 0);   // (the file loads at the first ask; asked again until its reading is in)
  return new Promise(function (ok) { (function w() { var s = typeof _aePlace === 'undefined' ? 0 : _aePlace.state; if (s === 2) ok(true); else if (s === 3) ok(false); else { if (s === 0 && typeof _aePlaceRead === 'function') _aePlaceUnder({ lat: 0, lon: 0 }, 'load', 0); setTimeout(w, 50); } })(); }); }"""
UNDER = "([lat, lon]) => _aePlaceText({ lat: lat, lon: lon })"
# A latitude and longitude as a point of the scene at a radius, through the Earth's own frame (what the craft's position is).
SCENE_AT = """([lat, lon, r]) => { var n = _aeLatLonVec(lat, lon, 0), f = _aeStBodyNow('earth').f;
  return [0, 1, 2].map(function (k) { return r * (f.x[k] * n[0] + f.y[k] * n[1] + f.z[k] * n[2]); }); }"""


@pytest.fixture()
def session(no_map):
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    br = pw.chromium.launch(args=GL_ARGS)
    ctx, pg = _open(br, no_map, view=PHONE, dpr=2)
    asked = []
    pg.on("request", lambda r: asked.append(r.url))
    _open_3d(pg)
    pg.asked = asked
    yield pg
    br.close()
    pw.stop()


def test_three_known_points_are_named(session):
    pg = session
    assert pg.evaluate(LOAD), "the places file did not load"
    kenya = pg.evaluate(UNDER, [-1.3, 36.8])
    assert kenya.startswith("Kenya") and "Nairobi" in kenya, kenya
    pacific = pg.evaluate(UNDER, [0, -140])
    assert pacific == "Pacific Ocean", pacific  # (no town within 250 km of open water)
    atlantic = pg.evaluate(UNDER, [30, -40])
    assert atlantic == "Atlantic Ocean", atlantic
    nowhere = pg.evaluate(UNDER, [-80, 0])
    assert nowhere.startswith("Antarctica") and "near" not in nowhere, nowhere
    assert any("places-v1.bin" in u for u in pg.asked), "the places file was not asked for"
    assert not pg.errors, pg.errors


def test_the_nearest_town_is_the_nearest_and_the_almanacs_own_place_is_named(session):
    """A small city is named though a big one is far off (not only the cities a continent's scale labels), and standing in the
    Almanac's own named place says its name, not the nearest big city's."""
    pg = session
    assert pg.evaluate(LOAD)
    upington = pg.evaluate(UNDER, [-28.45, 21.25])
    assert "Upington" in upington, upington  # (the nearest big city, Bloemfontein, is ~490 km off)
    home = pg.evaluate(
        """() => { var was = localStorage.getItem('zimi_almanac_place');
          localStorage.setItem('zimi_almanac_place', JSON.stringify({ lat: 40.96, lon: -5.66, name: 'Salamanca, Spain' }));
          try { return [_aePlaceText({ lat: 40.965, lon: -5.664 }), _aePlaceText({ lat: 40.2, lon: -5.66 })]; }
          finally { if (was === null) localStorage.removeItem('zimi_almanac_place'); else localStorage.setItem('zimi_almanac_place', was); } }"""
    )
    assert home[0].endswith("Salamanca") and "Madrid" not in home[0], home
    assert "Salamanca" not in home[1], home  # (80 km off it is not)


def test_a_country_is_named_in_the_readers_language(session):
    pg = session
    pg.evaluate(LOAD)
    got = pg.evaluate("() => { _aePlace.regions = new Intl.DisplayNames(['de'], { type: 'region' }); return _aeCountryName('DE', 'Germany'); }")
    assert got == "Deutschland", got


def test_the_lookup_runs_once_a_second_and_not_while_still(session):
    pg = session
    pg.evaluate(LOAD)
    got = pg.evaluate(
        """() => { var a = _aePlaceUnder({ lat: -1.3, lon: 36.8 }, 't', 10000), b = _aePlaceUnder({ lat: 48.8, lon: 2.3 }, 't', 10500),
          c = _aePlaceUnder({ lat: 48.8, lon: 2.3 }, 't', 11200), d = _aePlaceUnder({ lat: 48.8, lon: 2.3 }, 'other', 11201), e = _aePlaceUnder({ lat: 48.801, lon: 2.3 }, 'other', 12400);
          return [a, b, c, d, e]; }"""
    )
    assert got[0].startswith("Kenya"), got
    assert got[1] == got[0], got  # (half a second on: the last reading stands)
    assert got[2].startswith("France"), got  # (a second on: read again)
    assert got[3].startswith("France"), got  # (a change of mode reads at once)
    assert got[4] == got[3], got  # (a hundred metres on, past the second: the reading stands)


@pytest.mark.local_gate  # the station, the UFO and a walk in motion
@pytest.mark.satellites  # the station is drawn only while its shipped elements are fresh: a clock near today
def test_the_station_the_ufo_and_a_walk_say_what_is_under_them(session):
    pg = session
    assert pg.evaluate(LOAD)
    # The station's follow: its line is the place under it, and follows it.
    pg.evaluate("() => _aePreset('iss')")
    pg.wait_for_function("() => _ae.target === 'iss' && !!_ae.issPos && !_ae.fly", timeout=WAIT_MS)
    first = pg.evaluate("() => _ahInfoOrbit(1e7).lines")
    assert first[0] and first[1], first
    over = pg.evaluate(SCENE_AT, [-1.3, 36.8, 1.06])
    moved = pg.evaluate("(p) => { var was = _ae.issPos; _ae.issPos = p; var l = _ahInfoOrbit(2e7).lines; _ae.issPos = was; return l; }", over)
    assert moved[1].startswith("Kenya"), moved
    # A walk: the place, then the latitude and longitude.
    walk = pg.evaluate(
        "() => { var was = _ae.stand; _ae.stand = { key: 'earth', lat: -1.3, lon: 36.8 }; var l = _ahInfoGround().lines; _ae.stand = was; return l; }"
    )
    assert walk[1].startswith("Kenya") and "°" in walk[1], walk
    # The UFO over the Earth: name, what it is over, then height and speed.
    pg.evaluate("() => enterFly()")
    pg.wait_for_function("() => !!(_ae.ship && _ae.ship.near && _ae.ship.craft)", timeout=WAIT_MS)
    ufo = pg.evaluate(
        """(p) => { var sh = _ae.ship, was = [sh.pos, sh.near.body.key]; sh.pos = p; var l = _ahInfoFly(3e7).lines; sh.pos = was[0]; return [l, sh.near.body.key]; }""",
        pg.evaluate(SCENE_AT, [-1.3, 36.8, 1.2]),
    )
    lines, body = ufo
    assert body == "earth" and lines[1].startswith("Kenya"), ufo
    assert not pg.errors, pg.errors
