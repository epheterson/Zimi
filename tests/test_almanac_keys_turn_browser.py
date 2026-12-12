"""At a body in the 3D view, held arrow keys turn the view round it like a drag: eased, by the clock rather than the key
repeat, under the same elevation limit, and never while typing in a field.

Run: pytest tests/test_almanac_keys_turn_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import PORTRAIT, _open  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401
import pytest

# Local gate: held arrow keys turning the view.
pytestmark = pytest.mark.local_gate

AZ = "() => ({ az: _ae.az, el: _ae.el_ })"
# The held keys are stepped by the clock: the same second of holding, in 60 frames or in 20, turns the view the same.
PACE = """(frames) => {
  _aeKeyHeld(true, 'ArrowLeft');
  var az0 = _ae.az, dt = 1000 / frames;
  for (var i = 0; i < frames; i++) _aeStepKeyTurn(dt);
  var turned = Math.abs(_ae.az - az0);
  _aeKeyHeld(false, 'ArrowLeft'); _ae.keyTurn.vx = _ae.keyTurn.vy = 0;
  return turned;
}"""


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


def test_a_held_arrow_turns_the_view_and_eases_to_a_stop(library):
    def body(pg):
        pg.evaluate("() => _ae.dist = Math.max(_ae.dist, 6)")   # far enough that the turn is not slowed to follow the surface
        pg.evaluate("() => document.getElementById('ae-canvas').focus()")
        a0 = pg.evaluate(AZ)
        pg.keyboard.down("ArrowRight")
        pg.wait_for_timeout(700)
        a1 = pg.evaluate(AZ)
        assert abs(a1["az"] - a0["az"]) > 0.15, (a0, a1)
        pg.keyboard.up("ArrowRight")
        pg.wait_for_function("() => !_ae.keyTurn || (!_ae.keyTurn.vx && !_ae.keyTurn.vy)", timeout=5000)
        a2 = pg.evaluate(AZ)
        pg.wait_for_timeout(400)
        assert pg.evaluate(AZ) == a2, "it stays where it stopped"
        pg.keyboard.down("ArrowUp")
        pg.wait_for_timeout(300)
        assert pg.evaluate(AZ)["el"] != a2["el"], "up and down turn the elevation"
        pg.keyboard.up("ArrowUp")

    _run(library, body)


def test_the_turn_is_the_same_at_any_frame_rate_and_keeps_the_elevation_limit(library):
    def body(pg):
        pg.evaluate("() => { _ae.dist = Math.max(_ae.dist, 6); _ae.fly = null; }")
        fast, slow = pg.evaluate(PACE, 60), pg.evaluate(PACE, 20)
        assert fast > 0.1 and abs(fast - slow) / fast < 0.02, (fast, slow)
        pg.evaluate("() => { _aeKeyHeld(true, 'ArrowUp'); for (var i = 0; i < 400; i++) _aeStepKeyTurn(50); }")
        el = pg.evaluate("() => [_ae.el_, AE_MAX_ELEVATION]")
        assert el[0] <= el[1] + 1e-9, el
        pg.evaluate("() => _aeKeysLetGo()")

    _run(library, body)


def test_arrows_typed_in_a_field_do_not_turn_the_view(library):
    def body(pg):
        pg.evaluate(
            "() => { var i = document.createElement('input'); i.id = 'kt-field'; i.type = 'text'; "
            "i.style.cssText = 'position:fixed;left:0;top:0;z-index:99'; _ae.el.appendChild(i); i.focus(); }"
        )
        a0 = pg.evaluate(AZ)
        pg.keyboard.down("ArrowLeft")
        pg.wait_for_timeout(500)
        pg.keyboard.up("ArrowLeft")
        assert pg.evaluate(AZ) == a0

    _run(library, body)
