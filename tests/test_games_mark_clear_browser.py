"""The maker's mark in a game's bottom-right corner never sits under a control and is never cut off.

Inside Zimi's reader on a 390 x 844 and a 430 x 932 phone, Five Letters (a bottom keyboard), Solitaire (a card table), Snake and
Road Rush (arcade pads) each end with the mark either off (a control reaches its corner) or fully on screen with no control over it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_mark_clear_browser.py -v
"""

import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_games_final_fixes import playwright_driver, zimi  # noqa: E402,F401
from tests.phonekit import phone_context  # noqa: E402

GAMES = ["fiveletters", "solitaire", "snake", "roadrush"]
SIZES = [(390, 844), (430, 932)]
SHOT_DIR = os.environ.get("GAMES_SHOT_DIR")

# The mark's box as the page draws it (the table's corner, else the window's) and every control over it.
MARK = """() => {
  const d = document.getElementById('reader-frame').contentDocument, w = d.defaultView, root = d.documentElement;
  const table = d.querySelector('.zc-table');
  const el = table || d.body, cs = w.getComputedStyle(el, '::before');
  const box = table ? table.getBoundingClientRect() : { right: w.innerWidth, bottom: w.innerHeight };
  const right = box.right - parseFloat(cs.right), bottom = box.bottom - parseFloat(cs.bottom);
  const r = { left: right - 20, right: right, top: bottom - 20, bottom: bottom };
  const SEL = 'button, a, input, select, textarea, canvas, [role="button"], .zc-card';
  const hits = [...d.querySelectorAll(SEL)].filter(e => {
    const b = e.getBoundingClientRect(), s = w.getComputedStyle(e);
    return b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'
      && b.left < r.right && b.right > r.left && b.top < r.bottom && b.bottom > r.top;
  }).map(e => e.tagName + '.' + String(e.className).slice(0, 30));
  return { off: root.classList.contains('gs-mark-off'), opacity: cs.opacity, hits: hits, r: r, iw: w.innerWidth, ih: w.innerHeight };
}"""


@pytest.fixture(scope="module")
def browser(playwright_driver):
    b = playwright_driver.chromium.launch()
    yield b
    b.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("game", GAMES)
def test_the_mark_is_clear_of_the_controls_or_gone(browser, zimi, game, size):
    ctx = phone_context(browser, viewport={"width": size[0], "height": size[1]}, service_workers="block", reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/%s.html" % game, safe=""))
    page.locator("#reader.open").wait_for(timeout=60000)
    page.frame_locator("#reader-frame").locator("body").wait_for(timeout=60000)
    page.wait_for_function("() => { const d = document.getElementById('reader-frame').contentDocument; return d && d.documentElement.classList.contains('gs-hosted'); }", timeout=60000)
    page.wait_for_timeout(1500)
    m = page.evaluate(MARK)
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        page.screenshot(path=os.path.join(SHOT_DIR, "mark-%s-%dx%d.png" % (game, size[0], size[1])))
    if not m["off"]:
        r = m["r"]
        assert r["left"] >= 0 and r["top"] >= 0 and r["right"] <= m["iw"] and r["bottom"] <= m["ih"], "the mark is cut off %s" % m
        assert m["hits"] == [], "a control sits on the mark %s" % m
    ctx.close()


def test_five_letters_drops_the_mark_where_the_backspace_reaches(browser, zimi):
    ctx = phone_context(browser, service_workers="block", reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/fiveletters.html", safe=""))
    page.locator("#reader.open").wait_for(timeout=60000)
    page.frame_locator("#reader-frame").locator(".fl-keys").wait_for(timeout=60000)
    page.wait_for_timeout(1500)
    assert page.evaluate(MARK)["off"] is True
    ctx.close()
