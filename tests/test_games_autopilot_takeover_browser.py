"""Take over on an arcade demo (Play.autopilot) gives the player's own run back, the same as Stop.

The autopilot's stop always goes back to the ready screen, so nothing is handed over. Take over used to leave the parked run
unrestored, and the next save (the ready screen has none) deleted it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_autopilot_takeover_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import open_page  # noqa: E402
from tests.test_games_watch_handback_browser import watch_from_menu  # noqa: E402

KEY = "zimi.games.save.bricks"


def run_id(page):
    raw = page.evaluate("k => localStorage.getItem(k)", KEY)
    return json.loads(raw)["data"]["runId"] if raw else None


def test_take_over_an_arcade_demo_gives_the_players_run_back(served, browser):
    ctx, page, errors = open_page(browser, served, "bricks", query="")
    page.wait_for_selector(".gs-splash .gs-sp-play")
    page.locator(".gs-sp-play").click()   # the start card's Play: a run under way
    page.wait_for_timeout(300)
    page.evaluate("ZimiShell.saveNow()")
    mine = run_id(page)
    assert mine, "no run was under way to keep"
    watch_from_menu(page)
    page.wait_for_timeout(500)
    page.evaluate("ZimiShell.stopWatching('takeover')")
    page.evaluate("ZimiShell.saveNow()")
    assert run_id(page) == mine, "Take over on an arcade demo lost the player's run"
    assert not errors, errors
    ctx.close()
