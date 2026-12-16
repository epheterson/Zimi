"""Shared by the modules that build on almanac corners browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
NEW_YORK = '{"lat":40.71,"lon":-74.0,"name":"New York"}'


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    root = tmp_path_factory.mktemp("alm_corners")
    (root / "zims").mkdir()
    (root / "data").mkdir()
    saved = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(root / "zims"), str(root / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
    env.undo()


def _open(pw, base, lang="en", width=390, place=NEW_YORK, init="", cards=5):
    br = pw.chromium.launch()
    ctx = br.new_context(
        viewport={"width": width, "height": 844},
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        locale=lang,
    )
    ctx.add_init_script(
        "try{localStorage.setItem('zimi_almanac_place',%r);localStorage.setItem('zimi_ui_lang',%r)}catch(e){};%s"
        % (place, lang, init)
    )
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
    pg.goto(base + "/#almanac")
    pg.wait_for_selector("#almanac-head-time .ep", timeout=60000)
    # Settled: the panels are built and the head's tiles are drawn (a state, not a fixed wait).
    pg.wait_for_function("() => window._almPanelsReady && document.querySelectorAll('#almanac-head .alm-card').length >= %d" % cards, timeout=60000)
    return br, pg, errs
