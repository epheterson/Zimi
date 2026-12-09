"""One ⋯ on everything Home draws, and on every app's top bar; the same About sheet behind each.

"All the apps are supposed to have a ... menu with what's relevant including about that lists what's in it" and
"I want ... menu on every tile on homepage, every app".

On a phone, in a real browser, over a small library: every tile and row on Home (each source, each app, in the list and
in the tiles) has a ⋯ with a hit area of at least 44x44, which opens the card's menu with an About; every app page has a
⋯ in the top bar whose About says what the app is and which sources it reads; the sheet closes on Escape and on Back and
hands focus back to the ⋯; the Discover cards carry the same ⋯.

Run: pytest tests/test_home_more_menu.py -v
"""

import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from tests.kit_home_apps_live import HOME, LIBRARY  # noqa: E402

pytestmark = pytest.mark.fieldguide_on
PHONE = {
    "width": 390,
    "height": 3000,
}  # as wide as a phone, tall enough to hit-test the whole of Home at once
DAY = 86400


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_fixture_zim

    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("morehome")
    zdir = tmp / "zims"
    zdir.mkdir()
    for filename, meta, _ in LIBRARY:
        build_fixture_zim(str(zdir / filename), meta)
    mp = pytest.MonkeyPatch()
    mp.setenv("ZIMI_APPS", ",".join(srv.APP_NAMES))
    mp.setenv("ZIMI_OFFLINE", "1")
    mp.setattr(srv, "ZIM_DIR", str(zdir))
    mp.setattr(srv, "ZIMI_DATA_DIR", str(tmp / "data"))
    os.makedirs(str(tmp / "data"), exist_ok=True)
    srv.load_cache(force=True)
    now = time.time()
    by_file = {srv._zim_short_name(f): when for f, _, when in LIBRARY}
    for z in srv._zim_list_cache:
        if z["name"] in by_file:
            days, hours, entries = by_file[z["name"]]
            z["first_seen"] = now - days * DAY
            z["updated_at"] = now - hours * 3600 if hours else None
            z["entries"] = entries
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    mp.undo()


def _page(pw, served, view="list", lang="en", theme="light"):
    br = pw.chromium.launch()
    ctx = br.new_context(
        viewport=PHONE,
        is_mobile=True,
        has_touch=True,
        color_scheme="dark" if theme == "dark" else "light",
        locale="he-IL" if lang == "he" else "en-US",
    )
    init = "localStorage.setItem('zimi_library_view','%s');" % view
    if theme == "red":
        init += "localStorage.setItem('zimi_app_theme','red');"
    ctx.add_init_script(init)
    pg = ctx.new_page()
    pg.goto(served + "/")
    pg.wait_for_function(HOME, timeout=30000)
    pg.wait_for_timeout(500)
    return br, pg


# Every tile and row on Home, with the ⋯ it wears and how big a tap on it is. A square app tile wears none:
# a right click or a long press opens its menu (nine ⋯ over nine icons were noise).
# A finger held 600 ms on a card's icon, then lifted.
PRESS = r"""async (i) => {
  const c = document.querySelectorAll('#output .stat-card')[i], el = c.querySelector('.card-icon') || c;
  const r = el.getBoundingClientRect();
  const t = new Touch({ identifier: 1, target: el, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 });
  el.dispatchEvent(new TouchEvent('touchstart', { touches: [t], targetTouches: [t], changedTouches: [t], bubbles: true, cancelable: true }));
  await new Promise(res => setTimeout(res, 600));
  el.dispatchEvent(new TouchEvent('touchend', { touches: [], targetTouches: [], changedTouches: [t], bubbles: true, cancelable: true }));
}"""
TILES = r"""() => Array.from(document.querySelectorAll('#output .stat-card')).map(c => {
  const square = !!c.closest('.pick-tiles');
  const m = square ? null : c.querySelector('.card-more');
  let w = 0, h = 0;
  if (m) {
    const r = m.getBoundingClientRect(), L = r.left - 30, T = r.top - 30; let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (let y = T; y < r.bottom + 30; y += 2) for (let x = L; x < r.right + 30; x += 2) {
      const e = document.elementFromPoint(x, y);
      if (e && (e === m || m.contains(e))) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    }
    w = x1 - x0 + 2; h = y1 - y0 + 2;
  }
  const shown = !!c.querySelector('.card-more') && !!c.querySelector('.card-more').offsetParent;
  return { zim: c.dataset.zim, app: c.dataset.app || '', square: square, more: !!m, shownMore: shown, w: w, h: h };
})"""


@pytest.mark.parametrize("view", ["list", "tiles"])
def test_every_tile_and_row_has_a_more_that_opens_an_about(served, view):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, served, view)
        try:
            cards = pg.evaluate(TILES)
            assert len(cards) >= 10, cards
            assert any(c["app"] for c in cards) and any(c["zim"] for c in cards)
            bare = [c for c in cards if not c["more"] and not c["square"]]
            assert not bare, "tiles with no ⋯: %s" % bare
            assert not [c for c in cards if c["square"] and c["shownMore"]], "no ⋯ on a square tile"
            small = [c for c in cards if not c["square"] and (c["w"] < 43 or c["h"] < 43)]
            assert not small, "a ⋯ with a tap area under 44x44: %s" % small
            # Each opens a menu with an About, and About opens a sheet that says what it is.
            for i in range(len(cards)):
                pg.evaluate(
                    "(i) => document.querySelectorAll('#output .stat-card')[i].scrollIntoView({block: 'center'})",
                    i,
                )
                if cards[i]["square"]:
                    pg.evaluate(PRESS, i)
                else:
                    pg.evaluate(
                        "(i) => document.querySelectorAll('#output .stat-card')[i].querySelector('.card-more').click()",
                        i,
                    )
                pg.wait_for_selector(
                    "#zim-ctx-menu.visible [data-action^=about]", timeout=5000
                )
                kind = pg.evaluate(
                    "document.querySelector('#zim-ctx-menu [data-action^=about]').dataset.action"
                )
                assert kind == ("about-app" if cards[i]["app"] else "about"), (i, kind)
                pg.click("#zim-ctx-menu [data-action^=about]")
                pg.wait_for_selector(
                    "#zim-about .zi-body .zi-title, #zim-about .zi-body .zi-none",
                    timeout=8000,
                )
                body = pg.inner_text("#zim-about")
                assert "zi_load_failed" not in body and len(body) > 20, body
                if cards[i]["app"]:
                    assert pg.evaluate(
                        "(a) => document.querySelector('#zim-about').innerText.includes(t('app_about_' + a))",
                        cards[i]["app"],
                    ), body
                pg.keyboard.press("Escape")
                pg.wait_for_selector("#zim-about", state="detached", timeout=3000)
                if not cards[i]["square"]:
                    assert pg.evaluate(
                        "(i) => document.activeElement === document.querySelectorAll('#output .stat-card')[i].querySelector('.card-more')",
                        i,
                    ), "focus goes back to the ⋯ that opened it"
        finally:
            br.close()


def test_the_discover_cards_carry_the_same_more(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, served)
        try:
            pg.wait_for_selector(
                "#output .discover-card:not(.dc-loading)", timeout=15000
            )
            cards = pg.evaluate(
                "() => Array.from(document.querySelectorAll('.discover-card:not(.dc-loading)')).map(c => !!c.querySelector('.dc-more'))"
            )
            assert cards and all(cards), cards
            pg.evaluate("document.querySelector('.discover-card .dc-more').click()")
            pg.wait_for_selector(
                "#zim-ctx-menu.visible [data-action^=about]", timeout=5000
            )
        finally:
            br.close()


# Left out: Zimipedia (it needs a wiki ZIM) and the Games (Zimi's own ZIM, which the test suite turns off): same code path.
APPS = {
    "tube": "openTube()",
    "exchange": "openExchange()",
    "books": "openBooks()",
    "dictionary": "openDictionary()",
    "fieldguide": "openFieldguide()",
    "almanac": "openAlmanac()",
}


@pytest.mark.parametrize("app", sorted(APPS))
def test_every_app_has_a_more_in_its_top_bar_with_an_about(served, app):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, served)
        try:
            pg.evaluate("() => " + APPS[app])
            pg.wait_for_function("(a) => _openAppId() === a", arg=app, timeout=15000)
            pg.wait_for_function(
                "() => { const b = document.querySelector('.topbar-more'); return b && b.getBoundingClientRect().width > 0; }"
            )
            pg.click(".topbar-more")
            pg.wait_for_selector("#topbar-menu.visible .topbar-menu-item", timeout=3000)
            pg.click("#topbar-menu .topbar-menu-item >> nth=0")
            pg.wait_for_selector("#zim-about .zi-desc", timeout=5000)
            said = pg.evaluate(
                "(a) => document.querySelector('#zim-about').innerText.includes(t('app_about_' + a))",
                app,
            )
            assert said, pg.inner_text("#zim-about")
            if app in ("tube", "exchange", "books"):
                assert pg.query_selector(
                    "#zim-about .zi-src"
                ), "the sources it reads are listed"
            # Escape closes it and focus returns to the ⋯.
            pg.keyboard.press("Escape")
            pg.wait_for_selector("#zim-about", state="detached", timeout=3000)
            assert pg.evaluate(
                "document.activeElement && document.activeElement.classList.contains('topbar-more')"
            )
            # Back closes it too, and stays on the app.
            pg.wait_for_timeout(400)  # the step Escape took back has landed
            pg.click(".topbar-more")
            pg.click("#topbar-menu .topbar-menu-item >> nth=0")
            pg.wait_for_selector("#zim-about", timeout=3000)
            pg.go_back()
            pg.wait_for_selector("#zim-about", state="detached", timeout=3000)
            assert pg.evaluate("(a) => _openAppId() === a", app)
        finally:
            br.close()


def test_the_sheet_mirrors_in_hebrew_and_names_the_app_in_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, served, lang="he")
        try:
            # A square tile's menu is its long press (the same one a ⋯ on a row opens).
            pg.evaluate(PRESS, pg.evaluate("[...document.querySelectorAll('#output .stat-card')].findIndex(c => c.dataset.app === 'books')"))
            pg.wait_for_selector("#zim-ctx-menu.visible [data-action=about-app]")
            pg.click("#zim-ctx-menu [data-action=about-app]")
            pg.wait_for_selector("#zim-about .zi-src", timeout=5000)
            assert pg.evaluate("document.documentElement.dir") == "rtl"
            text = pg.inner_text("#zim-about")
            assert pg.evaluate("t('app_about_books')") in text
            assert "app_about_books" not in text
        finally:
            br.close()


def test_a_long_press_and_a_right_click_on_an_app_tile_open_its_menu(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _page(pw, served)
        try:
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.evaluate(
                "document.querySelector('.app-tile[data-app=books]:not(.app-empty)').scrollIntoView({block: 'center'})"
            )
            box = pg.locator(".app-tile[data-app=books]:not(.app-empty) .card-info").bounding_box()
            x, y = box["x"] + 20, box["y"] + box["height"] / 2
            cdp = pg.context.new_cdp_session(pg)
            pt = [{"x": x, "y": y}]
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt})
            pg.wait_for_selector("#zim-ctx-menu.visible [data-action=about-app]", timeout=4000)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            assert pg.evaluate("_openAppId()") != "books", "a long press opens the menu, not the app"
            pg.keyboard.press("Escape")
            pg.mouse.click(x, y, button="right")
            pg.wait_for_selector("#zim-ctx-menu.visible [data-action=about-app]", timeout=4000)
            assert not errors, errors
        finally:
            br.close()


def test_an_app_whose_menu_holds_only_about_shows_about_as_a_button(served):
    """A menu of one is a button: on a wide bar the app's name plus About is still one row."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            pg = br.new_context(viewport={"width": 1280, "height": 900}).new_page()
            pg.goto(served + "/")
            pg.wait_for_function(HOME, timeout=30000)
            pg.evaluate("() => openTube()")
            pg.wait_for_function("() => _openAppId() === 'tube'", timeout=15000)
            pg.wait_for_function(
                "() => { const b = document.querySelector('.topbar-more'); return b && b.getBoundingClientRect().width > 0; }"
            )
            label = pg.evaluate(
                "() => document.querySelector('.topbar-more').getAttribute('aria-label')"
            )
            assert label == pg.evaluate("() => tH('about')"), label
            pg.click(".topbar-more")
            pg.wait_for_selector("#zim-about .zi-desc", timeout=5000)
            assert not pg.query_selector("#topbar-menu.visible")
        finally:
            br.close()
