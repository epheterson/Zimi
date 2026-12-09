"""The Games shelf opens on All types, and every row title sits the same distance under whatever is above it.

Run: pytest tests/test_games_shelf_row_titles_browser.py -v
"""

import functools
import http.server
import json
import os
import threading
import time

import pytest

GAMES = os.environ.get("ZIMI_TEST_GAMES_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games"
)

# Per visible row title: the gap above its section box and above the lowest tile or table drawn in the section before it.
GAPS = """() => {
  const all = [...document.querySelectorAll('.ar-section')].filter((s) => s.offsetHeight);
  return all.slice(1, 9).map((s, i) => {
    const prev = all[i], top = s.querySelector('h2').getBoundingClientRect().top;
    const drawn = Math.max(...[...prev.querySelectorAll('.ar-table, a.ar-game')].filter((e) => e.offsetHeight).map((e) => e.getBoundingClientRect().bottom));
    return { id: s.className + ' ' + s.querySelector('h2').textContent.slice(0, 12), box: top - prev.getBoundingClientRect().bottom, drawn: top - drawn };
  });
}"""


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        yield b
        b.close()


def open_shelf(browser, site, width, view):
    now = int(time.time() * 1000)
    recent = [{"path": "sudoku.html", "title": "Sudoku", "at": now}, {"path": "minesweeper.html", "title": "Minesweeper", "at": now - 1000}]
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    ctx.add_init_script(
        "try { localStorage.setItem('zimi.games.view', %s); localStorage.setItem('zimi.games.recent', %s); } catch (e) {}"
        % (json.dumps(view), json.dumps(json.dumps(recent)))
    )
    pg = ctx.new_page()
    pg.goto(site + "index.html#lang=en")
    pg.wait_for_selector(".ar-box", timeout=15000)
    pg.wait_for_timeout(800)
    return ctx, pg


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("view", ["lobby", "index"])
def test_every_row_title_has_the_same_gap_above_it(browser, site, width, view):
    ctx, pg = open_shelf(browser, site, width, view)
    gaps = pg.evaluate(GAPS)
    ctx.close()
    assert len(gaps) >= 5, gaps
    for key in ("box", "drawn"):
        vals = [g[key] for g in gaps]
        assert max(vals) - min(vals) <= 1, gaps


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("view", ["lobby", "index"])
def test_the_shelf_opens_on_all_types(browser, site, width, view):
    ctx, pg = open_shelf(browser, site, width, view)
    visible = pg.evaluate("() => [...document.querySelectorAll('.sh-list > .ar-section')].filter((s) => s.offsetHeight).length")
    ctx.close()
    assert visible >= 3, visible
