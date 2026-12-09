"""A card table opened inside Zimi: what Zimi's frame adds around the felt stays off the cards and off the eye.

Inside Zimi the game's own bar is reduced to its one line (the hand, the clock), and the Zimi mark sits in the table's corner.
Two faults showed only there:
- the line kept the bar's pale surface, a strip between Zimi's header and the green table that read as unstyled chrome;
- the mark stayed up when a hand's last card ended right beside it, where it read as a badge stuck on that card.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_card_table_in_zimi_browser.py -v
"""

import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.phonekit import set_app_theme  # noqa: E402
from tests.kit_games_final_fixes import PHONE, WAIT, chromium, playwright_driver, zimi  # noqa: E402,F401

MARK_PX = 20        # the mark's side, and the clear room it keeps toward the page
DARK_LUMINANCE = 0.2

STRIP = """() => {
  const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
  const bar = document.querySelector('.ar-bar'), s = getComputedStyle(bar), stat = bar.querySelector('.ar-stat');
  if (s.display === 'none' || !bar.getClientRects().length) return { shown: false };
  const a = lum(getComputedStyle(stat).color), b = lum(s.backgroundColor);
  return { shown: true, bg: s.backgroundColor, luminance: lum(s.backgroundColor), border: parseFloat(s.borderBottomWidth) || 0, text: stat.textContent.trim(),
           ratio: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) };
}"""
# The mark's box (the table's ::before) and the nearest hand card beside or over it.
MARK = """() => {
  const table = document.querySelector('.zc-table'), cs = getComputedStyle(table, '::before'), box = table.getBoundingClientRect();
  const right = box.right - parseFloat(cs.right), bottom = box.bottom - parseFloat(cs.bottom), left = right - parseFloat(cs.width), top = bottom - parseFloat(cs.height);
  let gap = Infinity;
  for (const c of table.querySelectorAll('.zc-card')) {
    const r = c.getBoundingClientRect();
    if (!r.width || r.bottom <= top || r.top >= bottom) continue;
    gap = Math.min(gap, Math.max(0, left - r.right));
  }
  return { gap: gap, opacity: +cs.opacity, off: document.documentElement.classList.contains('gs-mark-off') };
}"""


def _open(chromium, zimi, game, theme="light"):
    ctx = chromium.new_context(viewport=PHONE, has_touch=True, is_mobile=True, color_scheme=theme)
    page = ctx.new_page()
    page.goto(zimi["url"] + "/")
    set_app_theme(page, theme, timeout=WAIT)
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/%s.html" % game, safe=""))
    page.locator("#reader.open").wait_for(timeout=WAIT)
    page.wait_for_function(
        "g => { try { const w = document.getElementById('reader-frame').contentWindow; return w.location.pathname.endsWith('/' + g + '.html') && w.document.documentElement.classList.contains('gs-ready') && !w.document.querySelector('.zc-dealing'); } catch (e) { return false; } }",
        arg=game, timeout=WAIT)
    frame = next(f for f in page.frames if f is not page.main_frame and ("/%s.html" % game) in f.url)
    return ctx, page, frame


@pytest.mark.parametrize("game", ["hearts", "ohhell", "gin", "koikoi"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_line_over_a_card_table_lies_on_the_felt(chromium, zimi, game, theme):
    ctx, page, frame = _open(chromium, zimi, game, theme)
    frame.wait_for_selector(".zc-table .zc-card")
    got = frame.evaluate(STRIP)
    if got["shown"]:
        assert got["luminance"] < DARK_LUMINANCE and got["border"] == 0, "%s (%s): a pale strip sits over the felt: %s" % (game, theme, got)
        assert not got["text"] or got["ratio"] >= 4.5, "%s (%s): the line cannot be read on the felt: %s" % (game, theme, got)
    ctx.close()


@pytest.mark.parametrize("game", ["ohhell", "belote"])
def test_the_mark_steps_aside_for_a_hand_card_beside_it(chromium, zimi, game):
    ctx, page, frame = _open(chromium, zimi, game)
    frame.wait_for_selector(".zc-table .zc-card")
    frame.wait_for_function("(%s)().gap < Infinity" % MARK)
    assert frame.evaluate(MARK)["gap"] < MARK_PX, "the case is gone: no hand card ends within a mark's width of the mark"
    frame.wait_for_function("(%s)().off" % MARK)
    assert frame.evaluate(MARK)["opacity"] == 0
    ctx.close()
