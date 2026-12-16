"""Gem Swap: a won level is kept the moment the winning swap lands, and stopping Watch in the middle of a demo swap gives the
player's own board back, in memory and in the save.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_gemswap_watch_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_gemswap_browser import STATE, best_move, by_keys, open_game, play_one  # noqa: E402
from tests.test_games_watch_guards_browser import STEP  # noqa: E402

KEY = "zimi.games.save.gemswap"


def kept(page):
    raw = page.evaluate("k => localStorage.getItem(k)", KEY)
    return json.loads(raw)["data"] if raw else None


def test_a_won_level_is_kept_before_its_cascade_plays(browser, served):
    c, page, errors = open_game(browser, served, 1280, 800)
    page.evaluate(STATE + ".nearWin()")
    a, b = best_move(page)
    by_keys(page, a, b)
    assert page.evaluate(STATE + ".busy") is True, "the winning swap is still playing out"
    assert page.evaluate(STATE + ".g.over") is True
    assert page.evaluate(STATE + ".progress.level") == 2, "the next level is unlocked as the swap lands, not after its animation"
    assert kept(page)["g"], "the finished board is saved"
    assert not errors, errors
    c.close()


def test_stopping_a_demo_mid_swap_keeps_the_players_board(browser, served):
    c, page, errors = open_game(browser, served, 1280, 800)
    play_one(page, 1280)
    page.evaluate("ZimiShell.saveNow()")
    mine = kept(page)
    assert mine, "the player's board is saved"
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-item", has_text="Watch").first.click()
    page.locator(".gs-sheet:not([hidden]) .gs-primary").first.click()
    page.wait_for_function("ZimiShell.isWatching()")
    page.wait_for_function("document.querySelector('%s:not([disabled])')" % STEP, timeout=15000)
    page.locator(STEP).click()
    page.wait_for_function(STATE + ".busy === true", timeout=5000)
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_timeout(2500)   # longer than any swap's cascade: a late retry would have dealt over the board by now
    assert kept(page) == mine, "the player's save survives the demo"
    assert page.evaluate(STATE + ".g.moves") == 1 and page.evaluate(STATE + ".busy") is False
    assert not errors, errors
    c.close()
