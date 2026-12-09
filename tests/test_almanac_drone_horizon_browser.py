"""Stand here's first stop, the drone's height: the picture always has a horizon, and its way on down is a plain disc that hides with the controls.

Over open sea at night, with no map, the drone's stop looked down by its height alone: one flat colour from edge to edge. On an emulated iPhone.

Run: pytest tests/test_almanac_drone_horizon_browser.py -v   (a real GPU; -p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: Stand here's way down through the drone stop.
pytestmark = pytest.mark.local_gate

SEA = (11.3, -169.2)  # open ocean, far from any land
NIGHT = "2026-12-05T05:27:00Z"  # (dusk to night there)
DRONE = "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'drone' && !_ae.stand.easing"
# Over a blur the view turns toward the horizon by at most a set rate, counted in frames that are each at most a short step:
# at a second a frame (software GL) the turn takes many seconds, so the picture is read once the turn has arrived.
SOFT_TURNED = "() => { const st = _ae.stand; return !!st && st.softW !== undefined && Math.abs(st.softW - _aeStandSoftShare(st)) < 1e-6; }"
# Where the horizon stands in the picture, as a share of the way from the middle to the top (above 1 or below -1: not in it).
HORIZON = """() => { const st = _ae.stand, c = st.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, elev = Math.asin(-e[10]);
  const dip = Math.acos(st.b.km / (st.b.km + st.altKm)); return (-dip - elev) / _aeRad(c.fov / 2); }"""


def _drone(br, served):
    pg = _page(br, served)
    pg.evaluate("(w) => { _almFocus = new Date(w); _aeFollowClock(); }", NIGHT)
    pg.wait_for_function("() => !_ae.fly", timeout=READY_MS, polling=200)
    pg.evaluate("([la, lo]) => _aeStandAt('earth', la, lo, null, true)", list(SEA))
    pg.wait_for_function(DRONE, timeout=READY_MS, polling=200)
    pg.wait_for_timeout(600)
    return pg


def test_the_drones_stop_over_the_sea_at_night_keeps_the_horizon_in_the_picture(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _drone(br, served)
            h = pg.evaluate(HORIZON)
            assert -1 < h < 1, h  # the horizon is in the picture
            # A drag down looks down: still the horizon stays in.
            pg.evaluate("() => _aeStandLook(0, -400)")
            pg.wait_for_timeout(300)
            h2 = pg.evaluate(HORIZON)
            assert -1 < h2 < 1, h2
        finally:
            br.close()


def test_with_nothing_sharp_below_the_drone_keeps_the_horizon_and_its_way_on_is_there_from_the_start(served):
    """Mars with no map and no HD terrain: the stop's height is the view's own choice over a picture no sharper than from orbit.
    It looked straight down at a blur, and the way on down came only once the whole fall was over, seconds after the ground was up."""
    from playwright.sync_api import sync_playwright

    walk = "() => { const b = document.getElementById('ae-stand-walk'); return !!b && !b.hidden; }"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("() => _aePreset('mars')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'mars'", timeout=READY_MS, polling=200)
            pg.evaluate("() => _aeStandAt('mars', 4.5, 137.4, null, true)")
            pg.wait_for_function("() => _ae.stand && _ae.stand.live", timeout=READY_MS, polling=100)
            got = {"mode": pg.evaluate("() => _ae.stand.mode"), "walk": pg.evaluate(walk)}
            assert got["mode"] == "descend" and got["walk"], ("the way on down is offered from the start of the fall", got)
            pg.wait_for_function(DRONE, timeout=READY_MS, polling=200)
            pg.wait_for_function(SOFT_TURNED, timeout=READY_MS, polling=200)
            h = pg.evaluate(HORIZON)
            assert -1 < h < 1, ("the horizon is in the drone's picture", h)
            # Again, and the walker pressed mid-fall: on down to the ground, no stop on the way.
            pg.evaluate("() => _aeStandLeave()")
            pg.wait_for_function("() => !_ae.stand && !_ae.fly", timeout=READY_MS, polling=200)
            pg.evaluate("() => _aeStandAt('mars', 4.5, 137.4, null, true)")
            pg.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'descend'", timeout=READY_MS, polling=100)
            pg.evaluate("() => document.getElementById('ae-stand-walk').click()")
            seen = pg.evaluate(
                "() => new Promise((res) => { const modes = new Set(), t0 = performance.now();"
                " (function f() { const st = _ae.stand; if (st) modes.add(st.mode); if (st && st.mode === 'ground' || performance.now() - t0 > 20000) res([...modes]); else requestAnimationFrame(f); })(); })"
            )
            assert "ground" in seen and "drone" not in seen, seen
        finally:
            br.close()


def test_the_drones_way_on_down_is_a_plain_walker_disc_that_hides_with_the_controls(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _drone(br, served)
            # The way on down: the walker, a disc like its neighbours (no lit ring), and gone with the controls.
            b = pg.evaluate(
                "() => { const b = document.getElementById('ae-stand-walk'), n = document.getElementById('ae-stand-motion') || b.parentElement.querySelector('.ae-btn:not(#ae-stand-walk)');"
                " const c = getComputedStyle(b); return { walker: !!b.querySelector('circle'), border: c.borderColor, color: c.color,"
                " other: n ? [getComputedStyle(n).borderColor, getComputedStyle(n).color] : null, vis: c.visibility }; }"
            )
            assert b["walker"] and b["vis"] == "visible", b
            if b["other"]:
                assert [b["border"], b["color"]] == b["other"], b
            pg.evaluate("() => _aeBare(true)")
            pg.wait_for_timeout(400)
            gone = pg.evaluate("() => { const c = getComputedStyle(document.getElementById('ae-stand-walk')); return c.visibility === 'hidden' || +c.opacity === 0; }")
            assert gone
        finally:
            br.close()
