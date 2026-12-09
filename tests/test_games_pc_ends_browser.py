"""End states of the older board games on a 390 px touch phone: what the end sheet says, and what a game that comes back to its end
sheet does and says.

Run: pytest tests/test_games_pc_ends_browser.py -v
"""

import functools
import http.server
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
from tests.kit_games_pc_ends_browser import END, PHONE, _open, base, browser  # noqa: E402,F401











def test_mancala_last_move_into_the_store_does_not_say_play_again(browser, base):
    """A move that lands in the store gives another turn, unless it empties your side: that ends the game, and the sheet must not
    say you play again."""
    pg = _open(browser, base, "mancala")
    pg.evaluate(
        "() => { const s = __mc.state(); s.pits.set([0, 0, 0, 0, 0, 1, 30, 2, 0, 0, 0, 0, 0, 4]); s.score = [30, 4]; s.turn = 0; }"
    )
    pg.locator('.mc-pit-btn[data-i="5"]').tap()
    pg.wait_for_selector(END, timeout=15000)
    text = pg.inner_text(END)
    assert "play again" not in text.lower(), text
    assert "31 to 6" in text, text
    pg.context.close()


def test_a_game_that_comes_back_to_its_end_sheet_makes_no_vibrate_call(browser, base):
    """The browser refuses a buzz before the first tap and logs an error: a page that opens on an end sheet has had no tap."""
    # Chromium may count the navigation itself as activity, so the page is made to report no tap yet, as a reload does on a phone.
    stub = (
        "window.__buzz = 0; navigator.vibrate = function () { window.__buzz++; return true; };"
        " Object.defineProperty(navigator, 'userActivation', { get: function () { return { hasBeenActive: false, isActive: false }; } });"
    )
    pg = _open(browser, base, "mancala", init=stub)
    pg.evaluate("() => ZimiShell.endSheet({ result: 'win', text: 'x', after: 300 })")
    pg.wait_for_selector(END, timeout=15000)
    pg.wait_for_timeout(1500)
    assert pg.evaluate("() => window.__buzz") == 0
    pg.context.close()


def test_snakes_end_sheet_keeps_its_reason_after_a_reload(browser, base):
    pg = _open(browser, base, "snakesandladders")
    pg.evaluate("() => __sl.setPositions([99, 0])")
    for _ in range(40):
        if pg.locator(END).count():
            break
        try:
            pg.locator(".sl-dieb").tap(timeout=1500)
        except Exception:
            pass
        pg.wait_for_timeout(1300)
    pg.wait_for_selector(END, timeout=5000)
    before = pg.inner_text(END)
    assert "100" in before, before
    pg.wait_for_timeout(900)
    pg.reload()
    shell_ready(pg)
    pg.wait_for_selector(END, timeout=15000)
    assert pg.inner_text(END) == before
    pg.context.close()
