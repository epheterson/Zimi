"""The debug log, in a real page: server off, the page fetches and sends nothing; server on, a tap and a script
error land in the server's file, and switching it off live stops the recorder.

Run: pytest tests/test_debuglog_browser.py -v
"""

import json
import os
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import debuglog, manage, users  # noqa: E402


@pytest.fixture
def served(tmp_path, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    import zimi.server as srv
    from zimi.http import ZimHandler

    (tmp_path / "zims").mkdir()
    monkeypatch.setattr(srv, "ZIM_DIR", str(tmp_path / "zims"))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path))
    monkeypatch.delenv(debuglog.ENV, raising=False)
    monkeypatch.setattr(users, "request_data_owner", lambda handler: "alice")
    manage._prefs_cache.clear()
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1], tmp_path
    httpd.shutdown()


def _lines(tmp):
    p = tmp / "debug" / debuglog.FILE
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def _wait(cond, secs=20):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


def _open(pw, url, seen):
    br = pw.chromium.launch()
    ctx = br.new_context(
        viewport={"width": 390, "height": 844}, service_workers="block"
    )
    pg = ctx.new_page()
    pg.on("request", lambda r: seen.append((r.method, r.url)))
    pg.goto(url + "/", wait_until="load")
    return br, pg


def test_off_sends_nothing_and_loads_nothing(served):
    from playwright.sync_api import sync_playwright

    url, tmp = served
    seen = []
    with sync_playwright() as pw:
        br, pg = _open(pw, url, seen)
        try:
            pg.wait_for_timeout(3000)  # the stream's first tick has said "off"
            pg.mouse.click(20, 20)
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => typeof _dbl") == "undefined"
            assert not any("debuglog" in u for _, u in seen), seen
        finally:
            br.close()
    assert not (tmp / "debug").exists()


def test_on_a_tap_and_an_error_reach_the_file_and_off_stops_it(served, monkeypatch):
    from playwright.sync_api import sync_playwright

    url, tmp = served
    monkeypatch.setenv(debuglog.ENV, "1")
    seen = []
    with sync_playwright() as pw:
        br, pg = _open(pw, url, seen)
        try:
            pg.wait_for_function(
                "() => typeof _dbl !== 'undefined' && _dbl.on", timeout=30000
            )
            pg.evaluate(
                "() => { var b = document.createElement('button'); b.id = 'dbl-probe'; b.textContent = 'Probe me'; b.style.cssText = 'position:fixed;left:10px;top:10px;z-index:99999;width:120px;height:40px'; document.body.appendChild(b); }"
            )
            pg.click("#dbl-probe")
            pg.evaluate("() => setTimeout(() => { throw new Error('probe boom'); }, 0)")
            pg.wait_for_timeout(300)
            pg.evaluate("() => _dbl.flush(false)")
            assert _wait(
                lambda: any(
                    g["k"] == "tap" and "dbl-probe" in g.get("el", "")
                    for g in _lines(tmp)
                )
            ), _lines(tmp)[-5:]
            got = _lines(tmp)
            tap = next(g for g in got if g["k"] == "tap" and "dbl-probe" in g["el"])
            assert (
                'button#dbl-probe "Probe me"' in tap["el"]
                and tap["user"] == "alice"
                and tap["client"]
            )
            assert any(g["k"] == "error" and "probe boom" in g["msg"] for g in got)
            assert any(g["k"] == "start" for g in got)
            # an input's value is never recorded
            pg.evaluate(
                "() => { var i = document.createElement('input'); i.type = 'password'; i.id = 'dbl-pw'; i.value = 'hunter2'; i.style.cssText = 'position:fixed;left:10px;top:70px;z-index:99999'; document.body.appendChild(i); }"
            )
            pg.click("#dbl-pw")
            pg.evaluate("() => _dbl.flush(false)")
            assert _wait(lambda: any("dbl-pw" in g.get("el", "") for g in _lines(tmp)))
            assert "hunter2" not in (tmp / "debug" / debuglog.FILE).read_text(encoding="utf-8")
            # a tapped panel that merely has an id is named, never read: a token shown in it stays out of the log
            pg.evaluate(
                "() => { var d = document.createElement('div'); d.id = 'dbl-panel'; d.innerHTML = '<span>tok-s3cret-value</span>'; d.style.cssText = 'position:fixed;left:10px;top:120px;z-index:99999;width:200px;height:40px;background:#fff'; document.body.appendChild(d); }"
            )
            pg.click("#dbl-panel span")
            pg.evaluate("() => _dbl.flush(false)")
            assert _wait(lambda: any("dbl-panel" in g.get("el", "") for g in _lines(tmp)))
            assert "tok-s3cret-value" not in (tmp / "debug" / debuglog.FILE).read_text(encoding="utf-8")
            # switched off in Manage's way: the server stops keeping it and the window stops recording
            monkeypatch.delenv(debuglog.ENV)
            assert debuglog.set_enabled(False)
            assert _wait(
                lambda: pg.evaluate("() => _dbl.on") is False, 10
            ), "the window heard it is off"
            before = len(_lines(tmp))
            pg.click("#dbl-probe")
            pg.wait_for_timeout(500)
            assert len(_lines(tmp)) == before
        finally:
            br.close()


def test_every_event_says_what_was_on_screen(served, monkeypatch):
    """A slow frame or an error is tied to its view: the mode, the page in the reader (an app, a game), the Almanac and
    where its 3D view is. Before, only a line of its own said the view when it changed, and a slow frame said nothing."""
    from playwright.sync_api import sync_playwright

    url, tmp = served
    monkeypatch.setenv(debuglog.ENV, "1")
    with sync_playwright() as pw:
        br, pg = _open(pw, url, [])
        try:
            pg.wait_for_function("() => typeof _dbl !== 'undefined' && _dbl.on", timeout=30000)

            def view_of(mark):
                pg.evaluate("(m) => { _dbl.rec('slow', { ms: 123, probe: m }); _dbl.flush(false); }", mark)
                assert _wait(lambda: any(g.get("probe") == mark for g in _lines(tmp))), _lines(tmp)[-3:]
                return next(g for g in _lines(tmp) if g.get("probe") == mark)["v"]

            home = view_of("home")
            assert home.startswith("mode=") and "almanac" not in home and "3d=" not in home, home
            # An app's page in the reader frame, then a game's: read from the frame's own address.
            pg.evaluate(
                """() => new Promise(function (done) { var f = document.getElementById('reader-frame');
                  readerOpen = true; f.onload = done; f.src = '/static/tube.html?v=1#x'; })"""
            )
            assert "app=tube" in view_of("app").split(" ")
            pg.evaluate(
                """() => new Promise(function (done) { var f = document.getElementById('reader-frame');
                  f.onload = done; f.src = '/w/zimi_games/chess.html'; })"""
            )
            assert "game=chess" in view_of("game").split(" ")
            pg.evaluate("() => { readerOpen = false; }")
            assert "game=" not in view_of("closed")
            # The Almanac, and its 3D view by where it is.
            pg.evaluate("() => { window._almanacOpen = true; window._aeIsOpen = true; window._ae = { target: 'saturn' }; }")
            assert view_of("orbit").split(" ")[-2:] == ["almanac", "3d=saturn"]
            pg.evaluate("() => { _ae.stand = { key: 'moon' }; }")
            assert view_of("ground").split(" ")[-1] == "3d=stand:moon"
            # The line that marks a change of view carries the same words.
            pg.wait_for_timeout(1200)
            pg.evaluate("() => _dbl.flush(false)")
            assert _wait(lambda: any(g["k"] == "view" and g.get("v", "").endswith("3d=stand:moon") for g in _lines(tmp)))
            assert all("v" in g for g in _lines(tmp)), [g for g in _lines(tmp) if "v" not in g][:3]
        finally:
            br.close()


def test_an_open_window_hears_the_log_turn_off_when_its_time_is_up(served):
    from playwright.sync_api import sync_playwright

    url, tmp = served
    seen = []
    with sync_playwright() as pw:
        br, pg = _open(pw, url, seen)
        try:
            pg.wait_for_timeout(2000)
            debuglog.set_choice("10m")
            pg.wait_for_function(
                "() => typeof _dbl !== 'undefined' && _dbl.on", timeout=30000
            )
            # the end passes: the server turns it off by itself, and the window stops recording
            assert debuglog._expire_if_due(now=time.time() + 601) is True
            pg.wait_for_function("() => !_dbl.on", timeout=30000)
        finally:
            br.close()


def test_the_manage_row_can_be_used_on_the_first_visit(served):
    """The Server tab's first draw: the row asks the server once it is on the page, so its choice can be changed."""
    from playwright.sync_api import sync_playwright

    url, tmp = served
    seen = []
    with sync_playwright() as pw:
        br, pg = _open(pw, url, seen)
        try:
            pg.wait_for_selector("#q")
            pg.evaluate("() => { var o = document.getElementById('setup-overlay'); if (o) o.remove(); }")
            pg.evaluate("() => enterManage(null, 'server')")
            pg.wait_for_selector("#ms-debuglog-switch")
            pg.wait_for_function("() => !document.getElementById('ms-debuglog-switch').disabled", timeout=15000)
        finally:
            br.close()
