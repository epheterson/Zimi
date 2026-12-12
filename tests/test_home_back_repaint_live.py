"""Back to Home paints once, in its final shape: the Discover row drawn before the person left is the row they come back to
(same elements, so no card picture is made again and decoded a beat after the page shows), and nothing on Home is
drawn a second time after the first paint.

Run: pytest tests/test_home_back_repaint_live.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_home_switch_flash_live import CONTEXTS, READY, served  # noqa: F401

DISCOVER_DRAWN = "() => { const r = document.getElementById('discover-row'); return !!(r && r.dataset.lib && r.querySelector('.discover-card')); }"

WATCH = r"""
() => {
  window.__homeDraws = 0;
  const orig = window.renderHome;
  window.renderHome = function () { window.__homeDraws++; return orig.apply(this, arguments); };
  window.__row = document.getElementById('discover-row').querySelector('.discover-section');
  window.__card = window.__row.querySelector('.discover-card');
}
"""

SAME = r"""
() => {
  const r = document.getElementById('discover-row');
  return {
    draws: window.__homeDraws,
    section: !!r && r.querySelector('.discover-section') === window.__row,
    card: !!r && r.querySelector('.discover-card') === window.__card,
  };
}
"""


@pytest.mark.parametrize("kind", sorted(CONTEXTS))
@pytest.mark.parametrize("how", ["browser", "app"])
def test_back_to_home_keeps_the_discover_row_that_was_drawn(served, kind, how):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            pg = br.new_context(service_workers="block", **CONTEXTS[kind]).new_page()
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_function(DISCOVER_DRAWN, timeout=30000)
            pg.wait_for_timeout(1500)
            pg.evaluate(WATCH)
            pg.evaluate("() => enterSource(zimsCache[0].name, true)")
            pg.wait_for_function("() => mode === 'source'", timeout=10000)
            if how == "browser":
                pg.evaluate("() => history.back()")
            else:
                pg.evaluate("() => goHome()")
            pg.wait_for_function("() => mode === 'home'", timeout=10000)
            pg.wait_for_timeout(1500)
            got = pg.evaluate(SAME)
            assert got["section"] and got["card"], got
            assert got["draws"] == 1, got
        finally:
            br.close()
