"""Inside Zimi, a Daily tile opens the daily: the reader keeps a game link's address (?daily=).

Zimi routes a click inside its reader through its own history, and it dropped a link's query on the way, so a Daily tile
on the shelf opened the ordinary game (an Easy Sudoku where the day's Medium one was asked for). Links into Zimi's own
apps now keep their query; links into other ZIMs are routed as before.

Run: pytest tests/test_games_daily_reader_live.py -v
"""

import json
import os
import socket
import sys
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_offline_truth_live import Server  # noqa: E402
from tests.kit_games_daily_reader_live import PHONE, _game_frame, zimi  # noqa: E402,F401

DAY = "2026-11-04"








def test_a_daily_link_on_the_shelf_opens_the_daily_inside_zimi(zimi):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context(viewport=PHONE).new_page()
        page.goto(zimi.base + "/?a=zimi_games%2Findex.html")
        shelf = _game_frame(page, "/w/zimi_games/index.html")
        shelf.wait_for_selector("a.ar-game", state="attached", timeout=20000)
        # The shelf's Daily tile, as the shelf writes it (built here, so the test holds whatever the committed ZIM's shelf has).
        shelf.evaluate(
            "d => { const a = document.createElement('a'); a.id = 'daily-link'; a.href = 'sudoku.html?daily=' + d; a.textContent = 'Daily'; document.body.prepend(a); }",
            DAY,
        )
        shelf.click("#daily-link")
        game = _game_frame(page, "/w/zimi_games/sudoku.html")
        assert game.url.split("#")[0].endswith("sudoku.html?daily=" + DAY)
        b.close()
