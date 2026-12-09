"""Home's side rail: a column beside the library on a wide window, off by default, drawn from the lists the person
already has (Continue reading, Favorites...), at most five rows each with a way to the whole list.

Run: pytest tests/test_home_rail_live.py -v
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HOME = "() => typeof mode !== 'undefined' && mode === 'home' && !!document.querySelector('.stats-grid')"
READY = "() => _swPrimed && collectionsCache"
SEED = """() => { for (var i = 1; i <= 7; i++)
  Saved.setPosition({ kind: 'book', app: 'books', zim: 'water', path: 'book' + i, title: 'Book ' + i }, { s: 'x' }); }"""
RAIL = "() => document.querySelectorAll('#home-rail').length"
ROWS = "() => document.querySelectorAll('#home-rail [data-rail=continue] .rail-row').length"
LIB_LEFT = "() => document.querySelector('.stats-grid').getBoundingClientRect().left"
LIB_W = "() => document.querySelector('.stats-grid').getBoundingClientRect().width"


@pytest.fixture
def served(tmp_path, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_fixture_zim, build_wiki_fixture_zim

    import zimi.server as srv
    from zimi.http import ZimHandler

    zdir = tmp_path / "zims"
    zdir.mkdir()
    build_wiki_fixture_zim(str(zdir / "wiki.zim"))
    build_fixture_zim(str(zdir / "water.zim"))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _open(p, served, width, rail_on, seed=True):
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": width, "height": 900})
    pg = ctx.new_page()
    pg.goto(served + "/")
    pg.evaluate("(on) => { if (on) localStorage.setItem('zimi_home_rail', '1'); }", rail_on)
    pg.reload()
    pg.wait_for_function(HOME, timeout=15000)
    pg.wait_for_function(READY, timeout=15000)
    if seed:
        pg.evaluate(SEED)
        pg.evaluate("renderHome()")
    pg.wait_for_timeout(400)
    return br, pg


def test_rail_is_present_only_when_on_and_wide(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        for width, on, want in ((1700, True, 1), (1400, True, 0), (1700, False, 0), (1400, False, 0), (2560, False, 0)):
            br, pg = _open(p, served, width, on)
            assert pg.evaluate(RAIL) == want, (width, on)
            br.close()


def test_top_five_and_show_all(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, pg = _open(p, served, 1700, True)
        assert pg.evaluate(ROWS) == 5
        assert pg.locator("#home-rail [data-rail=continue] .rail-all").count() == 1
        pg.locator("#home-rail [data-rail=continue] .rail-all").click()
        pg.wait_for_function("() => document.getElementById('history-panel').classList.contains('open')", timeout=5000)
        br.close()


def test_the_x_hides_an_item_and_survives_reload_history_stays(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, pg = _open(p, served, 1700, True)
        first = pg.locator("#home-rail [data-rail=continue] .rail-name").first.inner_text()
        pg.locator("#home-rail [data-rail=continue] .rail-x").first.click()
        pg.wait_for_function(
            "(n) => document.querySelector('#home-rail [data-rail=continue] .rail-name').innerText !== n", arg=first
        )
        assert pg.evaluate(ROWS) == 5  # the sixth takes its place
        pg.reload()
        pg.wait_for_function(HOME, timeout=15000)
        pg.wait_for_function(READY, timeout=15000)
        pg.wait_for_timeout(400)
        names = pg.evaluate(
            "() => Array.from(document.querySelectorAll('#home-rail [data-rail=continue] .rail-name')).map(e => e.innerText)"
        )
        assert first not in names
        assert pg.evaluate("() => Saved.continued({}).length") == 7  # history itself is untouched
        br.close()


def test_the_library_keeps_its_layout_below_1600(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        seen = []
        for on in (False, True):
            br, pg = _open(p, served, 1400, on)
            seen.append((pg.evaluate(LIB_LEFT), pg.evaluate(LIB_W)))
            br.close()
        assert seen[0] == seen[1]


def test_no_extra_request_when_off_and_the_rail_is_live(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        counts = []
        for on in (False, True):
            br = p.chromium.launch()
            ctx = br.new_context(viewport={"width": 1700, "height": 900})
            pg = ctx.new_page()
            pg.goto(served + "/")
            pg.evaluate("(on) => { if (on) localStorage.setItem('zimi_home_rail', '1'); }", on)
            seen = []
            pg.on("request", lambda r: seen.append(r.url))
            pg.reload()
            pg.wait_for_function(HOME, timeout=15000)
            pg.wait_for_function(READY, timeout=15000)
            pg.wait_for_timeout(600)
            counts.append(len(seen))
            if on:  # a change to the lists reaches the open rail
                pg.evaluate(SEED)
                pg.wait_for_function("() => (" + ROWS + ")() === 5", timeout=5000)
            br.close()
        assert counts[1] <= counts[0] + 1, counts  # the rail itself fetches nothing


def test_the_setting_rides_the_account(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, pg = _open(p, served, 1700, False, seed=False)
        keys = pg.evaluate(
            "() => [SK.HOME_RAIL, SK.HOME_RAIL_PICKS, SK.HOME_RAIL_HIDDEN].map(k => _isPrefKey(k))"
        )
        assert keys == [True, True, True]
        # Signed in as someone: the switch is pending for the account.
        pg.evaluate(
            "() => { _accountId = 'ann'; var st = _prefState(); st.owner = 'ann'; _prefSaveState(st); }"
        )
        pg.evaluate("() => _setHomeRail(true)")
        assert pg.evaluate("() => !!_prefState().pending[SK.HOME_RAIL]")
        br.close()


FAV_ROW = "() => Array.from(document.querySelectorAll('#output .cat-heading')).filter(h => h.textContent.indexOf('\\u2605') === 0).length"
SET_FAVS = "() => { collectionsCache.favorites = ['water', 'wiki']; renderHome(); }"


def test_favorites_stay_the_librarys_own_row_whether_or_not_the_sidebar_is_drawn(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, pg = _open(p, served, 1700, True)
        pg.evaluate(SET_FAVS)
        assert pg.evaluate("() => document.querySelectorAll('#home-rail [data-rail=favorites]').length") == 0  # a source, not a page
        assert pg.evaluate("() => _homeRailSidePicks()") == ["continue", "saved"]
        assert pg.evaluate(FAV_ROW) == 1
        pg.set_viewport_size({"width": 1400, "height": 900})  # the sidebar goes, the row stays
        pg.wait_for_function("() => !document.querySelector('#home-rail')", timeout=5000)
        assert pg.evaluate(FAV_ROW) == 1
        br.close()


def test_rail_rows_carry_icons_and_the_rail_sits_a_gutter_pair_off_the_library(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        for width in (1700, 2560):
            br, pg = _open(p, served, width, True)
            rows = pg.evaluate("() => document.querySelectorAll('#home-rail .rail-row').length")
            icons = pg.evaluate("() => document.querySelectorAll('#home-rail .rail-row .rail-icon img, #home-rail .rail-row .rail-icon .rs-letter').length")
            assert rows and icons == rows
            box = pg.evaluate("""() => { var r = document.getElementById('home-rail').getBoundingClientRect(),
              g = document.querySelector('.stats-grid').getBoundingClientRect(), c = document.querySelector('.container').getBoundingClientRect();
              return { gap: r.left - g.right, over: r.right - c.right, surface: getComputedStyle(document.querySelector('.rail-sec')).backgroundColor }; }""")
            assert box["gap"] >= 31, (width, box)  # two gutters, never the 24px that crowded the dismiss x
            assert box["over"] <= 0, (width, box)  # beside the library's right edge, inside the centred container
            assert box["surface"] != "rgba(0, 0, 0, 0)", (width, box)
            br.close()


def test_the_sidebar_starts_on_discovers_first_card_and_its_head_is_a_category_heading(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, pg = _open(p, served, 1800, True)
        pg.wait_for_selector(".discover-card", timeout=10000)
        got = pg.evaluate("""() => ({ rail: document.querySelector('#home-rail .rail-sec').getBoundingClientRect().top,
          card: document.querySelector('.discover-card').getBoundingClientRect().top,
          head: getComputedStyle(document.querySelector('#home-rail .rail-head')).backgroundImage,
          cat: getComputedStyle(document.querySelector('#output .cat-heading')).backgroundImage })""")
        assert abs(got["rail"] - got["card"]) <= 1, got
        assert got["head"] == got["cat"] and "gradient" in got["head"], got
        br.close()
