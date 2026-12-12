"""Hovering a picture tile in the Coloring book names the picture (a tile with no title of its own shows the reader frame's
generic one when the game is read inside Zimi).

Run: pytest tests/test_games_coloring_tile_titles_browser.py -v
"""

import functools
import http.server
import os
import threading

import pytest

GAMES = os.environ.get("ZIMI_TEST_GAMES_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games"
)


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()


def test_every_picture_tile_carries_its_name_as_a_title(site):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.goto(site + "coloring.html#lang=en")
        pg.wait_for_selector(".cp-tile", timeout=15000)
        tiles = pg.evaluate("() => [...document.querySelectorAll('.cp-tile')].map((t) => [t.getAttribute('aria-label'), t.title])")
        b.close()
    assert len(tiles) > 5, tiles
    assert all(label and title == label for label, title in tiles), tiles
