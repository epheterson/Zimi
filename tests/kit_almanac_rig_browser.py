"""Shared by the modules that build on almanac rig browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS
PLACE = '{"lat":40.71,"lon":-74.0,"name":"New York"}'
READY_MS = 300_000


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("rig")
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
            % (PLACE, PLACE)
        )
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(served + "/#almanac", wait_until="load")
        pg.wait_for_function(
            "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
            timeout=READY_MS,
        )
        pg.evaluate("openAlmanacEarth({ target: 'earth' })")
        pg.wait_for_function(
            "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
            timeout=READY_MS,
            polling=200,
        )
        pg.evaluate("() => _aeLmLoad()")
        pg.wait_for_function("() => !!_aeLm", timeout=60_000)
        yield pg
        br.close()


def _at(pg, body):
    """The plain view of a body, nothing else going on."""
    pg.evaluate(
        "() => { if (_ae.site) _aeSiteLeave(true); if (_ae.ship || _ae.shipParked) _afStop(true); _aeNow(); }"
    )
    pg.evaluate("(b) => _aePreset(b)", body)
    pg.wait_for_function(
        "(b) => !_ae.fly && _ae.target === b", arg=body, timeout=READY_MS, polling=250
    )


def _fly(pg):
    pg.evaluate("document.getElementById('ae-fly-btn').click()")
    pg.wait_for_function(
        "() => !!_ae.ship && !!_ae.ship.craft", timeout=READY_MS, polling=100
    )


SUNLIT_OVER = """([key, radii]) => { const b = _afBody(_afBodies(_ae.scene), key), sun = _aeNorm(_aeSub(_aeSunShown(_ae.scene), b.pos)), side = _aeNorm(_aeCross(sun, [0, 0, 1])),
  up = _aeNorm(_aeAdd(_aeScale(sun, 0.75), _aeScale(side, 0.66))), p = _aeAdd(b.pos, _aeScale(up, b.r * radii));
  _afLinkPlace([p[0], p[1], p[2], -up[0], -up[1], -up[2], 0]); _afAdvance(0.1); }"""
