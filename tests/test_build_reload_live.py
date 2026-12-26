"""A window left open picks up a new build without a relaunch.

Eric, on his installed app: "I still had to relaunch the PWA to see the new
tiles." Back from the background on the Almanac, the build was heard (the
stream's first tick) but the Almanac counted as in use, so the reload waited
for a hide that an iPhone app may never run. An Almanac not yet touched since
it was shown, and at its top, comes back the same from #almanac: it reloads.
Reading aloud, a field with text, and an Almanac that was used still wait.

Run: pytest tests/test_build_reload_live.py -v
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

NEW_BUILD = "zimi-a-newer-build"
SETTLE_MS = 1500  # a reload that is coming has begun by then


@pytest.fixture
def served(tmp_path, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_fixture_zim

    import zimi.server as srv
    from zimi.http import ZimHandler

    zdir = tmp_path / "zims"
    zdir.mkdir()
    build_fixture_zim(str(zdir / "water.zim"))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _reloads(page, setup=None):
    """Hear a new build on the page as it stands; whether it reloaded."""
    page.evaluate("() => { window.__same = 1; }")
    if setup:
        page.evaluate(setup)
    page.evaluate("(b) => _buildHeard(b)", NEW_BUILD)
    page.wait_for_timeout(SETTLE_MS)
    try:
        return page.evaluate("() => window.__same !== 1")
    except Exception:  # the page navigated under the call
        return True


def _almanac(browser, p, base):
    ctx = browser.new_context(service_workers="block", **p.devices["iPhone 13"])  # no worker to wait for
    pg = ctx.new_page()
    pg.goto(base + "/#almanac")
    pg.wait_for_function("() => typeof _almanacOpen !== 'undefined' && _almanacOpen", timeout=20000)
    pg.wait_for_function("() => typeof _BUILD === 'string' && _BUILD", timeout=5000)
    pg.wait_for_timeout(800)
    return pg


def test_almanac_reloads_only_when_nothing_would_be_lost(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br = p.chromium.launch()

        pg = _almanac(br, p, served)
        assert _reloads(pg), "an Almanac just shown, untouched, at its top: it reloads for the new build"
        pg.wait_for_function("() => _almanacOpen", timeout=20000)  # and comes back at #almanac
        assert pg.evaluate("() => location.hash") == "#almanac"

        pg = _almanac(br, p, served)
        assert not _reloads(pg, "() => { _ttsSpeaking = true; }"), "reading aloud: it waits"

        pg = _almanac(br, p, served)
        assert not _reloads(pg, "() => { _buildTouched = true; }"), "an Almanac that was used: it waits"

        pg = _almanac(br, p, served)
        field = "() => { var i = document.createElement('input'); i.value = 'Tokyo'; document.body.appendChild(i); i.focus(); }"
        assert not _reloads(pg, field), "a field with text being typed in: it waits"
        br.close()


def test_fresh_load_asks_for_the_build_and_reloads_once(served):
    """Loaded with an older build than the server's: reloaded before anyone engages, once."""
    import json

    from playwright.sync_api import sync_playwright

    pages = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(service_workers="block", **p.devices["iPhone 13"])
        pg = ctx.new_page()

        def newer(route):
            route.fetch()
            real = route.fetch().json()
            real["asset_version"] = NEW_BUILD
            route.fulfill(status=200, content_type="application/json", body=json.dumps(real))

        pg.route("**/health", newer)
        pg.on("request", lambda r: pages.append(r.url) if r.resource_type == "document" and r.frame.parent_frame is None else None)
        pg.goto(served + "/")
        pg.wait_for_timeout(4000)
        br.close()
    assert len(pages) == 2, pages  # the load, and the one reload; never a loop


def test_fresh_article_waits_when_read_aloud_or_typed_in(served):
    """The fresh-load reload never lands under a reading aloud or a field with text."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br = p.chromium.launch()
        for setup in (
            "() => { _ttsSpeaking = true; }",
            "() => { var d = document.getElementById('reader-frame').contentDocument; var i = d.createElement('input'); i.value = 'abc'; d.body.appendChild(i); i.focus(); }",
        ):
            ctx = br.new_context(service_workers="block", **p.devices["iPhone 13"])
            pg = ctx.new_page()
            pg.goto(served + "/")
            pg.wait_for_function("() => typeof readerOpen !== 'undefined' && readerOpen && typeof _BUILD === 'string' && _BUILD", timeout=20000)
            pg.wait_for_timeout(800)
            assert not _reloads(pg, setup), setup
        br.close()


def test_coming_back_to_the_front_asks_and_reloads(served):
    """A window that was used, hidden and shown again is fresh: it asks and reloads, whatever is up."""
    import json

    from playwright.sync_api import sync_playwright

    pages = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(service_workers="block", **p.devices["iPhone 13"])
        pg = ctx.new_page()
        pg.goto(served + "/")
        pg.wait_for_function("() => typeof readerOpen !== 'undefined' && readerOpen && typeof _BUILD === 'string' && _BUILD", timeout=20000)
        pg.wait_for_timeout(1000)
        pg.evaluate("() => { _buildTouched = true; _buildShownAt = Date.now() - 600000; }")  # used a while ago

        def newer(route):
            real = route.fetch().json()
            real["asset_version"] = NEW_BUILD
            route.fulfill(status=200, content_type="application/json", body=json.dumps(real))

        pg.route("**/health", newer)
        pg.on("request", lambda r: pages.append(r.url) if r.resource_type == "document" and r.frame.parent_frame is None else None)
        pg.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")  # back at the front
        pg.wait_for_timeout(3000)
        br.close()
    assert len(pages) == 1, pages


def test_a_reload_that_never_happened_is_asked_again_when_back_at_the_front(served):
    """The reload was asked as the app went to the background and the navigation was dropped (an iPhone app is frozen
    as it hides): the page is still here, on the old build, with that build marked tried. Shown again a while later, it
    asks again and reloads; it never sits on the old build for every deploy after."""
    import json

    from playwright.sync_api import sync_playwright

    pages = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(service_workers="block", **p.devices["iPhone 13"])
        pg = ctx.new_page()
        pg.goto(served + "/")
        pg.wait_for_function("() => typeof readerOpen !== 'undefined' && typeof _BUILD === 'string' && _BUILD", timeout=20000)
        pg.wait_for_timeout(1000)

        def newer(route):
            real = route.fetch().json()
            real["asset_version"] = NEW_BUILD
            route.fulfill(status=200, content_type="application/json", body=json.dumps(real))

        pg.route("**/health", newer)
        # What the dropped reload leaves: the build waiting, marked tried, asked a minute ago, and the page still here.
        pg.evaluate(
            """(b) => { _buildWaiting = b; _buildWorkerBy = 'change'; _buildTouched = true;
                        sessionStorage.setItem('zimi_update_tried', b); _buildAskedAt = Date.now() - 60000; }""",
            NEW_BUILD,
        )
        pg.on("request", lambda r: pages.append(r.url) if r.resource_type == "document" and r.frame.parent_frame is None else None)
        pg.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")  # back at the front
        pg.wait_for_timeout(3000)
        br.close()
    assert len(pages) == 1, pages


def test_a_reload_still_on_its_way_is_left_to_land(served):
    """Shown again a moment after the reload was asked: the navigation may still land, so the page does not start over
    (starting over under it could loop on a page an old worker served)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(service_workers="block", **p.devices["iPhone 13"])
        pg = ctx.new_page()
        pg.goto(served + "/")
        pg.wait_for_function("() => typeof _BUILD === 'string' && _BUILD", timeout=20000)
        state = pg.evaluate(
            """(b) => { _buildWaiting = b; sessionStorage.setItem('zimi_update_tried', b); _buildAskedAt = Date.now();
                        _buildShown(); return [_buildWaiting, sessionStorage.getItem('zimi_update_tried')]; }""",
            NEW_BUILD,
        )
        br.close()
    assert state == [NEW_BUILD, NEW_BUILD], state


# ---- from test_build_admin1.py ----
# The region outlines' builder (scripts/build_admin1.py), its pure parts: a hole in a region stays (the even-odd rule
# needs it to leave an enclave out), a rock off its coast does not.
#
# Run: pytest tests/test_build_admin1.py -v
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "build_admin1", os.path.join(ROOT, "scripts", "build_admin1.py")
)
build_admin1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_admin1)


def _square(x, y, size):
    return [[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]]


def _feature(polygons):
    return {
        "properties": {"admin": "Italy", "iso_a2": "IT", "name": "Lazio"},
        "geometry": {"type": "MultiPolygon", "coordinates": polygons},
    }


def test_a_small_hole_is_kept_and_a_small_island_is_not():
    outline = _square(12.0, 41.0, 1.0)
    enclave = _square(
        12.40, 41.50, 0.05
    )  # smaller than an outer ring is kept at, larger than the rounding
    rock = _square(14.0, 41.0, 0.01)
    built = build_admin1.build([_feature([[outline, enclave], [rock]])])
    assert len(built["regions"][0][3]) == 2, built["regions"][0][3]


def test_only_a_hole_below_the_rounding_is_lost():
    assert build_admin1.keeps_ring(build_admin1.UNIT, True, False)
    assert not build_admin1.keeps_ring(build_admin1.UNIT / 2, True, False)
    assert not build_admin1.keeps_ring(build_admin1.MIN_RING_SPAN / 2, False, False)
    assert build_admin1.keeps_ring(build_admin1.MIN_RING_SPAN / 2, False, True)
