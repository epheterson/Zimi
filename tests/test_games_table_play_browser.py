"""A game goes on the shelf's table only once it is played: watching its Watch and learn demo is not play.

The table ("On the table") is the recent list recent.js keeps. It used to be written as soon as a game page opened, so a
person who only watched a demo found the game on their table as if they had played it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_table_play_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.test_games_watch_end_browser import run_to_end  # noqa: E402
from tests.test_games_watch_guards_browser import start_watch  # noqa: E402

RECENT = "zimi.games.recent"


def on_table(page):
    raw = page.evaluate("k => localStorage.getItem(k)", RECENT)
    return [e["path"] for e in json.loads(raw)] if raw else []


def test_a_watched_demo_is_not_play_and_a_move_is(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/noughts.html?intro=1" % served)
    shell_ready(page)
    start_watch(page)
    run_to_end(page)
    page.wait_for_selector(".gs-watch-end", timeout=5000)
    assert "noughts.html" not in on_table(page), "watching the demo put the game on the table"
    # The end row's Play hands the board over; that tap is the strip's, not a move.
    page.locator(".gs-watch-end button").last.click()
    page.wait_for_function("!ZimiShell.isWatching()", timeout=5000)
    assert "noughts.html" not in on_table(page), "leaving the demo put the game on the table"
    page.locator(".nc-cell:not([disabled])").first.click()
    page.wait_for_function("k => (localStorage.getItem(k) || '').indexOf('noughts.html') >= 0", arg=RECENT, timeout=5000)
    assert not errors, errors
    ctx.close()


def test_only_opening_a_game_is_not_play(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    page.goto("%s/noughts.html?intro=1" % served)
    shell_ready(page)
    page.locator(".gs-sheet:not([hidden]) .gs-intro-actions .gs-primary").click()
    page.wait_for_timeout(300)
    assert "noughts.html" not in on_table(page), "opening the game and closing its intro put it on the table"
    ctx.close()
