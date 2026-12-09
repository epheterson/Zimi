"""The orbiters of Mars, Mercury, Venus, Vesta and Ceres in the 3D view, in a real browser: each stands on its mean orbit round its world
for the dates it flew there, is nowhere outside them, and a flight to it ends with its model across the screen.

Software GL (swiftshader). Run: pytest tests/test_almanac_worldorbits_browser.py -v -p no:randomly
Set ZIMI_ARRIVAL_SHOTS to a folder to keep each arrival's screenshot.
"""

import json
import os

import pytest

pytest.importorskip("numpy")

from test_craft_models_browser import _open, browser, served  # noqa: F401  (fixtures: one server, one browser)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENT = os.path.join(ROOT, "zimi", "static", "earth", "sent-v1.json")

# key: (world, a date inside the mission at that world, the km band round the world's centre it stays in, dates it is nowhere)
CASES = {
    "mro": ("mars", (2010, 6, 1), (3396.2 + 255, 3396.2 + 320), [(2004, 1, 1)]),
    "odyssey": ("mars", (2005, 1, 1), (3396.2 + 400, 3396.2 + 400), [(2000, 1, 1)]),
    "maven": ("mars", (2018, 3, 1), (3396.2 + 150, 3396.2 + 6200), [(2013, 1, 1), (2026, 6, 1)]),
    "messenger": ("mercury", (2013, 5, 1), (2439.7 + 200, 2439.7 + 15193), [(2004, 1, 1), (2016, 1, 1)]),
    "magellan": ("venus", (1992, 6, 1), (6051.8 + 295, 6051.8 + 8500), [(1989, 1, 1), (1995, 1, 1)]),
    "dawn": ("ceres", (2016, 3, 1), (469.7 + 385, 469.7 + 385), [(2007, 1, 1)]),
}
# Where the Horizons table carries the cruise: a date on the way, when the craft is at no world yet (or between worlds), where it is millions of km away.
CRUISE = {"mro": (2005, 12, 1), "odyssey": (2001, 7, 1), "maven": (2014, 3, 1), "messenger": (2009, 1, 1), "dawn": (2013, 6, 1)}
CRUISE_MIN_KM = 1e6
DAWN_VESTA = ("vesta", (2012, 1, 15), (262.7 + 210, 262.7 + 210))

READY = """async () => {
  _aeTracksLoad();
  await _aeLoadJs(AE_SENT_JS);
  for (var i = 0; i < 400 && !(_aeTracks && typeof _aeWorldOrbitJoin === 'function' && _aeTracks.tracks.dawn && _aeSent && _aeSent.pics); i++) await new Promise(function (r) { setTimeout(r, 100); });
  return !!(_aeTracks && _aeTracks.tracks.dawn);
}"""

# Distance (km) from its world's centre at a date, or null where it is nowhere.
RANGE = """([key, body, ms]) => {
  var jd = ms / MS_PER_DAY + JD_UNIX_EPOCH, t = _aeTracks.tracks[key], h = _aeTrackAt(t, jd);
  if (!h) return null;
  var b = _aePlanetBody(body), w = _aeHelioOf(b)(jd);
  return _aeLen(_aeSub(h, w)) * AU_KM;
}"""

ARRIVE = """async ([key, ms]) => {
  _aeGoTo(ms);
  for (var i = 0; i < 60 && !_aeCraftPosOf(key); i++) await new Promise(function (r) { setTimeout(r, 100); });
  _aePreset(key);
  var t0 = performance.now();
  while (performance.now() - t0 < 100000 && !(_ae.target === key && !_ae.fly && _aeCraftData(AE_CRAFT_MODEL[key]) && _ae.gl.crafts && _ae.gl.crafts[key] && _ae.gl.crafts[key].root.visible)) await new Promise(function (r) { setTimeout(r, 200); });
  await new Promise(function (r) { setTimeout(r, 800); });
  var d = _aeCraftData(AE_CRAFT_MODEL[key]), I = _ae.gl.crafts[key], pos = _aeCraftPosOf(key);
  return { model: AE_CRAFT_MODEL[key], target: _ae.target, tris: d.idx.length / 3, visible: I.root.visible, show: I.show,
    px: _aeCraftPx(_aeCraftSpanRe(AE_CRAFT_MODEL[key]), pos), view: Math.min(innerWidth, innerHeight) };
}"""


def _ms(d):
    import calendar

    return calendar.timegm((d[0], d[1], d[2], 12, 0, 0)) * 1000


def test_each_orbiter_is_on_its_orbit_inside_its_dates_and_nowhere_outside(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        assert pg.evaluate(READY)
        for key, (body, day, band, outside) in CASES.items():
            m = pg.evaluate("(k) => AE_CRAFT_MODEL[k]", key)
            assert m == key, (key, "resolves to its own model")
            km = pg.evaluate(RANGE, [key, body, _ms(day)])
            assert km is not None and band[0] - 1 <= km <= band[1] + 1, (key, km, band)
            for d in outside:
                assert pg.evaluate(RANGE, [key, body, _ms(d)]) is None, (key, d)
        for key, day in CRUISE.items():
            km = pg.evaluate(RANGE, [key, CASES[key][0], _ms(day)])
            assert km is not None and km > CRUISE_MIN_KM, (key, "on the way, far from its world", km)
        # Dawn at Vesta, then between the two worlds on the way
        km = pg.evaluate(RANGE, ["dawn", DAWN_VESTA[0], _ms(DAWN_VESTA[1])])
        assert km is not None and abs(km - DAWN_VESTA[2][0]) < 1, km
        assert errors == []
    finally:
        ctx.close()


def test_the_orbit_is_a_kepler_ellipse_that_closes_on_its_period(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        assert pg.evaluate(READY)
        out = pg.evaluate(
            """() => {
              // MAVEN: 150 x 6200 km, so its distance from the centre at periapsis and apoapsis, over a few laps
              var t = _aeTracks.tracks.maven, b = _aePlanetBody('mars'), jd0 = _aeWoJd('2018-03-01'), lo = 1e9, hi = 0;
              for (var i = 0; i < 4000; i++) {
                var jd = jd0 + i * 0.005, d = _aeLen(_aeSub(_aeTrackAt(t, jd), _aeHelioOf(b)(jd))) * AU_KM;
                lo = Math.min(lo, d); hi = Math.max(hi, d);
              }
              return { lo: lo, hi: hi };
            }"""
        )
        assert abs(out["lo"] - (3396.2 + 150)) < 25 and abs(out["hi"] - (3396.2 + 6200)) < 25, out
    finally:
        ctx.close()


def test_the_sent_rows_fly_to_each_orbiter_and_dawn_has_one(browser, served):
    with open(SENT, encoding="utf-8") as f:
        rows = {o["id"]: o for o in json.load(f)["objects"]}
    assert rows["dawn"]["model"] == "dawn" and rows["dawn"]["where"]["orbit"] == "dawn"
    for key in CASES:
        assert rows[key]["where"]["orbit"] == key
    ctx, pg, errors = _open(browser, served)
    try:
        assert pg.evaluate(READY)
        out = pg.evaluate(
            """() => {
              var o = {};
              Object.keys(%s).forEach(function (k) { var n = _aeSentNow(_aeSent.byId[k]); o[k] = [n.go, n.craft, _aeSentListed(_aeSent.byId[k]) === (n.word !== 'sent_lost')]; });
              return o;
            }"""
            % json.dumps(CASES)
        )
        for key, (go, craft, listed) in out.items():
            assert go == "craft" and craft == key and listed, (key, out[key])
    finally:
        ctx.close()


@pytest.mark.parametrize(
    "key,day",
    [("mro", (2010, 6, 1)), ("messenger", (2013, 5, 1)), ("dawn", (2016, 3, 1)), ("magellan", (1992, 6, 1)), ("odyssey", (2005, 1, 1)), ("maven", (2018, 3, 1))],
)
def test_a_flight_to_the_orbiter_ends_with_its_model_across_the_screen(browser, served, key, day):
    ctx, pg, errors = _open(browser, served)
    try:
        assert pg.evaluate(READY)
        out = pg.evaluate(ARRIVE, [key, _ms(day)])
        assert out["target"] == key and out["model"] == key
        assert out["visible"] and out["show"] > 0.99, out
        assert out["tris"] >= 3000, out
        assert out["px"] >= out["view"] * 0.25, ("a dot, not a model", out)
        shots = os.environ.get("ZIMI_ARRIVAL_SHOTS")
        if shots:
            os.makedirs(shots, exist_ok=True)
            pg.screenshot(path=os.path.join(shots, "%s.png" % key))
        assert errors == []
    finally:
        ctx.close()
