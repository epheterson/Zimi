"""Five Letters on a tall phone: the board grows into the room the bottom keyboard freed, and it still fits at Reader text 130%.

Alone on a 390 x 844 and a 430 x 932 phone the board is wider than the old 62 px cap, board and keyboard do not overlap and the
page does not scroll. Inside the full shell with the reader's text size at 130% (the way the app stores it) the game is opened from
the Games shelf and the board and keyboard sit on screen, unzoomed.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_five_tall_phone_browser.py -v
"""

import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_final_fixes import playwright_driver, zimi  # noqa: E402,F401
from tests.kit_games_persist_browser import served  # noqa: E402,F401


@pytest.fixture(scope="module")
def browser(playwright_driver):
    """WebKit when installed (iPhone's engine), else Chromium."""
    for kind in (playwright_driver.webkit, playwright_driver.chromium):
        try:
            b = kind.launch()
        except Exception:
            continue
        yield b
        b.close()
        return
    pytest.skip("no browser installed")

OLD_CAP = 62
SHOT_DIR = os.environ.get("GAMES_SHOT_DIR")

MEASURE = """(doc) => {
  const d = doc || document, w = d.defaultView, de = d.documentElement;
  const board = d.querySelector('.fl-board').getBoundingClientRect(), keys = d.querySelector('.fl-keys').getBoundingClientRect();
  const tile = d.querySelector('.fl-tile').getBoundingClientRect();
  const r = e => { const b = e.getBoundingClientRect(); return b.left >= -0.5 && b.right <= w.innerWidth + 0.5 && b.bottom <= w.innerHeight + 0.5; };
  return { tile: tile.width, boardBottom: board.bottom, keysTop: keys.top, keysBottom: keys.bottom, ih: w.innerHeight, iw: w.innerWidth,
           scrollH: de.scrollHeight, clientH: de.clientHeight, scrollW: de.scrollWidth, clientW: de.clientWidth,
           offscreen: [...d.querySelectorAll('.fl-tile, .fl-key')].filter(e => !r(e)).length };
}"""


def _shot(page, name):
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        page.screenshot(path=os.path.join(SHOT_DIR, name + ".png"))


@pytest.mark.parametrize("size", [(390, 844), (430, 932)])
def test_the_board_fills_the_height_the_keyboard_left(browser, served, size):
    w, h = size
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, reduced_motion="reduce")
    page = ctx.new_page()
    page.goto("%s/fiveletters.html" % served)
    page.wait_for_function("() => window.__five && window.__five.game")
    page.wait_for_timeout(300)
    m = page.evaluate(MEASURE)
    assert m["tile"] > OLD_CAP, "the board kept the old cap %s" % m
    assert m["tile"] >= (w - 24 - 24) / 5 - 1, "the board is narrower than the screen allows %s" % m
    assert m["boardBottom"] <= m["keysTop"], "the board overlaps the keyboard %s" % m
    assert m["keysBottom"] <= m["ih"] and m["scrollH"] <= m["clientH"] and m["scrollW"] <= m["clientW"], "the page scrolls %s" % m
    assert m["offscreen"] == 0, m
    _shot(page, "five-%dx%d" % size)
    ctx.close()


def test_a_wide_screen_keeps_the_old_cap(browser, served):
    ctx = browser.new_context(viewport={"width": 1000, "height": 1000})
    page = ctx.new_page()
    page.goto("%s/fiveletters.html" % served)
    page.wait_for_function("() => window.__five && window.__five.game")
    assert page.evaluate(MEASURE)["tile"] <= OLD_CAP
    ctx.close()


@pytest.mark.parametrize("size", [(390, 844), (430, 932)])
def test_at_reader_text_130_the_game_fits_inside_zimi(browser, zimi, size):
    w, h = size
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, reduced_motion="reduce")
    ctx.add_init_script("try { localStorage.setItem('zimi_reader_font_scale', '130'); } catch (e) {}")
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/fiveletters.html", safe=""))
    page.locator("#reader.open").wait_for(timeout=60000)
    frame = page.frame_locator("#reader-frame")
    frame.locator(".fl-keys").wait_for(timeout=60000)
    assert page.evaluate("() => localStorage.getItem('zimi_reader_font_scale')") == "130"
    page.wait_for_timeout(1200)
    m = page.evaluate("(src) => { const d = document.getElementById('reader-frame').contentDocument; return (0, eval)('(' + src + ')')(d); }", MEASURE)
    zoom = page.evaluate("() => document.getElementById('reader-frame').contentDocument.body.style.zoom || ''")
    assert zoom == "", "the game page was zoomed by the reader size: %s" % zoom
    assert m["tile"] > OLD_CAP, m
    assert m["boardBottom"] <= m["keysTop"], m
    assert m["offscreen"] == 0 and m["scrollW"] <= m["clientW"], m
    # The frame sits under Zimi's header, so its own height is what must hold the board and keys.
    assert m["keysBottom"] <= m["ih"], m
    _shot(page, "five-shell130-%dx%d" % size)
    ctx.close()
