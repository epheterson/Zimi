"""The Surface button on a world with no ground (Jupiter) means the same thing while the view is still easing to that world as when it has settled: it
takes the view down to the cloud-top stop in one motion, rather than turning the UFO on and stopping there. The rim's dot also travels with that
descent, from space toward the ground, as it does for the Stand.

Run: pytest tests/test_almanac_surface_tap_easing_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the Surface button pressed while the view eases.
pytestmark = pytest.mark.local_gate

RUN_S = 900
STEP_S = 0.25
END_JS = (
    "() => { const sh = _ae.ship, b = _afBody(_afBodies(_ae.scene), 'jupiter'), a = _afAt(b, sh.pos);"
    " return [a.alt / b.r, AF_DECK_SHARE, !!sh.auto, !!sh.dive, !!sh.arrived]; }"
)


def _drive(pg):
    """Run the craft's clock until nothing it was set going on is left, noting the rim's dot each step."""
    pg.evaluate(
        "([n, dt]) => { window.__p = []; for (let i = 0; i < n; i++) { _afAdvance(dt); const sh = _ae.ship; window.__p.push(_aeRimProgress());"
        " if (!sh.auto && !sh.dive && !sh.arrived && !sh.diveAfter && i > 8) break; } }",
        [int(RUN_S / STEP_S), STEP_S],
    )


def test_tap_while_the_view_eases_to_jupiter_still_goes_down_in_one_motion(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("() => { _aePreset('jupiter'); _aeRimSync(true); }")   # Go to Jupiter, and the tap straight after: the view is mid-ease
            assert pg.evaluate("() => !!_ae.fly"), "the view is still easing"
            assert pg.evaluate("() => _aeRimState() && _aeRimState().label") == pg.evaluate("() => _aeT('alm_fly_down')"), "the rim already means down"
            pg.evaluate("() => document.getElementById('ae-rim').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=200)
            _drive(pg)
            end = pg.evaluate(END_JS)
            assert abs(end[0] - end[1]) < 1e-3, ("one tap ends held at the cloud-top stop", end)
            assert not end[2] and not end[3] and not end[4], ("nothing left waiting for a second tap", end)
            # The rim's dot went down with the descent: from space toward the ground, never back.
            p = [x for x in pg.evaluate("() => window.__p") if x is not None]
            assert len(p) > 5 and p[0] < 0.5 and max(p) > 0.9, ("the dot travels with the dive", p[:3], p[-3:])
            assert all(b >= a - 1e-9 for a, b in zip(p, p[1:])), "the dot only goes toward the ground"
        finally:
            br.close()
