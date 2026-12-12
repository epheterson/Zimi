"""The splash's buttons say what they do. A game with nothing under way has New game as its one primary (never Resume), and
Watch and learn, where the game has it, is a real button with an icon. A game under way has Resume as the primary, with New game
and Watch and learn beside it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_splash_buttons_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import GAMES, VIEW, browser, served  # noqa: E402,F401

ACTIONS = ".gs-sheet:not([hidden]) .gs-intro-actions"
BUTTONS = ACTIONS + " .ar-btn"
# Pages that are not a game of their own: the shelf and its helpers.
NOT_A_GAME = {"index"}


def every_game():
    rows = json.load(open(os.path.join(GAMES, "games.json"), encoding="utf-8"))
    return sorted({r["path"][:-5] for r in rows if r["path"][:-5] not in NOT_A_GAME})


def open_splash(browser, served, name):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    page.goto("%s/%s.html?intro=1" % (served, name))
    shell_ready(page)
    page.wait_for_selector(ACTIONS, timeout=15000)
    return ctx, page


def test_no_game_opens_on_resume_when_nothing_was_played(served, browser):
    wrong = {}
    for name in every_game():
        ctx, page = open_splash(browser, served, name)
        primary = page.locator(ACTIONS + " .gs-primary").all_inner_texts()
        if primary != ["New game"]:
            wrong[name] = primary
        ctx.close()
    assert not wrong, "a fresh page's primary must be New game: %s" % wrong


def test_watch_and_learn_is_a_button_with_an_icon(served, browser):
    ctx, page = open_splash(browser, served, "puzzles/group")
    watch = page.locator(ACTIONS + " .gs-intro-watch")
    assert watch.count() == 1 and watch.inner_text().strip() == "Watch and learn"
    assert watch.locator("svg.gs-icon").count() == 1
    box, primary = watch.bounding_box(), page.locator(ACTIONS + " .gs-primary").bounding_box()
    assert box["height"] >= 44 and box["width"] >= primary["width"] - 2, "a clear offering under the primary, not a text link"
    ctx.close()


def test_a_puzzle_with_a_move_offers_resume(served, browser):
    ctx, page = open_splash(browser, served, "puzzles/group")
    page.locator(ACTIONS + " .gs-primary").click()
    page.wait_for_function("() => document.documentElement.classList.contains('zf-running')", timeout=20000)
    page.mouse.click(155, 272)   # an empty square of the grid
    page.keyboard.press("a")
    page.wait_for_function("() => { const u = document.getElementById('undo'); return u && !u.disabled; }", timeout=5000)
    page.wait_for_timeout(1500)   # the save is debounced
    page.goto("%s/puzzles/group.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(ACTIONS, timeout=15000)
    assert page.locator(ACTIONS + " .gs-primary").all_inner_texts() == ["Resume"]
    ctx.close()


def test_a_game_with_a_move_comes_back_to_resume(served, browser):
    ctx, page = open_splash(browser, served, "2048")
    page.locator(ACTIONS + " .gs-primary").click()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(700)
    page.goto("%s/2048.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(ACTIONS, timeout=15000)
    assert page.locator(ACTIONS + " .gs-primary").all_inner_texts() == ["Resume"]
    assert page.locator(BUTTONS).all_inner_texts()[-2:] == ["New game", "Resume"]
    ctx.close()
