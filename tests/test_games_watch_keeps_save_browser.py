"""Watch and learn never writes its demo over the player's saved game, from the first demo to the hand-back.

Watch another ends one demo and starts the next once watch.js has loaded again; a save written in that gap (the tap's own
debounced save, a pagehide) used to take the finished demo board for the player's game. Leaving in the middle of a demo
must also come back to the player's own position.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_keeps_save_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.test_games_watch_end_browser import run_to_end  # noqa: E402
from tests.test_games_watch_guards_browser import start_watch  # noqa: E402

KEY = "zimi.games.save.noughts"
MINE = {"board": ["X", None, None, None, "O", None, None, None, None], "turn": "X", "over": False, "opp": "cpu", "level": "hard", "me": "X"}
SEED = "localStorage.setItem('%s', %s);" % (KEY, json.dumps(json.dumps({"v": 1, "at": 1, "data": MINE})))
SLOW_SCRIPT_MS = 1500   # longer than the shell's save debounce: the gap a slow fetch of watch.js leaves


def open_noughts(browser, served):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); %s }" % SEED)
    page.goto("%s/noughts.html?intro=1" % served)
    shell_ready(page)
    return ctx, page, errors


def kept_board(page):
    raw = page.evaluate("k => localStorage.getItem(k)", KEY)
    return json.loads(raw)["data"]["board"] if raw else None


def test_watch_another_keeps_the_players_save(served, browser):
    ctx, page, errors = open_noughts(browser, served)
    start_watch(page)
    run_to_end(page)
    page.wait_for_selector(".gs-watch-end", timeout=5000)

    def slow(route):
        page.wait_for_timeout(SLOW_SCRIPT_MS)
        route.continue_()
    page.route("**/watch.js*", slow)
    page.locator(".gs-watch-end button").first.click()
    page.wait_for_function("ZimiShell.isWatching() && !document.querySelector('.gs-watch-end')", timeout=10000)
    page.unroute("**/watch.js*")
    assert kept_board(page) == MINE["board"], "the demo between two demos was saved as the player's game"
    page.reload()
    shell_ready(page)
    assert kept_board(page) == MINE["board"], "leaving during the second demo lost the player's game"
    assert not errors, errors
    ctx.close()


def test_leaving_mid_demo_comes_back_to_the_players_game(served, browser):
    ctx, page, errors = open_noughts(browser, served)
    start_watch(page)
    page.wait_for_timeout(600)
    page.evaluate("dispatchEvent(new Event('pagehide'))")
    page.reload()
    shell_ready(page)
    assert kept_board(page) == MINE["board"]
    assert page.evaluate("__noughts.board") == MINE["board"]
    assert not errors, errors
    ctx.close()
