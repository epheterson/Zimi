"""A barrel roll in the UFO, made with one quick twist of two fingers on empty space.

A twist rolls the craft as far as the fingers turn, and fingers cannot turn a whole circle. A quick flick of the twist (a good part of a
quarter turn inside a third of a second) therefore rolls the craft once about its nose, whichever way it was flicked. A slow twist, a pinch
and a spread of the fingers are not a flick.

Run: pytest tests/test_almanac_ufo_roll_browser.py -v
"""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401

# Local gate: a barrel roll in the UFO.
pytestmark = pytest.mark.local_gate

CX, CY = 195, 300   # the middle of two fingers, on empty space above the levers
FLICK_STEP_MS = 40
# Records, a frame at a time, how far the craft has rolled about its nose (signed, summed over every frame), and the most any one frame turned it.
WATCH = """() => {
  const w = window.__roll = { total: 0, worst: 0, up: _ae.ship.up.slice() };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  (function tick() {
    const s = _ae.ship;
    if (!s) return;
    const n = s.view, a = w.up, b = s.up;
    const d = Math.atan2(dot(cross(a, b), n), dot(a, b));
    if (s.flip) w.flipped = true;
    w.total += d; w.worst = Math.max(w.worst, Math.abs(d)); w.up = b.slice();
    requestAnimationFrame(tick);
  })();
}"""
RESULT = "() => ({ total: window.__roll.total * 180 / Math.PI, worst: window.__roll.worst * 180 / Math.PI, flipped: !!window.__roll.flipped })"


def _fly(pw, served):
    br, pg, _ = _open(pw, served, "")
    pg.evaluate("_aePreset('earth')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
    pg.evaluate("document.getElementById('ae-fly-btn').click()")
    pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
    pg.evaluate("() => { _ae.el.classList.remove('ae-bare'); }")
    cdp = pg.context.new_cdp_session(pg)

    def touch(kind, pts):
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in pts]})

    def fingers(angle_deg, gap):
        a = math.radians(angle_deg)
        return [(0, (CX - gap / 2 * math.cos(a), CY - gap / 2 * math.sin(a))), (1, (CX + gap / 2 * math.cos(a), CY + gap / 2 * math.sin(a)))]

    def twist(pg, total_deg, ms, gap0=90, gap1=90, start_deg=0):
        """Two fingers down, turned by total_deg (and spread from gap0 to gap1) over ms, then lifted."""
        steps = max(2, int(ms / FLICK_STEP_MS))
        touch("touchStart", fingers(start_deg, gap0))
        for i in range(1, steps + 1):
            f = i / steps
            touch("touchMove", fingers(start_deg + total_deg * f, gap0 + (gap1 - gap0) * f))
            pg.wait_for_timeout(ms / steps)
        touch("touchEnd", fingers(start_deg + total_deg, gap1))

    return br, pg, twist


def _roll(pg, twist, *args, settle_ms=2600, **kw):
    pg.evaluate(WATCH)
    twist(pg, *args, **kw)
    pg.wait_for_timeout(settle_ms)   # (a roll is a second long; a craft the hand has left levels itself a little after that, which a short wait leaves out)
    return pg.evaluate(RESULT)


@pytest.mark.local_gate   # a flick is a quarter turn inside a third of a second, and each touch move is handled a frame apart: at software GL's frames the test's own flick takes seconds
def test_a_quick_twist_rolls_the_craft_a_whole_turn_either_way(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, twist = _fly(pw, served)
        try:
            for sign in (1, -1):
                r = _roll(pg, twist, sign * 75, 240)
                assert abs(r["total"]) > 330, ("a flick of the twist rolls the craft about once", sign, r)
                assert (r["total"] > 0) == (sign > 0), ("and the way the fingers turned", sign, r)
                assert r["worst"] < 40, ("in one smooth turn, not a jump", r)
                pg.evaluate("() => _afAdvance(6)")
        finally:
            br.close()


def test_a_slow_twist_rolls_only_as_far_as_the_fingers_turn(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, twist = _fly(pw, served)
        try:
            pg.evaluate(WATCH)
            twist(pg, 75, 1600)
            r = pg.evaluate(RESULT)
            assert not r["flipped"] and 50 < r["total"] < 100, ("a slow twist is a roll as far as it turns, no more", r)
        finally:
            br.close()


def test_a_pinch_or_a_spread_is_not_a_roll(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, twist = _fly(pw, served)
        try:
            # Fingers that come together or go apart while they wobble a little round each other (a quick pinch turns them 20 degrees at most).
            for gap0, gap1, turn in ((160, 70, 20), (70, 160, -20)):
                r = _roll(pg, twist, turn, 240, gap0=gap0, gap1=gap1, settle_ms=500)
                assert abs(r["total"]) < 60, ("a pinch is no barrel roll", gap0, gap1, r)
                pg.evaluate("() => _afAdvance(6)")
            # The same quick turn with the fingers going far apart as they turn is a spread, not a flick.
            r = _roll(pg, twist, 75, 240, gap0=60, gap1=200, settle_ms=500)
            assert abs(r["total"]) < 120, ("a spread that turns a little is no barrel roll", r)
        finally:
            br.close()
