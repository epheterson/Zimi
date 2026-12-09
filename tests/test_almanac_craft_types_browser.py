"""Flying to a Sent object with no NASA model shows its kind's mesh on arrival, never a bare dot.

A deep-space probe (Solar Orbiter), a lunar orbiter that came down (Lunar Orbiter 1) and a lander that crashed (Luna 25): each flight
ends with the craft's triangles on screen, wide enough to be seen (not a few pixels), in its own colours. In headless Chromium at a phone's size.

Run: pytest tests/test_almanac_craft_types_browser.py -v -p no:randomly
"""

import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from browser_slots import WEBGL_ARGS

GL_ARGS = WEBGL_ARGS + ["--disable-accelerated-2d-canvas"]
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402

# Local gate: flights to craft with no model of their own.
pytestmark = pytest.mark.local_gate
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 240_000
MIN_PX = 40  # the craft stands at least this wide on arrival (a dot is a few pixels)
SHOT_DIR = os.environ.get("ZIMI_SHOT_DIR")

# What reads the craft on screen: its mesh's triangles, its width in CSS px, and the colours it was painted with.
STATE = """(k) => {
  var I = k.indexOf('sent:') === 0 ? (_ae.spotCraft && _ae.spotCraft.I) : (_ae.gl.crafts && _ae.gl.crafts[k]);
  if (!I || !I.root.visible) return null;
  var d = I.d, span = d.span * d.metres / 1000 / AE_EARTH_RADIUS_KM, p = I.root.position;
  return { tris: d.idx.length / 3, px: _aeCraftPx(span, [p.x, p.y, p.z]), model: I.model, bus: d.look[0].rgb, dish: d.look[2].rgb, metres: d.span * d.metres,
    fly: !!_ae.fly, target: _ae.target };
}"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("ctypes")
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
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script(
                "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
                % (PLACE, PLACE)
            )
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=120_000)
            pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
            pg.evaluate("() => { _aeShowGo(false); _aeSentStart(); _aeTracksLoad(); _aeLmLoad(); }")
            pg.wait_for_function("() => !!_aeSent && !!_aeTracks && !!_aeLm && typeof _aeCtypeJoin === 'function' && !!_aeCtype.rows", timeout=60_000)
            yield pg
            assert errors == []
        finally:
            br.close()


def test_a_craft_with_no_model_of_its_own_is_left_out_by_default(page):
    """Drawn only as its kind, it is neither in the Sent list, nor a dot, nor a mesh (AE_CTYPE_SHOW is the later toggle)."""
    got = page.evaluate("""() => {
      var only = _aeSent.objects.filter(function (o) { return _aeCtypeOnly(o); }).map(function (o) { return o.id; });
      var listed = _aeSentListedObjects().map(function (o) { return o.id; });
      var tracked = _aeSent.objects.filter(function (o) { return o.where && o.where.track && AE_CTYPE_HIDE[o.where.track]; })
        .map(function (o) { return o.where.track; });
      return { show: AE_CTYPE_SHOW, only: only, leaked: only.filter(function (id) { return listed.indexOf(id) >= 0; }),
        meshes: tracked.filter(function (k) { return !!AE_CRAFT_MODEL[k]; }), found: _aeSentFind('solar orbiter') };
    }""")
    assert got["show"] is False
    assert "luna25" in got["only"] and "lunarorbiter1" in got["only"] and len(got["only"]) > 20, got
    assert got["leaked"] == [] and got["meshes"] == [], got
    assert "sent:solarorbiter" not in got["found"] or "solarorbiter" not in got["only"], got


@pytest.fixture(scope="module")
def shown(page):
    """The later toggle on: the kinds' models come back."""
    page.evaluate("() => { AE_CTYPE_SHOW = true; return _aeCtypeJoin(_aeSent).then(function () { _ae.dirty = true; _aeKick(); }); }")
    page.wait_for_timeout(1500)  # a frame places the probes that were left out
    return page


def _arrive(pg, craft, ident):
    pg.evaluate("(id) => _aeSentPick(AE_SENT + id)", ident)
    pg.wait_for_function(
        "(k) => { _ae.dirty = true; _aeKick(); return !_ae.fly && !!(%s)(k); }" % STATE,
        arg=craft,
        timeout=90_000,
        polling=300,
    )
    pg.wait_for_timeout(2500)  # the camera's descent to a craft on the ground settles
    st = pg.evaluate("(%s)" % STATE + "('%s')" % craft)
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOT_DIR, ident + ".png"))
    return st


@pytest.mark.parametrize(
    "ident, craft, kind",
    [
        ("solarorbiter", "solarorbiter", "probe"),
        ("lunarorbiter1", "sent:lunarorbiter1", "orbiter"),
        ("luna25", "sent:luna25", "lander"),
    ],
)
def test_arrival_shows_the_kinds_mesh(shown, ident, craft, kind):
    page = shown
    st = _arrive(page, craft, ident)
    assert st["model"] == "ct:" + ident
    assert st["tris"] >= 100, st
    assert st["px"] >= MIN_PX, st
    row = page.evaluate("(id) => _aeCtypeRow(id)", ident)
    assert row[0] == kind
    assert abs(st["metres"] - row[1]) < 0.01 * row[1], (st, row)
    # painted in the row's own colours, not the kind's defaults for every craft
    look = page.evaluate("(n) => AE_CTYPE_LOOK[n].rgb", row[2])
    assert st["bus"] == pytest.approx(look, abs=1e-6)


def test_one_kind_serves_craft_in_different_colours(shown):
    page = shown
    page.evaluate("() => _aeCraftLoad('ct:lcross')")
    page.wait_for_function("() => typeof _aeCraftParse === 'function'", timeout=30_000)
    a = page.evaluate("() => _aeCtypeData('ct:lcross').then(function (d) { return d.look[0].rgb; })")
    b = page.evaluate("() => _aeCtypeData('ct:ranger7').then(function (d) { return d.look[0].rgb; })")
    assert a != b
