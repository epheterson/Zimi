"""Gem Swap in a browser, on a 390 x 844 phone and a 1280 x 800 desktop: a swap by drag, by two taps and by the keyboard; a swap
that makes nothing slides back and costs no move; a level played to its win sheet and on to Next level; an Endless game chosen in
Menu > New game and played to its end sheet; a game in progress comes back after a reload.

The test hooks (window.__gemswap.nearWin / nearEnd) move a game to its last move without changing the rules: the last swap is
still a real one, and the sheet comes from the rules saying the game is over.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_gemswap_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, game_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

SIZES = [(390, 844), (1280, 800)]
END = ".ar-sheet.gs-end .ar-sheet-card"
STATE = "window.__gemswap"


def open_game(browser, served, w, h, **ctx):
    phone = w < 500
    c = browser.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone, **ctx)
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/gemswap.html" % served)
    game_ready(page, STATE)
    return c, page, errors


def centre(page, i):
    return page.evaluate("i => { const b = document.querySelectorAll('.gw-cell')[i].getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }", i)


def settled(page, moves):
    try:
        page.wait_for_function("%s.busy === false && %s.g.moves === %d" % (STATE, STATE, moves), timeout=20000)
    except Exception:
        state = page.evaluate("[%s.busy, %s.g.moves, %s.sel, document.getElementById('gw-msg').textContent, [...document.querySelectorAll('.ar-sheet:not([hidden]), .gs-sheet:not([hidden])')].map(s => s.className)]" % (STATE, STATE, STATE))
        raise AssertionError("the move did not land: busy, moves, picked, status, open sheets = %s" % (state,))


def drag(page, a, b):
    p, q = centre(page, a), centre(page, b)
    page.mouse.move(*p)
    page.mouse.down()
    page.mouse.move((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, steps=3)
    page.mouse.move(*q, steps=2)
    page.mouse.up()


def by_keys(page, a, b):
    page.evaluate("i => document.querySelectorAll('.gw-cell')[i].focus()", a)
    page.keyboard.press("Enter")
    assert page.evaluate(STATE + ".sel") == a, "Enter picks the focused gem"
    page.keyboard.press({1: "ArrowRight", -1: "ArrowLeft", 7: "ArrowDown", -7: "ArrowUp"}[b - a])


def best_move(page):
    return page.evaluate(STATE + ".moves()[0]")


def play_one(page, w, how=None):
    moves = page.evaluate(STATE + ".g.moves")
    a, b = best_move(page)
    how = how or ("drag" if w < 500 else "keys")
    if how == "drag":
        drag(page, a, b)
    elif how == "taps":
        page.mouse.click(*centre(page, a))
        frames(page)
        assert page.evaluate(STATE + ".sel") == a, "a tap picks a gem"
        page.mouse.click(*centre(page, b))
    else:
        by_keys(page, a, b)
    settled(page, moves + 1)


@pytest.mark.parametrize("w,h", SIZES)
def test_a_level_plays_to_its_win_sheet_and_on_to_the_next(browser, served, w, h):
    c, page, errors = open_game(browser, served, w, h)
    assert page.evaluate(STATE + ".g.mode") == "levels" and page.evaluate(STATE + ".g.level") == 1
    board = page.locator("#gw-board").bounding_box()
    assert board["x"] >= 0 and board["x"] + board["width"] <= w and board["y"] + board["height"] <= h, "the board is on screen: %s" % board
    cell = page.locator(".gw-cell").first.bounding_box()
    assert cell["width"] >= 44 and cell["height"] >= 44, "each gem is a 44px target: %s" % cell
    assert page.locator("[role=gridcell]").count() == 56 and page.locator("[role=row]").count() == 8
    play_one(page, w)
    play_one(page, w, "taps")
    score = page.evaluate(STATE + ".g.score")
    assert score > 0 and page.locator("#gw-score").inner_text().replace(",", "") == str(score)
    if not page.evaluate(STATE + ".g.over"):   # a lucky board can clear level 1's points in two moves of cascades
        page.evaluate(STATE + ".nearWin()")
        play_one(page, w)
    page.locator(END).wait_for(state="visible", timeout=20000)
    assert "won" in page.locator(END + " h2").inner_text()
    nxt = page.locator(END + " .gs-primary")
    assert nxt.inner_text() == "Next level"
    assert page.evaluate(STATE + ".progress.level") == 2 and page.evaluate(STATE + ".progress.top") == 1
    page.wait_for_timeout(700)   # the end sheet takes no tap for its first moments
    nxt.click()
    page.wait_for_function(STATE + ".g.level === 2 && !" + STATE + ".g.over")
    assert page.locator(END).count() == 0 or not page.locator(END).is_visible()
    assert not errors, errors
    c.close()


@pytest.mark.parametrize("w,h", SIZES)
def test_endless_is_chosen_in_the_menu_and_plays_to_its_end_sheet(browser, served, w, h):
    c, page, errors = open_game(browser, served, w, h)
    page.locator(".ar-bar .gs-menu-btn").click()
    page.locator(".gs-sheet .gs-item", has_text="New game").first.click()
    page.locator(".gs-sheet .gs-seg button", has_text="Endless").click()
    page.locator(".gs-sheet .gs-actions button", has_text="Start").last.click()
    page.wait_for_function(STATE + ".g.mode === 'endless'")
    assert page.evaluate(STATE + ".g.goal.moves") == 30
    assert "30 moves" in page.locator("#gw-msg").inner_text()
    play_one(page, w)
    page.evaluate(STATE + ".nearEnd()")
    play_one(page, w)
    page.locator(END).wait_for(state="visible", timeout=20000)
    assert page.locator(END + " h2").inner_text() == "Game over"
    best = page.evaluate("JSON.parse(localStorage.getItem('zimi.games.gemswap.best')).endless")
    assert best == page.evaluate(STATE + ".g.score") > 0, "the score is kept as the Endless best"
    assert not errors, errors
    c.close()


def test_a_swap_that_makes_nothing_slides_back_and_costs_no_move(browser, served):
    c, page, errors = open_game(browser, served, 390, 844)
    pair = page.evaluate("""() => { const E = GemSwapEngine, g = __gemswap.g;
        for (let i = 0; i < g.cells.length; i++) { const j = i + 1; if (j % E.W === 0) continue;
          const copy = E.restore(E.snapshot(g)); if (!E.swap(copy, i, j).ok) return [i, j]; } return null; }""")
    assert pair, "a board always has a swap that does nothing"
    drag(page, *pair)
    page.wait_for_function(STATE + ".busy === false")
    frames(page, 4)
    assert page.evaluate(STATE + ".g.moves") == 0
    assert page.locator("#gw-msg").inner_text() == "No match there"
    assert not errors, errors
    c.close()


def test_a_game_in_progress_comes_back_after_a_reload(browser, served):
    c, page, errors = open_game(browser, served, 390, 844)
    play_one(page, 390)
    kept = page.evaluate("JSON.stringify([%s.g.cells, %s.g.score, %s.g.moves])" % (STATE, STATE, STATE))
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    page.reload()
    game_ready(page, STATE)
    page.wait_for_function(STATE + ".g.moves === 1")
    assert page.evaluate("JSON.stringify([%s.g.cells, %s.g.score, %s.g.moves])" % (STATE, STATE, STATE)) == kept
    assert not errors, errors
    c.close()


def test_the_hint_marks_a_move_that_works(browser, served):
    c, page, errors = open_game(browser, served, 390, 844)
    page.locator("#gw-hint").click()
    marked = page.evaluate("[...document.querySelectorAll('.gw-cell.gw-hinted')].map(b => +b.dataset.at)")
    assert len(marked) == 2
    assert page.evaluate("p => { const E = GemSwapEngine; return E.swap(E.restore(E.snapshot(__gemswap.g)), p[0], p[1]).ok; }", marked)
    assert not errors, errors
    c.close()
