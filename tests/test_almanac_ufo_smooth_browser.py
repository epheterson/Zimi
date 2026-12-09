"""The UFO's levers are eased into its motion, a trip to a world ends hovering in front of it, and the levers thrown against each other roll it.

Run: pytest tests/test_almanac_ufo_smooth_browser.py -v -p no:randomly
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the UFO's levers eased into its motion.
pytestmark = pytest.mark.local_gate


def _flying(pw, served):
    br, pg, _ = _open(pw, served, "")
    pg.evaluate("_aePreset('earth')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
    pg.evaluate("document.getElementById('ae-fly-btn').click()")
    pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
    return br, pg


def test_two_hands_throwing_a_lever_back_and_forth_do_not_wiggle_the_craft(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _flying(pw, served)
        try:
            got = pg.evaluate("""() => {
              const s = _ae.ship, seen = [];
              for (let i = 0; i < 40; i++) { s.throttle = i % 2 ? 1 : -1; s.hand = true; _afAdvance(0.05); seen.push(s.ask.f); }
              let jump = 0; for (let i = 1; i < seen.length; i++) jump = Math.max(jump, Math.abs(seen[i] - seen[i - 1]));
              return { jump, peak: Math.max(...seen.slice(4).map(Math.abs)) };
            }""")
            assert got["jump"] < 0.5, ("each step of the ask is a share of the swing, not the whole of it", got)
            assert got["peak"] < 0.5, ("a lever thrown to and fro every frame is mostly cancelled", got)
            settled = pg.evaluate("() => { const s = _ae.ship; s.throttle = 1; s.hand = true; _afAdvance(1.5); return s.ask.f; }")
            assert settled > 0.99, "a held lever still gets all of its ask"
            pg.evaluate("() => { _ae.ship.throttle = 0; }")
            assert pg.evaluate("() => { _afAdvance(0.05); return _ae.ship.ask.f; }") == 0, "and a lever at rest is stop at once"
        finally:
            br.close()


def test_a_way_down_from_afar_flies_in_and_carries_on_down_in_one_motion_taken_smoothly(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _flying(pw, served)
        try:
            pg.evaluate("() => { _afDive('moon'); }")
            st = pg.evaluate("() => ({ auto: _ae.ship.auto, dive: _ae.ship.dive, after: _ae.ship.diveAfter })")
            assert st["auto"] == "moon" and st["after"] == "moon" and not st["dive"], ("from afar the autopilot brings it to the world, the way down already asked for", st)
            pg.evaluate("() => { for (let i = 0; i < 4000 && _ae.ship.auto; i++) _afAdvance(0.05); }")
            st = pg.evaluate("() => { const s = _ae.ship; return { arrived: s.arrived, dive: s.dive, alt: _afAt(_afBody(_afBodies(_ae.scene), 'moon'), s.pos).alt, floor: _afFloor(_afBody(_afBodies(_ae.scene), 'moon')) }; }")
            assert st["dive"] == "moon" and not st["arrived"], ("no stop at the world, no second press: the way down goes on from where the flight ended", st)
            assert st["alt"] > st["floor"] * 20, ("handed over in front of the world, not at its surface", st)
            # The descent starts gently and keeps going down.
            a = pg.evaluate("() => { const s = _ae.ship; _afAdvance(0.05); return { dive: s.dive, u: s.ask.u, d: _afAt(_afBody(_afBodies(_ae.scene), 'moon'), s.pos).alt }; }")
            assert a["dive"] == "moon" and -0.5 < a["u"] < 0, ("the descent eases in", a)
            b = pg.evaluate("() => { const s = _ae.ship; _afAdvance(2); return { u: s.ask.u, d: _afAt(_afBody(_afBodies(_ae.scene), 'moon'), s.pos).alt }; }")
            assert b["u"] < -0.99 and b["d"] < a["d"], ("then it goes steadily down", a, b)
        finally:
            br.close()


def test_the_levers_thrown_against_each_other_roll_the_saucer_once_and_it_settles(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _flying(pw, served)
        try:
            pg.evaluate("() => { const s = _ae.ship; s.hold = null; s.leveling = true; s.rollOnly = false; s.free = false; for (let i = 0; i < 400 && s.leveling; i++) _afAdvance(0.05); window._up0 = s.up.slice(); window._min = 1; }")
            for i in range(5):   # throttle ahead with the lift down, then throttle back with the lift up: four times over in well under a second and a half
                pg.evaluate("(i) => { const s = _ae.ship; s.throttle = i % 2 ? -1 : 1; s.lever = i % 2 ? 1 : -1; s.hand = true; _afAdvance(0.05); }", i)
                pg.wait_for_timeout(120)
            pg.evaluate("() => { const s = _ae.ship; s.throttle = 0; s.lever = 0; }")
            assert pg.evaluate("() => !!_ae.ship.flip"), "four throws against each other start the roll"
            pg.wait_for_function("""() => { const s = _ae.ship; _afAdvance(0.05); window._min = Math.min(window._min, s.up[0] * window._up0[0] + s.up[1] * window._up0[1] + s.up[2] * window._up0[2]); return !s.flip; }""",
                                 timeout=10000, polling=60)
            lowest = pg.evaluate("() => window._min")
            assert lowest < -0.8, ("it went right over", lowest)
            pg.wait_for_function("() => { _afAdvance(0.05); const s = _ae.ship; return !s.leveling; }", timeout=10000, polling=100)
            same = pg.evaluate("() => { const s = _ae.ship; return s.up[0] * window._up0[0] + s.up[1] * window._up0[1] + s.up[2] * window._up0[2]; }")
            assert same > 0.9, ("and settles the way up it was", same)
        finally:
            br.close()


def test_a_single_throw_of_each_lever_does_not_roll_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _flying(pw, served)
        try:
            pg.evaluate("() => { const s = _ae.ship; s.throttle = 1; s.lever = -1; s.hand = true; _afAdvance(0.2); s.throttle = -1; s.lever = 1; _afAdvance(0.2); }")
            assert pg.evaluate("() => !_ae.ship.flip")
        finally:
            br.close()
