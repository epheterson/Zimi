"""A demo's board is not the player's: keys do nothing to it, and the autopilot dodges away from a shot.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_demo_guards_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.test_games_watch_guards_browser import open_page, start_watch  # noqa: E402

PRESS = "k => document.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }))"


def test_minicrossword_keys_do_not_type_into_the_demo_grid(served, browser):
    ctx, page, errors = open_page(browser, served, "minicrossword")
    start_watch(page)
    page.evaluate("ZimiShell.watchHold(true)")
    before = page.evaluate("JSON.stringify(__cw.g.cells)")
    assert page.evaluate("document.querySelector('.ar-sheet:not([hidden])')") is None
    for k in ("a", "q", "Backspace"):
        page.evaluate(PRESS, k)
    assert page.evaluate("JSON.stringify(__cw.g.cells)") == before, "a key typed into the demo's grid"
    assert not errors, errors
    ctx.close()


def test_lastline_autopilot_dodges_away_from_a_shot(served, browser):
    ctx, page, errors = open_page(browser, served, "lastline")
    start_watch(page)
    page.wait_for_function("__lastline.mode === 'playing'", timeout=10000)
    page.wait_for_function("(() => { const p = __lastline.pos; const was = window.__was; window.__was = p; return was !== undefined && was !== p; })()", timeout=30000)   # the run is going (a caption holds it still)
    # A shot that stays just right of the cannon (in the left half) for a while: the cannon must end up further left.
    moved = page.evaluate("""() => new Promise(resolve => {
        const s = () => __lastline.st, start = 100;
        s().px = start;
        const end = performance.now() + 800;
        (function tick() {
            s().enemyBullets.length = 0;
            s().enemyBullets.push({ x: s().px + 10, y: 440 - 28 - 60 });
            if (performance.now() < end) requestAnimationFrame(tick); else resolve(s().px - start);
        })();
    })""")
    assert moved < 0, "the cannon stepped under the shot instead of away from it (moved %s)" % moved
    assert not errors, errors
    ctx.close()
