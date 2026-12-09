"""Yacht inside Zimi: the dice and Roll are on the first screen.

Zimi's reader gives a game a shorter window than the phone's (its own header is above it), and the score card is taller than
that window. Roll is the one thing a turn starts with, so it never waits below the fold: at rest, and with the card scrolled.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_yacht_in_zimi_browser.py -v
"""

import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_final_fixes import PHONE, WAIT, chromium, playwright_driver, zimi  # noqa: E402,F401

SEEN = """() => {
  const box = id => { const r = document.getElementById(id).getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; };
  const on = id => { const r = document.getElementById(id).getBoundingClientRect(), e = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    return !!e && (e.id === id || !!e.closest('#' + id)); };
  return { roll: box('yc-roll'), dice: box('yc-dice'), rollOnTop: on('yc-roll'), vh: innerHeight, scrollY: scrollY, tall: document.documentElement.scrollHeight };
}"""


def test_roll_and_the_dice_are_on_the_first_screen_inside_zimi(chromium, zimi):
    ctx = chromium.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/yacht.html", safe=""))
    page.locator("#reader.open").wait_for(timeout=WAIT)
    page.wait_for_function(
        "() => { try { const w = document.getElementById('reader-frame').contentWindow; return w.location.pathname.endsWith('/yacht.html') && w.document.documentElement.classList.contains('gs-ready'); } catch (e) { return false; } }",
        timeout=WAIT)
    frame = next(f for f in page.frames if f is not page.main_frame and "/yacht.html" in f.url)
    frame.wait_for_selector("#yc-roll")
    # The rules paragraph under the card is left to How to play here: it ended half cut behind the docked Roll row.
    assert not frame.locator("main > .pl-help").is_visible(), "the rules paragraph is still under the score card"
    for where in ("at rest", "scrolled to the end"):
        got = frame.evaluate(SEEN)
        assert 0 <= got["roll"]["top"] and got["roll"]["bottom"] <= got["vh"] and got["rollOnTop"], "Roll is not on the screen %s: %s" % (where, got)
        assert 0 <= got["dice"]["top"] and got["dice"]["bottom"] <= got["vh"], "the dice are not on the screen %s: %s" % (where, got)
        frame.evaluate("() => { const s = document.scrollingElement; s.scrollTop = s.scrollHeight; const m = document.querySelector('main'); m.scrollTop = m.scrollHeight; }")
        frame.wait_for_timeout(200)
    ctx.close()
