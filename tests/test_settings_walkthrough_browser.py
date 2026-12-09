"""Settings fixes from the 1.16.2 walkthrough, each in a real browser against a real server (nothing is fetched).

- Languages: Show languages has All and None like the Apps chooser; None keeps Zimi's own language.
- Preferences: Customize categories' button sits on the section's rhythm.
- Voices: one plain line explains Natural against Clear; accents sit quietly under the language's name;
  turning Speaking off asks the server to drop its voice cache.
- Server: the upload restriction shows with the nightly window with or without BitTorrent; hot ZIMs go largest
  first with their sizes; the Debug log is a section like its neighbours; the private-address line is calm.
- Offline readiness: the settings under the list have a header and no environment variable name; the progress bar
  starts where the text does; Get everything fits a phone; Scanned PDFs offers no Get while reading is off; the
  first-run step shows the same list.

Run: pytest tests/test_settings_walkthrough_browser.py -v
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
from tests.test_offline_panel_browser import MB, Fake, _addon, _item, base  # noqa: E402,F401

DESKTOP = {"width": 1280, "height": 900}


def _page(pw, base, viewport, section, routes=None, scheme="dark"):
    br = pw.chromium.launch()
    pg = br.new_context(viewport=viewport, color_scheme=scheme, service_workers="block").new_page()
    for pattern, handler in (routes or {}).items():
        pg.route(pattern, handler)
    pg.goto(base + "/")
    pg.wait_for_selector("#q")
    pg.evaluate("() => { var o = document.getElementById('setup-overlay'); if (o) o.remove(); }")
    pg.evaluate("(s) => enterManage(null, s)", section)
    return br, pg


def _json(body, status=200):
    def handle(route):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    return handle


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_show_languages_has_all_and_none(base, viewport):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "languages")
        pg.wait_for_selector("#ms-lang-fold:not([hidden])")
        pg.click("#ms-lang-fold")
        pg.wait_for_selector("#ms-lang-all")
        labels = pg.evaluate("() => [...document.querySelectorAll('#ms-lang-all button')].map(b => b.textContent.trim())")
        assert labels == ["All", "None"]
        pg.click("#ms-lang-all button:nth-child(2)")
        checked = pg.evaluate("() => [...document.querySelectorAll('.lang-pick.mine')].map(r => r.dataset.lang)")
        assert checked == ["en"]  # Zimi's own language stays
        pg.click("#ms-lang-all button:nth-child(1)")
        assert pg.evaluate("() => document.querySelectorAll('.lang-pick.mine').length") == pg.evaluate(
            "() => _AVAILABLE_LANGS.length"
        )
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_customize_categories_button_keeps_its_distance(base, viewport):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "preferences")
        pg.wait_for_selector(".ms-reorder-toggle", state="attached")
        gap = pg.evaluate(
            """() => { var b = document.querySelector('.ms-reorder-toggle'), h = b.previousElementSibling;
                 return b.getBoundingClientRect().top - h.getBoundingClientRect().bottom; }"""
        )
        assert 10 <= gap <= 14, gap  # one --sp-3 under its hint
        br.close()


# What the server says when an admin has neither Natural nor Clear yet: both are offered to fetch.
_VOICES_ROUTE = {
    "**/dictionary/voices*": _json(
        {
            "can_change": True,
            "setting": {"mode": "ask", "choices": ["ask", "auto", "never"]},
            "langs": [{"lang": "en", "engines": [], "regions": [], "piper": {"tag": "x", "bytes": 20e6, "newer": False}}],
            "voices": [{"tag": "nat", "langs": ["en"], "installed": False, "runnable": True, "bytes": 90e6}],
            "tags": [
                {
                    "tag": "en-US", "lang": "en", "region": "US", "pick": None, "saying": None,
                    "voices": [
                        {"id": "piper:x", "name": "X", "accent": None, "kind": "piper", "here": False, "bytes": 20e6, "license": "", "credit": "", "credit_required": False, "sample": None},
                        {"id": "kokoro:y", "name": "Y", "accent": None, "kind": "kokoro", "here": False, "bytes": 90e6, "license": "", "credit": "", "credit_required": False, "sample": None},
                    ],
                }
            ],
            "cache": None,
        }
    )
}


def test_a_browsers_speaking_switch_leaves_the_server_cache_and_the_voices_list_stays(base):
    from playwright.sync_api import sync_playwright

    posts = []

    def cache_action(route):
        posts.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body='{"status":"cleared"}')

    with sync_playwright() as pw:
        br, pg = _page(pw, base, PHONE, "languages", {**_VOICES_ROUTE, "**/manage/cache-action": cache_action})
        pg.wait_for_selector(".vp-item")
        # a browser's own switch is its own: nothing is asked of the server, admin or not
        pg.evaluate("() => { _setSpeaking(false); }")
        pg.wait_for_timeout(300)
        assert posts == []
        pg.evaluate("() => { _setSpeaking(true); _renderVoicePrefs(); }")
        pg.wait_for_selector(".vp-item")
        # the server's switch says what it also does
        hint = pg.evaluate("() => document.getElementById(_VOICES_MODE_ID).parentElement.nextElementSibling.textContent")
        assert "clears the cache of spoken audio" in hint, hint
        br.close()


@pytest.mark.parametrize("lang", ["en", "ar", "de", "es", "fr", "he", "hi", "pt", "ru", "zh"])
def test_no_string_shows_the_raw_offline_variable_name(lang):
    path = os.path.join(os.path.dirname(HERE), "zimi", "static", "i18n", lang + ".json")
    with open(path, encoding="utf8") as f:
        strings = json.load(f)
    assert "ZIMI_OFFLINE" not in strings["alm_earth_sat_offline"]


def _server_routes(upload=True, bt=False):
    sched = {
        "enabled": True, "locked": False, "start": "01:00", "end": "05:00", "in_window": False,
        "upload_restrict": upload, "upload_trickle_kb": 50, "upload_throttled": False,
        "download_kb": 0, "max_active_downloads": 4,
    }
    return {
        "**/manage/download-schedule": _json(sched),
        "**/manage/debuglog": _json({"on": False, "env_locked": False}),
    }


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_server_pane_upload_row_hot_zims_debug_log(base, viewport):
    from playwright.sync_api import sync_playwright

    zims = [
        {"name": "small_en", "title": "Small", "size_gb": 0.2},
        {"name": "huge_en", "title": "Huge", "size_gb": 95.0},
        {"name": "mid_en", "title": "Middle", "size_gb": 4.5},
    ]
    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "server", _server_routes())
        pg.wait_for_selector("#ms-dl-schedule .ms-dl-window", timeout=30000)
        # BitTorrent off: the upload restriction still shows with the window
        pg.evaluate("() => document.getElementById('ms-pane').classList.add('ms-bt-off')")
        assert pg.is_visible("#ms-dl-schedule .ms-dl-upload")
        # the Debug log: a header, then a switch row in the same card the others use
        pg.wait_for_selector("#ms-debuglog .ms-section-label")
        assert pg.text_content("#ms-debuglog .ms-section-label") == "Debug log"
        assert pg.is_visible("#ms-debuglog .share-rows .set-row #ms-debuglog-switch", strict=False) or pg.evaluate(
            "() => !!document.querySelector('#ms-debuglog .share-rows .set-row #ms-debuglog-switch')"
        )
        left = pg.evaluate(
            """() => [document.querySelector('#ms-debuglog .ms-section-label'), document.querySelector('#ms-debuglog .share-rows')]
                 .map(e => Math.round(e.getBoundingClientRect().left))"""
        )
        assert left[0] == left[1]
        # hot ZIMs: largest first, each with its size. The pane's own render fetches the real list; let it finish first,
        # or it lands after ours and replaces the rows.
        pg.wait_for_function("() => (document.getElementById('ms-hot-zims') || {childElementCount: 0}).childElementCount > 0")
        pg.evaluate("(z) => { _fetchList = async () => z; _hotZimsForceShow = true; _renderHotZimsSection(); }", zims)
        pg.wait_for_selector("#ms-hot-zims .hot-zims-row")
        rows = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-hot-zims .hot-zims-row')].map(r => [r.querySelector('.hot-zims-id').textContent,
                 r.querySelector('.hot-zims-size').textContent])"""
        )
        assert rows == [["huge_en", "95 GB"], ["mid_en", "4.5 GB"], ["small_en", "200 MB"]], rows
        br.close()


def test_private_address_line_is_calm_and_said_once(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, DESKTOP, "preferences")
        pg.wait_for_selector("#ms-apps-wrap", state="attached")
        text = pg.evaluate("() => t('creator_private_locked_open')")
        assert "anyone could use captures" not in text
        assert text.startswith("Stays off")
        br.close()


# ---- Offline readiness: the pieces under the list ----


def _ocr(mode="ask"):
    return {"supported": True, "mode": mode, "locked": False, "env": "ZIMI_OCR", "choices": ["ask", "auto", "never"],
            "running": "", "queued": [], "scans": 0, "pending": 0, "error": ""}


def _offline_routes(fake, ocr_mode="ask"):
    return {
        "**/manage/offline-ready*": fake.handle_offline,
        "**/manage/addons": fake.handle_addons,
        "**/manage/ocr": _json(_ocr(ocr_mode)),
    }


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_settings_under_the_list_have_a_header_and_no_variable_name(base, viewport):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "library", _offline_routes(fake))
        pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
        pg.evaluate("() => { document.querySelector('.offline-fold').open = true; }")
        pg.wait_for_selector("#ms-addons .offline-settings .offline-head-title", timeout=30000)
        assert pg.text_content("#ms-addons .offline-head-title") == "Fetching and reading"
        rows = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-addons .offline-set-row')].map(r => ({
                 title: r.querySelector('.share-row-title').textContent.trim(),
                 desc: r.querySelector('.share-row-desc').textContent.trim(),
                 choices: [...r.querySelectorAll('.app-theme-btn')].map(b => b.textContent.trim()) }))"""
        )
        assert [r["title"] for r in rows] == ["Get add-ons", "Read scanned PDFs"]
        assert all(r["desc"] and r["choices"] == ["Ask first", "Automatically", "Never"] for r in rows)
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        # offline says what it says in words: no environment variable's name
        assert "ZIMI_OFFLINE" not in pg.evaluate("() => t('net_offline')")
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_progress_bar_starts_where_the_text_does_and_get_everything_fits(base, viewport):
    from playwright.sync_api import sync_playwright

    live = {"busy": True, "done": 40, "total": 100, "step": ""}
    fake = Fake([_addon("ocr", "read", size=120 * MB, **live), _item("voices", "listen", size=63 * MB, lang="en", engine=None, have_langs=[]),
                 _item("almanac_hd", "sky", size=800 * MB)])
    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "library", _offline_routes(fake))
        pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
        pg.evaluate("() => { document.querySelector('.offline-fold').open = true; }")
        pg.wait_for_selector("[data-addon=ocr][data-state=downloading]", timeout=30000)
        geo = pg.evaluate(
            """() => { var r = document.querySelector('[data-addon=ocr]'), bar = r.querySelector('.addon-bar').getBoundingClientRect(),
                 text = r.querySelector('.share-row-text').getBoundingClientRect(), row = r.getBoundingClientRect();
                 return { bar: bar.left, text: text.left, barRight: bar.right, rowRight: row.right }; }"""
        )
        assert abs(geo["bar"] - geo["text"]) <= 1, geo
        assert geo["barRight"] <= geo["rowRight"] + 0.5, geo
        # the longest label Get everything takes: a piece's name and its place in the queue
        pg.evaluate(
            """() => { _offlineGetting = 'Maps for where you are (2/5)'; _offlinePaint(); }"""
        )
        btn = pg.evaluate(
            """() => { var b = document.querySelector('#offline-get-all'), r = b.getBoundingClientRect();
                 return { left: r.left, right: r.right, clipped: b.scrollWidth > b.clientWidth, h: r.height }; }"""
        )
        assert btn["left"] >= 0 and btn["right"] <= pg.evaluate("() => innerWidth")
        assert not btn["clipped"], btn
        br.close()


def test_scanned_pdfs_offers_no_get_while_reading_is_off(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _page(pw, base, PHONE, "library", _offline_routes(fake, ocr_mode="never"))
        pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
        pg.evaluate("() => { document.querySelector('.offline-fold').open = true; }")
        pg.wait_for_selector("[data-addon=ocr]", timeout=30000)
        pg.wait_for_function("() => document.querySelector('[data-addon=ocr] .addon-state').textContent.includes('off')")
        assert pg.evaluate("() => document.querySelectorAll('[data-addon=ocr] button').length") == 0
        # and it is not in what Get everything fetches (voices, Almanac HD and the browser are)
        total = pg.evaluate("(n) => fmtBytes(n)", (63 + 800 + 300) * MB)
        assert pg.inner_text("#offline-get-all") == "Get everything (%s)" % total
        br.close()


def test_scanned_pdfs_offers_get_again_once_reading_is_on(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    mode = {"v": "never"}

    def ocr(route):
        if route.request.method == "POST":
            mode["v"] = json.loads(route.request.post_data or "{}").get("mode", mode["v"])
        route.fulfill(status=200, content_type="application/json", body=json.dumps(_ocr(mode["v"])))

    routes = _offline_routes(fake)
    routes["**/manage/ocr"] = ocr
    with sync_playwright() as pw:
        br, pg = _page(pw, base, PHONE, "library", routes)
        pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
        pg.evaluate("() => { document.querySelector('.offline-fold').open = true; }")
        pg.wait_for_selector("#ocr-mode", timeout=30000)
        pg.wait_for_function("() => document.querySelectorAll('[data-addon=ocr] button').length === 0")
        pg.click("#ocr-mode .app-theme-btn:nth-child(1)")
        pg.wait_for_function("() => document.querySelectorAll('[data-addon=ocr] button').length === 1")
        br.close()


def test_first_run_step_lists_the_pieces_and_fits_a_phone(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _page(pw, base, PHONE, "library", _offline_routes(fake))
        pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
        pg.evaluate("() => document.body.insertAdjacentHTML('beforeend', '<div id=\"setup-overlay\"><div id=\"setup-card\"></div></div>')")
        pg.evaluate("() => _openAddonsStep()")
        pg.wait_for_selector("#setup-addons .offline-row", timeout=30000)
        assert pg.text_content("#setup-card h2") == "Offline Readiness"
        assert pg.evaluate("() => document.querySelectorAll('#setup-addons .offline-row').length") >= 5
        get = pg.evaluate(
            """() => { var b = document.querySelector('#setup-addons #offline-get-all').getBoundingClientRect();
                 return [b.left, b.right, innerWidth]; }"""
        )
        assert get[0] >= 0 and get[1] <= get[2]
        # the same bar rule inside the card: it starts at the text
        gap = pg.evaluate(
            """() => { var r = document.querySelector('#setup-addons .offline-row');
                 return r.querySelector('.addon-bar').getBoundingClientRect().left - r.querySelector('.share-row-text').getBoundingClientRect().left; }"""
        )
        assert abs(gap) <= 1, gap
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_server_pane_puts_the_debug_log_right_above_the_environment(base, viewport):
    """The two folds sit next to each other: Debug log, then Environment, with nothing between them."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "server", _server_routes())
        pg.wait_for_selector("#ms-debuglog .ms-section-label")
        pg.wait_for_selector("#ms-env")
        got = pg.evaluate(
            """() => { var log = document.getElementById('ms-debuglog'), env = document.getElementById('ms-env');
          var after = !!(log.compareDocumentPosition(env) & Node.DOCUMENT_POSITION_FOLLOWING);
          var between = []; for (var n = log.nextElementSibling; n && !n.contains(env); n = n.nextElementSibling) between.push(n.className || n.id || n.tagName);
          var label = env.previousElementSibling;
          return { after: after, between: between, label: label && label.textContent }; }"""
        )
        assert got["after"], got
        # Only the rule between the two sections, then the Environment header that directly heads it.
        assert got["label"] == "Environment" and len(got["between"]) <= 2, got
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_language_boxes_are_ticked_the_locked_one_says_why_and_all_none_sit_below(base, viewport):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, viewport, "languages")
        pg.wait_for_selector("#ms-lang-fold:not([hidden])")
        pg.click("#ms-lang-fold")
        pg.wait_for_selector("#ms-lang-all")
        pg.click("#ms-lang-all button:nth-child(2)")  # None: only Zimi's own is on
        pg.wait_for_selector(".lang-pick.mine")
        info = pg.evaluate(
            """() => {
              const rows = [...document.querySelectorAll('.lang-pick')];
              const on = rows.filter(r => r.classList.contains('mine'));
              const tick = r => { const s = r.querySelector('.zk-check svg'); if (!s) return null;
                const b = getComputedStyle(r.querySelector('.zk-check')).backgroundColor;
                return { stroke: getComputedStyle(s.querySelector('path')).stroke, fill: b }; };
              const head = document.getElementById('ms-lang-all').getBoundingClientRect();
              const last = rows[rows.length - 1].getBoundingClientRect();
              return { on: on.map(r => r.dataset.lang), ticks: on.map(tick),
                       why: on.map(r => (r.querySelector('.lang-why') || {}).textContent || ''),
                       others: rows.filter(r => !r.classList.contains('mine')).every(r => !r.querySelector('svg')),
                       headBelow: head.top >= last.bottom - 1 };
            }"""
        )
        assert info["on"] == ["en"]
        # a checked box carries a tick that is not the box's own colour
        assert info["ticks"][0] and info["ticks"][0]["stroke"] != info["ticks"][0]["fill"], info
        assert info["why"] == ["Zimi's language"]
        assert info["others"] and info["headBelow"], info
        br.close()


def test_every_checkbox_is_drawn_by_the_one_style(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, base, DESKTOP, "languages")
        pg.wait_for_selector("#ms-lang-fold")
        look = pg.evaluate(
            """() => {
              const host = document.createElement('div');
              host.innerHTML = '<label class="ms-allow-row"><input type="checkbox" checked></label>' +
                '<label class="create-flag"><input type="checkbox" checked></label>' +
                '<label class="bm-exp-row"><input type="checkbox" checked></label>' +
                '<span class="zk-check on"></span>';
              document.body.appendChild(host);
              const q = [...host.querySelectorAll('input, .zk-check')].map(e => {
                const c = getComputedStyle(e);
                return [c.appearance, c.width, c.height, c.borderTopLeftRadius, c.backgroundColor].join('|'); });
              host.remove();
              return q;
            }"""
        )
        assert len(set(look)) == 1, look
        assert look[0].startswith("none|18px|18px|5px|"), look
        br.close()
