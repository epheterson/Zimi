"""Home polish: the Offline state gates what only the server can do, compact tiles are one size at every width, and a Discover
article's menu is about the article.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_home_polish_browser.py -p no:randomly -v
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static")
LANGS = ["ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh"]
READY = "() => typeof zimsCache !== 'undefined' && (zimsCache || []).length > 0"


def _strings(lang):
    with open(os.path.join(STATIC, "i18n", lang + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_the_pill_says_offline_and_the_catalog_says_kiwix_in_every_language():
    for lang in LANGS:
        t = _strings(lang)
        assert t["maps_source_kiwix"] == "Kiwix", lang
        assert t["conn_pill_server"] == t["conn_pill_nonet"], lang  # one word for being cut off, whatever the cause
        for key in ("saved_remove_item", "about_source"):
            assert t[key].strip(), (lang, key)
    assert _strings("en")["conn_pill_server"] == "Offline"
    assert "server" not in _strings("en")["conn_pill_server"].lower()


@pytest.fixture
def served(tmp_path, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from app_saved_fixture import build_library

    import zimi.server as srv
    from zimi.http import ZimHandler

    zdir = tmp_path / "zims"
    build_library(zdir)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def test_unreachable_server_blocks_manage_and_downloads_and_the_pill_says_offline(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_context(**pw.devices["iPhone 13"], service_workers="block").new_page()
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.evaluate("() => { _connState = CONN_OFFLINE; _connWhy = WHY_SERVER; _renderConnBanner(); }")
            assert pg.inner_text("#conn-pill .conn-pill-text") == "Offline"
            assert pg.evaluate("() => document.documentElement.classList.contains('conn-down')")
            pg.evaluate("() => { window._fetched = []; const f = window.fetch; window.fetch = function (u) { window._fetched.push(String(u)); return f.apply(this, arguments); }; }")
            # The badge's poll, whenever the page goes quiet and it fires, does not ask an unreachable server either.
            pg.evaluate("() => _pollActivity()")
            # Manage does not open, and says why; a download does not start.
            entered = pg.evaluate("() => _manageLoad().then(() => enterManage(null))")
            assert entered is False
            assert pg.evaluate("() => mode") != "manage"
            assert pg.evaluate("(m) => [...document.body.children].some(e => e.textContent === m)", pg.evaluate("() => t('conn_offline_msg')"))
            started = pg.evaluate("() => downloadZim('https://example.invalid/x.zim', null)")
            assert started is False
            assert not [u for u in pg.evaluate("() => window._fetched") if "/manage/" in u], "nothing was asked of the server"
            # Back online, Manage opens again.
            pg.evaluate("() => { _connState = CONN_OK; _renderConnBanner(); }")
            assert not pg.evaluate("() => document.documentElement.classList.contains('conn-down')")
        finally:
            br.close()


def test_the_search_all_row_searches_words_with_an_apostrophe(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_context(service_workers="block").new_page()
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.evaluate("() => { window._asked = []; window.doSearch = q => { window._asked.push(q); }; }")
            for words in ("newton's laws", 'a "quoted" \\ word'):
                # In one go: Home's own repaint may draw over the row between two steps.
                asked = pg.evaluate(
                    """(w) => {
                      renderHome(w);
                      const row = document.querySelector('.search-deeper');
                      row.click();
                      row.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
                      return window._asked.splice(0);
                    }""",
                    words,
                )
                assert asked == [words, words]
        finally:
            br.close()


# One tile size at every width: squares of --tile-size flowing as the room allows.
TILES = r"""() => {
  const tiles = Array.from(document.querySelectorAll('.stats-grid.tiles > .stat-card')).map(t => t.getBoundingClientRect());
  const cols = new Set(tiles.map(r => Math.round(r.top))).size ? tiles.filter(r => Math.round(r.top) === Math.round(tiles[0].top)).length : 0;
  return { widths: [...new Set(tiles.map(r => Math.round(r.width)))], heights: [...new Set(tiles.map(r => Math.round(r.height)))], cols };
}"""


def test_compact_tiles_are_one_size_flowing_at_every_width():
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    css = "".join(open(os.path.join(STATIC, n), encoding="utf-8").read() for n in ("tokens.css", "kit.css", "app.css"))
    card = ("<a class='stat-card' data-zim='z%d'><div class='card-icon'></div><div class='card-info'><div class='name'>"
            "<span class='zt'>Zim %d</span></div></div></a>")
    html = ("<!doctype html><meta name=viewport content='width=device-width'><style>%s</style><body><div class=container>"
            "<div class='stats-grid tiles'>%s</div></div>" % (css, "".join(card % (i, i) for i in range(40))))
    seen = []
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            for width in (390, 520, 640, 760, 900, 1128, 1300, 1500, 1700):
                pg = br.new_context(viewport={"width": width, "height": 900}).new_page()
                pg.set_content(html)
                m = pg.evaluate(TILES)
                assert len(m["widths"]) == 1 and len(m["heights"]) == 1, (width, m)
                assert m["heights"][0] <= m["widths"][0], ("one-line names never make a tile taller than wide", width, m)
                seen.append((width, m["widths"][0], m["cols"]))
                pg.close()
        finally:
            br.close()
    assert len({w for _, w, _ in seen}) == 1, ("one tile size at every width", seen)
    cols = [c for _, _, c in seen]
    assert cols == sorted(cols) and all(b - a <= 2 for a, b in zip(cols, cols[1:])), ("no jump from three to six", seen)


ITEMS = r"""() => {
  zimsCache.push({ name: 'wikiquote_de_all_nopic_2026-01', title: 'Wikiquote', main_path: 'index', language: 'deu' },
                 { name: 'wiktionary_de_all_nopic_2026-01', title: 'Wiktionary', main_path: 'index', language: 'deu' });
  _rebuildZimsMap();
  _renderDiscover(document.getElementById('discover-row'), [
    { zim: 'wikiquote_de_all_nopic_2026-01', path: 'Albert_Einstein', title: 'Albert Einstein', blurb: '“Imagination is more important than knowledge.”', attribution: 'Albert Einstein' },
    { zim: 'wiktionary_de_all_nopic_2026-01', path: 'Haus', title: 'Haus', blurb: 'a building for living in', part_of_speech: 'noun' },
    { zim: 'wikiquote_de_all_nopic_2026-01', path: 'Marie_Curie', title: 'Marie Curie', blurb: 'Plain card about Marie Curie that is not a quote at all' }
  ]);
}"""


def test_discover_article_menu_is_about_the_article_and_word_titles_fit(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_context(**pw.devices["iPhone 13"], service_workers="block").new_page()
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_function(
                "() => document.querySelector('#discover-row .discover-card') && !document.querySelector('#discover-row .dc-loading')", timeout=20000)
            pg.evaluate(ITEMS)
            # The language is not in the title line of the word and quote cards.
            for sel in (".dc-word-card", ".dc-quote-card:not(.dc-word-card)"):
                pg.wait_for_selector(sel)
                assert pg.locator(sel + " .dc-header .lang-badge").count() == 0, sel
            assert pg.locator(".dc-word-card .dc-pos .lang-badge").count() == 1
            # Each title is whole on one line.
            for sel in (".dc-word-card .dc-header span", ".dc-quote-card:not(.dc-word-card) .dc-header span"):
                m = pg.evaluate("s => { const e = document.querySelector(s), r = e.getBoundingClientRect(); return [e.scrollWidth <= e.clientWidth + 1, r.height, parseFloat(getComputedStyle(e).lineHeight) || 14]; }", sel)
                assert m[0] and m[1] <= m[2] * 1.5, (sel, m)
            # The article card's menu: the article's actions, never the source's (favorite, move, download, delete, random).
            card = pg.locator(".discover-card[data-path='Marie_Curie']")
            card.scroll_into_view_if_needed()
            card.locator(".dc-more").click()
            pg.wait_for_selector("#zim-ctx-menu.visible")
            actions = pg.evaluate("() => [...document.querySelectorAll('#zim-ctx-menu [data-action]')].map(e => e.dataset.action)")
            assert actions[0] == "art-open" and "art-save" in actions and "art-link" in actions and actions[-1] == "about", actions
            assert not {"favorite", "random-zim", "delete", "download-zim"} & set(actions), actions
            # A source tile's own menu keeps its source actions, with a break after Random.
            pg.keyboard.press("Escape")
            pg.evaluate("() => _openZimMenu(zimsCache[0].name, 40, 200, false, null, null)")
            order = pg.evaluate("() => [...document.querySelectorAll('#zim-ctx-menu > *')].map(e => e.classList.contains('ctx-sep') ? '|' : (e.dataset.action || '?'))")
            i = order.index("random-zim")
            assert order[i + 1] == "|" and order[i + 2] == "favorite", order
            # The circle under a hovering finger is smaller than the 44px target.
            pg.keyboard.press("Escape")
            pg.hover(".discover-card[data-path='Marie_Curie'] .dc-more")
            bg = pg.evaluate("() => getComputedStyle(document.querySelector('.discover-card[data-path=\"Marie_Curie\"] .dc-more')).backgroundImage")
            assert "radial-gradient" in bg, bg
        finally:
            br.close()
