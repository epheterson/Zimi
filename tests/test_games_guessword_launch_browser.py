"""Guess the Word: a won word launches the rocket clean off the top of the screen (and, with reduced motion, leaves it standing).

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_guessword_launch_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

LAUNCH_MS = 6000
ROCKET_LOWEST = "() => Math.max(...[...document.querySelectorAll('.gw-part:not([data-p=\"1\"])')].map(p => p.getBoundingClientRect().bottom))"


def _win(served, browser, **ctx_args):
    ctx = browser.new_context(viewport=VIEW, has_touch=True, service_workers="block", **ctx_args)
    page = ctx.new_page()
    page.goto("%s/guessword.html" % served)
    shell_ready(page)
    page.wait_for_function("() => window.__guessword && __guessword.g")
    for u in page.evaluate("() => __guessword.g.need"):
        page.locator(".gw-key", has_text=u).first.click()
    assert page.evaluate("() => __guessword.g.won")
    return ctx, page


def test_a_win_launches_the_rocket_off_the_top_of_the_screen(served, browser):
    ctx, page = _win(served, browser)
    try:
        page.wait_for_function("(" + ROCKET_LOWEST + ")() < 0", timeout=LAUNCH_MS)
    finally:
        ctx.close()


def test_with_reduced_motion_the_rocket_stays_where_it_is_built(served, browser):
    ctx, page = _win(served, browser, reduced_motion="reduce")
    try:
        page.wait_for_timeout(2500)
        assert page.evaluate(ROCKET_LOWEST) > 0, "still on screen"
    finally:
        ctx.close()
