"""The 3D view's things link to their articles, on a real server with a Wikipedia that has no Q-ID index.

A full English Wikipedia has no Q-ID index (it takes a day and more to build), so an article is found by its exact
title. The curated set (almanac-links.js) sends its titles with its Q-IDs; the view's own Q-IDs (its landmarks, the
things sent away) are many, and their titles are the server's (zimi/assets/almanac-qid-titles.json). Per kind, a card
whose article is in the library names it as a link, and the link opens that article:

  - a world's sheet (Mars), a comet's sheet (Halley), a craft round the Earth's sheet (Chandra);
  - a landmark's card (a crater on the Moon), a landing site's card (Apollo 11), a Sent object's card (Mir);
  - and a thing whose article is not in the library shows its name as plain text, never a dead link.

Run: pytest tests/test_almanac_3d_links_browser.py -v
"""

import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_bodyinfo_browser import GL_ARGS, PHONE, open_view  # noqa: E402

EARTH = os.path.join(ROOT, "zimi", "static", "earth")
TITLES = os.path.join(ROOT, "zimi", "assets", "almanac-qid-titles.json")
POLL_MS = 100
WAIT_MS = 60_000
CRATER = "Tycho"  # a crater on the Moon, a plain landmark (not a site)
SITE = "Apollo 11"  # a landing on the Moon, a site's card
SENT = "mir"  # a Sent object that ended (its own card)
UNLINKED = "Copernicus"  # a crater whose article the test library leaves out


def _view_titles():
    with open(TITLES, encoding="utf-8") as f:
        titles = json.load(f)["titles"]
    with open(os.path.join(EARTH, "landmarks-v1.json"), encoding="utf-8") as f:
        moon = {r[0]: r for r in json.load(f)["moon"]}
    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        sent = {o["id"]: o for o in json.load(f)["objects"]}
    return {
        "crater": titles[moon[CRATER][4]],
        "site": titles[moon[SITE][4]],
        "sent": titles[sent[SENT]["qid"]],
        "unlinked": titles[moon[UNLINKED][4]],
    }


ARTICLES = dict(_view_titles(), mars="Mars", comet="Halley's Comet", craft="Chandra X-ray Observatory")


def _path(title):
    return "A/" + title.replace(" ", "_")


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from conftest_zim import Creator, _Article
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("links3d")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    with Creator(str(tmp / "zims" / "wikipedia_en_links3d.zim")).config_indexing(False, "eng") as creator:
        creator.set_mainpath(_path("Mars"))
        for key, title in ARTICLES.items():
            if key != "unlinked":
                creator.add_item(_Article(_path(title), title, ("<html><body><p>%s</p></body></html>" % title).encode()))
        creator.add_metadata("Title", "Wikipedia")
        creator.add_metadata("Language", "eng")
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
    srv.load_cache(force=True)


@pytest.fixture(scope="module")
def page(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx = br.new_context(viewport=PHONE, device_scale_factor=2, has_touch=True, is_mobile=True, service_workers="block", locale="en-US")
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        open_view(pg, served)
        # The closed set's batch has landed (the sheets' names read it), and opening an article is recorded, not done.
        pg.wait_for_function("() => !!AlmanacLinks.linkFor('planet:mars')", timeout=WAIT_MS, polling=POLL_MS)
        pg.evaluate("() => { window._opened = []; window.openArticle = function (z, p) { window._opened.push(p); }; }")
        yield pg
        assert not pg.errors, pg.errors
        br.close()


def _sheet_link(pg, key):
    """The sheet's name for `key`, opened as the view opens it: its link's text, or None when it is plain."""
    return pg.evaluate(
        """(k) => { _ae.arrived = k; _aeOpenInfo(k); var a = document.querySelector('#ae-info-title .alm-link');
            var out = a ? a.textContent : null; _aeCloseInfo(true); return out; }""",
        key,
    )


def _card_link(pg, open_js, sel, arg):
    """Opens a card with `open_js`, waits for its link at `sel`, taps it and returns the article path it opened."""
    pg.evaluate("() => { window._opened = []; }")
    pg.evaluate(open_js, arg)
    pg.wait_for_function("(s) => !!document.querySelector(s)", arg=sel, timeout=WAIT_MS, polling=POLL_MS)
    pg.evaluate("(s) => document.querySelector(s).click()", sel)
    return pg.evaluate("() => window._opened.slice()")


def test_a_world_a_comet_and_a_craft_name_their_articles(page):
    page.evaluate("() => _aeLoadJs(AE_MINOR_JS)")
    page.wait_for_function("() => _aeHasFacts('halley')", timeout=WAIT_MS, polling=POLL_MS)
    assert _sheet_link(page, "mars") == "Mars"
    assert _sheet_link(page, "halley")   # the comet's sheet names Halley's Comet
    assert _sheet_link(page, "chandra") == "Chandra X-ray Observatory"
    assert page.evaluate("() => AlmanacLinks.linkFor('planet:halley').path") == _path(ARTICLES["comet"])


LM_OPEN = """(name) => { _aeLmLoad(); _aeSitesLoad(); var go = function () {
    var row = (_aeLm.moon || []).filter(function (r) { return r[0] === name; })[0]; _aeLmOpen('moon', row); };
  (function wait() { if (_aeLm && typeof _asData !== 'undefined' && _asData) go(); else setTimeout(wait, 100); })(); }"""


def test_a_landmark_names_its_article(page):
    assert _card_link(page, LM_OPEN, "#ae-card #ae-lm-read", CRATER) == [_path(ARTICLES["crater"])]


def test_a_landing_site_names_its_article(page):
    opened = _card_link(page, LM_OPEN, "#ae-card .ae-sitecard #ae-lm-read", SITE)
    assert opened == [_path(ARTICLES["site"])]


def test_a_thing_sent_names_its_article(page):
    open_sent = """(id) => { _aeSentStart(); (function wait() { if (_aeSent) _aeSentGo(AE_SENT + id); else setTimeout(wait, 100); })(); }"""
    assert _card_link(page, open_sent, "#ae-card #ae-sent-read", SENT) == [_path(ARTICLES["sent"])]


def test_no_article_no_link(page):
    page.evaluate(LM_OPEN, UNLINKED)
    page.wait_for_function("(n) => { var h = document.querySelector('#ae-card h3'); return h && h.textContent === n; }", arg=UNLINKED, timeout=WAIT_MS, polling=POLL_MS)
    page.wait_for_timeout(1500)   # the answer for its Q-ID has come back by now
    assert page.evaluate("() => !document.querySelector('#ae-card a, #ae-card .alm-link')")
