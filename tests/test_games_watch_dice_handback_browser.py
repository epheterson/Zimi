"""Dice games: ending Watch and learn hands back a turn that can go on.

Stop restores the player's table; when the demo had cut a computer's turn short, that turn has to go on (the shell sees the
same save as before the demo and does not reload it). Take over in Ten Thousand while a demo pick is still on show used to
leave its timer set, so the person's dice never became theirs.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_dice_handback_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STEP, open_page  # noqa: E402
from tests.test_games_watch_handback_browser import watch_from_menu  # noqa: E402

YACHT_ONE_COMPUTER = "localStorage.setItem('zimi.games.yacht.settings', JSON.stringify({ computers: 1 }));"

CASES = [
    # page, seed, how to hand the turn to the computer, the computer has moved
    ("shutthebox", None, "__shutthebox.g.turn = 1", "__shutthebox.g.turn === 0 || __shutthebox.g.rolled || __shutthebox.g.over"),
    ("tenthousand", None, "__tenthousand.g.turn = 1", "__tenthousand.g.turn === 0 || __tenthousand.g.phase === 'pick' || __tenthousand.g.pot > 0 || __tenthousand.g.over"),
    ("yacht", YACHT_ONE_COMPUTER, "__yacht.g.turn = 1", "__yacht.g.turn === 0 || __yacht.g.rollsLeft < 3 || __yacht.g.over"),
]


@pytest.mark.parametrize("name,seed,cpu_turn,moved", CASES, ids=[c[0] for c in CASES])
def test_stop_goes_on_with_the_computers_turn(served, browser, name, seed, cpu_turn, moved):
    ctx, page, errors = open_page(browser, served, name, query="", seed=seed)
    page.evaluate(cpu_turn)   # the computer's turn, as Watch found it
    watch_from_menu(page)
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_function(moved, timeout=8000)
    assert not errors, errors
    ctx.close()


def test_tenthousand_take_over_during_a_demo_pick_gives_the_dice(served, browser):
    ctx, page, errors = open_page(browser, served, "tenthousand", query="")
    watch_from_menu(page)
    for _ in range(40):
        page.wait_for_function("document.querySelector('%s:not([disabled])')" % STEP, timeout=15000)
        if page.evaluate("__tenthousand.g.phase === 'pick' && __tenthousand.g.turn === 0 && !__tenthousand.g.over"):
            break
        page.locator(STEP).click()
        page.wait_for_timeout(150)
    else:
        pytest.skip("the demo never offered a pick on the first seat")
    page.locator(STEP).click()   # the pick shows its dice; keeping them waits on a timer
    page.evaluate("ZimiShell.stopWatching('takeover')")
    page.wait_for_timeout(1500)
    if page.evaluate("__tenthousand.g.turn === 0 && __tenthousand.g.phase === 'pick' && !__tenthousand.g.over"):
        assert page.locator("#tt-dice [aria-disabled='false']").count() > 0, "the taken-over dice never became the person's"
    else:
        assert not page.locator("#tt-roll").is_disabled(), "the taken-over turn never became the person's"
    assert not errors, errors
    ctx.close()
