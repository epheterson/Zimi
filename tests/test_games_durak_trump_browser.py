"""Durak: the trump card is face up and most of it shows beside the stock, so a player can read the trump at any time.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_durak_trump_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from games_wait import game_ready, quiet  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402

CARDS = """() => [...document.querySelectorAll('.zc-card')].map(e => {
  const r = e.getBoundingClientRect();
  return {down: e.classList.contains('zc-down'), x: r.left, w: r.width, y: Math.round(r.top)};
})"""
SHOWN = 0.7   # the share of the trump card's width the stock leaves clear


def test_most_of_the_trump_card_shows(served, browser):  # noqa: F811
    ctx = browser.new_context(**phone_args(VIEW))
    page = ctx.new_page()
    page.goto("%s/durak.html" % served)
    page.wait_for_function("() => document.querySelectorAll('.zc-card:not(.zc-off)').length >= 5")
    game_ready(page)
    quiet(page, 600)
    cards = page.evaluate(CARDS)
    trump = next(c for c in cards if not c["down"] and c["y"] > 300 and c["y"] < 600 and c["x"] < 40)
    stock = [c for c in cards if c["down"] and c["y"] == trump["y"] and c["x"] > trump["x"]]
    assert stock, "the stock sits beside the trump card"
    clear = (min(c["x"] for c in stock) - trump["x"]) / trump["w"]
    assert clear >= SHOWN, "the stock covers the trump card: %.2f of it is clear" % clear
    ctx.close()
