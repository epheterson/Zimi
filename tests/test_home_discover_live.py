"""Discover's switch and the home page's counts, on a 390px phone.

Eric, 2026-09-30 (1.12.1):
- Turning Discover off in Settings > Preferences sent him to the home page.
  Settings and home paint into the same #output, and the switch drew home.
- With Discover off, the counts line moved to the top and sat squeezed over
  the Apps row: "with it off we need better spacing here or just always
  that at the bottom now if apps are at the top?" The counts close the
  page, Discover on or off, and the Apps row leads it.

Run: pytest tests/test_home_discover_live.py -v
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

READY = "() => typeof zimsCache !== 'undefined' && (zimsCache || []).length > 0"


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


def _phone(pw):
    br = pw.chromium.launch()
    return (
        br,
        br.new_context(**pw.devices["iPhone 13"], service_workers="block").new_page(),
    )


def test_the_discover_switch_leaves_settings_where_it_is(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _phone(pw)
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.evaluate("() => enterManage(null, 'preferences')")
            pg.wait_for_selector("#ms-show-discover", state="attached")
            row = pg.locator("label:has(#ms-show-discover)")
            row.scroll_into_view_if_needed()
            row.click()
            pg.wait_for_timeout(400)
            assert (
                pg.evaluate("() => localStorage.getItem('zimi_hide_discover')") == "1"
            )
            assert pg.evaluate("() => mode") == "manage"
            assert (
                pg.locator("#ms-show-discover").count() == 1
            ), "Settings was replaced by the home page"
            assert not pg.locator("#ms-show-discover").is_checked()
            assert pg.locator("#output .app-tile, #discover-row").count() == 0
            row.click()  # and back on, still in Settings
            pg.wait_for_timeout(400)
            assert (
                pg.evaluate("() => localStorage.getItem('zimi_hide_discover')") is None
            )
            assert pg.locator("#ms-show-discover").is_checked()
            # Home, when it is shown next, has Discover again.
            pg.evaluate("() => enterHome(true)")
            pg.wait_for_timeout(400)
            assert pg.locator("#output #discover-row").count() == 1
        finally:
            br.close()


@pytest.mark.parametrize("discover", ["on", "off"])
def test_the_counts_close_home_and_the_apps_lead_it(served, discover):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _phone(pw)
        try:
            pg.goto(served + "/")
            if discover == "off":
                pg.evaluate("() => localStorage.setItem('zimi_hide_discover', '1')")
                pg.reload()
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_timeout(500)
            assert (
                pg.evaluate(
                    "() => getComputedStyle(document.getElementById('stats-bar')).display"
                )
                == "none"
            ), "no counts over the page"
            last = pg.evaluate(
                "() => { var k = [...document.getElementById('output').children].filter(e => e.offsetHeight > 0); return k[k.length - 1].className + '|' + k[k.length - 1].textContent; }"
            )
            assert last.startswith("stats-bar|") and "sources" in last, last
            first = pg.evaluate(
                "() => { var k = [...document.getElementById('output').children].filter(e => e.offsetHeight > 0); return k[0].id || k[0].className; }"
            )
            assert first != "stats-bar", first
            if discover == "off":
                # The Apps heading is the first thing under the top bar, at the
                # page's own top padding, not pushed down by a counts line.
                gap = pg.evaluate(
                    "() => document.querySelector('#output .cat-heading').getBoundingClientRect().top - document.querySelector('.topbar').getBoundingClientRect().bottom"
                )
                assert gap < 40, gap
        finally:
            br.close()


def _silence_wav(seconds=1.0, rate=8000):
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


QUOTE = (
    "Imagination is more important than knowledge. For knowledge is limited,"
    " whereas imagination embraces the entire world."
)


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_the_quote_card_says_its_quote_and_stays(served, scheme):
    """Eric, 2026-10-03: "What if we also offered speaking the quote of the
    day to hear it with more impact!?" The quote card's Say asks for the
    quote alone (not who said it) as a sentence in the Wikiquote's
    language, pulses while it plays, and is not a tap on the card."""
    from urllib.parse import parse_qs, urlparse

    from playwright.sync_api import sync_playwright

    wav = _silence_wav()
    asked = []

    def speak(route):
        asked.append(route.request.url)
        route.fulfill(status=200, body=wav, headers={"Content-Type": "audio/wav"})

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_context(
            **pw.devices["iPhone 13"], service_workers="block", color_scheme=scheme
        ).new_page()
        try:
            pg.route("**/dictionary/speak?*", speak)
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_selector("#discover-row", state="attached")
            # Discover's own cards in first, so they do not paint over ours.
            pg.wait_for_function(
                "() => document.querySelector('#discover-row .discover-card') && !document.querySelector('#discover-row .dc-loading')",
                timeout=20000,
            )
            pg.wait_for_timeout(500)
            # The quote's ZIM is in the library: a card whose ZIM is gone is not drawn (a3551603).
            pg.evaluate(
                """() => { zimsCache.push({ name: 'wikiquote_de_all_nopic_2026-01', title: 'Wikiquote', main_path: 'index' }); _rebuildZimsMap(); }"""
            )
            pg.evaluate(
                """q => _renderDiscover(document.getElementById('discover-row'), [{
                  zim: 'wikiquote_de_all_nopic_2026-01', path: 'Albert_Einstein',
                  title: 'Albert Einstein', blurb: '\\u201c' + q + '\\u201d',
                  attribution: 'Albert Einstein' }])""",
                QUOTE,
            )
            say = pg.locator(".dc-quote-card .dc-say")
            assert say.count() == 1
            say.scroll_into_view_if_needed()
            # A finger's target: a tap just outside the 32px circle still lands on it.
            assert pg.evaluate(
                """() => { const b = document.querySelector('.dc-quote-card .dc-say').getBoundingClientRect();
                  const at = document.elementFromPoint(b.left - 6, b.top + b.height / 2);
                  return !!(at && at.closest('.dc-say')); }"""
            ), "the speaker's target reaches past its circle"
            if os.environ.get("ZIMI_SHOTS"):
                pg.locator(".dc-quote-card").screenshot(
                    path=os.path.join(
                        os.environ["ZIMI_SHOTS"], "discover-quote-say-%s.png" % scheme
                    )
                )
            where = pg.url
            say.click()
            pg.wait_for_function("() => !!document.querySelector('.dc-say.on')")
            # The button lights in the tap; the request is seen a moment later.
            for _ in range(50):
                if asked:
                    break
                pg.wait_for_timeout(100)
            assert asked, "Say asked the server for nothing"
            got = parse_qs(urlparse(asked[-1]).query)
            assert got["text"] == [QUOTE]
            assert got["lang"] == ["de"] and got["kind"] == ["sentence"]
            pg.wait_for_timeout(300)
            assert pg.url == where and pg.evaluate("() => mode") != "reader"
            box = pg.locator(".dc-quote-card").bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        finally:
            br.close()


def test_discover_drawn_before_the_library_fills_in_when_it_arrives(served):
    """A home drawn while the library list is still on its way (a reader just
    signed in) gets Discover with Today alone. When the list arrives and home
    draws again, the row is chosen afresh, not kept as it was."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _phone(pw)
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            # The two draws below are the test's own: the page's follow-up draws for late data (collections, the
            # provenance walk) are set aside, or one landing between the two steps is counted as a third ask.
            pg.evaluate(
                """() => { window.__asked = 0; const load = _loadDiscover;
                     window._loadDiscover = function() { window.__asked++; return load.apply(this, arguments); };
                     clearTimeout(_homeRerenderTimer); window._renderHomeSoon = function() {}; }"""
            )
            # The list not in yet: home draws Discover from nothing.
            pg.evaluate("() => { window.__lib = zimsCache; zimsCache = []; _rebuildZimsMap(); renderHome(); }")
            assert pg.evaluate("() => window.__asked") == 1
            # It arrives: Discover is chosen again, for this library.
            pg.evaluate("() => { zimsCache = window.__lib; _rebuildZimsMap(); renderHome(); }")
            assert pg.evaluate("() => window.__asked") == 2, "kept the row drawn before the library"
            # A redraw of the same library keeps its row (no flash).
            pg.evaluate("() => renderHome()")
            assert pg.evaluate("() => window.__asked") == 2
        finally:
            br.close()


def test_say_reads_the_language_from_the_zim_not_only_its_name(served):
    """"I can't believe we lost the speak button on the
    word of the day." The NAS serves its Wiktionary as wiktionary_en-simple and
    its Wikiquote as plain wikiquote; Say read the language from the name alone,
    matched neither, and drew no button. The ZIM's Language says it."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _phone(pw)
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_selector("#discover-row", state="attached")
            pg.wait_for_function(
                "() => document.querySelector('#discover-row .discover-card') && !document.querySelector('#discover-row .dc-loading')",
                timeout=20000,
            )
            pg.wait_for_timeout(500)
            got = pg.evaluate(
                """() => {
                  zimsCache.push({ name: 'wiktionary_en-simple', title: 'Wiktionary', main_path: 'index', language: 'eng' },
                                 { name: 'wikiquote', title: 'Wikiquote', main_path: 'index', language: 'deu' },
                                 { name: 'wiktionary_fr_all_nopic_2026-01', title: 'Wiktionnaire', main_path: 'index' });
                  _rebuildZimsMap();
                  const row = document.getElementById('discover-row');
                  _renderDiscover(row, [
                    { zim: 'wiktionary_en-simple', path: 'paintbrush', title: 'paintbrush', blurb: 'A brush for paint.' },
                    { zim: 'wikiquote', path: 'Goethe', title: 'Goethe', blurb: '\\u201cMehr Licht!\\u201d', attribution: 'Goethe' },
                    { zim: 'wiktionary_fr_all_nopic_2026-01', path: 'pinceau', title: 'pinceau', blurb: 'Outil.' }]);
                  return [...row.querySelectorAll('.discover-card')].map(c => {
                    const s = c.querySelector('.dc-say'); return [c.dataset.zim, s ? s.dataset.lang : null]; });
                }"""
            )
            assert got == [
                ["wiktionary_en-simple", "en"],
                ["wikiquote", "de"],
                ["wiktionary_fr_all_nopic_2026-01", "fr"],
            ], got
        finally:
            br.close()


def test_switching_full_and_compact_tiles_keeps_the_discover_row_itself(served):
    """The view switch draws the library again; the Discover row is moved, not copied, so its pictures are not
    decoded again (the row blinked)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _phone(pw)
        try:
            pg.goto(served + "/")
            pg.wait_for_function(READY, timeout=30000)
            pg.wait_for_function("() => { const r = document.getElementById('discover-row'); return r && r.innerHTML.length > 0 && r.dataset.lib; }", timeout=30000)
            # The switch is synchronous: the row and its picture are read, the view switched and the row read again in one task, so the row's own
            # later fill (a cold start's retry draws it again when the rest of the cards arrive) is not taken for the switch.
            switch = """(m) => { const row = document.getElementById('discover-row'), img = row.querySelector('img');
                _setLibraryView(m);
                return { same: document.getElementById('discover-row') === row, kept: !img || row.contains(img) }; }"""
            for mode in ("tiles", "list", "tiles"):
                got = pg.evaluate(switch, mode)
                assert got["same"], mode
                assert got["kept"], mode
        finally:
            br.close()
