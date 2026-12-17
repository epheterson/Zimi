"""A game with options of its own offers them wherever a New game starts, not only in the Menu.

The start page shows them above New game (the board is dealt again only when one was changed), and the end sheet's New game and
the button left on a finished board open the New game pane first; Cancel puts the finished board's button back.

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
