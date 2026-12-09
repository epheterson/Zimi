"""The UFO as low as it goes over the Sun sees the photosphere's own limb against black space, not against a haze.

The Sun's glow shell added a bloom and the corona's glare at every height, so from 0.3 radii up the sky above the limb was as bright as the
disc and the limb (darkened, as a real one is) read as a hard edge against it. The glare now goes as the eye comes down. At the floor, level
with the horizon: the rows just above the edge are dark, the same as far above it, and the surface just under the edge is the brighter side.

Run: pytest tests/test_almanac_sun_low_pass_browser.py -v
"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the UFO flown low over the Sun.
pytestmark = pytest.mark.local_gate

SKY_MAX = 40        # a black sky: well under the limb's own brightness (about 100 and up)
LIMB_MIN = 70
EDGE_SEARCH = (60, 560)
COLUMN_X = 300      # clear of the UFO and the buttons

# The craft at the floor over the Sun, the nose down toward the horizon, turned `yaw` round the up axis.
PUT = """([yaw, pitch]) => { const sh = _ae.ship, b = _afBody(_afBodies(_ae.scene), 'sun'), d = [0, 1, 2].map(i => sh.pos[i] - b.pos[i]), l = Math.hypot(...d), up = d.map(v => v / l);
  sh.hold = null; sh.auto = null; sh.pos = [0, 1, 2].map(i => b.pos[i] + up[i] * (b.r + _afFloor(b)));
  const s1 = _aeNorm(_aeCross(up, [0, 0, 1])), s2 = _aeCross(up, s1), hz = _aeAdd(_aeScale(s1, Math.cos(yaw)), _aeScale(s2, Math.sin(yaw)));
  sh.view = _aeNorm(_aeAdd(_aeScale(up, -pitch), _aeScale(hz, 1 - Math.abs(pitch)))); sh.up = up; sh.free = true; }"""
# The prominences and flares are made up for the clock and stand where they like: off, so the measurement is of the photosphere and the sky.
# Both kinds: the close-up's arches (almanac-sun.js) and the plain glow shader's noise ones, which move with the shown time's
# granule clock and at some instants stand right above the measured column.
PLAIN_PROM = "* prom * 0.6"
QUIET = """() => { _aeSunFxTick = function () {}; var f = _ae.gl.sunFx; if (f) { f.promA.fill(0); f.promB.fill(0); f.flares.fill(0); }
  var m = _ae.gl.sunGlowMat; if (m.fragmentShader.indexOf(%r) < 0) return false;
  m.fragmentShader = m.fragmentShader.replace(%r, '* 0.0'); m.needsUpdate = true; return true; }""" % (PLAIN_PROM, PLAIN_PROM)


def _lum(im, x, y):
    r, g, b = im.getpixel((x, y))
    return (r + g + b) / 3


def _mean(im, ys):
    return sum(_lum(im, COLUMN_X + dx, y) for dx in range(-30, 31, 6) for y in ys) / (11 * len(ys))


def test_sky_above_the_limb_is_dark_at_the_lowest_pass(served):
    from PIL import Image
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('sun')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'sun'", timeout=READY_MS, polling=500)
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            # The close-up's shaders first: installing them rebuilds the glow shader from its source and would undo the quieting.
            pg.wait_for_function("() => !!(_ae.gl.sunFx && _ae.gl.sunFx.on)", timeout=READY_MS, polling=500)
            assert pg.evaluate(QUIET),"the glow shader's own prominence term moved: update PLAIN_PROM"
            for yaw in (0.0, 1.5, 3.0):
                pg.evaluate(PUT, [yaw, 0.35])
                pg.wait_for_timeout(1200)
                im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
                edge = max(range(*EDGE_SEARCH), key=lambda y: abs(_lum(im, COLUMN_X, y + 3) - _lum(im, COLUMN_X, y - 3)))
                above, far, below = _mean(im, range(edge - 14, edge - 3, 3)), _mean(im, range(edge - 120, edge - 90, 6)), _mean(im, range(edge + 4, edge + 14, 3))
                assert above < SKY_MAX and far < SKY_MAX, (yaw, edge, above, far)   # no haze, near the edge or away from it
                assert below > LIMB_MIN and below > above * 2, (yaw, edge, below, above)   # the surface is the lit side of the edge
        finally:
            br.close()
