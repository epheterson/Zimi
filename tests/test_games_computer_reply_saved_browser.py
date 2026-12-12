"""A game against the computer keeps the computer's reply, not only the person's move: reopening shows the same position
instead of asking the computer again (which answered differently each time).

A save is written on a tap and after a short delay, so a reply that lands later was left out. The test reads what is kept
in the browser, then asks the page to save now, and the two must be the same.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_computer_reply_saved_browser.py -v
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready, quiet  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.kit_games_trick_fixtures import INIT  # noqa: E402

KEPT = "(k) => { const v = localStorage.getItem(k); return v && JSON.stringify(JSON.parse(v).data, (key, x) => key === 'ms' ? undefined : x); }"   # the clock ticks on
# A deal where the first card the person can play is a plain one: an eight opens the suit chooser instead of playing, and a hand
# with nothing to play has no card to tap, so an unseeded deal failed about one run in two.
CARD_DEAL_SEED = 1
SETTLE_MS = 1500   # past the save's delay, so a reply that was going to be kept has been


def kept_and_live(page, game):
    key = "zimi.games.save." + game
    kept = page.evaluate(KEPT, key)
    page.evaluate("ZimiShell.saveNow()")
    return kept, page.evaluate(KEPT, key)


def test_chess_keeps_the_computers_reply(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('zimi.games.chess.settings', %s); }"
                         % json.dumps(json.dumps({"mode": "cpu", "level": "beginner", "side": "first"})))
    page.goto("%s/chess.html?debug" % served)
    page.wait_for_function("window.__cs")
    game_ready(page)
    page.evaluate("__cs.play(__cs.engine.legalMoves(__cs.pos())[0])")   # no tap: only the computer's reply could trigger a save
    page.wait_for_function("__cs.pos().turn === 1 || JSON.parse(ZimiGameSave()).d.played.length >= 2", timeout=20000)
    page.wait_for_function("JSON.parse(ZimiGameSave()).d.played.length >= 2", timeout=20000)
    page.wait_for_timeout(SETTLE_MS)
    kept, live = kept_and_live(page, "chess")
    assert kept is not None and kept == live
    ctx.close()


def test_a_card_game_keeps_the_computers_play(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.add_init_script(INIT % {"seed": CARD_DEAL_SEED})
    page.goto("%s/crazyeights.html" % served)
    page.wait_for_function("() => document.querySelectorAll('.zc-card:not(.zc-off)').length >= 5")
    game_ready(page)
    quiet(page, 600)
    x, y = page.evaluate("""(() => {
      const e = [...document.querySelectorAll('.zc-card:not(.zc-off):not(.zc-down):not(.zc-dim)')].find(c => c.getBoundingClientRect().y > 500);
      const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2];
    })()""")
    page.mouse.click(x, y)             # the first tap lifts the card, the second plays it
    page.wait_for_timeout(300)
    page.mouse.click(x, y - 40)
    page.wait_for_timeout(SETTLE_MS * 2)
    kept, live = kept_and_live(page, "crazyeights")
    assert kept is not None and kept == live
    ctx.close()
