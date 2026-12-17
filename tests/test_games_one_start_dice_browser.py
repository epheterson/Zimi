"""Yacht, Liar's Dice and Courtier open ready to play: the shell's launch screen is the only start screen.

The players (how many, who sits where) are options of Menu > New game and apply only when New game is pressed.
Yacht keeps its Roll button on a phone screen at the start of a turn, with a solo card and with four.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_one_start_dice_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, settled, shell_ready, truthy  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import IPHONE_UA, phone_args  # noqa: E402

INDICATOR_PX = 34   # the strip the shell keeps clear on an iPhone with a home indicator
SCREEN_PX = 844

# name: (what says the table is up, a first move that proves it is playable, what to read for the number at the table,
#        the count button to pick in the New game pane and the number it should seat)
GAMES = {
    "yacht": ("__yacht.g", "#yc-roll", "__yacht.g.rollsLeft === 2", "__yacht.g.players.length", "3", 3),
    "liarsdice": ("__liarsdice.g", "#ld-bidbtn", "!!__liarsdice.g.bid", "__liarsdice.g.players.length", "4", 4),
    "courtier": ("__courtier.g", "#cr-hand button.cr-card", "!!document.querySelector('#cr-hand button.cr-card[aria-pressed=true]')", "__courtier.g.players.length", "2", 2),
}


@pytest.fixture()
def phone(browser, served):
    ctx = browser.new_context(**phone_args(user_agent=IPHONE_UA, device_scale_factor=2))

    def open_game(name, settings=None):
        page = ctx.new_page()
        if settings:
            ctx.add_init_script("localStorage.setItem('zimi.games.%s.settings', %s)" % (name, json.dumps(json.dumps(settings))))
        page.goto("%s/%s.html" % (served, name))
        shell_ready(page)
        page.wait_for_function(truthy(GAMES[name][0]))
        frames(page, 3)
        return page

    yield open_game
    ctx.close()


@pytest.mark.parametrize("name", list(GAMES))
def test_the_game_opens_dealt_with_no_setup_sheet_of_its_own(phone, name):
    page = phone(name)
    assert page.evaluate("document.querySelectorAll('.ar-sheet:not([hidden])').length") == 0, "%s opens on a setup sheet" % name
    ready, move, proof, _, _, _ = GAMES[name]
    page.locator(move).first.click()
    page.wait_for_function(truthy(proof))


@pytest.mark.parametrize("name", list(GAMES))
def test_the_players_are_in_the_new_game_pane_and_apply_on_new_game(phone, name):
    page = phone(name)
    assert page.evaluate("ZimiShell.gameInfo.menu().options.length") >= 1
    _, _, _, count, pick, want = GAMES[name]
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-newgame").click()
    page.locator(".gs-options .gs-seg").first.wait_for(state="visible")
    before = page.evaluate(count)
    page.locator(".gs-options .gs-row").first.locator(".gs-seg button", has_text=pick).click()
    # the count row is labelled apart; the seats block carries the only 'Players' heading
    said = page.evaluate("""() => [...document.querySelectorAll('.gs-sheet:not([hidden]) :is(h3, span, label)')]
        .filter(e => e.getClientRects().length && !e.children.length && e.textContent.trim() === 'Players').length""")
    assert said == 1, "'Players' is written %s times in the New game pane" % said
    assert page.evaluate(count) == before, "choosing a count must not change the table until New game is pressed"
    page.locator(".gs-actions .gs-primary").click()
    page.wait_for_function(truthy("%s === %d" % (count, want)))
    assert page.evaluate("document.querySelectorAll('.ar-sheet:not([hidden])').length") == 0


@pytest.mark.parametrize("computers", [0, 3])
def test_yacht_roll_is_on_the_phone_screen_without_scrolling(phone, computers):
    page = phone("yacht", {"computers": computers})
    assert page.evaluate("__yacht.g.players.length") == computers + 1
    limit = SCREEN_PX - INDICATOR_PX
    settled(page, "Math.round(document.getElementById('yc-roll').getBoundingClientRect().top)", quiet=10)

    def roll_box():
        return page.evaluate("(() => { const r = document.getElementById('yc-roll').getBoundingClientRect(), bar = document.querySelector('.ar-bar').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, bar: bar.bottom, y: scrollY }; })()")

    box = roll_box()
    assert box["y"] == 0 and box["bottom"] <= limit, "Roll starts the turn below the fold: %s" % box
    page.locator("#yc-roll").click()
    page.wait_for_function(truthy("__yacht.g.rollsLeft === 2"))
    frames(page, 3)
    box = roll_box()
    assert box["y"] == 0 and box["bottom"] <= limit, "Roll is below the fold after rolling: %s" % box
    # the card is taller than the screen: scrolled to its foot, dice and Roll are still reachable under the bar
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    frames(page, 3)
    box = roll_box()
    assert 0 <= box["top"] and box["bottom"] <= limit, "Roll is not reachable while the card scrolls: %s" % box
    dice = page.evaluate("(() => { const r = document.getElementById('yc-dice').getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; })()")
    assert dice["top"] >= 0 and dice["bottom"] <= limit, "the dice scrolled away with the card: %s" % dice
