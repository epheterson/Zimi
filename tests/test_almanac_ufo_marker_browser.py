"""The UFO's pointer to a world out of the picture never lies over the first flight's hint card, in either orientation.

Run: pytest tests/test_almanac_ufo_marker_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401

SIZES = [(390, 844), (844, 390)]
# Looking along each axis puts the Sun out of the picture in a different direction (above, below, left, right).
TURNS = [[0, 1, 0], [0, -1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]]
SHOW_HINT = "() => { document.getElementById('af-hint').hidden = false; }"
OVERLAP = """() => {
  const h = document.getElementById('af-hint'), hr = h.getBoundingClientRect();
  return [...document.querySelectorAll('#af-refs .af-ref')].filter(e => !e.hidden && !e.classList.contains('af-ring') && e.textContent).map(e => {
    const r = e.getBoundingClientRect();
    return { text: e.textContent, hit: r.left < hr.right && r.right > hr.left && r.top < hr.bottom && r.bottom > hr.top, box: [r.left, r.top, r.right, r.bottom], hint: [hr.left, hr.top, hr.right, hr.bottom] };
  });
}"""
TURN = "(v) => { const sh = _ae.ship; sh.hold = null; sh.auto = null; sh.view = _aeNorm(v); _ae.dirty = true; }"


@pytest.mark.parametrize("size", SIZES)
def test_the_world_pointer_keeps_off_the_hint_card(served, size):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.set_viewport_size({"width": size[0], "height": size[1]})
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            seen = 0
            for turn in TURNS:
                pg.evaluate(TURN, turn)
                pg.evaluate(SHOW_HINT)
                pg.wait_for_timeout(900)
                pg.evaluate(SHOW_HINT)
                marks = pg.evaluate(OVERLAP)
                seen += len(marks)
                assert not [m for m in marks if m["hit"]], (size, turn, marks)
            assert seen, "no pointer was out of the picture, so nothing was checked"
        finally:
            br.close()
