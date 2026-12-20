"""A game with options of its own offers them wherever a New game starts, not only in the Menu.

The start page shows them first, under the game's picture and above its history (the board is dealt again only when one was
changed). Enter on the start page is its New game; Escape or its × keeps the choices shown, dealing again after a change, while
a real-time game's run still waits for its own start card. The end sheet's New game and the button left on a finished board open
the New game pane first; Cancel puts the finished board's button back.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_new_game_options_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

OPEN = ".gs-sheet:not([hidden])"
END = "ZimiShell.endSheet({ result: 'win', after: 0 })"


def open_game(browser, served, query=""):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/solitaire.html%s" % (served, query))
    game_ready(page)
    return ctx, page, errors


def test_start_page_offers_the_options(served, browser):
    ctx, page, errors = open_game(browser, served, "?intro=1")
    page.wait_for_selector(OPEN + " .gs-intro-options", timeout=10000)
    assert page.locator(OPEN + " .gs-intro-options").inner_text().strip(), "the options are empty"
    assert not errors, errors
    ctx.close()


INTRO = OPEN + " .gs-intro-options"
# Every deal the shell asks for goes through the page's own New game button: count them.
COUNT_DEALS = "() => { window.__deals = 0; document.getElementById('zc-new').addEventListener('click', () => { window.__deals += 1; }); }"
SHEET_GONE = "() => !document.querySelector('.gs-sheet:not([hidden])')"
CHANGE = INTRO + " button[aria-pressed='false']"


def launch_solitaire(browser, served):
    ctx, page, errors = open_game(browser, served, "?intro=1")
    page.wait_for_selector(INTRO, timeout=10000)
    page.evaluate(COUNT_DEALS)
    return ctx, page, errors


def test_start_page_options_come_before_the_history_and_on_the_first_screen(served, browser):
    ctx, page, errors = launch_solitaire(browser, served)
    first = page.evaluate("""() => {
        const o = document.querySelector('.gs-sheet:not([hidden]) .gs-intro-options');
        const later = document.querySelector('.gs-sheet:not([hidden]) .gs-intro-story, .gs-sheet:not([hidden]) .gs-how');
        return !later || !!(o.compareDocumentPosition(later) & Node.DOCUMENT_POSITION_FOLLOWING);
    }""")
    assert first, "the options sit under the history and how to play"
    box = page.locator(INTRO).bounding_box()
    assert box and box["y"] + box["height"] <= VIEW["height"], "the options are below the first screen: %s" % box
    assert not errors, errors
    ctx.close()


def test_enter_on_the_start_page_is_its_new_game(served, browser):
    ctx, page, errors = launch_solitaire(browser, served)
    page.locator(OPEN + " .gs-card").focus()
    page.keyboard.press("Enter")
    page.wait_for_function(SHEET_GONE, timeout=5000)
    assert page.evaluate("window.__deals") == 0, "nothing was changed: the board on the table is the game"
    assert not errors, errors
    ctx.close()


def test_escape_without_a_change_keeps_the_board(served, browser):
    ctx, page, errors = launch_solitaire(browser, served)
    page.keyboard.press("Escape")
    page.wait_for_function(SHEET_GONE, timeout=5000)
    assert page.evaluate("window.__deals") == 0
    assert not errors, errors
    ctx.close()


def test_escape_after_a_change_deals_with_the_shown_choice(served, browser):
    ctx, page, errors = launch_solitaire(browser, served)
    page.locator(CHANGE).first.click()
    page.evaluate("window.__deals = 0")   # the game may deal at once on the pick: count only what closing does
    page.keyboard.press("Escape")
    page.wait_for_function(SHEET_GONE, timeout=5000)
    assert page.evaluate("window.__deals") == 1, "closing after a change deals once under the shown choice"
    assert not errors, errors
    ctx.close()


def test_the_close_button_after_a_change_deals_too(served, browser):
    ctx, page, errors = launch_solitaire(browser, served)
    page.locator(CHANGE).first.click()
    page.evaluate("window.__deals = 0")
    page.locator(OPEN + " .gs-head .gs-x").click()
    page.wait_for_function(SHEET_GONE, timeout=5000)
    assert page.evaluate("window.__deals") == 1
    assert not errors, errors
    ctx.close()


def test_a_real_time_game_closed_after_a_change_still_waits_for_its_start_card(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/snake.html?intro=1" % served)
    page.wait_for_selector(INTRO, timeout=10000)
    page.locator(CHANGE).first.click()
    page.keyboard.press("Escape")
    page.wait_for_selector(".gs-splash .gs-sp-play", timeout=10000)
    assert page.evaluate("() => { const p = document.querySelector('[id$=\"pause\"]'); return !p || p.disabled; }"), "closing started the run"
    assert not errors, errors
    ctx.close()


def test_end_sheet_new_game_offers_the_options_and_cancel_keeps_the_button(served, browser):
    ctx, page, errors = open_game(browser, served)
    page.evaluate(END)
    page.locator(".ar-sheet:not(.gs-sheet) .gs-primary").click()
    page.wait_for_selector(OPEN + " .gs-options", timeout=10000)
    page.locator(OPEN + " .gs-actions .ar-btn", has_text="Cancel").click()
    page.wait_for_selector(".gs-rest .gs-rest-new", timeout=5000)
    page.locator(".gs-rest .gs-rest-new").click()
    page.wait_for_selector(OPEN + " .gs-options", timeout=10000)
    page.locator(OPEN + " .gs-actions .gs-primary").click()
    page.wait_for_function("() => !document.querySelector('.gs-rest') && !document.querySelector('.gs-sheet:not([hidden])')", timeout=10000)
    assert not errors, errors
    ctx.close()
