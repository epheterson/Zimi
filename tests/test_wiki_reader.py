"""Zimipedia's article reader, in a real browser: a phone and a desk.

Eric, 2026-09-25: "It not useful it doesn't own the pages or help dive in
and learn better ... Have a refined article reader."

An article opened from Zimipedia reads in Zimipedia's reader: Reader View
laid out as an encyclopedia. On a phone: the lead image over the title, the
facts folded, a bar at the top under Zimi's header (contents, reading settings) that steps
aside with Zimi's header as you read, and a citation as a card in place. On
a desk: the contents in a rail that follows you, the facts beside the text.
The reading settings are the book reader's own sheet; where you were goes to
Saved, as Zimipedia's Continue reading. A mini says what it is. The fixture
is mwoffliner's Parsoid HTML (tests/wiki_fixture.py).

Run: pytest tests/test_wiki_reader.py -v
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from zimi import wiki  # noqa: E402
from tests.kit_wiki_reader import READY, _boot, _from_zimipedia, _q, served  # noqa: E402,F401

FRAME = "() => document.getElementById('reader-frame').contentDocument"










def test_an_article_from_zimipedia_reads_in_its_reader_on_a_phone(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        pg = ctx.new_page()
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            s = _q(
                pg,
                """{ reader: !!d.querySelector('.zimi-reader'), bar: d.querySelector('.zw-bar').getBoundingClientRect().top,
              barH: d.querySelector('.zw-bar').getBoundingClientRect().height, title: d.querySelector('.zimi-reader-title').getBoundingClientRect().top,
              h: w.innerHeight, facts: !!d.querySelector('details.zw-facts table.infobox'), open: d.querySelector('details.zw-facts').open,
              hero: (d.querySelector('.zw-hero img') || {}).getAttribute ? d.querySelector('.zw-hero img').getAttribute('src') : '',
              heroShown: !!(d.querySelector('.zw-hero') && d.querySelector('.zw-hero').getBoundingClientRect().height > 0),
              sub: (d.querySelector('.zw-sub') || {}).textContent, sister: !!d.querySelector('.sistersitebox'),
              zoom: d.body.style.zoom, top: !!d.getElementById('zimi-top') }""",
            )
            assert s["reader"], "Reader View is on for an article from Zimipedia"
            # At the top, under Zimi's header, within a thumb's reach on a
            # curved screen; the article starts below it.
            assert abs(s["bar"]) < 2, "the bar sits at the top on a phone"
            assert s["title"] >= s["barH"], "nothing of the article is under the bar"
            assert s["facts"] and not s["open"], "the infobox is kept, folded"
            assert (
                s["hero"].endswith("I/Einstein_1921.png") and s["heroShown"]
            ), "the lead image over the title"
            assert s["sub"] == "German-born physicist (1879 to 1955)"
            assert not s["top"], "no jump-to-top button: the reader has its own bar"
            # A citation opens in place, with its note.
            mark = fr.locator("p sup.reference a").nth(1)
            # In the middle of the screen, as a reader taps it: at the
            # screen's foot it is under the reader's bar.
            mark.evaluate("e => e.scrollIntoView({ block: 'center' })")
            pg.wait_for_timeout(300)
            y0 = _q(pg, "w.scrollY")
            mark.click()
            pg.wait_for_timeout(300)
            card = _q(
                pg,
                "{ shown: !d.querySelector('.zw-card').hidden, text: d.querySelector('.zw-card').textContent, y: w.scrollY }",
            )
            assert (
                card["shown"]
                and "Source number 2" in card["text"]
                and abs(card["y"] - y0) < 100
            ), "the note, where you are: the page does not jump to the references"
            fr.locator("h1").first.click()
            pg.wait_for_timeout(200)
            assert _q(pg, "d.querySelector('.zw-card').hidden")
            # Contents: a sheet from the bar; a section opens at its heading.
            _q(pg, "w.scrollTo(0, 0)")
            pg.wait_for_timeout(300)
            fr.locator(".zw-cbtn").click()
            pg.wait_for_timeout(300)
            items = _q(
                pg,
                "Array.prototype.map.call(d.querySelectorAll('.zw-toc-sheet .zb-toc-list li'), function(li) { return li.className + ':' + li.textContent; })",
            )
            assert items[1:] == [
                ":Life",
                "zb-sub:Early life",
                ":Relativity",
                ":Legacy",
                # "Other websites" held only the sister-project boxes, which
                # Reader View takes out (the strip carries them): a heading
                # over nothing is not a place to go.
                ":References",
            ], items
            fr.locator('.zw-toc-sheet button[data-k="2"]').click()
            pg.wait_for_timeout(400)
            top = _q(pg, "d.getElementById('Relativity').getBoundingClientRect().top")
            # Just under the bar, which is at the top now.
            assert s["barH"] <= top < s["barH"] + 60, top
            assert (
                _q(pg, "d.querySelector('.zw-cbtn span').textContent") == "Relativity"
            ), "the bar says where you are"
            # Reading on: the bar and Zimi's header stay up, down or up.
            _q(pg, "w.scrollBy(0, 300)")
            pg.wait_for_timeout(400)
            assert not _q(pg, "d.documentElement.classList.contains('zb-away')")
            assert not pg.evaluate(
                "() => document.body.classList.contains('chrome-away')"
            )
            _q(pg, "w.scrollBy(0, -120)")
            pg.wait_for_timeout(400)
            assert not _q(pg, "d.documentElement.classList.contains('zb-away')")
            # The reading settings are the book reader's sheet; bigger type keeps the passage.
            fr.locator(".zw-bar .zb-aa").click()
            pg.wait_for_timeout(300)
            rows = _q(pg, "d.querySelectorAll('.zw-set-sheet .zb-set').length")
            assert rows == 3, "theme, font, size (no layout: that is a book's)"
            fr.locator('.zw-set-sheet [data-size="3"]').click()  # Large
            pg.wait_for_timeout(300)
            assert (
                _q(pg, "d.documentElement.style.getPropertyValue('--zw-size')")
                == "22px"
            )
            assert (
                pg.evaluate(
                    "() => JSON.parse(localStorage.getItem('zimi_wiki_prefs')).size"
                )
                == 22
            )
            assert (
                pg.evaluate("() => localStorage.getItem('zimi_book_prefs')") is None
            ), "a book's settings are its own"
            fr.locator(".zw-set-sheet .zb-x").click()
            # Where you were: a place in Saved, for Zimipedia's Continue reading.
            _q(pg, "w.dispatchEvent(new Event('pagehide'))")
            place = pg.evaluate(
                "() => Saved.position({ zim: 'wikipedia', path: 'Albert_Einstein' })"
            )
            assert (
                place
                and place["app"] == "wiki"
                and place["kind"] == "article"
                and place["where"]["s"]
            ), place
            assert place["title"] == "Albert Einstein"
        finally:
            br.close()


def test_on_a_desk_the_contents_follow_and_the_facts_sit_beside_the_text(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            s = _q(
                pg,
                """{ rail: getComputedStyle(d.querySelector('.zw-rail')).display, open: d.querySelector('details.zw-facts').open,
              facts: d.querySelector('details.zw-facts').getBoundingClientRect().left, text: d.querySelector('.zimi-reader-body').getBoundingClientRect().right,
              hero: d.querySelector('.zw-hero').getBoundingClientRect().height, bar: d.querySelector('.zw-bar').getBoundingClientRect().top,
              wide: d.documentElement.scrollWidth <= w.innerWidth }""",
            )
            assert s["rail"] == "block" and s["open"], s
            assert s["facts"] > s["text"], "the facts sit beside the text, not in it"
            assert s["hero"] == 0, "the lead image is in the facts on a desk"
            assert s["bar"] == 0 and s["wide"], s
            _q(pg, "d.getElementById('Relativity').scrollIntoView()")
            pg.wait_for_timeout(400)
            assert (
                _q(
                    pg,
                    "d.querySelector('.zw-rail [aria-current=\"true\"]').textContent",
                )
                == "Relativity"
            )
        finally:
            br.close()


def test_the_header_offers_nothing_the_readers_bar_already_holds(served):
    """One save, one set of reading settings, one place for the article's
    languages: the reader's bar. Zimi's header keeps what is Zimi's (Saved,
    its own language) and gets its save back when the article is shown as
    the wiki made it."""
    from playwright.sync_api import sync_playwright

    shown = "(id) => { var b = document.getElementById(id); return !!b && b.getBoundingClientRect().width > 0; }"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            assert not pg.evaluate(shown, "library-btn"), "one bookmark: the bar's"
            assert pg.evaluate(shown, "bm-panel-btn"), "Saved is still one tap away"
            pg.click(".topbar-more")
            pg.wait_for_timeout(300)
            assert pg.locator("#tbm-readerview").count() == 1
            assert (
                pg.locator("#topbar-menu .tbm-reader-settings").count() == 0
            ), "the reading settings are the bar's Aa sheet, not a second copy here"
            pg.evaluate("() => _closeTopbarMenu()")
            pg.evaluate("() => toggleLangDropdown({ stopPropagation: function () {} })")
            pg.wait_for_timeout(500)
            assert (
                pg.locator(
                    "#lang-dropdown .ld-interlang, #lang-dropdown .switchable"
                ).count()
                == 0
            ), "the article's languages are the bar's; this menu is Zimi's language"
            pg.evaluate("() => _closeLangDropdown()")
            # The wiki's own page: the header saves again.
            pg.evaluate("() => _readerViewToggle()")
            pg.wait_for_timeout(300)
            assert pg.evaluate(shown, "library-btn")
        finally:
            br.close()


def test_languages_by_qid_land_on_the_same_section_and_sit_side_by_side(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            # No Q-ID and no Simple twin: the switch is not there at all.
            _from_zimipedia(pg, "wikipedia", "Physics")
            pg.wait_for_timeout(800)
            assert _q(pg, "d.querySelector('.zw-lbtn').hidden")
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            pg.wait_for_function(
                "() => !document.getElementById('reader-frame').contentDocument.querySelector('.zw-lbtn').hidden",
                timeout=10000,
            )
            assert (
                _q(pg, "d.querySelector('.zw-lbtn span').textContent") == "2"
            ), "Hebrew, and Simple English as a level"
            # Side by side: Simple English beside the full article.
            fr.locator(".zw-lbtn").click()
            pg.wait_for_timeout(300)
            rows = _q(
                pg,
                "Array.prototype.map.call(d.querySelectorAll('.zw-lang-list .zw-go b'), function(b) { return b.textContent; })",
            )
            assert rows == ["Simple English", "עברית"], rows
            fr.locator(".zw-lang-list .zw-level .zw-side").click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return d.documentElement.classList.contains('zw-split') && d.querySelector('.zw-pane'); }",
                timeout=10000,
            )
            pane = _q(
                pg,
                "{ text: d.querySelector('.zw-pane').textContent, left: d.querySelector('.zw-pane').getBoundingClientRect().left, main: d.querySelector('.zimi-reader-body').getBoundingClientRect().right }",
            )
            assert (
                "He was born in Germany" in pane["text"]
                and pane["left"] >= pane["main"]
            ), pane
            fr.locator(".zw-pane-head button").click()
            assert not _q(pg, "d.documentElement.classList.contains('zw-split')")
            # In another language, from where you were: the section at the same place.
            _q(pg, "w.scrollTo(0, 0)")
            _q(
                pg,
                "w.scrollBy(0, d.getElementById('Relativity').getBoundingClientRect().top - 20)",
            )
            pg.wait_for_timeout(400)
            _q(pg, "w.scrollBy(0, -40)")
            pg.wait_for_timeout(400)
            fr.locator(".zw-lbtn").click()
            pg.wait_for_timeout(300)
            fr.locator(".zw-lang-list li:not(.zw-level) .zw-go").click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return d && d.documentElement && d.documentElement.lang === 'he' && d.querySelector('.zw-bar'); }",
                timeout=15000,
            )
            pg.wait_for_timeout(500)
            here = _q(pg, "d.getElementById('מורשת').getBoundingClientRect().top")
            assert (
                0 <= here < 120
            ), "lands on the section at the same place, not the top"
            # A mini points to the full article once the lookup answers.
            _from_zimipedia(pg, "wikipedia_en", "Albert_Einstein")
            pg.wait_for_function(
                "() => !!document.getElementById('reader-frame').contentDocument.querySelector('.zw-note a')",
                timeout=10000,
            )
            assert (
                _q(pg, "d.querySelector('.zw-note a').getAttribute('href')")
                == "/w/wikipedia/Albert_Einstein"
            )
            assert not _q(
                pg, "d.querySelector('.zw-lbtn').hidden"
            ), "a borrowed Q-ID: the switch works on a mini"
        finally:
            br.close()


@pytest.fixture
def installed_map(served):
    """A map of France and its neighbours in the library for one test, taken out again after (the strip asks the
    server which map holds a place, so it must be a real ZIM, not a row in the page)."""
    from conftest_zim import build_fixture_zim

    path = os.path.join(srv.ZIM_DIR, "osm-test.zim")
    build_fixture_zim(
        path,
        {"Scraper": "maps2zim v0.2.1", "Title": "Test map"},
        files={
            "content/config.json": json.dumps(
                {"boundingBox": [[-5.0, 40.0], [10.0, 55.0]], "maxzoom": 12}
            ).encode()
        },
        main_path="content/config.json",
    )
    srv.load_cache(force=True)
    yield "osm-test"
    os.unlink(path)
    srv.load_cache(force=True)


def test_one_topic_every_wiki_a_strip_after_the_lead(served, installed_map):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            pg.wait_for_function(
                "() => !!document.getElementById('reader-frame').contentDocument.querySelector('.zw-strip')",
                timeout=10000,
            )
            s = _q(
                pg,
                """{ items: Array.prototype.map.call(d.querySelectorAll('.zw-strip a'), function(a) { return a.querySelector('i').textContent + ':' + a.getAttribute('data-path'); }),
              afterLead: d.querySelector('.zw-strip').previousElementSibling.getAttribute('data-mw-section-id') }""",
            )
            assert s["items"] == [
                "Wikiquote:Albert_Einstein",
                "Wikisource:Author:Albert_Einstein",
            ], s
            assert s["afterLead"] == "0", "after the lead, not over the text"
            fr.locator(".zw-strip a").first.click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return /\\/w\\/wikiquote\\/Albert_Einstein/.test(d.location.pathname) && d.querySelector('.zw-bar'); }",
                timeout=15000,
            )
            # A place, with a map of there installed: a way onto the map at it.
            _from_zimipedia(pg, "wikipedia", "Paris")
            pg.wait_for_function(
                "() => !!document.getElementById('reader-frame').contentDocument.querySelector('.zw-strip .zw-map')",
                timeout=10000,
            )
            fr.locator(".zw-strip .zw-map").click()
            pg.wait_for_timeout(300)
            assert pg.evaluate("() => currentArticle.zim") == installed_map
            assert "map=12.00/48.85670/2.35080" in pg.evaluate("() => location.hash")
        finally:
            br.close()


def test_the_strip_offers_the_map_to_get_where_a_place_has_none_installed(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 390, "height": 844})
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Paris")
            pg.wait_for_function(
                "() => !!document.getElementById('reader-frame').contentDocument.querySelector('.zw-strip .zw-map')",
                timeout=20000,
            )
            line = _q(pg, "d.querySelector('.zw-strip .zw-map').textContent")
            assert "France" in line or "Europe" in line, line
            # What is on offer is not a map of somewhere else.
            assert "Japan" not in line and "Asia" not in line, line
            pg.frame_locator("#reader-frame").locator(".zw-strip .zw-map").click()
            pg.wait_for_selector("#mh-sheet .mh-row", timeout=20000)
            rows = pg.evaluate(
                "() => Array.from(document.querySelectorAll('#mh-sheet .mh-row .mh-name')).map(r => r.textContent)"
            )
            assert rows and any("France" in r or "Europe" in r for r in rows), rows
        finally:
            br.close()


def test_diving_in_a_card_for_a_link_a_trail_and_read_next(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        pg = ctx.new_page()
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            # A link asks first: its first sentence, and the way on.
            fr.locator('p a[href="./Physics"]').click()
            pg.wait_for_function(
                "() => { var c = document.getElementById('reader-frame').contentDocument.querySelector('.zw-card .zw-prev-s'); return c && c.textContent.trim(); }",
                timeout=10000,
            )
            s = _q(
                pg,
                "{ title: d.querySelector('.zw-prev-t').textContent, text: d.querySelector('.zw-prev-s').textContent, path: w.location.pathname }",
            )
            assert (
                s["title"] == "Physics"
                and s["text"]
                == "Physics is the science of matter, energy, space and time."
            ), s
            assert s["path"].endswith(
                "/Albert_Einstein"
            ), "the page stays until you choose"
            fr.locator(".zw-prev-go").click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return /\\/Physics$/.test(d.location.pathname) && d.querySelector('.zw-bar'); }",
                timeout=15000,
            )
            pg.wait_for_timeout(300)
            assert _q(
                pg,
                "Array.prototype.map.call(d.querySelectorAll('.zw-trail button, .zw-trail b'), function(x) { return x.textContent; })",
            ) == ["Albert Einstein", "Physics"]
            kept = pg.evaluate(
                "() => JSON.parse(localStorage.getItem('zimi_wiki_trails'))"
            )
            assert [s["path"] for s in kept[0]["items"]] == [
                "Albert_Einstein",
                "Physics",
            ]
            # A second tap on a link follows it; back along the trail cuts it there.
            link = fr.locator('p a[href="./Albert_Einstein"]')
            link.click()
            pg.wait_for_timeout(300)
            link.click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return /\\/Albert_Einstein$/.test(d.location.pathname) && d.querySelector('.zw-bar'); }",
                timeout=15000,
            )
            pg.wait_for_timeout(300)
            assert (
                _q(pg, "d.querySelector('.zw-trail')") is None
            ), "Einstein again: the trail is back to its start"
            # Read next: the lead's links, after the article, their lines when near.
            _q(pg, "d.querySelector('.zw-next').scrollIntoView()")
            pg.wait_for_function(
                "() => { var e = document.getElementById('reader-frame').contentDocument.querySelector('.zw-next em'); return e && e.textContent; }",
                timeout=10000,
            )
            nxt = _q(
                pg,
                "Array.prototype.map.call(d.querySelectorAll('.zw-next b'), function(b) { return b.textContent; })",
            )
            assert nxt == ["Physics", "Energy"], nxt
        finally:
            br.close()


@pytest.mark.parametrize("device", ["desk", "phone"])
def test_read_aloud_is_offered_in_the_more_menu_of_an_article(served, device):
    """While an article is read, the header's reading controls fold into the ... menu on every width: Read aloud is
    there, for an article in Zimipedia's reader as for any other."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        kw = {"viewport": {"width": 1456, "height": 820}} if device == "desk" else dict(pw.devices["iPhone 13"])
        pg = br.new_context(**kw).new_page()
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            assert pg.evaluate("() => _wikiReading"), "the article is in Zimipedia's reader"
            pg.click(".topbar-more")
            pg.wait_for_selector("#tbm-tts", state="visible", timeout=5000)
        finally:
            br.close()


_PNG_1PX = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def test_a_link_cards_picture_shows_only_once_it_has_arrived(served):
    """On a desk, a link's card: a picture that will not load is no box at all, and one still on its way is no
    empty box either; it shows when it lands."""
    import base64

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        # (no service worker: its fetches would pass the routes below by)
        pg = br.new_page(viewport={"width": 1440, "height": 900}, service_workers="block")
        held = []
        pg.route(
            "**/snippet?*",
            lambda r: r.fulfill(
                json={
                    "snippet": "A line about it.",
                    "thumbnail": "/zw-test/gone.png" if "Physics" in r.request.url else "/zw-test/slow.png",
                }
            ),
        )
        pg.route("**/zw-test/gone.png", lambda r: r.fulfill(status=404, body=""))
        pg.route("**/zw-test/slow.png", lambda r: held.append(r))
        img = "() => { var i = document.getElementById('reader-frame').contentDocument.querySelector('.zw-card .zw-prev img'); return i && { hidden: i.hidden, h: i.getBoundingClientRect().height }; }"
        said = "() => { var c = document.getElementById('reader-frame').contentDocument.querySelector('.zw-card .zw-prev-s'); return c && c.textContent.trim(); }"
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            fr.locator('p a[href="./Physics"]').click()
            pg.wait_for_function(said, timeout=10000)
            pg.wait_for_timeout(600)
            assert pg.evaluate(img) == {"hidden": True, "h": 0}, "a picture that will not load leaves no box"
            fr.locator('p a[href="./Energy"]').click()
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument, t = d.querySelector('.zw-card .zw-prev-t'), s = d.querySelector('.zw-card .zw-prev-s'); return t && t.textContent === 'Energy' && s.textContent.trim(); }",
                timeout=10000,
            )
            for _ in range(50):
                if held:
                    break
                pg.wait_for_timeout(100)
            assert held, "the picture was asked for"
            assert pg.evaluate(img)["hidden"], "no empty box while the picture is on its way"
            held[0].fulfill(status=200, content_type="image/png", body=base64.b64decode(_PNG_1PX))
            pg.wait_for_function(
                "() => { var i = document.getElementById('reader-frame').contentDocument.querySelector('.zw-card .zw-prev img'); return i && !i.hidden && i.getBoundingClientRect().height > 0; }",
                timeout=5000,
            )
        finally:
            br.close()


def test_saving_to_reading_lists(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        pg = ctx.new_page()
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            assert (
                pg.evaluate("() => _savedRefOnScreen().app") == "wiki"
            ), "the header's button files it under Zimipedia too"
            fr.locator(".zw-sbtn").click()
            pg.wait_for_timeout(300)
            fr.locator(".zw-save-row").click()
            item = pg.evaluate(
                "() => Saved.get({ zim: 'wikipedia', path: 'Albert_Einstein' })"
            )
            assert (
                item
                and item["app"] == "wiki"
                and item["kind"] == "article"
                and item["title"] == "Albert Einstein"
            ), item
            assert _q(pg, "d.querySelector('.zw-sbtn').classList.contains('on')")
            # A new reading list, the article in it; and Liked.
            fr.locator(".zw-new input").fill("Physicists")
            fr.locator(".zw-new button").click()
            pg.wait_for_timeout(200)
            fr.locator('.zw-lists button[data-list="liked"]').click()
            lists = pg.evaluate(
                "() => Saved.get({ zim: 'wikipedia', path: 'Albert_Einstein' }).lists"
            )
            names = pg.evaluate(
                "(ids) => ids.map(function(id) { var l = Saved.lists().filter(function(x) { return x.id === id; })[0]; return l.builtin ? 'Liked' : l.name; })",
                lists,
            )
            assert sorted(names) == ["Liked", "Physicists"], names
            assert (
                pg.evaluate(
                    "() => Saved.lists({ app: 'wiki' }).filter(function(l) { return l.name === 'Physicists'; })[0].count"
                )
                == 1
            )
            # Taken back out.
            fr.locator(".zw-save-row").click()
            assert (
                pg.evaluate(
                    "() => Saved.has({ zim: 'wikipedia', path: 'Albert_Einstein' })"
                )
                is False
            )
        finally:
            br.close()


def test_today_is_where_you_were_and_the_day_of_every_wiki(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        pg = ctx.new_page()
        fr = pg.frame_locator("#reader-frame")
        page = lambda js: pg.evaluate(
            "() => { var d = document.getElementById('reader-frame').contentDocument; return ("
            + js
            + "); }"
        )  # noqa: E731
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia", "Albert_Einstein")
            # Part way through, then one link further.
            _q(
                pg,
                "w.scrollTo(0, (d.documentElement.scrollHeight - w.innerHeight) * 0.4)",
            )
            pg.wait_for_timeout(500)
            _q(pg, "w.dispatchEvent(new Event('pagehide'))")
            _q(pg, "w.scrollTo(0, 0)")
            fr.locator('p a[href="./Physics"]').click()
            pg.wait_for_timeout(300)
            fr.locator(".zw-prev-go").click()
            pg.wait_for_function(
                "() => /\\/Physics$/.test(document.getElementById('reader-frame').contentDocument.location.pathname)",
                timeout=15000,
            )
            pg.wait_for_timeout(300)
            # Today: the day's article, where you were, the day of the other
            # wikis (worked out in the background), the trail. Eric,
            # 2026-09-29, on the front door alone: "Pretty useless home
            # view... You had better homepage ideas before".
            pg.evaluate("() => openWiki()")
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return d && d.querySelector('#s-continue') && d.querySelector('#s-trails') && d.querySelector('.hero') && d.querySelector('#s-wk .card'); }",
                timeout=20000,
            )
            s = page(
                """{ cont: Array.prototype.map.call(d.querySelectorAll('#s-continue .t'), function(t) { return t.textContent; }),
              prog: d.querySelector('#s-continue .prog i').style.width, href: d.querySelector('#s-continue a').getAttribute('data-path'),
              trail: Array.prototype.map.call(d.querySelectorAll('#s-trails a'), function(a) { return a.textContent; }),
              order: Array.prototype.map.call(d.querySelectorAll('#today [id^="s-"]'), function(s) { return s.id; }),
              kinds: Array.prototype.map.call(d.querySelectorAll('#s-wk .card'), function(c) { return c.className; }) }"""
            )
            assert s["cont"] == ["Albert Einstein"] and s["prog"] not in ("", "0%"), s
            assert s["href"].startswith(
                "Albert_Einstein#"
            ), "back in at the section you were in"
            assert s["trail"] == ["Albert Einstein", "Physics"], s
            assert s["order"][:2] == ["s-hero", "s-continue"], s["order"]
            assert "s-trails" in s["order"], s["order"]
            # One card from each other wiki of the language, as what it is.
            assert "card word" in s["kinds"] and "card quote" in s["kinds"], s["kinds"]
            # A trail's step goes back in, with the trail as it was.
            pg.frame_locator("#reader-frame").locator("#s-trails a").nth(1).click()
            pg.wait_for_function(READY, timeout=15000)
            pg.wait_for_timeout(300)
            assert _q(
                pg,
                "Array.prototype.map.call(d.querySelectorAll('.zw-trail button, .zw-trail b'), function(x) { return x.textContent; })",
            ) == ["Albert Einstein", "Physics"]
        finally:
            br.close()


def test_the_wikis_lead_the_row_and_the_language_is_one_chip_at_its_end(served):
    """Eric, 2026-09-29: "maybe language can be shorter and flip it to be
    first filter on zims then languages". One row on a phone: the wikis,
    which scroll, then the language as a short chip that stays on screen and
    opens the list; choosing Hebrew turns the page right to left."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        pg = ctx.new_page()
        fr = pg.frame_locator("#reader-frame")
        try:
            _boot(pg, served)
            pg.evaluate("() => openWiki()")
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return d && d.querySelector('#lang-btn') && d.querySelector('#pills .chip'); }",
                timeout=20000,
            )
            row = _q(
                pg,
                """(function() { var r = function(e) { var b = e.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom }; };
                  return { pills: r(d.getElementById('pills')), lang: r(d.getElementById('lang-btn')), text: d.getElementById('lang-btn').textContent,
                    vw: d.documentElement.clientWidth, sw: d.documentElement.scrollWidth, rows: d.querySelectorAll('.chips').length }; })()""",
            )
            assert row["text"] == "EN" and row["rows"] == 1, row
            assert (
                row["lang"]["t"] < row["pills"]["b"]
                and row["pills"]["r"] <= row["lang"]["l"] + 1
            ), row
            assert row["lang"]["r"] <= row["vw"] and row["sw"] <= row["vw"], row
            fr.locator("#lang-btn").click()
            items = fr.locator("#lang-menu [role=menuitemradio]")
            assert items.count() == 2
            fr.locator('#lang-menu [lang="he"]').click()
            # Zimi's language follows (Eric, 2026-10-02), and the page opens
            # again in it.
            pg.wait_for_function(
                "() => _currentLang === 'he' && document.documentElement.dir === 'rtl'",
                timeout=10000,
            )
            pg.wait_for_function(
                "() => { var d = document.getElementById('reader-frame').contentDocument; return d && d.readyState === 'complete' && d.getElementById('lang-btn') && d.getElementById('lang-btn').textContent === 'HE'; }",
                timeout=20000,
            )
            pg.wait_for_timeout(300)
            got = _q(
                pg,
                "({ dir: d.documentElement.dir, text: d.getElementById('lang-btn').textContent, open: !!d.getElementById('lang-menu') })",
            )
            assert got == {"dir": "rtl", "text": "HE", "open": False}, got
            # In right to left the chip sits at the row's left end (Hebrew has one
            # wiki here, so no pills: the chip is the row).
            lr = _q(
                pg,
                "(function() { var l = d.getElementById('lang-btn').getBoundingClientRect(); return l.left >= 0 && l.right < d.documentElement.clientWidth / 2; })()",
            )
            assert lr
        finally:
            br.close()


def test_a_search_result_from_a_wiki_opens_in_zimipedias_reader(served):
    """Eric, 2026-09-29: a search result from a wiki opens in Zimipedia's
    reader (saving, highlights, languages), not the raw page; Settings >
    Reading can say otherwise. On the way, Zimipedia's globe in the
    breadcrumb is a line mark like the other apps' (it rendered as a dark
    disc on the light header)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(**pw.devices["iPhone 13"])
        try:
            pg = ctx.new_page()
            _boot(pg, served)
            pg.evaluate("() => openWiki()")
            pg.wait_for_timeout(800)
            assert (
                pg.evaluate(
                    "() => getComputedStyle(document.querySelector('#bc-icon circle')).fill"
                )
                == "none"
            )
            for on in (True, False):
                # A fresh page each time: Reader View stays on, once on, for
                # the tab's next articles.
                pg.close()
                pg = ctx.new_page()
                _boot(pg, served)
                pg.evaluate("(on) => _setOpenInApps(on)", on)
                pg.fill("#q", "Albert Einstein")
                pg.press("#q", "Enter")
                hit = 'a.result[data-zim="wikipedia"][data-path="Albert_Einstein"]'
                pg.wait_for_selector(hit, timeout=15000)
                pg.click(hit)
                pg.wait_for_function(
                    "() => { var d = document.getElementById('reader-frame').contentDocument; return d && /Albert_Einstein$/.test(d.location.pathname) && d.readyState === 'complete'; }",
                    timeout=15000,
                )
                pg.wait_for_timeout(800)
                bar = _q(pg, "!!d.querySelector('.zw-bar')")
                assert (
                    bar is on
                ), "Zimipedia's reader when the setting is on, the ZIM's page when off"
                if on:
                    # The reader's bar at the top, under Zimi's header.
                    assert (
                        abs(
                            _q(
                                pg,
                                "d.querySelector('.zw-bar').getBoundingClientRect().top",
                            )
                        )
                        < 2
                    )
        finally:
            br.close()


def test_the_background_pass_works_out_every_part_today_shows(library):
    import datetime

    day = datetime.date.today().strftime("%Y%m%d")
    names = [w["name"] for w in wiki.wikis()]
    wiki._warm(day, names)
    # Every part the page shows is kept before a page asks: opening Today
    # reads nothing.
    assert (
        wiki._pick_cache and wiki._otd_cache and wiki._extra_cache and wiki._front_cache
    )
    home = wiki.home(day, "en")
    assert home["otd"].get("wikipedia") is not None
    assert not wiki._warming, "a warm day starts no second pass"
    got = wiki.today(day, ["wikipedia"], ["picks"])
    assert set(got) == {"picks", "failed"} and got["picks"]["wikipedia"]["path"]
    assert set(wiki.today(day, ["wikipedia"])) == {
        "picks",
        "otd",
        "extras",
        "front",
        "failed",
    }


def test_a_right_to_left_article_and_a_mini(served):
    from playwright.sync_api import sync_playwright

    import wiki_fixture

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        try:
            _boot(pg, served)
            _from_zimipedia(pg, "wikipedia_he", wiki_fixture.HE_TITLE)
            s = _q(
                pg,
                """{ dir: d.querySelector('.zimi-reader').getAttribute('dir'), lang: d.querySelector('.zimi-reader').getAttribute('lang'),
              rail: d.querySelector('.zw-rail').getBoundingClientRect().left, text: d.querySelector('.zimi-reader-body').getBoundingClientRect().right }""",
            )
            assert s["dir"] == "rtl" and s["lang"] == "he"
            assert s["rail"] > s["text"], "the contents stand on the article's own side"
            # A mini says what it is, and a citation whose note it lacks says why.
            _from_zimipedia(pg, "wikipedia_en", "Albert_Einstein")
            note = _q(pg, "(d.querySelector('.zw-note') || {}).textContent || ''")
            assert "mini build" in note
            pg.frame_locator("#reader-frame").locator("p sup.reference a").first.click()
            pg.wait_for_timeout(300)
            assert "introduction only" in _q(
                pg, "d.querySelector('.zw-card').textContent"
            )
        finally:
            br.close()


# ── the lookup beside an article: languages, level, a mini's full build, the topic ──


@pytest.fixture
def library(tmp_path, monkeypatch):
    import wiki_fixture

    zdir = str(tmp_path / "zims")
    wiki_fixture.build_library(zdir)
    monkeypatch.setattr(srv, "ZIM_DIR", zdir)
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    wiki._reset_for_tests()
    srv.load_cache(force=True)
    wiki_fixture.index_wikipedias()
    yield


def test_an_article_knows_its_languages_its_simple_twin_and_its_sister_pages(library):
    got = wiki.article("wikipedia", "Albert_Einstein")
    assert got["qid"] == "Q937" and got["flavour"] == "maxi"
    assert [(lg["lang"], lg["zim"]) for lg in got["languages"]] == [
        ("he", "wikipedia_he")
    ]
    assert got["level"] == {
        "zim": "wikipedia_en_simple",
        "path": "Albert_Einstein",
        "title": "Albert Einstein",
        "simple": True,
    }
    assert got["full"] is None
    # Its own sister links name the pages: Wikisource's author page included.
    assert {t["project"]: t["path"] for t in got["topic"]} == {
        "wikiquote": "Albert_Einstein",
        "wikisource": "Author:Albert_Einstein",
    }


def test_a_mini_borrows_its_qid_and_points_to_the_full_article(library):
    from zimi import interlang

    got = wiki.article("wikipedia_en", "Albert_Einstein")
    assert got["flavour"] == "mini"
    assert got["qid"] == "Q937", "the same page of a fuller build of the language"
    assert [lg["lang"] for lg in got["languages"]] == [
        "he"
    ], "so the language switch still works"
    assert got["full"] == {
        "zim": "wikipedia",
        "path": "Albert_Einstein",
        "title": "Albert Einstein",
    }
    # Borrowed for the answer, never kept as the mini's own on disk.
    assert interlang._qid_lookup("wikipedia_en", "Albert_Einstein") is None


@pytest.fixture
def lenders(tmp_path, monkeypatch):
    """A mini whose pages the fuller builds of English cannot vouch for: in
    the maxi "Mercury" is a redirect to the planet, and only Simple English
    has "Venus". Hebrew has both planets, so a wrong ID shows as a language."""
    import wiki_fixture as wf
    from libzim.writer import Creator

    def planet(title, qid, lang="en"):
        # Long enough to be read for its ID (interlang reads 2 kB and more).
        body = "<p><b>%s</b> is a planet.</p>" % title + ("<p>%s</p>" % wf.FILLER) * 3
        auth = (
            '<div class="navbox authority-control"><a href="https://www.wikidata.org/wiki/%s#identifiers">Wikidata</a></div>'
            % qid
        )
        return wf.page(title, body + auth, lang=lang)

    def mini(title):
        return wf.page(title, "<p><b>%s</b> is a name. %s</p>" % (title, wf.FILLER))

    H = "text/html"
    zdir = str(tmp_path / "zims")
    os.makedirs(zdir)
    maxi = os.path.join(zdir, "wikipedia_en_all_maxi_2026-08.zim")
    with Creator(maxi).config_indexing(True, "eng") as cr:
        cr.set_mainpath("Main_Page")
        cr.add_item(wf._Page("Main_Page", "Main Page", wf.MAIN))
        cr.add_item(
            wf._Page("Mercury_(planet)", "Mercury (planet)", planet("Mercury", "Q308"))
        )
        cr.add_redirection("Mercury", "Mercury", "Mercury_(planet)", {})
        for k, v in {
            "Scraper": wf.MW,
            "Name": "wikipedia_en_all",
            "Language": "eng",
            "Title": "Wikipedia",
        }.items():
            cr.add_metadata(k, v)
    wf._zim(
        os.path.join(zdir, "wikipedia_en_top_mini_2026-09.zim"),
        "wikipedia_en_top",
        "eng",
        "Best of Wikipedia",
        [
            ("Main_Page", "Main Page", wf.MAIN, H),
            ("Mercury", "Mercury", mini("Mercury"), H),
            ("Venus", "Venus", mini("Venus"), H),
        ],
        "Main_Page",
    )
    wf._zim(
        os.path.join(zdir, "wikipedia_en_simple_all_nopic_2026-05.zim"),
        "wikipedia_en_simple_all",
        "eng",
        "Simple English Wikipedia",
        [
            ("Main_Page", "Main Page", wf.MAIN, H),
            ("Venus", "Venus", planet("Venus", "Q313"), H),
        ],
        "Main_Page",
    )
    wf._zim(
        os.path.join(zdir, "wikipedia_he_all_nopic_2026-04.zim"),
        "wikipedia_he_all",
        "heb",
        "ויקיפדיה",
        [
            ("Main_Page", "Main Page", wf.MAIN, H),
            ("כוכב_חמה", "כוכב חמה", planet("כוכב חמה", "Q308", "he"), H),
            ("נוגה", "נוגה", planet("נוגה", "Q313", "he"), H),
        ],
        "Main_Page",
    )
    monkeypatch.setattr(srv, "ZIM_DIR", zdir)
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    wiki._reset_for_tests()
    srv.load_cache(force=True)
    wf.index_wikipedias()
    yield


def test_a_mini_borrows_no_qid_from_a_redirect_or_from_simple_english(lenders):
    from zimi import interlang

    # The maxi's "Mercury" is a redirect: its page is the planet, which the
    # mini's "Mercury" (a name) is not.
    got = wiki.article("wikipedia_en", "Mercury")
    assert got["qid"] == "" and got["languages"] == [], got
    # Simple English holds "Venus", English does not: another wiki's page.
    got = wiki.article("wikipedia_en", "Venus")
    assert got["qid"] == "" and got["languages"] == [], got
    for path in ("Mercury", "Venus"):
        assert interlang._qid_lookup("wikipedia_en", path) is None, path


def test_the_shell_asks_for_the_languages_only(library):
    got = wiki.article("wikipedia", "Albert_Einstein", languages_only=True)
    assert got == {
        "qid": "Q937",
        "flavour": "maxi",
        "languages": wiki.article("wikipedia", "Albert_Einstein")["languages"],
    }
    assert [lg["lang"] for lg in got["languages"]] == ["he"]
    mini = wiki.article("wikipedia_en", "Albert_Einstein", languages_only=True)
    assert mini["qid"] == "Q937" and [lg["lang"] for lg in mini["languages"]] == ["he"]


def test_the_languages_only_ask_reads_no_article_and_holds_the_lock_per_read(
    library, monkeypatch
):
    # Nothing for level, full build or topic strip: no sister wiki is opened,
    # and the article's HTML is never read for its sister links.
    opened, holds = [], []
    real = wiki._archive
    monkeypatch.setattr(wiki, "_archive", lambda n: opened.append(n) or real(n))
    got = wiki.article("wikipedia", "Albert_Einstein", languages_only=True)
    assert got["languages"] and opened == ["wikipedia"], opened

    class Counted:
        def __init__(self, inner):
            self.inner = inner

        def __enter__(self):
            self.inner.acquire()
            holds.append(1)

        def __exit__(self, *a):
            self.inner.release()

    monkeypatch.setattr(srv, "_zim_lock", Counted(srv._zim_lock))
    wiki.article("wikipedia", "Albert_Einstein", languages_only=True)
    few = len(holds)
    holds.clear()
    wiki.article("wikipedia", "Albert_Einstein")
    assert few < len(holds), (few, len(holds))


def test_the_article_route_rides_the_content_bucket_and_answers_languages_only():
    from zimi import http

    assert http._rate_class("/wiki/article") == (True, True)
    assert http._rate_class("/snippet") == (True, True)
    assert http._rate_class("/wiki/home") == (True, False)


def test_simple_english_is_a_reading_level_not_a_language(library):
    import wiki_fixture

    got = wiki.article("wikipedia_en_simple", "Albert_Einstein")
    assert got["level"]["zim"] == "wikipedia" and got["level"]["simple"] is False
    # From Hebrew, English is the full English Wikipedia, never Simple.
    he = wiki.article("wikipedia_he", wiki_fixture.HE_TITLE)
    assert [(lg["lang"], lg["zim"]) for lg in he["languages"]] == [("en", "wikipedia")]


def test_a_word_is_found_in_the_dictionary_in_lower_case(library):
    got = wiki.article("wikipedia", "Physics")
    assert got["qid"] == "" and got["languages"] == [] and got["level"] is None
    assert [(t["project"], t["path"]) for t in got["topic"]] == [
        ("wiktionary", "physics")
    ]
    assert wiki.article("wikipedia", "No_such_page") is None
    assert wiki.article("not_a_wiki", "Albert_Einstein") is None


def test_the_word_a_card_shows_is_the_one_said_ahead(monkeypatch):
    """Discover asks for its own day and language; the word it is given is said by the server's voice, that word and
    no other: not a guess at the server's day, not another Wiktionary's, not a Wikipedia's pick."""
    from zimi import voices

    said = []
    monkeypatch.setattr(
        voices, "say_ahead", lambda text, lang: said.append((text, lang)) or True
    )
    monkeypatch.setattr(
        srv,
        "_zim_list_cache",
        [
            {"name": "wiktionary_en_simple_all", "project": "wiktionary", "language": "eng"},
            {"name": "wikipedia_en_all", "project": "wikipedia", "language": "eng"},
        ],
    )
    wiki.say_card_ahead({"zim": "wikipedia_en_all", "title": "Physics"})
    wiki.say_card_ahead({"zim": "no_such_zim", "title": "x"})
    wiki.say_card_ahead(None)
    wiki.say_card_ahead({"zim": "wiktionary_en_simple_all", "title": "thereabouts"})
    for t in [t for t in threading.enumerate() if t.name == "word-say-ahead"]:
        t.join(5)
    assert said == [("thereabouts", "en")]


def test_no_word_is_said_ahead_while_the_day_is_worked_out(monkeypatch):
    """The midnight pass works out each wiki's day and says nothing: what is said is what a page was shown."""
    from zimi import voices

    monkeypatch.setattr(
        voices, "say_ahead", lambda *a: (_ for _ in ()).throw(AssertionError(a))
    )
    monkeypatch.setattr(wiki, "_day_of", lambda name, day: None)
    monkeypatch.setattr(wiki, "words", lambda name, day: [])
    wiki._warm("20261022", ["wiktionary_en_simple_all"])
