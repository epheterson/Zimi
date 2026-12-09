"""Watch and learn shows nothing of the player's last result, and ends on a calm card that offers another.

A finished game saved from before (a loss) must not leave "You lost" up while a demo plays; a demo that ends offers Watch
another and Play, and is no win or loss for the player.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_end_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STATS, start_watch  # noqa: E402

LOST = {"board": ["O", "O", "O", "X", "X", None, None, None, None], "turn": "X", "over": True, "opp": "cpu", "level": "hard", "me": "X"}
SEED = "localStorage.setItem('zimi.games.save.noughts', %s);" % json.dumps(json.dumps({"v": 1, "at": 1, "data": LOST}))
STEP = ".gs-watch-ctl button:nth-child(2)"
SPEED = ".gs-watch-ctl button:nth-child(3)"


def open_noughts(browser, served):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); %s }" % SEED)
    page.goto("%s/noughts.html?intro=1" % served)
    shell_ready(page)
    return ctx, page, errors


def status_text(page):
    return page.evaluate("document.getElementById('nc-msg').textContent.trim()")


def run_to_end(page):
    for _ in range(12):
        page.wait_for_function("document.querySelector('%s:not([disabled])') || document.querySelector('.gs-watch-end')" % STEP, timeout=15000)
        if page.locator(".gs-watch-end").count():
            return
        page.locator(STEP).click()
        page.wait_for_timeout(100)


def test_no_stale_result_shows_during_a_watch(served, browser):
    ctx, page, errors = open_noughts(browser, served)
    page.wait_for_timeout(500)
    start_watch(page)
    assert "lost" not in status_text(page).lower()
    assert page.locator(".gs-sheet:not([hidden])").count() == 0
    assert not errors, errors
    ctx.close()


def test_a_finished_demo_offers_another_and_counts_for_no_one(served, browser):
    ctx, page, errors = open_noughts(browser, served)
    start_watch(page)
    run_to_end(page)
    page.wait_for_selector(".gs-watch-end", timeout=5000)
    card = page.locator(".gs-watch-end").inner_text()
    assert page.locator(".gs-watch-end button").count() == 2, card
    assert page.evaluate("localStorage.getItem('%s')" % STATS) is None
    assert "lost" not in card.lower() and "lose" not in card.lower()
    page.locator(".gs-watch-end button").first.click()
    page.wait_for_function("ZimiShell.isWatching() && !document.querySelector('.gs-watch-end')")
    assert not errors, errors
    ctx.close()


def test_a_finished_saved_game_opens_on_a_new_one(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    page.goto("%s/pictureslide.html" % served)
    shell_ready(page)
    page.evaluate("() => { const g = __pictureslide.g; g.tiles = g.tiles.map((_, i) => i); g.over = true; g.moves = 12; ZimiShell.saveNow(); }")
    assert page.evaluate("ZimiShell.saved().over") is True
    page.reload()
    shell_ready(page)
    page.wait_for_timeout(1500)
    assert page.locator(".gs-end, .gs-rest").count() == 0, "no old result on opening"
    assert page.evaluate("__pictureslide.g.over") is False
    ctx.close()


def test_a_game_opens_with_no_result_up(served, browser):
    ctx, page, errors = open_noughts(browser, served)
    page.wait_for_timeout(1500)
    assert page.locator(".gs-end, .gs-rest").count() == 0
    assert "lost" not in status_text(page).lower()
    assert not errors, errors
    ctx.close()
