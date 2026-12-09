"""Twiddle's presets name a block size ("rotating 3x3 blocks"), never "NaN".

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_twiddle_label_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready, truthy  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

RUNNING = "document.documentElement.classList.contains('zf-running')"


def test_twiddle_type_labels_have_no_nan(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.goto("%s/puzzles/twiddle.html" % served)
    shell_ready(page)
    page.wait_for_function(truthy(RUNNING))
    page.get_by_role("button", name="Menu").first.click()
    page.locator("button:visible", has_text="New game").first.click()
    page.wait_for_timeout(800)
    text = page.evaluate("document.documentElement.innerText + ' ' + [...document.querySelectorAll('option,[aria-label],[title]')]"
                         ".map(e => e.textContent + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.title || '')).join(' ')")
    assert "NaN" not in text
    assert "rotating 2x2 blocks" in text or "rotating 3x3 blocks" in text, text[:400]
    ctx.close()
