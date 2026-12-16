"""What a game is handed back when Watch and learn ends, in the games whose demo shares the page with the player's round.

Stop gives back a computer's turn that goes on, a race no stale roll moves, the same demo question the sentence explains, a
question already answered is never asked again after a reload, and Take over on a tour is a Stop (the player's round keeps
its credit).

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_handback_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STEP, TAKE_OVER, open_page  # noqa: E402


def watch_from_menu(page):
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-item", has_text="Watch").first.click()
    page.locator(".gs-sheet:not([hidden]) .gs-primary").first.click()
    page.wait_for_function("ZimiShell.isWatching()")


def step_ready(page):
    page.wait_for_function("document.querySelector('%s:not([disabled])')" % STEP, timeout=15000)


def test_pig_stop_goes_on_with_the_computers_turn(served, browser):
    ctx, page, errors = open_page(browser, served, "pig", query="")
    page.evaluate("__pig.g.turn = 1")   # the computer's turn, as Watch found it
    watch_from_menu(page)
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_function("__pig.g.turn === 0 || __pig.g.pot > 0 || __pig.g.over", timeout=6000)
    assert not errors, errors
    ctx.close()


def test_snakes_stop_mid_roll_leaves_the_race_alone(served, browser):
    ctx, page, errors = open_page(browser, served, "snakesandladders", query="")
    watch_from_menu(page)
    step_ready(page)
    page.locator(STEP).click()
    page.wait_for_timeout(700)   # the die has landed: the token is walking, or the turn is about to pass on
    page.evaluate("ZimiShell.stopWatching('stop')")
    before = page.evaluate("__slState()")
    page.wait_for_timeout(2500)
    assert page.evaluate("__slState()") == before, "a demo's roll moved the race that Stop gave back"
    assert not errors, errors
    ctx.close()


def test_numbers_demo_question_is_the_one_explained(served, browser):
    ctx, page, errors = open_page(browser, served, "numbers", query="")
    watch_from_menu(page)
    step_ready(page)
    shown = page.evaluate("() => { document.querySelector('%s').click(); return JSON.stringify(__numbers.q); }" % STEP)
    page.wait_for_timeout(400)
    assert page.evaluate("JSON.stringify(__numbers.q)") == shown, "the next question was replaced under its sentence"
    assert not errors, errors
    ctx.close()


def test_numbers_answered_question_is_not_asked_again_after_a_reload(served, browser):
    ctx, page, errors = open_page(browser, served, "numbers", query="")
    page.wait_for_function("__numbers.q && document.querySelectorAll('#nm-choices button').length > 0")
    answered = page.evaluate("""() => {
      const q = __numbers.q, i = q.choices.indexOf(q.answer);
      document.querySelectorAll('#nm-choices button')[i].click();
      ZimiShell.saveNow();
      return JSON.stringify(q);
    }""")
    count = page.evaluate("__numbers.results.length")
    page.reload()
    shell_ready(page)
    page.wait_for_function("!!__numbers.q")
    assert page.evaluate("__numbers.results.length") == count
    assert page.evaluate("JSON.stringify(__numbers.q)") != answered, "the answered question came back to be answered again"
    assert not errors, errors
    ctx.close()


def test_take_over_on_a_tour_keeps_the_players_credit(served, browser):
    ctx, page, errors = open_page(browser, served, "quizzical", query="")
    page.wait_for_function("__quiz.round && __quiz.round.length > 0", timeout=15000)
    watch_from_menu(page)
    step_ready(page)
    page.locator(TAKE_OVER).click()
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("ZimiShell.mayRecord()") is True, "a tour's Take over gave the player's round back but marked it assisted"
    assert not errors, errors
    ctx.close()


def test_take_over_on_odd_one_out_gives_the_players_game_back(served, browser):
    ctx, page, errors = open_page(browser, served, "oddone", query="")
    page.wait_for_function("__oddone.S.r && __oddone.S.r.pic", timeout=15000)
    mine = page.evaluate("JSON.stringify({ r: __oddone.S.r, names: __oddone.S.names, round: __oddone.S.round })")
    watch_from_menu(page)
    step_ready(page)
    page.locator(TAKE_OVER).click()
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("JSON.stringify({ r: __oddone.S.r, names: __oddone.S.names, round: __oddone.S.round })") == mine, "Take over dealt a new game over the player's"
    assert page.evaluate("ZimiShell.mayRecord()") is True, "the player's own game was marked assisted"
    assert not errors, errors
    ctx.close()

