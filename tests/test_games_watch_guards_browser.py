"""What Watch and learn may never touch: the player's bests and counts, and the player's game in progress.

A demo writes no best; a game taken over from a demo is not the player's record until a New game; Stop puts the player's own
game back, in a game of each family (board, trick and solitaire cards, 2048).

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_guards_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready, savable, shell_ready, truthy  # noqa: E402
from tests.kit_games_persist_browser import COMPUTER_TURN_MS, EUCHRE_MY_CARD, VIEW, browser, served, tap  # noqa: E402,F401

BEST_2048 = "zimi.games.2048.best"
STATS = "zimi.games.stats"
STEP = ".gs-watch-ctl button:nth-child(2)"
TAKE_OVER = ".gs-watch-ctl button:nth-child(4)"
LOW_BEST = {"score": 4}


def open_page(browser, served, name, query="?intro=1", seed=None):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    if seed:
        page.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); %s }" % seed)
    page.goto("%s/%s.html%s" % (served, name, query))
    shell_ready(page)
    return ctx, page, errors


def start_watch(page):
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.wait_for_function("[...document.querySelectorAll('.gs-sheet:not([hidden]) .gs-actions .ar-btn')].some(b => /Watch/.test(b.textContent))", timeout=5000)
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")


def step(page, times):
    for _ in range(times):
        page.wait_for_function("document.querySelector('%s:not([disabled])')" % STEP, timeout=15000)
        page.locator(STEP).click()
        page.wait_for_timeout(150)


def stored(page, key):
    raw = page.evaluate("k => localStorage.getItem(k)", key)
    return json.loads(raw) if raw else None


def seed_best():
    return "localStorage.setItem('%s', '%s');" % (BEST_2048, json.dumps(LOW_BEST))


def test_a_demo_never_writes_the_2048_best(served, browser):
    ctx, page, errors = open_page(browser, served, "2048", seed=seed_best())
    start_watch(page)
    step(page, 6)
    assert page.evaluate("window.__t2048.g.score") > LOW_BEST["score"], "the demo out-scored the stored best"
    assert stored(page, BEST_2048) == LOW_BEST
    assert not errors, errors
    ctx.close()


def test_a_game_taken_over_from_a_demo_is_not_the_players_record(served, browser):
    ctx, page, errors = open_page(browser, served, "2048", seed=seed_best())
    start_watch(page)
    step(page, 5)
    page.locator(TAKE_OVER).click()
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("ZimiShell.mayRecord()") is False
    for key in ("ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft", "ArrowDown"):
        page.keyboard.press(key)
        page.wait_for_timeout(120)
    assert page.evaluate("window.__t2048.g.score") > LOW_BEST["score"]
    assert stored(page, BEST_2048) == LOW_BEST, "the demo's score is not the player's best"
    # The strip's own buttons never count as the player touching the game, and the result of the taken-over game is no stat.
    page.evaluate("ZimiShell.endSheet({ result: 'win' })")
    assert stored(page, STATS) is None, "no stat for a game the demo played"
    assert not errors, errors
    ctx.close()


def test_a_new_game_after_taking_over_records_again(served, browser):
    ctx, page, errors = open_page(browser, served, "2048", seed=seed_best())
    start_watch(page)
    step(page, 3)
    page.locator(TAKE_OVER).click()
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("ZimiShell.mayRecord()") is False
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-newgame").click()
    page.locator(".gs-sheet:not([hidden]) .gs-primary", has_text="New game").click()   # the pane that asks first
    page.wait_for_function("ZimiShell.mayRecord()")
    assert not errors, errors
    ctx.close()


def test_a_game_of_the_players_own_still_records(served, browser):
    ctx, page, errors = open_page(browser, served, "2048", query="")
    assert page.evaluate("ZimiShell.mayRecord()") is True
    page.mouse.click(60, 400)
    page.evaluate("ZimiShell.endSheet({ result: 'win' })")
    stats = stored(page, STATS)
    assert stats and json.dumps(stats).count("2048"), "a normal game is counted: %s" % stats
    assert not errors, errors
    ctx.close()


def tap_euchre_until_the_table_changes(page):
    """Answer whatever the table asks until one move is in the history."""
    page.wait_for_function(truthy("ZimiEuchre.session.history"))
    deadline = page.evaluate("Date.now()") + COMPUTER_TURN_MS
    while page.evaluate("ZimiEuchre.session.history.length") == 0:
        assert page.evaluate("Date.now()") < deadline, "the table never changed"
        page.wait_for_function(
            "() => ZimiEuchre.session.history.length > 0 || document.querySelector('.ct-choice:not([disabled])') || (%s) !== null" % EUCHRE_MY_CARD,
            timeout=COMPUTER_TURN_MS)
        choice = page.locator(".ct-choice:not([disabled])")
        card = page.evaluate(EUCHRE_MY_CARD)
        if choice.count():
            tap(page, choice.first)
        elif card is not None:
            tap(page, page.locator('[data-pile="h%d"]' % card).first)
    page.evaluate("window.__kept = ZimiEuchre.session.history.length")


# family -> (page, how the player makes a move, JS for the position the player must get back)
FAMILIES = {
    "board": ("noughts", lambda p: tap(p, p.locator(".nc-cell").first), "JSON.stringify(__noughts.board)"),
    "solitaire": ("solitaire", lambda p: tap(p, p.locator('[data-pile="stock"]').last), "JSON.stringify(ZimiSolitaire.session.state)"),
    "tricks": ("euchre", tap_euchre_until_the_table_changes, "JSON.stringify(ZimiEuchre.session.history.slice(0, window.__kept))"),
    "2048": ("2048", lambda p: [p.keyboard.press(k) for k in ("ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp")], "JSON.stringify(__t2048.g.cells.map(t => t ? t.v : 0)) + __t2048.g.score"),
}


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_stopping_a_demo_brings_the_players_game_back(served, browser, family):
    name, move, position = FAMILIES[family]
    ctx, page, errors = open_page(browser, served, name, query="")
    game_ready(page)
    move(page)
    savable(page)
    page.wait_for_timeout(1500)   # the computer's answer, if it makes one
    if family != "tricks":
        page.wait_for_function("() => { try { return !!(%s); } catch (e) { return false; } }" % position)
    before = page.evaluate(position)
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-sheet:not([hidden]) .gs-item", has_text="Watch").first.click()
    page.locator(".gs-sheet:not([hidden]) .gs-primary").first.click()
    page.wait_for_function("ZimiShell.isWatching()")
    step(page, 2)
    # A demo that chooses among equal moves can reach the very position the player left (two noughts moves can match): one
    # more step moves the table for certain, so the proof that the demo ran over it waits for that, never for luck.
    extra = 0
    while family != "tricks" and page.evaluate(position) == before and extra < 3:
        step(page, 1)
        extra += 1
    assert page.evaluate(position) != before or family == "tricks", "the demo played over the table"
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_function("!ZimiShell.isWatching()")
    page.wait_for_timeout(1500)
    assert page.evaluate(position) == before, "the player's own game is back after Stop"
    assert not errors, errors
    ctx.close()
