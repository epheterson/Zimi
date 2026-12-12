"""A finger turns the 3D view calmly, wherever on the screen it is and whatever the view stands over.

On the shipped files, served by Zimi, in headless Chromium with software GL at an iPhone's size (390 x 844, touch,
mobile), the fingers sent as a phone sends them. The solar system seen from over the ecliptic's pole is the hard case:
a turn in azimuth there runs round a small circle, so following the finger asked for many turns in a short drag.

Run: pytest tests/test_almanac_calm_touch_browser.py -v
"""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_phone_defects_browser import (
    READY_MS,
    _page,
    browser,
    served,
)  # noqa: E402,F401

# Local gate: a finger turning the view.
pytestmark = pytest.mark.local_gate

OPEN = "() => typeof _aeIsOpen !== 'undefined' && _aeIsOpen && _aeReady() && !_ae.fly"
POSE = "() => ({ az: _ae.az, el: _ae.el_, coast: !!_ae.coast, target: _ae.target, preset: _ae.preset, calm: AE_DRAG_RAD_PER_PX })"
DRAG_PX = 100
FRAME_MS = 16


def _open(pg, preset):
    pg.wait_for_function("() => typeof _aeLoadThree === 'function'", timeout=60_000)
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(OPEN, timeout=READY_MS, polling=200)
    if preset != "earth":
        pg.evaluate("(t) => _aePreset(t)", preset)
        pg.wait_for_timeout(400)
        pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=200)
    pg.wait_for_timeout(300)


class _Finger:
    """One finger on the screen, through the browser's own touch input."""

    def __init__(self, ctx, pg):
        self.cdp = ctx.new_cdp_session(pg)
        self.pg = pg

    def _send(self, kind, pts):
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})

    def down(self, x, y):
        self._send("touchStart", [{"x": x, "y": y, "id": 1}])

    def move(self, x, y):
        self._send("touchMove", [{"x": x, "y": y, "id": 1}])
        self.pg.wait_for_timeout(FRAME_MS)

    def up(self):
        self._send("touchEnd", [])

    def drag(self, x0, y0, dx, dy, steps=10, rest_ms=250):
        """A drag that comes to rest before the finger lifts (no glide)."""
        self.down(x0, y0)
        for i in range(1, steps + 1):
            self.move(x0 + dx * i / steps, y0 + dy * i / steps)
        self.pg.wait_for_timeout(rest_ms)
        self.up()

    def flick(self, x0, y0, dx, dy, steps=6):
        """A drag let go while it is still moving."""
        self.down(x0, y0)
        for i in range(1, steps + 1):
            self.move(x0 + dx * i / steps, y0 + dy * i / steps)
        self.up()


def _turned(pg, finger, x0, y0, dx, dy):
    a = pg.evaluate(POSE)
    finger.drag(x0, y0, dx, dy)
    pg.wait_for_timeout(200)
    b = pg.evaluate(POSE)
    return math.degrees(b["az"] - a["az"]), math.degrees(b["el"] - a["el"]), b


@pytest.mark.parametrize("preset", ["planets", "jupiter", "earth"])
def test_a_drag_near_the_middle_turns_no_more_than_one_at_the_edge_and_never_wildly(
    browser, served, preset
):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, preset)
        finger = _Finger(ctx, pg)
        calm = math.degrees(pg.evaluate("AE_DRAG_RAD_PER_PX")) * DRAG_PX
        middle, _, _ = _turned(pg, finger, 195 - DRAG_PX / 2, 430, DRAG_PX, 0)
        edge, _, _ = _turned(pg, finger, 8, 300, DRAG_PX, 0)
        assert abs(middle) > 1, (preset, middle)  # it does turn
        assert abs(middle) <= calm * 1.02, (preset, middle, calm)
        assert abs(edge) <= calm * 1.02, (preset, edge, calm)
        assert abs(middle - edge) <= max(1.0, 0.25 * abs(edge)), (preset, middle, edge)
        back, _, _ = _turned(pg, finger, 195 + DRAG_PX / 2, 430, -DRAG_PX, 0)
        assert back * middle < 0, "the other way turns back"
        _, tilt, pose = _turned(pg, finger, 195, 500, 0, -DRAG_PX / 2)
        assert 0 < abs(tilt) <= calm / 2 * 1.02, (preset, tilt)
        assert abs(math.degrees(pose["el"])) <= 85.001, "never over a pole"
        assert not errors, errors
    finally:
        ctx.close()


def test_a_flick_glides_on_gently_and_a_touch_stops_it_at_once(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        finger = _Finger(ctx, pg)
        start = pg.evaluate(POSE)
        finger.flick(60, 430, 240, 0)
        lifted = pg.evaluate(POSE)
        assert lifted["coast"], "the turn glides on after the finger lifts"
        pg.wait_for_timeout(150)
        gliding = pg.evaluate(POSE)
        assert (gliding["az"] - lifted["az"]) * (lifted["az"] - start["az"]) > 0, (
            "it glides the way the finger went"
        )
        finger.down(200, 430)
        caught = pg.evaluate(POSE)
        assert not caught["coast"], "a touch stops it"
        pg.wait_for_timeout(200)
        held = pg.evaluate(POSE)
        assert held["az"] == caught["az"] and held["el"] == caught["el"], (
            "and it stays where it was caught"
        )
        finger.up()
        pg.wait_for_timeout(600)
        after = pg.evaluate(POSE)
        assert after["target"] == start["target"] and after["preset"] == start["preset"], (
            "the touch that stopped it chose nothing"
        )
        assert after["az"] == caught["az"]
        # Left alone, a flick ends by itself, within the glide's bound.
        finger.flick(60, 430, 240, 0)
        lifted = pg.evaluate(POSE)
        pg.wait_for_function("() => !_ae.coast", timeout=5_000, polling=50)
        rest = pg.evaluate(POSE)
        glide = abs(math.degrees(rest["az"] - lifted["az"]))
        most = pg.evaluate(
            "() => AE_COAST_MAX_DEG_S * AE_COAST_HALF_MS / 1000 / Math.LN2"
        )
        assert 1 < glide <= most * 1.1, (glide, most)
        assert not errors, errors
    finally:
        ctx.close()


def test_a_drag_that_rests_before_lifting_does_not_glide(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        finger = _Finger(ctx, pg)
        finger.drag(60, 430, 240, 0)
        assert not pg.evaluate(POSE)["coast"]
        assert not errors, errors
    finally:
        ctx.close()


def test_with_reduced_motion_a_flick_stops_where_the_finger_left_it(browser, served):
    ctx, pg, errors = _page(browser, served, reduced=True)
    try:
        _open(pg, "planets")
        finger = _Finger(ctx, pg)
        finger.flick(60, 430, 240, 0)
        assert not pg.evaluate(POSE)["coast"]
        assert not errors, errors
    finally:
        ctx.close()
