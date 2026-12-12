"""A rover driven kilometres from its lander stays in the picture: its wheels on the ground as drawn there, the chase camera over
that ground, and the camera's near plane short of the rover.

Far from its middle the ground's mesh is made of faces hundreds of metres across, which stand tens of metres off the terrain's own
height inside them; and up a mountain's flank the camera is a kilometre over the body's sphere though only metres over the ground.
The rover sank into the faces with the camera under them, and a near plane set by the height over the sphere cut away the rover
and the ground in front of it: the picture went black and stayed black while one drove on.

The drawn height is found here by brute force over every triangle of the ground's mesh, apart from the page's own lookup.

Run: pytest tests/test_almanac_rover_far_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit_almanac_sites_browser import _visit, page, served  # noqa: E402,F401

# Local gate: a rover driven kilometres from its lander.
pytestmark = pytest.mark.local_gate

PROBE = """(d) => { var st = _ae.site, r = st.rover;
  var g = st.host.st.groundMesh.geometry, P = g.getAttribute('position').array, I = g.index.array;
  var drawn = function (x, y) {
    for (var k = 0; k < I.length; k += 3) {
      var a = I[k] * 3, b = I[k + 1] * 3, c = I[k + 2] * 3, x1 = P[a], y1 = P[a + 1], x2 = P[b], y2 = P[b + 1], x3 = P[c], y3 = P[c + 1];
      var den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3);
      if (!den) continue;
      var l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / den, l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / den, l3 = 1 - l1 - l2;
      if (l1 >= -1e-9 && l2 >= -1e-9 && l3 >= -1e-9) return l1 * P[a + 2] + l2 * P[b + 2] + l3 * P[c + 2];
    }
    return null;
  };
  var cam = _ae.gl.camera, p = _aeRigLocal(st.fr, _aeXyz(cam.position));
  var sunk = Math.max.apply(null, r.wheels.map(function (w, i) { return drawn(w.x, w.y) - (w.z - r.hubs[i][2]); }));
  return { d: d, sunk: sunk, camOver: p[2] - drawn(p[0], p[1]), nearM: cam.near / AS_MRE, toRoverM: Math.hypot(p[0] - r.x, p[1] - r.y, p[2] - r.z) }; }"""


def test_a_rover_kilometres_out_stays_on_the_drawn_ground_and_in_the_picture(page):
    _visit(page, "moon", "Apollo 15", drive=True)
    page.wait_for_function("() => { var h = _ae.site.host; return h && h.live && h.st && h.st.groundMesh; }", timeout=120_000, polling=250)
    for d in (11000, 14000):   # out over the plain, then up the mountain's flank
        page.evaluate("(d) => { var r = _ae.site.rover; r.x = d; r.y = -20; r.v = 0; }", d)
        page.evaluate("() => new Promise(function (res) { var n = 0; (function f() { if (++n > 90) res(); else requestAnimationFrame(f); })(); })")
        got = page.evaluate(PROBE, d)
        assert got["sunk"] < 0.3, got   # the wheels on the ground that is seen, not inside its faces
        assert got["camOver"] > 0.3, got   # the camera over that ground, never under it (under it is all black)
        assert got["nearM"] < got["toRoverM"] * 0.5, got   # the near plane well short of the rover
    assert not page.errors, page.errors


NIGHT_AT_APOLLO_15_MS = 1893456000000   # 2030-01-01 00:00 UTC: night at the site, so the visit opens at the landing's daylight


def test_a_drive_given_its_gpu_back_and_built_again_keeps_its_daylight(page):
    """A phone takes the view's GPU while it is away and the view is built again on return: the drive comes back at the moment it
    was at (the landing's daylight), not at the moment before the visit (the night, everything black but the lamps)."""
    _visit(page, "moon", "Apollo 15", drive=True, at=NIGHT_AT_APOLLO_15_MS)
    before = page.evaluate("() => ({ ms: _aeDisplayMs(), sunZ: _aeSiteState().sunZ })")
    assert before["sunZ"] > 0 and abs(before["ms"] - NIGHT_AT_APOLLO_15_MS) > 86400e3, before   # it opened at the landing's daylight
    page.evaluate("() => _aeParkGl(true)")
    page.evaluate("() => _aeUnparkGl()")
    page.wait_for_function("() => { var s = _aeSiteState(); return s && s.drive && s.phase === 'stand' && s.ready; }", timeout=120_000, polling=250)
    after = page.evaluate("() => ({ ms: _aeDisplayMs(), sunZ: _aeSiteState().sunZ })")
    assert abs(after["ms"] - before["ms"]) < 3600e3, (before, after)
    assert after["sunZ"] > 0, after
    assert not page.errors, page.errors
