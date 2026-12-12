"""Going down over the Earth is one way, from the globe to eye level: pinching past the floor carries on to the ground, Stand here holds first at a
drone's height (the height at which the sharpest picture of the place is drawn at its own size), and the second tap or a pinch walks on down.

The library is the maps test's (a Kiwix-shaped map of France, made in tests/test_maps3d_browser.py). In headless Chromium at a phone's size:
  - Stand here's first tap holds at a height worked out from the installed map, with the view tipped by the tilt curve at that height, a drag turning the
    view on the spot, and the ground button walking on down to eye level;
  - a pinch (or the wheel) at the drone's height lowers and raises the eye smoothly, and raising it past where the fall began is Back;
  - the push past the globe's floor over a map, then the pinch, is one motion: the eye's height never goes up and the view tips by small steps;
  - Back from eye level climbs by the way it came down, through the drone's height, to the view it began from;
  - the near ground picture is sized by the eye's height, so the tile level rises as the eye comes down.

Run: pytest tests/test_almanac_zoom_through_browser.py -v   (browser tests share two slots across runs)
"""

import io
import os
import sys

import pytest

# Local gate: going down from the globe to eye level and climbing back.
pytestmark = pytest.mark.local_gate

HERE =os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_places_browser import GL_ARGS, PARIS  # noqa: E402
from tests.test_maps3d_browser import _go_low, _settled, _sun_at_place, maplib  # noqa: E402,F401
from tests.test_maps3d_browser import _open as _open_maps  # noqa: E402

GROUND_MS = 240_000
STAND_HERE = "([la, lo]) => _aeStandAt('earth', la, lo, null, true)"
DRONE = "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'drone'"
GROUND = "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'"
PLACE = "([la, lo]) => _aePlacePick({ name: 'Spot', label: 'Spot', lat: la, lon: lo, kind: 'town' })"


def _open(br, maplib, noon=True):
    """The view at noon (or midnight) over Paris. Most of these are the day's way down: at night over a map the drone's stop and the walk keep the
    horizon instead of the tilt curve's look down (tests/test_almanac_stand_night_descent_browser.py), so run by the wall clock they judged whichever
    the hour gave."""
    ctx, pg, errors = _open_maps(br, maplib)
    _sun_at_place(pg, PARIS[1], noon)
    return ctx, pg, errors


def _over_paris(pg):
    pg.evaluate(PLACE, list(PARIS))
    pg.wait_for_function("() => !_ae.fly", timeout=60_000, polling=200)


def _at_once(pg, js, arg, until):
    """`js`, then wait for `until`, as reduced motion takes it (the move at once). For a test whose subject is not that move: the fall to the
    drone and the walk down ease a step each frame, and at a second a frame (software GL on a runner) the fall alone ran past four minutes."""
    pg.emulate_media(reduced_motion="reduce")
    try:
        pg.evaluate(js, arg)
        pg.wait_for_function(until, timeout=GROUND_MS, polling=200)
    finally:
        pg.emulate_media(reduced_motion="no-preference")


FLOOR_KNOWN = "([la, lo]) => { var gm = typeof _aeGroundMaps === 'function' && _aeGroundMaps('earth'); return !!gm && gm.floorKmAt(la, lo) > 0; }"


def _drone_at_once(pg):
    """At the drone's stop over Paris, the way down taken at once. The drone's height is read from the installed map as Stand here starts, and
    Stand is what asks the map: at once, the first stop comes before the answer and holds at the no-map height (0.2 km, not the map's 27). So a
    first Stand asks, and once the map's floor is known the stop is taken again."""
    _at_once(pg, STAND_HERE, list(PARIS), DRONE)
    pg.wait_for_function(FLOOR_KNOWN, arg=list(PARIS), timeout=GROUND_MS, polling=200)
    _at_once(pg, "() => _aeStandClose()", None, "() => !_ae.stand && !_ae.fly")
    _at_once(pg, STAND_HERE, list(PARIS), DRONE)


def _drone_over_paris(pg, at_once=False):
    _over_paris(pg)
    if at_once:
        _drone_at_once(pg)
        return
    pg.evaluate(STAND_HERE, list(PARIS))
    pg.wait_for_function(DRONE, timeout=GROUND_MS, polling=200)


def _luma(png):
    from PIL import Image

    im = Image.open(io.BytesIO(png)).convert("L").resize((48, 96))
    px = list(im.getdata())
    return sum(px) / len(px)


@pytest.mark.local_gate   # the walk's every frame is the subject (each sample lower than the last), and the drone's ease is frame-count bound
def test_stand_heres_first_tap_holds_at_the_drone_height_then_walk_goes_down(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _drone_over_paris(pg)
            pg.wait_for_timeout(1500)
            st = pg.evaluate(
                "() => { var s = _ae.stand; return { alt: s.altKm, drone: s.droneKm, top: s.alt0, tilt: s.tilt, pitch: s.pitch,"
                " text: document.getElementById('ae-stand-text').textContent }; }"
            )
            assert st["drone"] > 0.0017 and st["drone"] <= st["top"], st
            assert abs(st["alt"] - st["drone"]) < 1e-6 * st["drone"], st  # held at it, not near it
            assert 0 <= st["tilt"] < 1 and st["pitch"] < 0, st  # the tilt curve's value at that height, not a chosen angle
            assert "48" in st["text"], st  # the position readout
            # The way on is on screen, a finger wide, painted, and the topmost thing at its middle (judged by its box and style, not its `hidden`).
            btn = pg.evaluate(
                "() => { var b = document.getElementById('ae-stand-walk'), r = b.getBoundingClientRect(), c = getComputedStyle(b),"
                " e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);"
                " return { x: r.x, y: r.y, w: r.width, h: r.height, vw: innerWidth, vh: innerHeight, display: c.display, vis: c.visibility, op: +c.opacity, top: !!e && b.contains(e) }; }"
            )
            assert btn["w"] >= 44 and btn["h"] >= 44 and btn["display"] != "none" and btn["vis"] == "visible" and btn["op"] > 0.9, btn
            assert 0 <= btn["x"] and btn["x"] + btn["w"] <= btn["vw"] and 0 <= btn["y"] and btn["y"] + btn["h"] <= btn["vh"] and btn["top"], btn
            # The map's names are on the ground at the drone's height (the pictures keep being asked for until the tiles are painted).
            # (painted: a box on screen, not merely a span without `hidden` inside a box the ground turns off)
            pg.wait_for_function(
                "() => Array.from(document.querySelectorAll('.ae-maps-name')).some(s => { var r = s.getBoundingClientRect();"
                " return !s.hidden && s.offsetParent !== null && r.width > 8 && r.height > 8 && r.x >= 0 && r.right <= innerWidth && r.y >= 0 && r.bottom <= innerHeight; })",
                timeout=120_000,
                polling=300,
            )
            # (the drone's height is the map's own: a deeper map's tile is drawn at its own size from lower down)
            floor = pg.evaluate("([la, lo]) => AlmanacMaps.floorKmAt(la, lo)", list(PARIS))
            assert floor and abs(floor - st["drone"]) < 0.02 * floor + 1e-6 or st["drone"] == st["top"], (floor, st)
            # A drag turns the view on the spot: the height stays.
            before = pg.evaluate("() => ({ yaw: _ae.stand.userYaw, alt: _ae.stand.altKm })")
            pg.evaluate("() => _aeStandLook(60, 0)")
            after = pg.evaluate("() => ({ yaw: _ae.stand.userYaw, alt: _ae.stand.altKm, mode: _ae.stand.mode })")
            assert after["yaw"] != before["yaw"] and abs(after["alt"] - before["alt"]) < 1e-9 * before["alt"] and after["mode"] == "drone", (before, after)
            # Walk: the same fall carries on to the eye.
            pg.evaluate("() => _ae.stand.altSamples = []")
            pg.evaluate("() => { var s = _ae.stand; (function f() { if (_ae.stand === s && s.mode !== 'ground') { s.altSamples.push(s.altKm); requestAnimationFrame(f); } })(); }")
            pg.click("#ae-stand-walk")
            pg.wait_for_function(GROUND, timeout=GROUND_MS, polling=100)
            samples = pg.evaluate("() => _ae.stand.altSamples")
            assert len(samples) > 3 and all(b <= a * 1.0001 for a, b in zip(samples, samples[1:])), samples
            assert pg.evaluate("() => _ae.stand.altKm") == pytest.approx(0.0017)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


@pytest.mark.local_gate   # every frame of the pinch's ease is the subject, and the ease takes at most 34 ms a frame: at about a second a frame six pinches move nothing in the wait
def test_a_pinch_at_the_drone_lowers_the_eye_smoothly_and_pinching_out_past_the_top_is_back(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _drone_over_paris(pg)
            h0 = pg.evaluate("() => _ae.stand.altKm")
            fov0 = pg.evaluate("() => _aeDeg(_aeStandFov())")
            pg.evaluate("() => { window.__h = []; var s = _ae.stand; (function f() { if (_ae.stand === s) { __h.push([s.altKm, s.pitch]); requestAnimationFrame(f); } })(); }")
            for _ in range(6):
                pg.evaluate("() => _aeStandZoom(0.7)")
                pg.wait_for_timeout(90)
            pg.wait_for_timeout(600)
            h1 = pg.evaluate("() => _ae.stand.altKm")
            assert h1 < h0 * 0.2 and pg.evaluate("() => _ae.stand.mode") == "drone", (h0, h1)
            hs = pg.evaluate("() => __h")
            assert all(b[0] <= a[0] * 1.0001 for a, b in zip(hs, hs[1:])), "the eye's height never rose on the way down"
            assert max(abs(b[1] - a[1]) for a, b in zip(hs, hs[1:])) < 0.035, "the view tips by small steps (2 degrees a frame)"
            # The lens is the view's own: a pinch at the drone is not a zoom of the picture.
            assert pg.evaluate("() => _aeDeg(_aeStandFov())") == pytest.approx(fov0)
            # Out again, past where the fall began: that is Back.
            for _ in range(40):
                if pg.evaluate("() => !_ae.stand || _ae.stand.mode === 'ascend'"):
                    break
                pg.evaluate("() => _aeStandZoom(1.6)")
                pg.wait_for_timeout(120)
            assert pg.evaluate("() => !_ae.stand || _ae.stand.mode === 'ascend'")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


@pytest.mark.local_gate   # every frame from the globe to the eye is the subject (the height only falls, the view tips by small steps)
@pytest.mark.parametrize("noon", [True, False], ids=["day", "night"])
def test_pinch_from_globe_to_eye_level_is_one_motion(maplib, noon):
    """The push past the globe's floor over the map, then a pinch the rest of the way: the eye's height only falls, the view tips by small steps, and no
    picture is dark. By night too, where the horizon comes in over the map: the measure of how much of a night it is once read a day under the
    air's own height (asked for a noon, the air answered the night's exposure), and the view tipped from the horizon to straight down in one frame."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib, noon)
            _go_low(pg, PARIS[0], PARIS[1], 1.012)
            _settled(pg)
            # The orbit view by the frame; the ground's every picture as it is drawn, with the time the view stepped it by (its file loads on the way
            # down, and is hooked as soon as it is there). Sampled from a frame callback of its own, a slow frame, such as one a screenshot holds up,
            # was paired with the time of the frame before it.
            pg.evaluate(
                "() => { window.__m = []; var hooked = false; (function f() { var s = _ae.stand;"
                " if (!hooked && typeof _aeStandDraw === 'function') { hooked = true; var draw = _aeStandDraw;"
                "   window._aeStandDraw = function (now) { draw.apply(this, arguments); var t = _ae.stand; if (t && t.live) __m.push([t.altKm, t.pitch, _ae.target, now]); }; }"
                " if (!(s && s.live)) __m.push([(_ae.dist - 1) * AE_EARTH_RADIUS_KM, -Math.PI / 2, _ae.target, performance.now()]);"
                " requestAnimationFrame(f); })(); }"
            )
            lumas = []
            for _ in range(40):  # the push in against the stop, as the wheel makes it
                pg.evaluate("() => _aeZoomBy(0.85)")
                pg.wait_for_timeout(60)
                if pg.evaluate("() => !!_ae.standPending || !!_ae.stand"):
                    break
            pg.wait_for_function(DRONE, timeout=GROUND_MS, polling=200)
            for i in range(60):
                lumas.append(_luma(pg.screenshot()))
                if pg.evaluate("() => _ae.stand.mode !== 'drone'"):
                    break
                pg.evaluate("() => _aeStandZoom(0.75)")   # (a quick pinch: a quarter of the height every tenth of a second)
                pg.wait_for_timeout(120)
            pg.wait_for_function(GROUND, timeout=GROUND_MS, polling=100)
            m = pg.evaluate("() => __m")
            # On the ground, under the air's own height: a night is still a night, a day a day.
            night = pg.evaluate("() => _aeStandNight(_ae.stand)")
            assert (night < 0.1) if noon else (night > 0.9), ("how much of a night it is, at eye level", noon, night)
            hs = [x[0] for x in m]
            assert all(b <= a * 1.02 for a, b in zip(hs, hs[1:])), "the height only falls (the flight's handover may settle a little)"
            stand = [x for x in m if x[1] > -1.5707][1:]   # (past the hand-over's first frame: the orbit view's straight-down look to the ground's steepest, a few degrees at the start of the fall)
            # (two degrees in a 60 Hz frame; a frame that took longer, software GL under load, is given its length: the time between two
            # different pictures, not between two samples, since a picture that takes 100 ms to draw is seen by six samples)
            stand = [p for i, p in enumerate(stand) if i == 0 or (p[0], p[1]) != (stand[i - 1][0], stand[i - 1][1])]
            worst = max(zip(stand, stand[1:]), key=lambda p: abs(p[1][1] - p[0][1]) / max(1.0, (p[1][3] - p[0][3]) / 16.7))
            assert abs(worst[1][1] - worst[0][1]) < 0.035 * max(1.0, (worst[1][3] - worst[0][3]) / 16.7), ("the view tips by under two degrees a frame", worst)
            assert lumas and min(lumas) > 0.05 * max(sum(lumas) / len(lumas), 1), lumas
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


STUCK_CLIMB_STATE = """() => { var st = _ae.stand; return { pending: !!_ae.standPending, fly: !!_ae.fly, frames: window.__up ? __up.length : -1,
  last: window.__up && __up.slice(-3), stand: st && { mode: st.mode, live: st.live, scene: !!st.scene, fading: !!st.fading, prog: st.prog, altKm: st.altKm,
  altTop: st.altTop, alt0: st.alt0, age: performance.now() - st.t0, busy: _aeStandBusy() }, reduce: _aeReduceMotion(), open: _aeIsOpen, hidden: document.hidden }; }"""


def test_back_from_eye_level_climbs_by_the_same_path(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            pg.evaluate(PLACE, list(PARIS))
            pg.wait_for_function("() => !_ae.fly", timeout=60_000, polling=200)
            began = pg.evaluate("() => ({ dist: _ae.dist, az: _ae.az, el: _ae.el_ })")
            # The way down at once (its frames are other tests' subject); the climb back, this test's, eases with motion on.
            _drone_at_once(pg)
            drone = pg.evaluate("() => _ae.stand.altKm")
            _at_once(pg, "() => document.getElementById('ae-stand-walk').click()", None, GROUND)
            pg.evaluate("() => { window.__up = []; var s = _ae.stand; (function f() { if (_ae.stand === s) { __up.push(s.altKm); requestAnimationFrame(f); } })(); }")
            pg.evaluate("() => _aeStandClose()")
            try:
                pg.wait_for_function("() => !_ae.stand", timeout=GROUND_MS, polling=100)
            except Exception:
                # The climb is a few seconds by the clock: one that never ends says where it stuck.
                raise AssertionError((STUCK_CLIMB_STATE, pg.evaluate(STUCK_CLIMB_STATE), errors))
            up = pg.evaluate("() => __up")
            assert all(b >= a * 0.9999 for a, b in zip(up, up[1:])), "the climb only rises"
            assert max(up) >= drone, (max(up), drone)  # through the drone's height, not around it
            pg.wait_for_function("() => !_ae.fly", timeout=60_000, polling=200)
            ended = pg.evaluate("() => ({ dist: _ae.dist, target: _ae.target })")
            assert ended["target"] == "earth" and ended["dist"] == pytest.approx(began["dist"], rel=0.25), (began, ended)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_near_ground_picture_is_sized_by_the_eyes_height(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _drone_over_paris(pg, at_once=True)
            pg.wait_for_function("() => _ae.stand.pics && _ae.stand.pics.hd && !!_ae.stand.pics.hd.mapKey", timeout=GROUND_MS, polling=300)
            got = pg.evaluate(
                "() => { var st = _ae.stand, g = st.pics, H = g.hd, d = st.droneKm, out = {};"
                " [8 * d, 4 * d, 2 * d].forEach(function (h) { st.altKm = h; out[h / d] = _aeRigNearShare(g, H); });"
                " out.cap = AE_RIG_HD_NEAR_SHARE; st.altKm = d; return out; }"
            )
            small, mid, big = got["2"], got["4"], got["8"]
            assert big == pytest.approx(2 * mid) or big == got["cap"], got
            assert mid == pytest.approx(2 * small) or mid == got["cap"], got
            assert small > 0 and small <= got["cap"], got
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
