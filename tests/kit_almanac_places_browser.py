"""Shared by the modules that build on almanac places browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 240_000
PARIS = (48.857, 2.352)


def _serve(root, with_map):
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi import mapplaces
    from zimi.http import ZimHandler

    zdir = root / "zims"
    zdir.mkdir()
    (root / "data").mkdir()
    import wiki_fixture

    wiki_fixture.build_library(str(zdir))
    if with_map:
        from conftest_zim import build_fixture_zim
        from tests.kit_place_autocomplete import NAME, _map_files

        build_fixture_zim(
            str(zdir / f"{NAME}.zim"),
            {"Scraper": "maps2zim v0.2.1"},
            files=_map_files(),
        )
    saved = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(zdir), str(root / "data")
    mapplaces._reset_for_tests()
    srv.load_cache(force=True)
    if with_map:
        mapplaces.build_all()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, saved


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    # Offline and no torrents for this module's server only: set for the session, they turned later modules' download
    # and catalog tests offline on the same worker.
    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    import zimi.server as srv
    from zimi import mapplaces

    httpd, saved = _serve(tmp_path_factory.mktemp("places_lib"), True)
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
    mapplaces._reset_for_tests()
    env.undo()


@pytest.fixture(scope="module")
def no_map(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    # Offline and no torrents for this module's server only: set for the session, they turned later modules' download
    # and catalog tests offline on the same worker.
    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    import zimi.server as srv
    from zimi import mapplaces

    httpd, saved = _serve(tmp_path_factory.mktemp("places_nomap"), False)
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
    mapplaces._reset_for_tests()
    env.undo()


def _open(browser, base, view=VIEW):
    ctx = browser.new_context(
        viewport=view,
        device_scale_factor=2 if view["width"] < 600 else 1,
        has_touch=view["width"] < 600,
        is_mobile=view["width"] < 600,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
        timeout=120_000,
    )
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly",
        timeout=READY_MS,
        polling=200,
    )
    return ctx, pg, errors


def _type(pg, text):
    pg.click("#ae-find")
    pg.wait_for_selector("#ae-go", state="visible")
    pg.wait_for_function("() => !!_aeLm", timeout=60_000)
    pg.fill("#ae-go-q", text)


def _rows(pg):
    return pg.evaluate(
        "() => Array.from(document.querySelectorAll('#ae-go-found .ae-go-row')).map(b => b.textContent)"
    )


def _landed(pg):
    pg.wait_for_function(
        "() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }",
        timeout=90_000,
        polling=200,
    )
