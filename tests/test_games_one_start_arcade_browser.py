"""An arcade game has one start, not two: the launch screen's New game begins the run.

Every game opens on the shell's launch screen. The real-time games then drew their own start card (Play) under it, so
the player tapped New game and met a second start. Now the card waits while the launch screen is up and New game runs
what Play would have run. The card is still the way in when there is no launch screen, or when it was closed another way.

?intro=1 asks for the launch screen, because an automated browser is not a first visit.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_one_start_arcade_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import IPHONE_UA, phone_args  # noqa: E402

ARCADE = ["blast", "bricks", "bubbles", "crossing", "echo", "hopper", "lander", "lastline", "lighttrails", "muncher", "paddles",
          "pinball", "quest", "roadrush", "rocks", "snake", "stacker", "wordshake"]
# A run under way: the game's Pause is live (it is disabled before the first run and after the last).
RUNNING = "() => { const p = document.querySelector('[id$=\"pause\"]'); return !!p && !p.disabled; }"
LAUNCH_UP = "() => !!document.querySelector('.gs-sheet:not([hidden]) .gs-intro-actions')"


@pytest.fixture()
def launch(browser, served):
    ctx = browser.new_context(**phone_args(user_agent=IPHONE_UA, device_scale_factor=2))
    page = ctx.new_page()

    def open_game(name, query="?intro=1"):
        page.goto("%s/%s.html%s" % (served, name, query))
        shell_ready(page)
        return page
    yield open_game
    ctx.close()


@pytest.mark.parametrize("name", ARCADE)
def test_new_game_on_the_launch_screen_starts_the_run(launch, name):
    page = launch(name)
    page.wait_for_function(LAUNCH_UP)
    assert page.locator(".gs-splash").count() == 0, "%s: a start card is drawn under the launch screen" % name
    assert not page.evaluate(RUNNING), "%s: the run began before New game" % name
    page.locator(".gs-intro-actions .gs-primary").click()
    page.wait_for_function(RUNNING)
    assert page.locator(".gs-splash").count() == 0, "%s: New game led to a second start" % name
    assert not page.evaluate(LAUNCH_UP)


@pytest.mark.parametrize("name", ["snake", "bubbles", "lander"])
def test_a_launch_screen_closed_another_way_leaves_the_start_card(launch, name):
    page = launch(name)
    page.wait_for_function(LAUNCH_UP)
    page.locator(".gs-sheet:not([hidden]) .gs-x").click()
    page.wait_for_selector(".gs-splash .gs-sp-play")
    assert not page.evaluate(RUNNING), "%s: closing the launch screen started the run" % name
    page.locator(".gs-sp-play").click()
    page.wait_for_function(RUNNING)
    assert page.locator(".gs-splash").count() == 0


@pytest.mark.parametrize("name", ["snake", "rocks"])
def test_without_a_launch_screen_the_start_card_is_the_one_start(launch, name):
    page = launch(name, "")
    page.wait_for_selector(".gs-splash .gs-sp-play")
    assert not page.evaluate(LAUNCH_UP)
    page.locator(".gs-sp-play").click()
    page.wait_for_function(RUNNING)
