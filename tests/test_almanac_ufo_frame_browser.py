"""The saucer's framing in the flying view: in the band between the two levers and above the readout, at a phone's size and a desktop's, through a turn.

It stood low in the picture (down by the Sun's label and the readout) and, turning with a thumb on the picture, slid out toward a lever and under it. The camera's
height over the craft and how far a turn may shift the craft are now the picture's own room: clear of the levers on both sides and of their tops below.

Run: pytest tests/test_almanac_ufo_frame_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, served  # noqa: E402,F401

# Local gate: the saucer framed through a turn.
pytestmark = pytest.mark.local_gate

CRAFT_HALF_PX = 40   # a phone's saucer is about 80 px across; the box keeps its middle this far from what it must not cross
TOP_PX = 64          # under the date pill and the back button

SAMPLE = """() => {
  const r = id => { const b = document.querySelector(id).getBoundingClientRect(); return { l: b.left, t: b.top, r: b.right, b: b.bottom }; };
  const p = _aeProject(_ae.ship.pos);
  return { x: p.x, y: p.y, turning: !!_ae.ship.release, throttle: r('#af-throttle'), lever: r('#af-lever'), info: r('.ah-info') };
}"""


def _open_flying(pw, served, size, mobile, settle_ms=1500):
    br = pw.chromium.launch(args=GL_ARGS)
    ctx = br.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1, has_touch=mobile, is_mobile=mobile, service_workers="block")
    ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
    pg.evaluate("_aePreset('earth')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
    pg.evaluate("document.getElementById('ae-fly-btn').click()")
    pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=20 if not settle_ms else 500)
    pg.wait_for_timeout(settle_ms)
    return br, pg


@pytest.mark.parametrize("size", [(390, 844), (1440, 900)], ids=["phone", "desktop"])
def test_the_saucer_stays_between_the_levers_and_above_the_readout_through_a_turn(served, size):
    from playwright.sync_api import sync_playwright

    mobile = size[0] < 600
    with sync_playwright() as pw:
        br, pg = _open_flying(pw, served, size, mobile)
        try:
            cdp = pg.context.new_cdp_session(pg) if mobile else None
            seen = [pg.evaluate(SAMPLE)]
            y = size[1] // 2
            for i in range(40):   # a long drag to the left on the picture: the nose swings round
                x = size[0] * 0.8 - i * (size[0] * 0.5 / 40)
                if mobile:
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart" if i == 0 else "touchMove", "touchPoints": [{"x": x, "y": y, "id": 2}]})
                else:
                    if i == 0:
                        pg.mouse.move(x, y)
                        pg.mouse.down()
                    pg.mouse.move(x, y)
                pg.wait_for_timeout(60)
                if i % 4 == 3:
                    seen.append(pg.evaluate(SAMPLE))
            assert len(seen) > 8
            for s in seen:
                left, right = s["throttle"]["r"] + CRAFT_HALF_PX, s["lever"]["l"] - CRAFT_HALF_PX
                low = min(s["lever"]["t"], s["throttle"]["t"], s["info"]["t"]) - CRAFT_HALF_PX / 2
                assert left <= s["x"] <= right, ("the saucer is under a lever", s)
                assert TOP_PX + CRAFT_HALF_PX / 2 <= s["y"] <= low, ("the saucer is low, on the readout, or up under the pill", s)
        finally:
            br.close()


LOOK = """() => { const e = _ae.gl.camera.matrixWorld.elements; return { look: [-e[8], -e[9], -e[10]], up: [e[4], e[5], e[6]] }; }"""
MAX_FRAME_TURN_DEG = 2.0   # between two samples 100 ms apart, with no hand on the craft
# With the throttle open the craft leaves the world behind, and the camera turns about it to keep the world in the picture; that is a steady follow, never a
# swing round to another view.
MAX_FOLLOW_TURN_DEG = 10.0


def _turn_deg(a, b):
    import math
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))


def test_opening_the_ufo_looking_straight_at_a_world_keeps_the_picture_steady(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open_flying(pw, served, (390, 844), True, settle_ms=0)
        try:
            seen = []
            for i in range(12):
                if i == 4:
                    pg.keyboard.down("w")   # the first hand on the controls: the old held picture swung round to the chase view here
                seen.append(pg.evaluate(LOOK))
                pg.wait_for_timeout(100)
            pg.keyboard.up("w")
            for i, (a, b) in enumerate(zip(seen, seen[1:])):
                most = MAX_FRAME_TURN_DEG if i < 4 else MAX_FOLLOW_TURN_DEG
                assert _turn_deg(a["look"], b["look"]) < most, ("the first frames are steady", a, b)
                assert _turn_deg(a["up"], b["up"]) < most, ("the first frames do not roll", a, b)
        finally:
            br.close()
