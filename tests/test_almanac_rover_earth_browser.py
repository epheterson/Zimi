"""The rover on the Earth, and the gravity readout, in the 3D view on an iPhone: the rover button on a walk over Egypt gets in, drives (its place changes) and gets out;
the gravity is one short item in the info corner on foot only (a tap says more, and the weight there opens the person's own), never in the UFO.

Run: pytest tests/test_almanac_rover_earth_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.kit_almanac_fly_browser import GL_ARGS, PINNED_INSTANT_MS, PLACE, READY_MS, served  # noqa: E402,F401

pytestmark = pytest.mark.local_gate

GROUND_MS = 300_000
EGYPT = (26.1, 25.6)
DAWN_MS = 1781926800000   # 2026-06-20 03:40 UTC: first light over Egypt


def _open(served, pw, viewport=None):
    dev = pw.devices["iPhone 13"]
    br = pw.chromium.launch(args=GL_ARGS)
    opts = {k: v for k, v in dev.items() if k != "default_browser_type"}
    if viewport:
        opts["viewport"] = viewport
        opts["screen"] = viewport
    ctx = br.new_context(**opts, service_workers="block")
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        "DeviceOrientationEvent.requestPermission = function () { return Promise.resolve('granted'); };" % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
    return br, pg


def _walk_egypt(pg):
    pg.evaluate("([la, lo]) => _aeStandAt('earth', la, lo)", list(EGYPT))
    pg.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.fr", timeout=GROUND_MS, polling=200)


def test_the_rover_on_the_earth_gets_in_drives_and_gets_out(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw)
        try:
            pg.evaluate("(ms) => { _aeGoTo(ms); _ae.dirty = true; _aeKick(); }", DAWN_MS)
            _walk_egypt(pg)
            pg.wait_for_selector("#ae-stand-drive", state="visible", timeout=60_000)
            pg.tap("#ae-stand-drive")
            pg.wait_for_function("() => _ae.site && _ae.site.drive && _ae.site.atEye", timeout=GROUND_MS, polling=200)
            assert pg.evaluate("() => _ae.site.body") == "earth"
            before = pg.evaluate("() => [_ae.site.rover.x, _ae.site.rover.y]")
            cdp = _thumb_forward(pg)
            if os.environ.get("ZIMI_ROVER_SHOTS"):
                pg.wait_for_timeout(2500)
                pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "rover-egypt-dawn.png"))
            pg.wait_for_function("(b) => Math.hypot(_ae.site.rover.x - b[0], _ae.site.rover.y - b[1]) > 1", arg=before, timeout=90_000, polling=200)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            pg.evaluate("() => _aeSiteLeave(true)")
            pg.wait_for_function("() => !_ae.site", timeout=60_000, polling=100)
            assert not pg.errors, pg.errors
        finally:
            br.close()


def test_the_rover_on_the_earth_moves_at_a_walking_pace_or_better_on_a_key(served):
    """W held at the ordinary clock rate: a person watching sees it drive (at a Mars rover's own 0.04 m/s it read as not moving at all)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw, {"width": 390, "height": 844})
        try:
            _walk_egypt(pg)
            pg.wait_for_selector("#ae-stand-drive", state="visible", timeout=60_000)
            pg.tap("#ae-stand-drive")
            pg.wait_for_function("() => _ae.site && _ae.site.drive && _ae.site.atEye", timeout=GROUND_MS, polling=200)
            pg.wait_for_timeout(2500)
            before = pg.evaluate("() => [_ae.site.rover.x, _ae.site.rover.y]")
            pg.keyboard.down("w")
            pg.wait_for_timeout(4000)
            got = pg.evaluate("(b) => ({ d: Math.hypot(_ae.site.rover.x - b[0], _ae.site.rover.y - b[1]), v: _ae.site.rover.v })", before)
            pg.keyboard.up("w")
            assert got["v"] > 1 and got["d"] > 3, got
            if os.environ.get("ZIMI_ROVER_SHOTS"):
                pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "rover-key.png"))
            assert not pg.errors, pg.errors
        finally:
            br.close()


LAND_UNDER_THE_CRAFT_MS = 2.5 * 3600 * 1000


def _ufo_down_to_earth(pg):
    """Into the UFO, over the Earth with its nose to the ground, down to its lowest height and set down by the right lever."""
    pg.evaluate("() => enterFly()")
    pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS)
    # The craft is placed in space, so the hour decides the ground under it: this one sets it down on the
    # plains of North America, where a rover can go (the sea has no Drive).
    pg.evaluate("(ms) => { _aeGoTo(ms); _ae.dirty = true; _aeKick(); }", PINNED_INSTANT_MS - LAND_UNDER_THE_CRAFT_MS)
    pg.wait_for_timeout(1500)
    pg.evaluate("() => _aeStandReady()")
    pg.wait_for_function("() => typeof _aeStBodyNow === 'function' && typeof _aeTerrainLoad === 'function'", timeout=READY_MS, polling=200)
    pg.evaluate(
        "() => { const s = _ae.ship, d = _aeNorm([0.6, 0.5, 0.62]); s.pos = d.map(x => x * 1.05); s.view = d.map(x => -x); s.up = _aeNorm(_aeCross(s.view, [0, 0, 1])); s.free = true; s.vel = [0, 0, 0]; s.auto = null; }"
    )
    pg.evaluate("() => _aeTerrainLoad('earth')")
    pg.keyboard.down("w")
    pg.evaluate("() => _afAdvance(20)")
    pg.wait_for_timeout(1500)
    pg.evaluate("() => _afAdvance(2)")
    pg.keyboard.up("w")
    pg.keyboard.down("c")
    pg.wait_for_function("() => { if (_ae.ship) _afAdvance(0.2); return _ae.shipLanded === 'earth'; }", timeout=GROUND_MS, polling=200)
    pg.keyboard.up("c")
    pg.wait_for_function("() => !_ae.ship && _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'", timeout=240_000, polling=250)


def _thumb_forward(pg):
    """A thumb on the stick, pushed up: the way a phone drives."""
    h = pg.evaluate("() => innerHeight")
    box = [110, h - 140]   # (the stick is drawn where the thumb lands, in the lower part of the view)
    hit = pg.evaluate("(b) => { const e = document.elementFromPoint(b[0], b[1]); return e && e.closest('.ah-info') ? 'ah-info' : null; }", box)
    assert hit is None, "the thumb's place is the info chip's, and a finger there taps the name instead of driving"
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": box[0], "y": box[1], "id": 1}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": box[0], "y": box[1] - 40, "id": 1}]})
    return cdp


def test_the_rover_after_the_ufo_set_down_on_the_earth(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw)
        try:
            _ufo_down_to_earth(pg)
            if os.environ.get("ZIMI_ROVER_SHOTS"):
                pg.wait_for_timeout(4000)
                pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "ufo-landed.png"))
            pg.wait_for_selector("#ae-stand-drive", state="visible", timeout=60_000)
            pg.tap("#ae-stand-drive")
            pg.wait_for_function("() => _ae.site && _ae.site.drive && _ae.site.atEye", timeout=GROUND_MS, polling=200)
            before = pg.evaluate("() => [_ae.site.rover.x, _ae.site.rover.y]")
            cdp = _thumb_forward(pg)
            if os.environ.get("ZIMI_ROVER_SHOTS"):
                pg.wait_for_timeout(2500)
                pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "rover-earth.png"))
            pg.wait_for_function("(b) => Math.hypot(_ae.site.rover.x - b[0], _ae.site.rover.y - b[1]) > 1", arg=before, timeout=90_000, polling=200)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            assert not pg.errors, pg.errors
        finally:
            br.close()


def test_the_weight_line_goes_when_the_ufo_lifts_off_the_ground(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw)
        try:
            _ufo_down_to_earth(pg)
            pg.wait_for_selector("#ae-weight", state="visible", timeout=30_000)   # landed, the pilot is on foot
            pg.keyboard.press(" ")
            pg.wait_for_function("() => !!_ae.ship && !_ae.stand && !_ae.shipLanded", timeout=240_000, polling=250)
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => { const w = document.getElementById('ae-weight'); return !w || getComputedStyle(w).display === 'none'; }"), "no weight in the craft"
            assert not pg.errors, pg.errors
        finally:
            br.close()



# Where the gravity readout is and what it says: inside the info corner (its own line), the whole of it in the view.
GRAVITY = """() => {
  const w = document.getElementById('ae-weight');
  if (!w) return null;
  const r = w.getBoundingClientRect(), s = getComputedStyle(w);
  return { text: w.textContent, inCorner: !!w.closest('#ah-info #ah-own'), shown: r.width > 2 && r.height > 2 && s.display !== 'none' && s.visibility !== 'hidden',
           box: [r.left, r.top, r.right, r.bottom], w: innerWidth, others: document.querySelectorAll('#ae-view .ae-weight').length };
}"""


def test_the_gravity_is_one_short_item_in_the_info_corner_and_a_tap_says_more(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        for name, vp in (("p", {"width": 390, "height": 844}), ("l", {"width": 844, "height": 390})):
            br, pg = _open(served, pw, vp)
            try:
                _walk_egypt(pg)
                pg.wait_for_selector("#ae-weight", state="visible", timeout=30_000)
                pg.wait_for_timeout(1500)
                got = pg.evaluate(GRAVITY)
                assert got["shown"] and got["inCorner"] and got["others"] == 1, ("in the info corner, not an overlay of its own", got)
                assert got["text"] == "1 g", ("closed: one short item, the gravity against the Earth's", got)
                assert got["box"][3] - got["box"][1] <= 24 and got["box"][0] >= 0 and got["box"][2] <= got["w"], ("one line, in the view", got)
                if os.environ.get("ZIMI_ROVER_SHOTS"):
                    pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "walk-" + name + ".png"))
                at = pg.evaluate("() => [_ae.stand.lat, _ae.stand.lon]")
                # a tap on it says more (and starts no walk under the finger), there in the corner
                pg.tap("#ae-weight .ae-weight-short")
                pg.wait_for_selector("#ae-weight .ae-weight-you", state="visible", timeout=10_000)
                got = pg.evaluate(GRAVITY)
                assert got["inCorner"] and "m/s" in got["text"] and "Earth" in got["text"] and "lb" in got["text"], got
                assert pg.evaluate("() => document.querySelector('#ae-weight .ae-weight-short').getAttribute('aria-expanded')") == "true"
                # the weight there opens the person's own weight and height; Done on figures left as they were keeps nothing
                pg.tap("#ae-weight .ae-weight-you")
                pg.wait_for_selector("#ae-weight-kg", state="visible", timeout=10_000)
                pg.tap("#ae-weight .ae-weight-done")
                pg.wait_for_selector("#ae-weight .ae-weight-you", state="visible", timeout=10_000)
                assert pg.evaluate("() => localStorage.getItem('zimi_almanac_body')") is None
                # and the short item closes it again
                pg.tap("#ae-weight .ae-weight-short")
                pg.wait_for_function("() => document.getElementById('ae-weight').textContent === '1 g'", timeout=10_000)
                assert pg.evaluate("() => [_ae.stand.lat, _ae.stand.lon]") == at, "the taps walked nowhere"
                # in the UFO there is none
                pg.evaluate("() => enterFly()")
                pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS)
                pg.wait_for_function("() => { const w = document.getElementById('ae-weight'); return !w || getComputedStyle(w).display === 'none'; }", timeout=30_000)
                if os.environ.get("ZIMI_ROVER_SHOTS") and name == "p":
                    pg.wait_for_timeout(1500)
                    pg.screenshot(path=os.path.join(os.environ["ZIMI_ROVER_SHOTS"], "ufo-p.png"))
                assert not pg.errors, pg.errors
            finally:
                br.close()
