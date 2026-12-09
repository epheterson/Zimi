"""Shared by the modules that build on almanac stand sites browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 300_000
STAND_MS = 300_000


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("standsites")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
    env.undo()


@pytest.fixture(scope="module")
def page(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx = br.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=1,
            has_touch=True,
            is_mobile=True,
            service_workers="block",
        )
        ctx.add_init_script(
            "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
            # Chromium now has iOS's permission ask, and a headless one answers no: answer yes, as a tap would.
            "DeviceOrientationEvent.requestPermission = function () { return Promise.resolve('granted'); };"
            % (PLACE, PLACE)
        )
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.on(
            "console",
            lambda m: (
                pg.errors.append(m.text[:400])
                if m.type == "error" and "THREE" in m.text
                else None
            ),
        )
        pg.goto(served + "/#almanac", wait_until="load")
        pg.wait_for_function(
            "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
            timeout=240_000,
        )
        pg.evaluate("() => openAlmanacEarth({ target: 'moon' })")
        pg.wait_for_function(
            "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
            timeout=READY_MS,
            polling=200,
        )
        pg.evaluate("() => _aeLmLoad()")
        pg.wait_for_function("() => !!_aeLm", timeout=60_000)
        yield pg
        br.close()


def _visit(pg, body, name, drive=False):
    pg.evaluate("() => { if (typeof _aeSiteLeave === 'function') _aeSiteLeave(true); }")
    pg.evaluate("() => _aeNow()")
    pg.evaluate("(b) => _aePreset(b)", body)
    pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=250)
    pg.evaluate(
        "([b, n]) => _aeLmOpen(b, _aeLm[b].filter(r => r[0] === n)[0])", [body, name]
    )
    pg.wait_for_function(
        "() => !!document.getElementById('as-visit')", timeout=120_000, polling=250
    )
    pg.evaluate(
        "(id) => document.getElementById(id).click()",
        "as-drive" if drive else "as-visit",
    )
    pg.wait_for_function(
        "() => { var s = _aeSiteState(); return s && s.phase === 'stand' && s.ready; }",
        timeout=STAND_MS,
        polling=500,
    )
    pg.wait_for_function(
        "() => _ae.site && _ae.site.host && _ae.site.host.live",
        timeout=STAND_MS,
        polling=500,
    )


def _on_foot(page):
    """On foot at the visited site, for a test whose subject is not the way down. The walk down from the eye's first height eases a
    share of the way each frame, some seventy frames in all: a second or two at a phone's rate, past a minute where each frame is
    software GL's. So the way down is taken as reduced motion takes it, at once, and motion comes back on the ground. The way down
    itself is the subject of test_almanac_site_walk_from_camera_browser."""
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.emulate_media(reduced_motion="reduce")
    try:
        page.evaluate("() => { if (!(_ae.site.eye && _ae.site.eye.on)) document.getElementById('as-eye').click(); }")
        page.wait_for_function("() => _ae.site.eye && _ae.site.eye.on", timeout=30_000)
        page.evaluate("() => { if (_ae.site.eye.drone) document.getElementById('as-eye').click(); }")
        page.wait_for_function("() => { _aeKick(); return _aeHostFootOn(_ae.site); }", timeout=60_000, polling=250)
    finally:
        page.emulate_media(reduced_motion="no-preference")
