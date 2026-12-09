"""Ur: taking over a demo while the second side's dice are tumbling gives the person a working Roll and the right targets.

Taking over the second side flips the rows, but the tap targets were laid out for the first side, so a tap on the person's
own pool reached the other one. A throw still tumbling at the takeover kept Roll disabled for good.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_ur_takeover_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STEP, open_page  # noqa: E402
from tests.test_games_watch_handback_browser import watch_from_menu  # noqa: E402

CAUGHT = "__ur.rolling() && __ur.state().turn === 1"
POOL_OF_SECOND = 21   # the overlay's targets: 20 squares, then the waiting pools of side 0 and side 1


def test_take_over_mid_throw_on_the_second_side(served, browser):
    ctx, page, errors = open_page(browser, served, "ur", query="?debug")
    watch_from_menu(page)
    for _ in range(60):
        page.wait_for_function("document.querySelector('%s:not([disabled])') || (%s)" % (STEP, CAUGHT), timeout=15000)
        if page.evaluate(CAUGHT):
            break
        page.locator(STEP).click()
        try:
            page.wait_for_function(CAUGHT, timeout=1500, polling=20)
            break
        except Exception:
            continue
    else:
        raise AssertionError("the second side's throw was never caught tumbling")
    page.evaluate("ZimiShell.stopWatching('takeover')")
    page.wait_for_timeout(1500)   # longer than a throw
    assert page.evaluate("__ur.phase()") == "roll"
    assert not page.locator("#ur-roll").is_disabled(), "Roll stayed disabled after taking over mid-throw"
    where = page.evaluate("""i => {
      const host = document.getElementById('ur-board').getBoundingClientRect(), b = document.querySelectorAll('.ur-pt')[i].getBoundingClientRect();
      return (b.top + b.height / 2 - host.top) / host.height;
    }""", POOL_OF_SECOND)
    assert where > 0.5, "the person's own pool is drawn at the bottom but its tap target is at the top"
    assert not errors, errors
    ctx.close()
