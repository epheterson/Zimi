"""A first visit on a device with nothing stored never shows the page in the wrong theme.

The head script paints the stored theme, else the OS's, before the stylesheet. An account whose theme is dark, opened
for the first time on a light-OS browser (nothing stored there yet), used to get the light page for a few hundred
milliseconds, until the account's settings came down and re-themed it. Now the page stays unseen until who is asking
and the account's theme are known, then appears in that theme; the device remembers it, so nothing repeats. Every
frame is sampled; one in which the page is visible in a theme other than the final one fails.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_theme_first_paint_live.py -v
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
import zimi.users as users  # noqa: E402

PASSWORD = "correct horse 1"
HOME = "() => typeof zimsCache !== 'undefined' && (zimsCache || []).length > 0"

# One entry per frame: the theme on <html>, whether the page is seen, and its colour.
RECORD = r"""
(() => { const T = window.__tl = []; let last = '';
 function snap() { const d = document, h = d.documentElement, b = d.body; if (!b) return;
  const o = { theme: h.getAttribute('data-theme'), seen: getComputedStyle(b).visibility !== 'hidden',
    bg: getComputedStyle(b).backgroundColor, scheme: h.style.colorScheme };
  const k = JSON.stringify(o); if (k !== last) { last = k; T.push(o); } }
 function loop() { snap(); requestAnimationFrame(loop); }
 requestAnimationFrame(loop);
})();
"""


@pytest.fixture
def served(tmp_path, monkeypatch):
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_wiki_fixture_zim

    from zimi.http import ZimHandler

    zdir, data = tmp_path / "zims", tmp_path / "data"
    zdir.mkdir()
    data.mkdir()
    build_wiki_fixture_zim(str(zdir / "wiki.zim"))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(data))
    monkeypatch.setattr(srv, "ZIMI_BUILTIN_ZIMS", False, raising=False)
    srv.load_cache(force=True)
    users.create_user("kid", PASSWORD, role="user")
    ok, err, _ = users.change_settings("kid", {"zimi_app_theme": {"v": "dark"}})
    assert ok, err
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _frames(br, base, cookies, scheme, throttle):
    ctx = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, service_workers="block")
    if cookies:
        ctx.add_cookies(cookies)
    ctx.add_init_script(RECORD)
    pg = ctx.new_page()
    if throttle:
        cdp = ctx.new_cdp_session(pg)
        cdp.send("Network.enable")
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 120, "downloadThroughput": 500000, "uploadThroughput": 250000})
    pg.goto(base + "/", wait_until="commit")
    pg.wait_for_function(HOME, timeout=60000)
    pg.wait_for_timeout(1200)
    return pg, pg.evaluate("window.__tl")


def _sign_in_cookies(br, base):
    ctx = br.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    pg.goto(base + "/")
    pg.wait_for_function(HOME, timeout=30000)
    assert pg.evaluate("(a) => doLogin(a[0], a[1], true).then(r => r.status)", ["kid", PASSWORD]) == 200
    cookies = ctx.cookies()
    ctx.close()
    return cookies


def test_a_dark_account_on_a_light_os_with_nothing_stored_never_shows_light(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            cookies = _sign_in_cookies(br, served)
            pg, tl = _frames(br, served, cookies, "light", throttle=True)
            assert tl and tl[-1]["theme"] == "dark" and tl[-1]["seen"], tl
            wrong = [f for f in tl if f["seen"] and f["theme"] != "dark"]
            assert not wrong, ("the page was seen in the wrong theme before the account's came", tl)
            # The device now holds it: the next visit paints dark from its first frame, nothing held back.
            assert pg.evaluate("() => localStorage.getItem('zimi_app_theme')") == "dark"
            assert pg.evaluate("() => localStorage.getItem('zimi_theme_known')") == "1"
        finally:
            br.close()


def test_a_visitor_with_no_account_is_not_held_back_twice(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            pg, tl = _frames(br, served, None, "light", throttle=True)
            assert tl[-1]["theme"] == "light" and tl[-1]["seen"], tl
            assert not [f for f in tl if f["seen"] and f["theme"] != "light"], tl
            assert pg.evaluate("() => localStorage.getItem('zimi_theme_known')") == "1"
            # Known now: a reload paints at once, with nothing held.
            pg.reload(wait_until="commit")
            pg.wait_for_function(HOME, timeout=60000)
            assert pg.evaluate("() => document.documentElement.classList.contains('theme-pending')") is False
        finally:
            br.close()
