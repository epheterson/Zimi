"""A driven rover's wheels rest on the ground: along a drive over a slope and over rough ground, at every speed and step length,
the lowest point of each wheel is never far under the terrain drawn there (no sinking), nor held far above it.

Headless Chromium at a phone's size; the rover is stepped on its own fixed step through the page's test hooks.

Run: pytest tests/test_almanac_rover_ground_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tests.kit_almanac_sites_browser as base  # noqa: E402

# Local gate: a rover driven over slopes and rough ground.
pytestmark = pytest.mark.local_gate

base.GL_ARGS.append("--disable-accelerated-2d-canvas")
served = base.served
page = base.page

# A steady rise (about 30 degrees) under a rolling, rough ground.
SLOPE = """() => { var st = _ae.site; st.terrainHere = null;
  st.terrain = function (x, y) { return 0.45 * y + 0.8 * Math.sin(x * 0.7) * Math.cos(y * 0.6) + 0.25 * Math.sin(x * 2.9 + y * 2.1); }; }"""
ROUGH = """() => { var st = _ae.site; st.terrainHere = null;
  st.terrain = function (x, y) { return 1.4 * Math.sin(x * 0.55) * Math.cos(y * 0.5) + 0.35 * Math.sin(x * 2.3 + y * 1.7); }; }"""

# Each wheel's lowest point (its hub height less the wheel's radius) against the ground at the wheel, worst over the drive.
DRIVE = """([dt, steps, hdg, fast]) => { var st = _ae.site, r = st.rover, sunk = 0, held = 0;
  st.input.keys.f = true; st.input.fast = fast; r.hdg = hdg;
  for (var n = 0; n < steps; n++) {
    _asRoverStep(st, dt);
    if (r.airborne) continue;
    for (var i = 0; i < r.wheels.length; i++) {
      var w = r.wheels[i], low = w.z - r.hubs[i][2], g = _asGroundAt(st, w.x, w.y, false);
      sunk = Math.max(sunk, g - low); held = Math.max(held, low - g);
    }
  }
  st.input.keys.f = false; st.input.fast = false;
  return { sunk: sunk, held: held, finite: [r.x, r.y, r.z].every(isFinite) }; }"""


@pytest.mark.parametrize("body,site", [("moon", "Apollo 15"), ("mars", "Perseverance")])
@pytest.mark.parametrize("ground", [SLOPE, ROUGH])
@pytest.mark.parametrize("dt,fast", [(1 / 60, False), (1 / 60, True), (0.1, True)])
def test_wheels_rest_on_the_ground(page, body, site, ground, dt, fast):
    base._visit(page, body, site, drive=True)
    page.evaluate(ground)
    page.evaluate("() => { var r = _ae.site.rover; for (var n = 0; n < 240; n++) _asRoverStep(_ae.site, 1 / 60); }")  # settle after the drop-in
    got = page.evaluate(DRIVE, [dt, int(6 / dt), 0.4, fast])
    assert got["finite"], got
    assert got["sunk"] < 0.05, got  # never into the surface
    assert got["held"] < 0.8, got  # nor left hanging in the air (a wheel can droop only so far over a drop)
