"""A long game name fits the bar on a phone: "International Draughts" beside Undo, Hint, Help and Menu shows whole instead
of being cut to "International Drau...". Undo and Menu give up their words for icons (the bar carries Hint and Help in
every game, so four worded buttons leave the name no room), and the name takes two lines before it is made unreadably small.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_title_fit_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

TARGET = 44
READABLE_PX = 14

BAR = """() => {
  const bar = document.querySelector('.ar-bar'), h = bar.querySelector('h1');
  const box = (sel) => { const r = bar.querySelector(sel).getBoundingClientRect(); return [r.width, r.height]; };
  return { whole: h.scrollWidth <= h.clientWidth && h.scrollHeight <= h.clientHeight, px: parseFloat(getComputedStyle(h).fontSize),
           lines: Math.round(h.getBoundingClientRect().height / parseFloat(getComputedStyle(h).lineHeight)),
           inBar: h.getBoundingClientRect().bottom <= bar.getBoundingClientRect().bottom && h.getBoundingClientRect().top >= bar.getBoundingClientRect().top,
           undo: box('[id$="undo"]'), menu: box('.gs-menu-btn'), over: document.documentElement.scrollWidth > innerWidth };
}"""


def _bar(served, browser, width, game):
    ctx = browser.new_context(viewport={"width": width, "height": 844}, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    page.goto("%s/%s.html" % (served, game))
    page.wait_for_function("() => document.documentElement.classList.contains('gs-ready')")
    page.wait_for_timeout(300)
    got = page.evaluate(BAR)
    ctx.close()
    return got


@pytest.mark.parametrize("width", [360, 390])
def test_the_whole_name_shows(served, browser, width):
    got = _bar(served, browser, width, "draughts")
    assert got["whole"] and got["inBar"] and not got["over"], got
    assert got["lines"] <= 2 and got["px"] >= READABLE_PX, got
    # Undo and Menu are icons here, still a full touch target each.
    assert got["undo"] == [TARGET, TARGET] and got["menu"] == [TARGET, TARGET], got


def test_a_short_name_keeps_the_words_on_its_buttons(served, browser):
    got = _bar(served, browser, 390, "go")
    assert got["whole"] and got["lines"] == 1, got
    assert got["menu"][0] > TARGET, got
