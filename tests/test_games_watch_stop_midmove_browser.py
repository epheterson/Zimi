"""Stopping Watch and learn while a demo piece is still moving gives the player's game back, and nothing replaces it later.

Chinese Checkers (a marble hopping) and Ludo (a token walking) used to wait for the animation before ending the demo. The
shell had already given the player's game back by then, so the late cleanup dealt a fresh game over it, and the save the
shell wrote while the demo still counted as running was empty, which deleted the player's game.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_stop_midmove_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import STEP, open_page  # noqa: E402
from tests.test_games_watch_handback_browser import watch_from_menu  # noqa: E402

SETTLE_MS = 2000   # longer than any hop or walk, and than the old 100 ms retry loop


def saved(page, key):
    raw = page.evaluate("k => localStorage.getItem(k)", key)
    return json.loads(raw)["data"] if raw else None


def step_until_moving(page, moving_js, tries=80):
    for _ in range(tries):
        page.wait_for_function("document.querySelector('%s:not([disabled])') || (%s)" % (STEP, moving_js), timeout=15000)
        if page.evaluate(moving_js):
            return
        page.locator(STEP).click()
        try:
            page.wait_for_function(moving_js, timeout=400, polling=20)
            return
        except Exception:
            continue
    raise AssertionError("no demo move was caught moving")


def seed_and_reload(page, key, build_js):
    """The player's game, built with the page's own engine, then opened in a second tab (the first one leaving would save over it)."""
    page.evaluate("([k, build]) => localStorage.setItem(k, JSON.stringify({ v: 1, at: 1, data: (0, eval)(build)() }))", [key, build_js])
    again = page.context.new_page()
    errors = []
    again.on("pageerror", lambda e: errors.append(str(e)))
    again.goto(page.url)
    shell_ready(again)
    return again, errors


CC_KEY = "zimi.games.save.chinesecheckers"
CC_MINE = """() => {
  const E = __cc.engine, st = E.newState(2), mv = E.allMoves(st, 0)[0];
  E.applyMove(st, 0, mv.from, mv.to); st.turn = 0; st.rounds = 1;   // the person to move: nothing plays on by itself
  return { cfg: { count: 2, level: 'easy', humans: [true, false] }, state: { ...st, owner: Array.from(st.owner) }, history: [], lastPath: mv.path, end: null };
}"""
CC_MOVING = "!!document.querySelector('.cc-marble[style*=\"transition\"]')"


def test_chinese_checkers_stop_mid_hop_keeps_the_players_game(served, browser):
    ctx, first, errors = open_page(browser, served, "chinesecheckers", query="?debug")
    page, errors = seed_and_reload(first, CC_KEY, CC_MINE)
    mine = saved(page, CC_KEY)
    assert mine, "the seeded game did not load"
    watch_from_menu(page)
    step_until_moving(page, CC_MOVING)
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_timeout(SETTLE_MS)
    kept = saved(page, CC_KEY)
    assert kept is not None, "stopping mid-hop deleted the player's saved game"
    assert list(kept["state"]["owner"].values() if isinstance(kept["state"]["owner"], dict) else kept["state"]["owner"]) == mine["state"]["owner"]
    now = page.evaluate("Array.from(__cc.state().owner)")
    assert now == mine["state"]["owner"], "a late demo cleanup dealt a fresh game over the player's"
    assert not errors, errors
    ctx.close()


LD_KEY = "zimi.games.save.ludo"
LD_MINE = """() => {
  const st = __ld.engine.newState(4); st.tokens[0][0] = 7; st.tokens[0][1] = 12; st.tries = 0;
  return { cfg: { count: 4, level: 'easy', humans: [true, false, false, false] }, state: st, die: 0, end: null };
}"""
LD_MOVING = "!!document.querySelector('.ld-token.moving')"


def test_ludo_stop_mid_walk_keeps_the_players_game(served, browser):
    ctx, first, errors = open_page(browser, served, "ludo", query="?debug")
    page, errors = seed_and_reload(first, LD_KEY, LD_MINE)
    mine = saved(page, LD_KEY)
    assert mine, "the seeded game did not load"
    watch_from_menu(page)
    step_until_moving(page, LD_MOVING)
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_timeout(SETTLE_MS)
    kept = saved(page, LD_KEY)
    assert kept is not None, "stopping mid-walk deleted the player's saved game"
    assert kept["state"]["tokens"] == mine["state"]["tokens"]
    assert page.evaluate("__ld.state().tokens") == mine["state"]["tokens"], "a late demo cleanup dealt a fresh game over the player's"
    assert not errors, errors
    ctx.close()


def test_take_over_mid_move_lands_it_and_waits_for_the_person(served, browser):
    for name, moving, waiting in (
        ("chinesecheckers", CC_MOVING, "__cc.settings.humans[__cc.state().turn] && !document.querySelector('.cc-marble[style*=\"transition\"]')"),
        ("ludo", LD_MOVING, "__ld.settings.humans[__ld.state().turn] && __ld.phase() === 'roll'"),
    ):
        ctx, page, errors = open_page(browser, served, name, query="?debug")
        watch_from_menu(page)
        step_until_moving(page, moving)
        page.evaluate("ZimiShell.stopWatching('takeover')")
        page.wait_for_function(waiting, timeout=20000)
        assert not errors, (name, errors)
        ctx.close()
