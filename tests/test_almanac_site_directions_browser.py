"""Directions at a landing site: the way and the distance to another landing on the same body, from where the vehicle stands.

Apollo 11 is visited with the rover; Apollo 12 is picked from the drive menu's list. The pill's distance must match an independent great-circle
computation from the rover's own latitude and longitude to the picked site's published row (a few metres), and the arrow's turn must be the
bearing to it less the way the rover faces (the rover's heading counts anticlockwise, a compass bearing clockwise). The list holds the body's
other landings and is built from rows already in the page: nothing is fetched to show it.

Run: pytest tests/test_almanac_site_directions_browser.py -v
"""

import math
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS

from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402

# Local gate: directions from where the driven rover stands.
pytestmark = pytest.mark.local_gate
READY_MS = 300_000
MOON_R_M = 1737400.0
DIST_TOL_M = 50.0     # the picture's own radius and rounding (a pill shows the distance to three figures)
ANGLE_TOL_DEG = 0.5
KNOWN_PAIR_M = 1.426e6  # Apollo 11 to Apollo 12 along the surface, to a few kilometres


def _gc(la1, lo1, la2, lo2, r=MOON_R_M):
    k = math.pi / 180
    p1, p2, dl = la1 * k, la2 * k, (lo2 - lo1) * k
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    d = 2 * r * math.asin(min(1, math.sqrt(a)))
    b = math.atan2(math.sin(dl) * math.cos(p2), math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))
    return d, math.degrees(b)


def _wrap(a):
    return (a + 180) % 360 - 180


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler
    from playwright.sync_api import sync_playwright

    tmp = tmp_path_factory.mktemp("sitedir")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    httpd = None
    try:
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
        srv.load_cache(force=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=WEBGL_ARGS)
            try:
                ctx = browser.new_context(**phone_args(VIEW), service_workers="block")
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/#almanac" % httpd.server_address[1], wait_until="load")
                pg.wait_for_function("() => typeof openAlmanacEarth === 'function'", timeout=120_000)
                pg.evaluate("openAlmanacEarth({ target: 'earth' })")
                pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
                pg.evaluate("() => new Promise((ok) => { _aePreset('moon'); _aeWhenSites(() => setTimeout(ok, 300)); })")
                pg.evaluate("() => _aeSiteVisit('moon', _aeLm.moon.filter((r) => r[0] === 'Apollo 11')[0], true)")
                pg.wait_for_function("() => _ae.site && _ae.site.rover && _ae.site.fr && typeof _asDirOpen === 'function'", timeout=READY_MS, polling=100)
                yield pg
            finally:
                browser.close()
    finally:
        if httpd:
            httpd.shutdown()
            httpd.server_close()
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


def _rows(pg):
    return pg.evaluate("() => { var r = _aeLm.moon.filter((x) => x[0] === 'Apollo 11' || x[0] === 'Apollo 12'); return r.map((x) => [x[0], x[1], x[2]]); }")


def test_known_pair_of_landings(page):
    rows = {r[0]: r for r in _rows(page)}
    d, _ = _gc(rows["Apollo 11"][1], rows["Apollo 11"][2], rows["Apollo 12"][1], rows["Apollo 12"][2])
    assert abs(d - KNOWN_PAIR_M) < 10_000, d


def test_pill_matches_independent_great_circle(page):
    rows = {r[0]: r for r in _rows(page)}
    # (the list opens on the nearest few; More shows the rest)
    page.evaluate("() => { var st = _ae.site; st.rover.hdg = 0.7; _asDirOpen(st); var m = document.getElementById('as-dirmore'); if (m) m.click(); }")
    names = page.evaluate("() => Array.prototype.map.call(document.querySelectorAll('#as-dirlist button[data-dir]'), (b) => b.firstChild.textContent)")
    assert "Apollo 12" in names and "Apollo 11" not in names, names
    page.evaluate("() => { var b = Array.prototype.filter.call(document.querySelectorAll('#as-dirlist button[data-dir]'), (x) => x.firstChild.textContent === 'Apollo 12')[0]; b.click(); }")
    page.wait_for_function("() => { var p = document.getElementById('as-dirpill'); return p && !p.hidden && _ae.site.dirNow; }", timeout=10_000)
    s = page.evaluate("() => { var st = _ae.site, r = _aeSiteState(); return { rover: r.rover, dir: r.dir, hdg: st.rover.hdg, rot: document.querySelector('#as-dirpill .as-dirarrow').style.transform, text: document.querySelector('#as-dirpill .as-dirtext').textContent }; }")
    d, b = _gc(s["rover"]["lat"], s["rover"]["lon"], rows["Apollo 12"][1], rows["Apollo 12"][2])
    assert abs(s["dir"]["now"]["d"] - d) < DIST_TOL_M, (s["dir"]["now"]["d"], d)
    want = _wrap(b - (-math.degrees(s["hdg"])))
    got = float(s["rot"].replace("rotate(", "").replace("deg)", ""))
    assert abs(_wrap(got - want)) < ANGLE_TOL_DEG, (got, want)
    assert s["text"].startswith("Apollo 12") and ("km" in s["text"] or "mi" in s["text"]), s["text"]


def test_arrow_follows_the_heading_and_clears(page):
    # (it picks its own place, so it runs alone as well as after the others)
    page.evaluate("() => { var st = _ae.site; _asDirBuild(); _asDirSet(st, _asDirRows(st, _asDirHere(st))[0]); }")
    before = page.evaluate("() => { var st = _ae.site; st.dirAt = 0; _asDirTick(st); return st.dirNow.rel; }")
    after = page.evaluate("() => { var st = _ae.site; st.rover.hdg += 0.5; st.dirAt = 0; _asDirTick(st); return st.dirNow.rel; }")
    assert abs(_wrap(after - before) - math.degrees(0.5)) < ANGLE_TOL_DEG, (before, after)
    page.evaluate("() => _asDirSet(_ae.site, null)")
    assert page.evaluate("() => document.getElementById('as-dirpill').hidden && !_ae.site.dir")
