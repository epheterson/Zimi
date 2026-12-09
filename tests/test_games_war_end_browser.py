"""War's result is never lost to a hidden tab or a Menu in the moment after the last battle, and Watch and learn gives back the
"taken over" mark it found.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_war_end_browser.py -v
Set ZIMI_GAMES_DIR to run the same tests against another copy of the games folder (to prove them against older code).
"""

import functools
import http.server
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready, shell_ready  # noqa: E402

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

GAMES = os.environ.get("ZIMI_GAMES_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402

LAST_BATTLE = """() => {
  const Z = ZimiCards, st = ZimiWar.deal([Z.make(1, 0), Z.make(2, 1)]);
  ZimiWar.session.follow(st);
}"""
OVER_WAIT_MS = 4000
SHOW_SETTLE_MS = 300


@pytest.fixture(scope="module")
def base():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture
def browser():
    with sync_playwright() as p:
        for kind in (p.chromium, p.webkit):
            try:
                b = kind.launch()
            except Exception:
                continue
            yield b
            b.close()
            return
        pytest.skip("no browser installed")


def test_a_hidden_tab_after_the_last_battle_still_ends_the_game(browser, base):
    ctx = browser.new_context(**phone_args(VIEW))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/war.html?intro=0")
    game_ready(page)
    page.mouse.click(30, 300)   # the player has touched the game: a result is counted
    page.evaluate(LAST_BATTLE)
    page.keyboard.press("Space")   # both lay: you win the battle
    page.wait_for_timeout(SHOW_SETTLE_MS)
    page.keyboard.press("Space")   # gather: the last card is taken, the game is over
    page.wait_for_function("ZimiWar.session.state.phase === 'over'")
    page.evaluate("Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(OVER_WAIT_MS)
    assert page.evaluate("localStorage.getItem('zimi.games.stats')"), "the win was counted"
    assert not errors, errors
    ctx.close()


def open_watch_pane(page):
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-tile", has_text="Watch and learn").click()


def test_stopping_a_second_watch_keeps_a_taken_over_game_unrecorded(browser, base):
    ctx = browser.new_context(**phone_args(VIEW))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/2048.html?intro=0")
    game_ready(page)
    for key in ("ArrowLeft", "ArrowDown"):   # a game of the player's own is in progress
        page.keyboard.press(key)
        page.wait_for_timeout(150)
    open_watch_pane(page)
    page.locator(".gs-sheet:not([hidden]) .gs-primary").click()   # Start
    page.wait_for_function("ZimiShell.isWatching()")
    page.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')")
    page.locator(".gs-watch-ctl button:nth-child(2)").click()
    page.locator(".gs-watch-ctl button:nth-child(4)").click()   # take the demo over
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("ZimiShell.mayRecord()") is False
    open_watch_pane(page)
    page.locator(".gs-sheet:not([hidden]) .gs-primary").click()   # Start again
    page.wait_for_function("ZimiShell.isWatching()")
    open_watch_pane(page)
    page.locator(".gs-sheet:not([hidden]) .gs-primary").click()   # Stop
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("ZimiShell.mayRecord()") is False, "the game is still one the demo played"
    assert not errors, errors
    ctx.close()
