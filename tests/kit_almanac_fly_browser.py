"""Shared by the modules that build on almanac fly browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 600_000
# A press on Jupiter sets the way down going at once only when the view stands inside the autopilot's stopping distance, and where the view stands
# depends on the hour (from farther out the autopilot flies in first and the way down follows), so the tests that press it name their instant.
PINNED_INSTANT_MS = 1781978400000   # 2026-06-20 18:00 UTC
DIVE_MS = 60_000                      # a press that sets no way down is a failure, not a ten-minute wait


def pin_the_hour(pg):
    pg.evaluate("(ms) => { _aeGoTo(ms); _ae.dirty = true; _aeKick(); }", PINNED_INSTANT_MS)
    pg.wait_for_timeout(1500)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("fly")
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
