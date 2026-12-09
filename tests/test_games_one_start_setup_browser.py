"""Odd One Out, ZimiKart and Circuit open on one start, not two: the page has no setup sheet of its own.

The shell already meets the player with a launch screen whose New game starts. These games used to put a second card
(their setup, with its own Start) behind it. Now the choices live only in Menu > New game, and the first tap starts with
the saved ones. Each case is a promise of that:
- on open nothing of the game's own is showing (no sheet, no Start);
- the race games start from the one Play card, or from the launch screen's button when that is up, and show no second card;
- the New game pane holds the choices, and at 390 x 844 its Start is on the screen and nothing is hidden under it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_one_start_setup_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import settled, shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import IPHONE_UA, phone_args  # noqa: E402

RACES = [("kart", "__kart"), ("circuit", "__circuit")]
ALL = [("oddone", "__oddone")] + RACES

NO_SHEET = "() => document.querySelectorAll('.ar-sheet:not([hidden]), .gs-sheet:not([hidden])').length"
PLAYING = "(h) => { try { return window[h].g.mode === 'playing'; } catch (e) { return false; } }"
# Where the pane's last option row ends and where its action row starts, with the card scrolled to its end.
PANE = """() => {
  const card = document.querySelector('.gs-sheet:not([hidden]) .ar-sheet-card');
  card.scrollTop = card.scrollHeight;
  const rows = [...card.querySelectorAll('.gs-options > *')].filter(e => e.getClientRects().length);
  const last = rows[rows.length - 1].getBoundingClientRect(), bar = card.querySelector('.gs-actions').getBoundingClientRect();
  const go = card.querySelector('.gs-actions .gs-primary').getBoundingClientRect(), c = card.getBoundingClientRect();
  return { lastBottom: last.bottom, barTop: bar.top, go: { top: go.top, bottom: go.bottom, left: go.left, right: go.right },
           card: { top: c.top, bottom: c.bottom }, vh: innerHeight, vw: innerWidth, scrolls: card.scrollHeight > card.clientHeight + 1 };
}"""


def _open(browser, served, name, query=""):
    ctx = browser.new_context(**phone_args(user_agent=IPHONE_UA, device_scale_factor=2))
    page = ctx.new_page()
    page.goto("%s/%s.html%s" % (served, name, query))
    shell_ready(page)
    settled(page, "document.querySelectorAll('.ar-sheet:not([hidden]), .gs-splash, .gs-sheet:not([hidden])').length", quiet=20)
    return ctx, page


@pytest.mark.parametrize("name,handle", ALL)
def test_no_setup_sheet_shows_on_open(browser, served, name, handle):
    ctx, page = _open(browser, served, name)
    assert page.evaluate(NO_SHEET) == 0, "%s opened on a sheet" % name
    assert not page.locator("#oo-sheet, #oo-go").count(), "the game still carries its own Start"
    ctx.close()


def test_odd_one_out_opens_on_the_first_players_cover(browser, served):
    ctx, page = _open(browser, served, "oddone")
    page.locator(".pk-cover").wait_for(state="visible")
    ctx.close()


@pytest.mark.parametrize("name,handle", RACES)
def test_the_one_play_card_starts_the_race(browser, served, name, handle):
    ctx, page = _open(browser, served, name)
    page.locator(".gs-splash .gs-sp-play").click()
    page.wait_for_function(PLAYING, arg=handle)
    assert page.locator(".gs-splash").count() == 0
    ctx.close()


@pytest.mark.parametrize("name,handle", RACES)
def test_the_launch_screen_button_starts_the_race_with_no_second_card(browser, served, name, handle):
    ctx, page = _open(browser, served, name, "?intro=1")
    page.locator(".gs-intro-actions .gs-primary").click()
    page.wait_for_function(PLAYING, arg=handle)
    assert page.locator(".gs-splash").count() == 0, "a second start card appeared"
    assert page.evaluate(NO_SHEET) == 0
    ctx.close()


@pytest.mark.parametrize("name,handle", ALL)
def test_the_choices_are_in_the_new_game_pane_and_start_is_in_reach(browser, served, name, handle):
    ctx, page = _open(browser, served, name)
    assert page.evaluate("ZimiShell.gameInfo.menu().options.length") >= 1
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-newgame").click()
    page.locator(".gs-sheet:not([hidden]) .gs-options").wait_for(state="visible")
    got = page.evaluate(PANE)
    assert got["lastBottom"] <= got["barTop"] + 0.5, "the last option row is under the Start row: %s" % got
    go = got["go"]
    assert 0 <= go["top"] and go["bottom"] <= got["vh"] and 0 <= go["left"] and go["right"] <= got["vw"], "Start is off the screen: %s" % got
    assert got["card"]["top"] >= 0 and got["card"]["bottom"] <= got["vh"] + 0.5, "the card runs off the screen: %s" % got
    ctx.close()
