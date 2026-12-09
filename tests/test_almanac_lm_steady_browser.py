"""A body's names stay through a small turn.

At Mars with Landmarks on, a turn of the view by a degree or so, back and forth, keeps the same names on the screen: a name near the edge of
what shows (its size, how squarely it faces the camera, the room the names around it leave, the screen's edge) is not dropped and taken back
on each wobble.

Run: pytest tests/test_almanac_lm_steady_browser.py -v   (a real GPU; -p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: names held through a turn of the view.
pytestmark = pytest.mark.local_gate

NAMES = "() => Array.from(document.querySelectorAll('#ae-lms .ae-lm')).filter(e => !e.hidden).map(e => e.textContent).sort()"
WOBBLE_RAD = 0.02  # a small turn of the finger, each way
WOBBLE = [(WOBBLE_RAD, 0), (-2 * WOBBLE_RAD, 0), (WOBBLE_RAD, WOBBLE_RAD), (0, -2 * WOBBLE_RAD), (0, WOBBLE_RAD)]  # right, left, up, down, back to the start
POSES = [(0.0, 0.2, 1.6), (1.2, -0.3, 1.9), (2.5, 0.5, 1.4), (4.0, 0.0, 2.4), (5.2, 0.8, 1.7)]


# A name's keep-or-drop leans on the frame before (a name shown stays on looser terms), so each read waits for the frame drawn at the
# new pose: where frames come a second apart (software GL), a read after a fixed wait saw the pose before, or two turns in one frame.
DRAWN = "(t0) => _ae.lastRender !== t0 && !_ae.dirty"


def _drawn_after(pg, js, arg):
    t0 = pg.evaluate("([arg]) => { const t0 = _ae.lastRender; (" + js + ")(arg); _ae.dirty = true; _aeKick(); return t0; }", [arg])
    pg.wait_for_function(DRAWN, arg=t0, timeout=60_000, polling=50)


def _turned(pg, daz, delv):
    _drawn_after(pg, "([a, e]) => { _ae.az += a; _ae.el_ += e; }", [daz, delv])
    return set(pg.evaluate(NAMES))


def test_a_small_turn_keeps_the_names(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("_aePreset('mars')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'mars'", timeout=READY_MS, polling=300)
            pg.evaluate("() => _aeLmSetLayer(true)")
            pg.wait_for_function("() => _aeLm && Array.isArray(_aeLm.mars)", timeout=60_000, polling=200)
            pg.evaluate("() => { _almRate = 0; _almClockSync(); }")   # Mars held still: only the turns move its names, however slow the frames
            churn = []
            for az, el, k in POSES:
                _drawn_after(pg, "([az, el, k]) => { _ae.az = az; _ae.el_ = el; _ae.twist = 0; _ae.pan = null; _ae.dist = AE_TARGETS.mars.surface * k; }", [az, el, k])
                # The first round reaches each end of the wobble for the first time: a name may go there for good (its place gone off the edge).
                # The rounds after go over the same ground, and a name that went must stay gone, one that stayed must stay.
                for n in range(3):
                    for step in WOBBLE:
                        now = _turned(pg, *step)
                        if n and now != shown:
                            churn.append(((az, el, k), step, sorted(now ^ shown)))
                        shown = now
                assert shown, (az, el, k)  # (else the test would prove nothing)
            assert not churn, churn
        finally:
            br.close()
