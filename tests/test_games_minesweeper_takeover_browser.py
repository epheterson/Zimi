"""Minesweeper: a demo board taken over keeps its own level, and winning it sets no best time.

Watch and learn deals a beginner board whatever level the player picked. Taken over, it was saved under the player's level
(an Expert save holding a 9 by 9 board), and its win wrote an assisted time into the best times.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_minesweeper_takeover_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STEP, open_page  # noqa: E402
from tests.test_games_watch_handback_browser import watch_from_menu  # noqa: E402

EXPERT = "localStorage.setItem('zimi.games.minesweeper.settings', JSON.stringify({ level: 'expert' }));"


def test_taken_over_demo_board_is_beginner_and_sets_no_best(served, browser):
    ctx, page, errors = open_page(browser, served, "minesweeper", query="?debug", seed=EXPERT)
    watch_from_menu(page)
    page.wait_for_function("document.querySelector('%s:not([disabled])')" % STEP, timeout=15000)
    page.locator(STEP).click()   # the first reveal: the demo's mines are laid
    page.wait_for_function("__ms.game().placed", timeout=5000)
    page.evaluate("ZimiShell.stopWatching('takeover')")
    page.evaluate("ZimiShell.saveNow()")
    raw = page.evaluate("localStorage.getItem('zimi.games.save.minesweeper')")
    kept = json.loads(raw)["data"]
    assert (kept["rows"], kept["cols"]) == (9, 9)
    assert kept["level"] == "beginner", "the demo's beginner board was saved as the player's level"
    page.evaluate("__msWin()")
    page.wait_for_function("__ms.game().status === 'won'", timeout=5000)
    best = page.evaluate("JSON.parse(localStorage.getItem('zimi.games.minesweeper.best') || '{}')")
    assert best == {}, "a board taken over from a demo set a best time"
    assert not errors, errors
    ctx.close()
