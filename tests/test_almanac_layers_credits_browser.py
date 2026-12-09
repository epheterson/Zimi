"""The 3D view's layers and credits: landing sites are names of the Landmarks layer (off, none show but the one chosen); the layer
switches are not inside the gear's panel; the gear's panel carries the credit line, so it can be read from any mode.

Run: pytest tests/test_almanac_layers_credits_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import PORTRAIT, _open  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401

NAMES = """() => Array.from(document.querySelectorAll('#ae-lms .ae-lm')).filter(b => !b.hidden).map(b => b.textContent)"""


def _run(library, body):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            body(pg)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def _at_the_moon(pg):
    pg.evaluate("() => { window._almReduceMotion = function () { return true; }; _aePreset('moon'); window._almReduceMotion = undefined; _aeLmLoad(); }")
    pg.wait_for_function("() => !!_aeLm && _ae.target === 'moon' && !_ae.fly", timeout=60_000)


def test_landing_sites_show_with_landmarks_on_and_hide_with_it_off(library):
    def body(pg):
        _at_the_moon(pg)
        pg.evaluate("() => { _aeLmSetLayer(true); _ae.lm = null; _aeRenderCard(); }")
        pg.wait_for_function("() => Array.from(document.querySelectorAll('#ae-lms .ae-lm:not([hidden])')).some(b => /^(Apollo|Luna|Surveyor)/.test(b.textContent))", timeout=30_000)
        pg.evaluate("() => _aeLmSetLayer(false)")
        pg.wait_for_function("() => document.querySelectorAll('#ae-lms .ae-lm:not([hidden])').length === 0", timeout=30_000)
        # A site that was chosen is still named, and nothing else.
        pg.evaluate("() => { var row = _aeLm.moon.filter(r => r[0] === 'Apollo 15')[0]; _aeLmOpen('moon', row); }")
        pg.wait_for_function("() => document.querySelectorAll('#ae-lms .ae-lm:not([hidden])').length >= 1", timeout=30_000)
        assert set(pg.evaluate(NAMES)) <= {"Apollo 15"}, pg.evaluate(NAMES)

    _run(library, body)


def test_the_layer_switches_stand_outside_the_gear_and_the_gear_carries_the_credit(library):
    def body(pg):
        pg.evaluate("() => _aeShowSettings(true)")
        pg.wait_for_selector("#ae-set-body .ae-set-credit", timeout=10_000)
        inside = pg.evaluate("() => document.querySelectorAll('#ae-set [data-ae-layer], #ae-set #ae-lm-btn, #ae-set #ae-orbits-btn, #ae-set #ae-sats-btn').length")
        assert inside == 0
        assert pg.evaluate("() => ['ae-lm-btn', 'ae-orbits-btn', 'ae-sats-btn'].every(id => { var b = document.getElementById(id); return !!b && !b.closest('#ae-set'); })")
        pg.evaluate("() => document.querySelector('#ae-set-body .ae-set-credit').scrollIntoView({ block: 'end' })")
        pg.wait_for_timeout(300)
        box = pg.evaluate("() => { var r = document.querySelector('#ae-set-body .ae-set-credit').getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; }")
        assert 0 <= box[0] and box[1] <= box[2], box   # reachable by scrolling the panel
        credit = pg.inner_text("#ae-set-body .ae-set-credit")
        assert "NASA" in credit, credit
        # The same line the facts sheet ends with.
        assert pg.evaluate("() => document.querySelector('#ae-set-body .ae-set-credit').textContent === _aeCreditLine()")

    _run(library, body)
