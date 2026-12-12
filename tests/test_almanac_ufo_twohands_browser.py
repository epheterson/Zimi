"""Two people on one UFO: the throttle and the lift lever each keep the finger that started on them, together with the nose drag and the keys.

Run: pytest tests/test_almanac_ufo_twohands_browser.py -v
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the UFO's levers and nose dragged together.
pytestmark = pytest.mark.local_gate

CENTRE = "(id) => { const r = document.getElementById(id).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2, r.height]; }"
SHIP = "() => { const s = _ae.ship; return { thr: s.throttle, lev: s.lever, ask: s.ask, view: s.view.slice(), look: s.lookDown }; }"


def _fly(pw, served):
    br, pg, _ = _open(pw, served, "")
    pg.evaluate("_aePreset('earth')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
    pg.evaluate("document.getElementById('ae-fly-btn').click()")
    pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
    cdp = pg.context.new_cdp_session(pg)

    def touch(kind, pts):
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in pts]})

    return br, pg, touch


def test_both_levers_work_at_once_and_ending_one_keeps_the_other(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, touch = _fly(pw, served)
        try:
            t = pg.evaluate(CENTRE, "af-throttle")
            l = pg.evaluate(CENTRE, "af-lever")
            a, b = (0, (t[0], t[1] - 50)), (1, (l[0], l[1] + 40))
            touch("touchStart", [a])
            touch("touchStart", [a, b])
            pg.wait_for_function("() => _ae.ship.throttle > 0.5 && _ae.ship.lever < -0.3", timeout=5000)
            touch("touchMove", [(0, (t[0], t[1] - 60)), (1, (l[0], l[1] + 50))])
            pg.evaluate("() => _afAdvance(1.5)")
            s = pg.evaluate(SHIP)
            assert s["thr"] > 0.5 and s["lev"] < -0.3, ("both held together", s)
            assert s["ask"]["f"] > 0.5 and s["ask"]["u"] < -0.3, s
            assert s["look"] == 0, "neither lever's finger is a look on the picture"
            # The second finger lets go: the lift lever springs back, the throttle is still held.
            touch("touchEnd", [(1, (l[0], l[1] + 50))])   # (touchEnd names the points lifted)
            pg.wait_for_function("() => _ae.ship.lever === 0", timeout=5000)
            pg.wait_for_timeout(300)
            s = pg.evaluate(SHIP)
            assert s["thr"] > 0.5, ("the throttle finger is still down", s)
            assert pg.evaluate("() => document.getElementById('af-throttle').classList.contains('af-lever-held')")
            # The throttle's own finger moves: it follows, and the lift lever stays at the middle.
            touch("touchMove", [(0, (t[0], t[1] - 20))])
            pg.wait_for_function("() => _ae.ship.throttle < 0.35 && _ae.ship.throttle > 0", timeout=5000)
            assert pg.evaluate("() => _ae.ship.lever") == 0
            touch("touchEnd", [])
            pg.wait_for_function("() => _ae.ship.throttle === 0", timeout=5000)
        finally:
            br.close()


def test_the_throttle_held_and_a_third_finger_on_the_picture_turns_the_nose_only(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, touch = _fly(pw, served)
        try:
            t = pg.evaluate(CENTRE, "af-throttle")
            l = pg.evaluate(CENTRE, "af-lever")
            a, b = (0, (t[0], t[1] - 50)), (1, (l[0], l[1] + 40))
            v0 = pg.evaluate(SHIP)["view"]
            touch("touchStart", [a])
            touch("touchStart", [a, b])
            touch("touchStart", [a, b, (2, (190, 330))])
            for dx in (-20, -50, -80):
                touch("touchMove", [a, b, (2, (190 + dx, 330))])
                pg.wait_for_timeout(60)
            pg.evaluate("() => _afAdvance(0.1)")
            s = pg.evaluate(SHIP)
            assert sum(p * q for p, q in zip(v0, s["view"])) < 0.99, "the free finger points the nose"
            assert s["thr"] > 0.5 and s["lev"] < -0.3, ("and neither lever moved", s)
            assert s["look"] == 1, ("one look finger, not three", s)
            touch("touchEnd", [(2, (110, 330))])
            pg.evaluate("() => _afAdvance(0.1)")
            s = pg.evaluate(SHIP)
            assert s["look"] == 0 and s["thr"] > 0.5 and s["lev"] < -0.3, ("the look ended, the levers did not", s)
            touch("touchEnd", [])
        finally:
            br.close()


def test_a_key_and_a_thumb_on_the_same_lever_add_and_neither_ends_the_other(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, touch = _fly(pw, served)
        try:
            t = pg.evaluate(CENTRE, "af-throttle")
            touch("touchStart", [(0, (t[0], t[1] - 40))])
            pg.wait_for_function("() => _ae.ship.throttle > 0.3", timeout=5000)
            pg.keyboard.down("a")   # one person turns by key while the other holds the throttle
            pg.evaluate("() => _afAdvance(1.5)")
            assert pg.evaluate("() => [_ae.ship.throttle > 0.3, _ae.ship.ask.t, _ae.ship.ask.f > 0.3]") == [True, -1, True]
            pg.keyboard.up("a")
            pg.keyboard.down("w")   # key and thumb add, clamped to full
            pg.evaluate("() => _afAdvance(1.5)")
            assert pg.evaluate("() => _ae.ship.ask.f") == 1
            pg.keyboard.up("w")
            pg.evaluate("() => _afAdvance(1.5)")
            assert 0.3 < pg.evaluate("() => _ae.ship.ask.f") < 1, "key up: the thumb is still holding"
            touch("touchEnd", [])
            pg.wait_for_function("() => _ae.ship.throttle === 0", timeout=5000)
        finally:
            br.close()


BOX = """() => { const s = _ae.ship, p = _aeProject(s.pos); return p && { x: p.x / _ae.w, y: p.y / _ae.h, view: s.view.slice() }; }"""


def test_the_camera_keeps_the_craft_in_the_middle_while_one_steers_and_the_other_climbs(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, touch = _fly(pw, served)
        try:
            t = pg.evaluate(CENTRE, "af-throttle")
            l = pg.evaluate(CENTRE, "af-lever")
            a, b = (0, (t[0], t[1] - 50)), (1, (l[0], l[1] - 50))
            v0 = pg.evaluate(SHIP)["view"]
            touch("touchStart", [a])
            touch("touchStart", [a, b])
            touch("touchStart", [a, b, (2, (330, 330))])
            seen = []
            x = 330
            for i in range(75):
                x -= 14   # a long drag to one side: the nose swings round
                touch("touchMove", [a, b, (2, (x if x > 120 else 120 + (i % 2), 330))])
                if x < 120:
                    x = 330   # lift and put down again: another swipe, the same turn
                    touch("touchEnd", [(2, (120, 330))])
                    touch("touchStart", [a, b, (2, (x, 330))])
                pg.wait_for_timeout(120)
                p = pg.evaluate(BOX)
                if p:
                    seen.append(p)
            touch("touchEnd", [])
            assert len(seen) > 20, len(seen)
            turned = min(sum(p * q for p, q in zip(v0, s["view"])) for s in seen)
            assert turned < -0.8, ("the nose swung well round", turned)
            out = [s for s in seen if not (0.2 < s["x"] < 0.8 and 0.15 < s["y"] < 0.85)]
            assert not out, ("the craft left the middle of the picture", out[:3])
        finally:
            br.close()


def test_a_second_finger_on_a_held_lever_is_ignored_and_its_lift_lets_nothing_go(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, touch = _fly(pw, served)
        try:
            t = pg.evaluate(CENTRE, "af-throttle")
            a, b = (0, (t[0], t[1] - 50)), (1, (t[0], t[1] + 50))
            touch("touchStart", [a])
            touch("touchStart", [a, b])   # a second hand lands on the same lever: it does not take it, nor pull it back
            pg.wait_for_timeout(200)
            assert pg.evaluate("() => _ae.ship.throttle") > 0.5, "the first finger keeps the lever"
            touch("touchEnd", [b])
            pg.wait_for_timeout(500)
            assert pg.evaluate("() => _ae.ship.throttle") > 0.5, "the lift of the second finger lets nothing go"
            touch("touchEnd", [])
            pg.wait_for_function("() => _ae.ship.throttle === 0", timeout=5000)
        finally:
            br.close()
