"""Flying the UFO through Saturn's rings, in the page (the numbers are tests/test_almanac_rings.cjs). Headless Chromium at a phone's size, software GL.

The craft is set down just over the B ring's plane: the particle lattices are drawn round it, the flat sheet fades near it, its pace is the crossing pace, and the planet's shadow and
the rings' shadow lie along the Sun's real direction.

Run: pytest tests/test_almanac_rings_fly_browser.py -v   (ZIMI_SHOTS=<dir> keeps the screenshots)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the UFO flown through Saturn's rings.
pytestmark = pytest.mark.local_gate

SHOTS = os.environ.get("ZIMI_SHOTS")

# Put the craft over the ring plane at a radius (km) and a height (m), in the planet's own axes, level and looking along the ring.
PLACE = """([km, h]) => {
  var p = _ae.gl.planets.saturn, E = p.mesh.matrix.elements, sh = _ae.ship, M = AE_EARTH_RADIUS_KM * 1000;
  var x = [E[0], E[1], E[2]], y = [E[4], E[5], E[6]], z = _aeNorm([E[8], E[9], E[10]]);
  sh.pos = [0, 1, 2].map(i => p.pos[i] + (x[i] * km * 1000 + z[i] * h) / M);
  sh.vel = [0, 0, 0]; sh.view = y; sh.up = z; sh.hold = null; sh.auto = null; sh.assist = false;
  return true;
}"""
READ = """() => {
  var sh = _ae.ship, S = _ae.gl, p = S.planets.saturn, L = sh.rings ? sh.rings.lattices : [];
  var sun = _aeNorm(_aeSub(_aeBodyPos('sun'), p.pos)), u = p.uni.sunDir.value;
  return { pace: sh.ringPace, lat: L.map(l => ({ vis: l.pts.visible, lit: l.uni.uLit.value, vis_: l.uni.uVis.value })), fade: p.ring.material.uniforms.uFadeR ? p.ring.material.uniforms.uFadeR.value.y * AE_EARTH_RADIUS_KM : null,
    sunErr: Math.hypot(u.x - sun[0], u.y - sun[1], u.z - sun[2]), scene: L.length ? L[0].pts.parent === S.scene : false };
}"""


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def test_the_craft_passes_through_the_b_ring_particles_slowly_and_the_sun_lights_them_right(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('saturn')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'saturn'", timeout=READY_MS, polling=500)
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.craft", timeout=READY_MS, polling=500)
            pg.evaluate(PLACE, [100000, 40])
            # (the file is fetched when the craft first comes within reach, then the lattices are built on the next step)
            pg.wait_for_function("() => { _aeRedraw(); return typeof _aeRingsStep === 'function' && !!_ae.ship.rings; }", timeout=120_000, polling=300)
            pg.evaluate(PLACE, [100000, 40])
            pg.wait_for_timeout(1500)
            got = pg.evaluate(READ)
            assert got["scene"] and len(got["lat"]) == 3 and all(l["vis"] for l in got["lat"]), got
            assert got["fade"] is not None and 1 < got["fade"] < 10, got   # the flat sheet is gone within a few km of the craft
            assert got["sunErr"] < 1e-6, got   # the shadows' Sun is the Sun's own direction
            # full throttle ahead from just over the plane: the craft's speed is the crossing pace, metres a second, not the planet's kilometres
            pg.evaluate("() => { _afKeys.f = true; }")
            pg.wait_for_timeout(2500)
            sp = pg.evaluate("() => { var sh = _ae.ship, M = AE_EARTH_RADIUS_KM * 1000; return { ms: Math.hypot(sh.vel[0], sh.vel[1], sh.vel[2]) * M, pace: sh.ringPace }; }")
            pg.evaluate("() => { _afKeys.f = false; }")
            assert 1 < sp["ms"] < 250 and sp["pace"] < 0.01, sp
            # the fastest keys (double-tapped and held) cross no faster: the plane's limit holds for every speed
            pg.evaluate(PLACE, [100000, 40])
            pg.evaluate("() => { _afKeys.f = true; _aeMaxKeys = { f: 1 }; }")
            pg.wait_for_timeout(1500)
            fast = pg.evaluate("() => { var sh = _ae.ship, M = AE_EARTH_RADIUS_KM * 1000; return { ms: Math.hypot(sh.vel[0], sh.vel[1], sh.vel[2]) * M, limit: _arPaceLimitMs(sh.ringAlt * M, AF_TAU_S) }; }")
            pg.evaluate("() => { _afKeys.f = false; _aeMaxClear(); }")
            assert 1 < fast["ms"] <= fast["limit"] * 1.05, fast
            _shot(pg, "rings-in")
            pg.evaluate(PLACE, [100000, 400])
            pg.wait_for_timeout(1500)
            _shot(pg, "rings-400m")
            pg.evaluate(PLACE, [133589, 30])   # (in the Encke Gap: no ring, the sheet is the planet view's thin line)
            pg.wait_for_timeout(1500)
            _shot(pg, "rings-encke")
            pg.evaluate(PLACE, [100000, 2000000])   # (two thousand km up: the particles are not drawn, the pace is the usual law's)
            pg.wait_for_timeout(1200)
            high = pg.evaluate(READ)
            assert all(not l["vis"] for l in high["lat"]), high
            assert high["fade"] is not None and high["fade"] < 1e-3, high
        finally:
            br.close()
