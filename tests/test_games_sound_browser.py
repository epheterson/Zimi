"""The shared kits make a sound when Sound is on, and none when it is off.

A stub AudioContext counts the notes and clicks a page asks for, so no speaker is needed.

Run: pytest tests/test_games_sound_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

STUB = """
window.__heard = 0;
function node() { return { connect() { return this; }, start() { window.__heard++; }, stop() {}, frequency: {}, gain: { value: 0, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, Q: {}, buffer: null }; }
window.AudioContext = function () {
  this.state = 'running'; this.currentTime = 0; this.sampleRate = 8000; this.destination = {};
  this.resume = function () {};
  this.createOscillator = node; this.createGain = node; this.createBiquadFilter = node; this.createBufferSource = node;
  this.createBuffer = function (c, n) { return { getChannelData: function () { return new Float32Array(n); } }; };
};
"""

ROW = ".gs-sheet:not([hidden]) .gs-row label"


def open_game(browser, served, name):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    ctx.add_init_script(STUB)
    page = ctx.new_page()
    page.goto("%s/%s.html" % (served, name))
    game_ready(page)
    return ctx, page


def has_sound_row(page):
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-tile", has_text="Settings").click()
    found = page.locator(ROW, has_text="Sound").count() == 1
    page.keyboard.press("Escape")
    return found


@pytest.mark.parametrize("name", ["chess", "solitaire", "snake"])
def test_every_kind_of_game_has_a_sound_row_that_starts_off(served, browser, name):
    ctx, page = open_game(browser, served, name)
    assert page.evaluate("ZimiShell.sound()") is False
    assert has_sound_row(page)
    ctx.close()


def test_a_cue_sounds_only_with_sound_on_and_a_tap(served, browser):
    ctx, page = open_game(browser, served, "snake")
    page.mouse.click(5, 5)
    page.evaluate("ZimiShell.cue('tick')")
    assert page.evaluate("window.__heard") == 0, "Sound is off"
    page.evaluate("ZimiShell.settings.set('sound', 'on')")
    page.wait_for_timeout(60)
    page.evaluate("ZimiShell.cue('tick')")
    assert page.evaluate("window.__heard") > 0, "Sound is on"
    ctx.close()


def test_a_board_move_makes_a_sound_only_with_sound_on(served, browser):
    for setting, expect in (("off", False), ("on", True)):
        ctx, page = open_game(browser, served, "chess")
        page.evaluate("ZimiShell.settings.set('sound', '%s')" % setting)
        page.locator('.bg-sq[data-d="52"]').click()
        page.locator('.bg-sq[data-d="36"]').click()
        page.wait_for_timeout(200)
        assert (page.evaluate("window.__heard") > 0) is expect, setting
        ctx.close()


def test_dealing_cards_makes_a_sound_only_with_sound_on(served, browser):
    for setting, expect in (("off", False), ("on", True)):
        ctx, page = open_game(browser, served, "solitaire")
        page.evaluate("ZimiShell.settings.set('sound', '%s')" % setting)
        page.mouse.click(5, 5)   # a tap: sound waits for one
        page.evaluate("document.getElementById('zc-new').click()")
        page.wait_for_timeout(300)
        assert (page.evaluate("window.__heard") > 0) is expect, setting
        ctx.close()


# One game from each family and the input that moves it: Sound on makes a cue, Sound off is silent.
def _slide(page):
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowUp")


def _type_word(page):
    page.keyboard.type("crane")


def _click_board(page):
    box = page.locator("#puzzlecanvas").bounding_box()
    for fx, fy in ((0.3, 0.3), (0.5, 0.5), (0.7, 0.7), (0.4, 0.6)):
        page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        page.wait_for_timeout(120)


def _reversi_move(page):
    page.locator("#rv-board .bg-sq.hint").first.click()


FAMILIES = [
    ("a tile game", "2048", _slide),
    ("a word game", "fiveletters", _type_word),
    ("a Tatham puzzle", "puzzles/flip", _click_board),
    ("a capture board", "reversi", _reversi_move),
]


@pytest.mark.parametrize("label,name,play", FAMILIES, ids=[f[0] for f in FAMILIES])
def test_each_family_answers_its_input_only_with_sound_on(served, browser, label, name, play):
    for setting, expect in (("off", False), ("on", True)):
        ctx, page = open_game(browser, served, name)
        page.evaluate("ZimiShell.settings.set('sound', '%s')" % setting)
        page.mouse.click(5, 5)   # a tap: sound waits for one
        page.wait_for_timeout(200)
        page.evaluate("window.__heard = 0")
        play(page)
        page.wait_for_timeout(500)
        assert (page.evaluate("window.__heard") > 0) is expect, (label, setting)
        ctx.close()


def test_the_first_sound_asks_to_play_through_the_silent_switch(served, browser):
    ctx, page = open_game(browser, served, "snake")
    page.evaluate("navigator.audioSession = navigator.audioSession || { type: 'auto' }; navigator.audioSession.type = 'auto'")
    page.mouse.click(5, 5)
    page.evaluate("ZimiShell.cue('tick')")
    assert page.evaluate("navigator.audioSession.type") == "auto", "Sound is off: nothing asked"
    page.evaluate("ZimiShell.settings.set('sound', 'on')")
    page.wait_for_timeout(60)
    page.evaluate("ZimiShell.cue('tick')")
    assert page.evaluate("navigator.audioSession.type") == "playback"
    ctx.close()
