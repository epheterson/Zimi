"""Opening the UFO over a world keeps that world in the picture: the first frame is the picture the view had (the camera is where it was, looking where it
looked), and the first hand on the controls does not swing the picture round to the nose; the look turns toward the nose only while the world stays in view.

Run: pytest tests/test_almanac_ufo_keeps_world_browser.py -v
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, VIEW, served  # noqa: E402,F401
import pytest

# Local gate: the UFO's first frames and first hand on the levers.
pytestmark = pytest.mark.local_gate

LOOK = """() => { const s = _ae.ship, P = s.pose, b = _afBody(_afBodies(_ae.scene), 'earth'), rel = _aeSub(b.pos, P.pos), d = _aeLen(rel),
  off = Math.acos(Math.max(-1, Math.min(1, _aeDot(_aeScale(rel, 1 / d), P.look)))); return { look: P.look, up: P.up, off: off * 180 / Math.PI, half: P.fov / 2 }; }"""
BEFORE = """() => { const c = _ae.gl.camera, e = c.matrixWorld.elements; return { pos: c.position.toArray(), look: [-e[8], -e[9], -e[10]] }; }"""


def _turn_deg(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))


def test_opening_the_ufo_keeps_the_world_in_the_picture_and_the_first_hand_does_not_swing_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
            pg = ctx.new_page()
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
            pg.evaluate("openAlmanacEarth({ target: 'earth' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
            pg.evaluate("_aePreset('earth')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
            pg.wait_for_timeout(2500)
            before = pg.evaluate(BEFORE)
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=READY_MS, polling=20)
            first = pg.evaluate(LOOK)
            assert first["off"] < first["half"], ("the world is in the picture at once", first)
            assert _turn_deg(first["look"], before["look"]) < 8, ("the first frame looks where the view looked", first["look"], before["look"])
            seen = []
            for i in range(14):
                if i == 4:
                    pg.keyboard.down("w")   # the first hand on the controls
                seen.append(pg.evaluate(LOOK))
                pg.wait_for_timeout(100)
            pg.keyboard.up("w")
            for a, b in zip(seen, seen[1:]):
                assert _turn_deg(a["look"], b["look"]) < 12, ("no swing at the first hand", a, b)
            assert not pg.evaluate("() => !!_ae.ship.release")
        finally:
            br.close()
