"""Zooming on in at the closest stop goes on down to the ground ("I should be able to keep scrolling and smoothly go down to the
surface same as if I was in the UFO heading toward"), and a crash with a place is marked where it happened.

Run: pytest tests/test_almanac_pushin_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: zooming on down from the closest stop to the ground.
pytestmark = pytest.mark.local_gate


def test_zooming_on_at_the_moons_stop_lands_and_zooming_out_starts_the_count_again(served):  # noqa: F811
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            pg.evaluate("() => _aePreset('moon')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'moon'", timeout=READY_MS, polling=200)
            stop = "() => { _ae.dist = AE_TARGETS.moon.min; _ae.dirty = true; _aeKick(); return _ae.atStop; }"
            pg.wait_for_function(stop, timeout=30_000, polling=200)
            # Out once between: the count starts again, nothing lands.
            pg.evaluate("() => { _aeZoomBy(0.85); _aeZoomBy(0.85); _aeZoomBy(1.2); }")
            assert pg.evaluate("() => !_ae.stand && !_ae.standPending && !_ae.pushIn")
            pg.wait_for_function(stop, timeout=30_000, polling=200)
            pg.evaluate("() => { for (var i = 0; i < 4; i++) _aeZoomBy(0.85); }")
            pg.wait_for_function("() => !!(_ae.stand || _ae.standPending)", timeout=60_000, polling=200)
            # A crash with a place: Sent's row is drawn as a site's dot where it came down.
            pg.evaluate("() => { if (_ae.stand && typeof _aeStandLeave === 'function') _aeStandLeave(); _aeSentStart(); }")
            pg.wait_for_function("() => !!_aeSent && _aeSent.objects.length > 0", timeout=60_000)
            pg.evaluate("() => _aeSentPick('sent:hakutor1')")
            pg.wait_for_function("() => !!_ae.sent && !!_ae.sent.spot && !_ae.fly", timeout=60_000, polling=200)
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return Array.from(document.querySelectorAll('#ae-lms .ae-lm')).some(e => !e.hidden && /Hakuto/.test(e.textContent)); }", timeout=30_000, polling=200)
            assert errors == [], errors
        finally:
            br.close()


def test_a_pinch_held_on_the_ground_at_the_stop_spreads_on_down_to_it(served):  # noqa: F811
    """Two fingers both on the Moon hold the ground under them; at the closest stop, spreading them on is the same push
    down to the surface as an unheld pinch or the wheel."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            cdp = pg.context.new_cdp_session(pg)
            pg.evaluate("() => _aePreset('moon')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'moon'", timeout=READY_MS, polling=200)
            stop = "() => { _ae.dist = AE_TARGETS.moon.min; _ae.dirty = true; _aeKick(); return _ae.atStop; }"
            pg.wait_for_function(stop, timeout=30_000, polling=200)
            r = pg.evaluate("() => { const b = document.getElementById('ae-canvas').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }")
            cx, cy = r

            def fingers(kind, half):
                cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": cx - half, "y": cy, "id": 1}, {"x": cx + half, "y": cy, "id": 2}]})

            fingers("touchStart", 30)
            assert pg.evaluate("() => !!(_ae.pinch && _ae.pinch.hold)"), "both fingers on the Moon: the pinch holds the ground"
            for half in range(40, 170, 10):
                fingers("touchMove", half)
                pg.wait_for_timeout(16)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            pg.wait_for_function("() => !!(_ae.stand || _ae.standPending)", timeout=60_000, polling=200)
            assert errors == [], errors
        finally:
            br.close()
