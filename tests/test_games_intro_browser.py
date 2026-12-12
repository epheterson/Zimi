"""Every game opens on the same splash, every time: its name and picture, its history, how to play, then New game (Resume
beside it when a game is under way) and Watch to learn. A deep link goes straight to the game. A game that makes sounds has the
Sound row in Settings and plays them until it is turned off; one that does not has neither.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_intro_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

INTRO = ".gs-sheet:not([hidden]) .gs-intro-art"


def open_game(browser, served, page_name, query="?intro=1"):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/%s.html%s" % (served, page_name, query))
    shell_ready(page)
    return ctx, page, errors


def test_every_open_shows_the_splash(served, browser):
    ctx, page, errors = open_game(browser, served, "echo")
    page.wait_for_selector(INTRO, state="attached")
    card = page.locator(".gs-sheet:not([hidden]) .gs-card")
    assert card.locator("h2").first.inner_text() == "Echo"
    assert card.locator(".gs-intro-story").inner_text().strip(), "the history is there"
    assert card.locator(".gs-how-line").count() == 1, "so is how to play"
    labels = card.locator(".gs-actions .ar-btn").all_inner_texts()
    assert labels[-1] == "New game", "nothing under way: New game, the one button (%s)" % labels
    card.locator(".gs-actions .gs-primary").click()
    assert page.locator(".gs-sheet:not([hidden])").count() == 0, "New game closes it onto a fresh game"
    page.goto(page.url)   # opened again (not a reload: New game began the run, and a reload mid-run goes straight back to it)
    shell_ready(page)
    page.wait_for_selector(INTRO, state="attached")
    assert not errors
    ctx.close()


def test_a_game_under_way_offers_resume_and_new_game(served, browser):
    ctx, page, errors = open_game(browser, served, "2048")
    page.wait_for_selector(INTRO, state="attached")
    page.locator(".gs-sheet:not([hidden]) .gs-actions .gs-primary").click()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(700)
    page.reload()
    shell_ready(page)
    page.wait_for_timeout(400)
    assert page.locator(".gs-sheet:not([hidden])").count() == 0, "a reload mid-game returns straight to the game"
    page.goto("%s/2048.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(INTRO, state="attached")
    labels = page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn").all_inner_texts()
    assert labels[-2:] == ["New game", "Resume"], labels
    page.locator(".gs-sheet:not([hidden]) .gs-actions .gs-primary").click()
    assert page.locator(".gs-sheet:not([hidden])").count() == 0
    assert not errors
    ctx.close()


def test_the_key_line_does_not_crowd_the_buttons_on_a_touch_screen(served, browser):
    ctx, page, errors = open_game(browser, served, "chess")
    page.wait_for_selector(INTRO, state="attached")
    assert page.locator(".gs-sheet:not([hidden]) .gs-how-note").count() == 1, "the tip stays, the keyboard line goes"
    card = page.locator(".gs-sheet:not([hidden]) .gs-card")
    assert card.evaluate("c => c.scrollHeight <= c.clientHeight + 1"), "nothing is left under the pinned buttons"
    assert not errors
    ctx.close()


def test_a_deep_link_goes_straight_to_the_game(served, browser):
    ctx, page, errors = open_game(browser, served, "echo", query="?intro=1&seed=5")
    page.wait_for_timeout(600)
    assert page.locator(".gs-sheet:not([hidden])").count() == 0
    assert not errors
    ctx.close()


def test_an_automated_browser_is_not_stopped_by_it(served, browser):
    ctx, page, errors = open_game(browser, served, "echo", query="")
    assert page.locator(".gs-sheet:not([hidden])").count() == 0
    assert not errors
    ctx.close()


def test_a_game_that_plays_itself_offers_watch(served, browser):
    ctx, page, errors = open_game(browser, served, "hearts")
    page.wait_for_selector(INTRO, state="attached")
    labels = page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn").all_inner_texts()
    assert len(labels) == 2 and labels[0] != labels[1], labels
    assert not errors
    ctx.close()


def test_sound_is_on_for_the_game_that_makes_it_and_only_there(served, browser):
    ctx, page, _ = open_game(browser, served, "echo", query="")
    assert page.evaluate("ZimiShell.sound()") is True
    assert page.evaluate("document.documentElement.getAttribute('data-sound')") == "on"
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-tile", has_text="Settings").click()
    assert page.locator(".gs-sheet:not([hidden]) .gs-row label", has_text="Sound").count() == 1
    ctx.close()
    ctx, page, _ = open_game(browser, served, "fiveletters", query="")
    assert page.evaluate("ZimiShell.sound()") is False
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-tile", has_text="Settings").click()
    assert page.locator(".gs-sheet:not([hidden]) .gs-row label", has_text="Sound").count() == 1, "the row is on every game, off here"
    ctx.close()
