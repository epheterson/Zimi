"""Stand here's way down at night: never a black screen, and below the sharp picture a horizon, not a brown blur.

A night fall from orbit went black for a second or more: the exposure opened by height alone (from the orbit view's, set for the
day side, to the place's own five decades wider), so the ground that had covered the globe and its city lights was drawn at a
thousandth of the light it needed until a few tens of kilometres up. And over an installed map, whose floor stops the drone far below
the height at which any imagery is sharp, the stop and the walk on down looked straight down at that imagery magnified: one dark
brown smear from edge to edge with no names, for seconds. On an emulated phone, a real GPU where there is one.

Run: pytest tests/test_almanac_stand_night_descent_browser.py -v   (-p no:xdist)
"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest  # noqa: E402

from stand_support import GROUND_MS, page, served  # noqa: E402,F401

# Every frame of the fall is the subject, and the fall is drawn frame by frame: the ground's fade over the globe and the drone's ease
# are frame-count bound. Under software GL at about a second a frame the ground never finished fading in within three minutes.
pytestmark = pytest.mark.local_gate

CANYON = (36.06, -112.14)
NIGHT = 1_796_878_800_000  # 2026-12-10 05:00 UTC: 22:00 there
DAY = 1_796_929_200_000  # 2026-12-10 19:00 UTC: noon there
MAP_FLOOR_KM = 25.8  # an installed map's floor over the canyon (zoom 10): far below Almanac HD's or the colour map's sharp height
# Where the horizon stands in the picture, as a share of the way from the middle to the top (past 1 or -1: not in it).
HORIZON = """() => { const st = _ae.stand, c = st.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, elev = Math.asin(-e[10]);
  const dip = Math.acos(st.b.km / (st.b.km + st.altKm)); return (-dip - elev) / _aeRad(c.fov / 2); }"""
# Every frame of the fall once the ground covers the globe: how far the exposure is from the place's own (decades) and the horizon's place.
SAMPLE = """() => { window.__f = []; window.__fs = false;
  (function s() { const st = _ae.stand;
    if (st && st.photo && st.photo.k && st.alpha >= 0.99 && (st.mode === 'descend' || st.mode === 'drone')) {
      const c = st.camera; c.updateMatrixWorld(); const elev = Math.asin(-c.matrixWorld.elements[10]), dip = Math.acos(st.b.km / (st.b.km + st.altKm));
      window.__f.push({ mode: st.mode, walk: !!st.walkOn, km: st.altKm, under: Math.log10(st.photo.k0 / st.photo.k), h: (-dip - elev) / _aeRad(c.fov / 2) }); }
    if (!window.__fs) requestAnimationFrame(s); })(); }"""


def _dark_share(page):
    """The share of the picture's middle (the bars above and below left out) that is black."""
    from PIL import Image

    im = Image.open(io.BytesIO(page.screenshot())).convert("L")
    w, h = im.size
    px = im.crop((0, int(h * 0.12), w, int(h * 0.8))).resize((60, 90)).tobytes()
    return sum(1 for v in px if v < 8) / len(px)


def _fall(page, when, floor_km=None):
    page.evaluate("() => { if (_ae.stand) _aeStandLeave(); }")
    page.wait_for_function("() => !_ae.stand && !_ae.standPending", timeout=GROUND_MS, polling=200)
    page.evaluate("() => { _aePreset('earth'); }")
    page.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=GROUND_MS, polling=200)
    if floor_km:   # an installed map holds the place (its floor, as almanac-maps.js gives it)
        page.evaluate(MAP_FLOOR, floor_km)
    page.evaluate(SAMPLE)
    page.evaluate("([t, la, lo]) => { _aeGoTo(t); _aeStandAt('earth', la, lo, null, true); }", [when, *CANYON])


# An installed map's floor at the place. With no map module loaded, a stand-in with the module's whole surface, as the globe and the
# ground call it every frame (a frame that draws nothing, no floor of its own, no map under the camera or the ground, no tiles);
# _done takes it away again.
MAP_FLOOR = """(km) => {
  if (!window.AlmanacMaps) { window.__mapsStub = true; window.AlmanacMaps = { maxLat: 85.0511, frame() {}, release() {}, libraryChanged() {},
    floor: () => Infinity, under: () => false, covers: () => false, fadeKm: () => ({ start: 0, full: 0 }), groundNames() {},
    groundTiles: () => ({ tiles: [], map: null, busy: false }) }; }
  else window.__floor = AlmanacMaps.floorKmAt;
  AlmanacMaps.floorKmAt = () => km; }"""


def _done(page):
    page.evaluate("""() => { window.__fs = true;
      if (window.__mapsStub) { delete window.AlmanacMaps; delete window.__mapsStub; }
      else if ('__floor' in window) { AlmanacMaps.floorKmAt = window.__floor; delete window.__floor; }
      _aeStandLeave(); }""")


def test_a_night_fall_is_never_black_once_the_ground_covers_the_globe(page):
    _fall(page, NIGHT)
    page.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.alpha >= 0.99", timeout=GROUND_MS, polling=50)
    dark = []
    for _ in range(4):   # the fall from where the ground covers the globe down to a few tens of kilometres
        if page.evaluate("() => _ae.stand.mode !== 'descend' || _ae.stand.altKm < 50"):
            break
        dark.append(round(_dark_share(page), 2))
        page.wait_for_timeout(250)
    page.wait_for_function("() => _ae.stand.mode === 'drone'", timeout=GROUND_MS, polling=100)
    rows = page.evaluate("() => window.__f")
    _done(page)
    assert dark and rows, (dark, len(rows))
    assert max(dark) < 0.9, ("a black screen on the way down", dark)
    worst = max(rows, key=lambda r: r["under"])
    assert worst["under"] < 0.5, ("the night ground drawn far darker than the place's own exposure", worst)
    assert not page.errors, page.errors


def test_at_night_the_stop_over_a_maps_floor_and_the_walk_down_keep_the_horizon(page):
    """The drone stops at the map's floor, under every sharp picture of the ground's colour: at night its view and every frame of the
    walk on down have the horizon in the picture (the sky, its stars and the ground's line), never straight down at the blur."""
    _fall(page, NIGHT, MAP_FLOOR_KM)
    page.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'drone' && !_ae.stand.easing", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(400)
    stop = {"km": page.evaluate("() => _ae.stand.altKm"), "h": page.evaluate(HORIZON)}
    page.evaluate("() => { window.__f = []; _aeStandWalk(); }")
    page.wait_for_function("() => _ae.stand && _ae.stand.mode === 'ground'", timeout=GROUND_MS, polling=100)
    walk = [r for r in page.evaluate("() => window.__f") if r["walk"]]
    _done(page)
    assert abs(stop["km"] - MAP_FLOOR_KM) < 0.5, stop
    assert -1 < stop["h"] < 1, ("the stop looks straight down at the magnified ground", stop)
    assert len(walk) > 10, len(walk)
    lost = [r for r in walk if not -1 < r["h"] < 1]
    assert not lost, ("the walk down lost the horizon", lost[:3])
    assert not page.errors, page.errors


def test_by_day_the_stop_over_a_maps_floor_still_looks_down_at_the_map(page):
    """By day the same stop keeps its look down at the map's roads: a daylit horizon seen from tens of kilometres up is a white haze over
    a pale ground, so the horizon is kept only near the ground."""
    _fall(page, DAY, MAP_FLOOR_KM)
    page.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'drone' && !_ae.stand.easing", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(400)
    h = page.evaluate(HORIZON)
    _done(page)
    assert h > 1, ("the daylit stop at the map's floor turned to the horizon", h)
    assert not page.errors, page.errors
