"""A finished Five Letters board stays finished, and the shelf's picture of it is never the demo's or a stale row's.

Typing after a win or a loss starts no row; the demo's table is not kept as the player's tile; a row still turning over when
the round is replaced paints nothing on the new one; the Menu's tiles keep one border on all four sides when hovered.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_fiveletters_end_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402

BOARD = "() => [...document.querySelectorAll('.fl-row')].map(r => [...r.children].map(t => t.textContent).join(''))"
SNAP = "() => JSON.parse(localStorage.getItem('zimi.games.snaps') || '{}')['fiveletters.html'] || null"
HIDE = "() => window.dispatchEvent(new Event('pagehide'))"


@pytest.fixture()
def page(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto("%s/fiveletters.html" % served)
    pg.wait_for_function("() => window.__five && window.__five.game && window.ZimiTableSnap")
    yield pg
    ctx.close()


def _play(page, *words):
    for n, w in enumerate(words, 1):
        page.keyboard.type(w)
        page.keyboard.press("Enter")
        page.wait_for_function("(n) => window.__five.game.guesses.length === n", arg=n)


def test_typing_after_a_win_starts_no_row(page):
    page.evaluate("() => { __five.game.answer = 'abode'; }")
    _play(page, "crane", "abode")
    assert page.evaluate("() => __five.game.status") == "won"
    before = page.evaluate(BOARD)
    page.keyboard.type("ab")
    page.locator(".fl-key[data-k='a']").click(force=True)
    assert page.evaluate("() => __five.game.current") == ""
    assert page.evaluate(BOARD) == before
    page.evaluate(HIDE)
    assert page.evaluate(SNAP) is None, "a finished board keeps no picture"


def test_typing_after_a_loss_starts_no_row(page):
    page.evaluate("() => { __five.game.answer = 'abode'; }")
    _play(page, "crane", "crane", "crane", "crane", "crane", "crane")
    assert page.evaluate("() => __five.game.status") == "lost"
    before = page.evaluate(BOARD)
    page.keyboard.type("ab")
    assert page.evaluate(BOARD) == before
    page.evaluate(HIDE)
    assert page.evaluate(SNAP) is None


def test_the_demo_is_not_kept_as_the_players_tile(served, browser):  # noqa: F811
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    pg = ctx.new_page()
    pg.goto("%s/fiveletters.html?intro=1" % served)
    shell_ready(pg)
    pg.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    pg.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    pg.wait_for_function("ZimiShell.isWatching()")
    pg.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
    pg.locator(".gs-watch-ctl button", has_text="Step").click()
    pg.wait_for_function("window.__five.game.guesses.length === 1")
    pg.evaluate(HIDE)
    assert pg.evaluate(SNAP) is None, "the demo's rows are not the player's picture"
    ctx.close()


def test_a_row_turning_over_when_the_round_is_replaced_paints_nothing_on_the_next(served, browser):  # noqa: F811
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    pg = ctx.new_page()
    pg.goto("%s/fiveletters.html?intro=1" % served)
    shell_ready(pg)
    pg.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    pg.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    pg.wait_for_function("ZimiShell.isWatching()")
    pg.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
    pg.locator(".gs-watch-ctl button", has_text="Step").click()
    pg.wait_for_function("window.__five.game.guesses.length === 1")
    # the demo is stopped while its row is still turning over
    pg.locator(".gs-menu-btn").click()
    pg.locator(".gs-grid .gs-tile", has_text="Watch and learn").click()
    pg.locator(".gs-primary", has_text="Stop watching").click()
    pg.wait_for_function("!ZimiShell.isWatching()")
    pg.wait_for_timeout(2000)
    leftover = pg.evaluate("() => [...document.querySelectorAll('.fl-tile')].filter(t => /flip|correct|present|absent/.test(t.className)).length")
    assert leftover == 0, "the demo's row painted itself onto the player's board"
    ctx.close()


def test_menu_tiles_keep_one_border_when_hovered(served, browser):  # noqa: F811
    for scheme in ("light", "dark"):
        ctx = browser.new_context(viewport={"width": 700, "height": 800}, color_scheme=scheme)
        pg = ctx.new_page()
        pg.goto("%s/fiveletters.html" % served)
        pg.wait_for_function("window.ZimiShell")
        pg.wait_for_timeout(600)
        pg.locator(".gs-menu-btn").click()
        pg.wait_for_selector(".gs-grid .gs-tile")
        tiles = pg.locator(".gs-grid .gs-tile")
        assert tiles.count() >= 5
        for i in range(tiles.count()):
            tiles.nth(i).hover()
            colours = tiles.nth(i).evaluate(
                "el => { const c = getComputedStyle(el); return [c.borderTopColor, c.borderRightColor, c.borderBottomColor, c.borderLeftColor]; }"
            )
            assert len(set(colours)) == 1, "%s tile %d: %s" % (scheme, i, colours)
        ctx.close()
