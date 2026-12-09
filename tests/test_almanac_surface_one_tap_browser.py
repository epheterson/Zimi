"""The Surface button on a world with no ground (Jupiter) takes the view down to its cloud-top stop in one tap and one continuous motion: from the plain
orbit view the first tap brings the UFO in and carries it, with no second tap, and the distance to the world only ever falls until the craft is held at the deck.

Run: pytest tests/test_almanac_surface_one_tap_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: the way down to the cloud tops in one motion.
pytestmark = pytest.mark.local_gate

RUN_S = 900   # the flight is paced by the world's height, so it is driven in simulated seconds rather than waited for
STEP_S = 0.25


def test_one_tap_goes_down_to_jupiters_cloud_tops_without_a_second_tap(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('jupiter')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'jupiter'", timeout=READY_MS, polling=500)
            pg.evaluate("() => { _ae.dist = _aeClampDist(1e9); _ae.dirty = true; _aeKick(); }")   # zoomed right out, farther than the craft's stopping distance
            pg.wait_for_function("() => _ae.dist >= _aeClampDist(1e9) - 1", timeout=READY_MS, polling=200)
            pg.wait_for_timeout(2500)   # the view has settled: a tap in the middle of its own ease reads a moving centre
            assert not pg.evaluate("() => !!_ae.ship"), "the plain view, no UFO yet"
            pg.wait_for_function("() => { const r = document.getElementById('ae-rim'); return !r.hidden && r.dataset.kind === 'enter'; }", timeout=READY_MS, polling=200)
            pg.evaluate("() => document.getElementById('ae-rim').click()")   # the one tap
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=200)
            # Drive the craft's clock: the tap is the only input; whatever it set going must end at the deck on its own.
            pg.evaluate(
                "([n, dt]) => { window.__d = []; for (let i = 0; i < n; i++) { _afAdvance(dt); const sh = _ae.ship, j = _afBody(_afBodies(_ae.scene), 'jupiter');"
                " window.__d.push(Math.hypot(...[0, 1, 2].map(k => sh.pos[k] - j.pos[k]))); if (!sh.auto && !sh.dive && !sh.arrived && i > 8) break; } }",
                [int(RUN_S / STEP_S), STEP_S],
            )
            end = pg.evaluate(
                "() => { const sh = _ae.ship, b = _afBody(_afBodies(_ae.scene), 'jupiter'), a = _afAt(b, sh.pos);"
                " return [a.alt / b.r, AF_DECK_SHARE, !!sh.auto, !!sh.dive, !!sh.arrived]; }"
            )
            assert abs(end[0] - end[1]) < 1e-3, ("one tap ends held at the cloud-top stop", end)
            assert not end[2] and not end[3] and not end[4], ("nothing left waiting for a second tap", end)
            # The distance to the world never turns back while it is closing, and the descent has no late jump.
            d = pg.evaluate("() => window.__d")
            assert len(d) > 5, d
            rises = [(i, d[i - 1], d[i]) for i in range(1, len(d)) if d[i] > d[i - 1] * (1 + 1e-6)]
            assert not rises, ("the distance only falls", rises[:5])
            jumps = [(i, d[i - 1], d[i]) for i in range(1, len(d)) if d[i] < d[i - 1] * 0.5]
            assert not jumps, ("no late jump to the surface", jumps[:5])
        finally:
            br.close()
