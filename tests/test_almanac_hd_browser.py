"""Almanac HD in the 3D view: tiles by view, nothing without it, and the offer.

A small Almanac HD is built here (three levels of solid tiles), served by Zimi, and the Earth view is driven in
headless Chromium at a phone's size. Without it the view asks for no tile and draws its one map; with it, far away
it draws level 0, close in the deepest level over what is in sight only, and the body's one map stays under them.

Run: pytest tests/test_almanac_hd_browser.py -v
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS
from tests.kit_almanac_hd_browser import GL_ARGS, LEVELS, PLACE, READY_MS, VIEW, WAIT_MS, _build_hd, _open_earth, _serve, _settle, browser  # noqa: E402,F401
OFFER = {
    "installed": False,
    "kind": None,
    "mode": "ask",
    "locked": None,
    "offer": {"file": "zimi_almanac_hd_2026-11.zim", "size": 312_000_000},
    "offers": {"hd": {"size": 312_000_000}, "max": {"size": 4_820_000_000}},
    "downloading": None,
    "can_change": True,
}




#: What the library holds: nothing; the HD flavour of the Almanac (tiles under hd/) under each generation of file names
#: (1.16.1's ``zimi_almanac_hd_<month>``, 1.16.0's ``zimi_almanac_maxi_<month>``); or 1.15.3's tiles-only ZIM.
KINDS = {
    "without": None,
    "flavour": "/w/zimi_almanac_hd/hd/",
    "flavour-1160-names": "/w/zimi_almanac_maxi/hd/",
    "tiles-only": "/w/zimi_almanac_hd/",
}






@pytest.fixture(params=list(KINDS), ids=list(KINDS))
def served(request, tmp_path):
    import zimi.server as srv

    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    httpd = _serve(tmp_path, request.param)
    yield request.param != "without", "http://127.0.0.1:%d" % httpd.server_address[1], KINDS[request.param]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old




DRAWN = "() => _ae.gl.hd ? _ae.gl.hd.bodies[0].drawn.map(n => n.z) : null"




def test_tiles_by_view(browser, served):
    with_hd, url, base = served
    ctx, pg, tiles = _open_earth(browser, url, base=base or "/w/zimi_almanac_")
    try:
        if not with_hd:
            pg.wait_for_timeout(2500)
            assert pg.evaluate("_ae.gl.hd") is None
            assert tiles == []
            assert pg.evaluate("_ae.gl.earth.material.visible") is True
            # The one base map sets the closest stop (_aeCloseStop: where its texels stay sharp), never nearer than the body's own limit.
            assert pg.evaluate("AE_TARGETS.earth.floor") == pytest.approx(1.12)
            assert pg.evaluate("AE_TARGETS.earth.min") == pytest.approx(pg.evaluate("Math.max(AE_TARGETS.earth.floor, _aeSharpMin('earth', _ae.gl))"))
            return
        # A data pack: served to the view, listed nowhere (Home, the library's grid).
        listed = pg.evaluate("() => fetch('/list').then(r => r.json()).then(l => (Array.isArray(l) ? l : l.zims).map(z => z.name))")
        assert not [n for n in listed if n.startswith("zimi_almanac_")], listed
        # Every tile came from where this library keeps them: inside the flavour's hd/, or the tiles-only ZIM's root.
        # The view is ready before its first tiles are asked for (hd.json is read after the satellites answer).
        pg.wait_for_function("() => _ae.gl.hd && _ae.gl.hd.bodies[0].drawn.length > 0", timeout=WAIT_MS, polling=200)
        assert tiles and all(base in u for u in tiles), (base, tiles[:3])
        # Far: level 0 covers the Earth, and its one map steps aside. Far enough that a level-0 tile covers no more
        # device pixels than it has (nearer, at 8 Earth radii and 2x, level 2 is the right choice, and the old check
        # passed only while level 2's tiles were still on their way), not so far the Earth is under 40 px and asks for
        # none. Worked out from the view's own numbers, the flight in done.
        pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }", timeout=WAIT_MS, polling=200)
        far = pg.evaluate("""() => { var d = Math.PI * _aeFocalPx() * _ae.gl.dpr / (AE_HD_TILE_PX * AE_HD_SPLIT) + 2.5;
            _ae.dist = d; _ae.dirty = true; _aeKick(); return { dist: d, radiusPx: _aeFocalPx() / d }; }""")
        assert far["radiusPx"] > 40, far
        _settle(
            pg,
            "() => { var d = ("
            + DRAWN
            + ")(); return d && d.length && d.every(z => z === 0); }",
        )
        # The one map stays under the tiles, refused the pixels they cover (their mark in the stencil): never see-through.
        assert pg.evaluate("(() => { var m = _ae.gl.earth.material, t = _ae.gl.hd.bodies[0].drawn[0].mesh; return m.visible && m.stencilWrite && m.stencilFunc === AE_THREE_NOT_EQUAL_STENCIL && t.material.stencilZPass === AE_THREE_REPLACE_STENCIL && t.material.stencilRef === m.stencilRef && t.renderOrder < _ae.gl.earth.renderOrder; })()") is True
        # The camera may come nearer with tiles to show it.
        assert pg.evaluate("AE_TARGETS.earth.min") < 1.1
        # Close in over one place: the deepest level, and only what is in sight.
        pg.evaluate(
            "_ae.fly = null; _ae.dist = AE_TARGETS.earth.min; _ae.dirty = true; _aeKick()"
        )
        _settle(
            pg,
            "() => { var d = ("
            + DRAWN
            + ")(); return d && d.length && d.every(z => z === 2); }",
        )
        deep = [u for u in tiles if "/earth/day/2/" in u]
        assert 0 < len(deep) < 32, deep
        assert not any(
            "/earth/night/2/" in u for u in tiles
        ), "night stops at its deepest level"
        # The Moon's relief: lit through its own shader, read in colour (east and north tilt), not as one channel.
        # Its tiles are asked for once the Moon is big enough to need them.
        pg.evaluate("_aePreset('moon')")
        _settle(pg, "() => { var b = _ae.gl.hd.bodies.filter(b => b.key === 'moon')[0]; var n = b.nodes['0/0/0'];"
                    " return !_ae.fly && n && n.tex['moon/relief'] && n.tex['moon/relief'].isTexture; }")
        moon = pg.evaluate("""() => { var b = _ae.gl.hd.bodies.filter(b => b.key === 'moon')[0];
            var n = b.nodes['0/0/0'], t = n && n.tex['moon/relief'], a = n && n.tex['moon/albedo'];
            return { relief: b.frag.indexOf('reliefMap') >= 0, maps: b.maps.map(m => m.uni),
                     reliefRed: t && t.isTexture ? t.format === AE_THREE_RED_FORMAT : null,
                     albedoRed: a && a.isTexture ? a.format === AE_THREE_RED_FORMAT : null }; }""")
        assert moon["relief"] and moon["maps"] == ["moonMap", "reliefMap"], moon
        assert moon["reliefRed"] is False and moon["albedoRed"] is True, moon
        # Over the Apollo 11 site the Moon goes past its max, into the insert; outside it, never.
        pg.evaluate("""() => { var row = _aeLm && _aeLm.moon ? _aeLm.moon.filter(r => r[0] === 'Apollo 11')[0] : ['Apollo 11', 0.67408, 23.47297, 'landing', '', 0];
            _ae.fly = null; _aeLmFly('moon', row); _ae.fly = null; _ae.dist = AE_TARGETS.moon.min; }""")
        _settle(pg, "() => { var b = _ae.gl.hd.bodies.filter(b => b.key === 'moon')[0]; return b.drawn.some(n => n.z === 2); }")
        deep = pg.evaluate("_ae.gl.hd.bodies.filter(b => b.key === 'moon')[0].drawn.filter(n => n.z === 2).map(n => [n.x, n.y])")
        assert all(4 <= x <= 5 and 0 <= y <= 1 for x, y in deep), deep
        assert not any("/moon/albedo/2/" in u and not any("/moon/albedo/2/%d/%d.webp" % (x, y) in u for x in (4, 5) for y in (0, 1)) for u in tiles)
    finally:
        ctx.close()


def test_the_offer_line(browser, served):
    with_hd, url, base = served
    if with_hd:
        pytest.skip("offered only while it is not installed")
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=OFFER)
    try:
        pg.wait_for_function(
            "() => !document.getElementById('ae-hd').hidden", timeout=20_000
        )
        text = pg.evaluate("() => document.getElementById('ae-hd').textContent")
        assert "312" in text and "MB" in text, text
        pg.wait_for_function("() => /312/.test(_aeCapNow())", timeout=15_000)   # said in the caption slot once the first visit's hint has gone by
        pg.evaluate("() => document.getElementById('ae-hd-later').click()")   # (its button stays in the page, unseen: the caption and the world sheet press it)
        assert pg.evaluate("document.getElementById('ae-hd').hidden")
        assert pg.evaluate("localStorage.getItem('zimi_alm_hd_later')") == "1"
    finally:
        ctx.close()


def _open_gear(pg):
    """Press the gear (its button stays in the page, unseen: the name pill's sheet presses it) and wait for the sheet to be
    drawn: the gear's rows come from a file loaded on the first call, so on a slow machine they are not there at once."""
    pg.evaluate("() => document.getElementById('ae-gear').click()")
    pg.wait_for_function("() => { const b = document.getElementById('ae-set-body'); return !!b && b.children.length > 0; }", timeout=30_000)


@pytest.mark.parametrize("who", ["admin", "viewer", "never"])
def test_the_gear_keeps_hd_after_not_now(browser, served, who):
    """Not now hides the line under the controls, never the way to it: the gear keeps a row for Almanac HD with its
    size and Download for someone who may; for anyone else it says who can add it; under Never there is none."""
    with_hd, url, base = served
    if with_hd:
        pytest.skip("offered only while it is not installed")
    st = dict(OFFER, can_change=who == "admin", mode="never" if who == "never" else "ask")
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=st)
    try:
        pg.wait_for_function("() => !!_ae.hdSt", timeout=20_000)
        if who == "admin":
            pg.evaluate("() => document.getElementById('ae-hd-later').click()")
        _open_gear(pg)
        row = pg.evaluate("() => { var r = document.querySelector('#ae-set-body .ae-set-hd'); return r ? r.innerText : null; }")
        if who in ("never", "viewer"):
            assert row is None, row   # data and downloads are the owner's, in Manage: anyone else is shown the display rows only
        else:
            assert row and "Sharper Earth, Moon and planets" in row and "312" in row and "Maximum" in row, row
            enabled = pg.evaluate("Array.prototype.filter.call(document.querySelectorAll('.ae-hd-kind'), r => !r.disabled).length")
            assert enabled == (2 if who == "admin" else 0), row
    finally:
        ctx.close()


def test_the_gear_offers_two_sizes_and_choosing_maximum_starts_it(browser, served):
    """HD installed: the gear marks it and offers Maximum with its size; choosing it asks the server for Maximum."""
    with_hd, url, base = served
    if with_hd:
        pytest.skip("the status is the routed one")
    st = dict(OFFER, installed=True, kind="hd", offer=None, offers={"max": {"size": 4_820_000_000}})
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=st)
    asked = []

    def start(route):
        asked.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body=json.dumps(dict(st, can_change=True)))

    pg.route("**/manage/almanac-hd", start)
    try:
        pg.wait_for_function("() => !!_ae.hdSt", timeout=20_000)
        _open_gear(pg)
        kinds = pg.evaluate("Array.prototype.map.call(document.querySelectorAll('.ae-hd-kind'), r => [r.value, r.checked, r.disabled])")
        assert kinds == [["hd", True, False], ["max", False, False]], kinds
        row = pg.inner_text("#ae-set-body .ae-set-hd")
        assert "Installed" in row and "4.8" in row, row
        pg.click(".ae-hd-kind[value=max]")
        pg.wait_for_function("() => true")
        pg.wait_for_timeout(500)
        assert asked == [{"start": True, "kind": "max"}], asked
    finally:
        ctx.close()


@pytest.mark.parametrize("flavour", ["standard", "flavour", "flavour-1160-names"])
def test_a_flavour_opened_alone_is_the_almanac_and_the_hd_one_draws_its_own_tiles(browser, tmp_path, flavour):
    """What Kiwix does: the ZIM's page with nothing of Zimi's app around it (?raw=1), reading only its own files. The
    standard flavour starts with no page error and no tile; the HD flavour draws the sharp tiles from hd/ inside itself."""
    import zimi.server as srv

    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    if flavour != "standard":
        httpd = _serve(tmp_path, flavour)
        page = KINDS[flavour][: -len("hd/")] + "index.html?raw=1"
    else:
        from zimi import ownzims

        (tmp_path / "zims").mkdir()
        ownzims.write_zim(next(o for o in ownzims.OWN if o.name == "zimi_almanac"), str(tmp_path / "zims" / "zimi_almanac_2026-11.zim"))
        httpd = _serve(tmp_path, "without", fresh=False)
        page = "/w/zimi_almanac/index.html?raw=1"
    ctx = browser.new_context(viewport=VIEW, device_scale_factor=2, has_touch=True, is_mobile=True, service_workers="block", reduced_motion="reduce")
    ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); } catch (e) {}" % PLACE)
    pg = ctx.new_page()
    reqs, errors = [], []
    pg.on("request", lambda r: reqs.append(r.url))
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto("http://127.0.0.1:%d%s" % (httpd.server_address[1], page), wait_until="load")
        pg.wait_for_function("() => typeof openAlmanacEarth === 'function'", timeout=120_000)
        pg.evaluate("openAlmanacEarth({ target: 'earth' })")
        pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
        if flavour == "standard":
            pg.wait_for_timeout(2500)
            assert pg.evaluate("_ae.gl.hd") is None and not [u for u in reqs if "/hd/" in u and u.endswith(".webp")]
        else:
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !!_ae.gl.hd; }", timeout=WAIT_MS, polling=250)
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }", timeout=WAIT_MS, polling=200)
            pg.evaluate("_ae.dist = AE_TARGETS.earth.min; _ae.dirty = true; _aeKick()")
            _settle(pg, "() => { var d = (" + DRAWN + ")(); return d && d.length && d.every(z => z === 2); }")
            tiles = [u for u in reqs if u.endswith(".webp") and "/earth/day/" in u and "/hd/" in u]
            assert tiles and all(KINDS[flavour] + "earth/day/" in u for u in tiles), tiles[:3]
            others = [n for n in ("zimi_almanac_hd", "zimi_almanac_maxi") if "/w/%s/" % n not in KINDS[flavour]]
            assert not [u for u in reqs if any("/w/%s/" % n in u for n in others)]
        assert errors == []
    finally:
        ctx.close()
        httpd.shutdown()
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
def test_the_earth_opens_cold_with_the_hd_set_installed_and_is_not_black(
    browser, tmp_path
):
    """The first frames have the camera at the body's centre. HD's closest-approach guard once took a latitude from
    that (0/0 = NaN), the view's distance became NaN, the opening flight never ended and the Earth stayed black, only
    with HD in the library. Every other test here opens with reduced motion or after a preset, which hides it: this one
    opens the Earth cold, with the view's own flight, and reads what a person sees."""
    import io

    from PIL import Image

    import zimi.server as srv

    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    httpd = _serve(tmp_path, "flavour")
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(
            "http://127.0.0.1:%d/#almanac" % httpd.server_address[1], wait_until="load"
        )
        pg.wait_for_function(
            "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
            timeout=120_000,
        )
        pg.evaluate("openAlmanacEarth({ target: 'earth' })")
        pg.wait_for_function(
            "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
            timeout=READY_MS,
            polling=200,
        )
        pg.wait_for_function(
            "() => _ae.gl.hd && _ae.gl.hd.bodies[0].drawn.length > 0",
            timeout=WAIT_MS,
            polling=200,
        )
        # The opening flight ends by itself, whatever the frame rate: no wait is raised to hide a distance that is not a number.
        pg.wait_for_function(
            "() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }",
            timeout=READY_MS,
            polling=200,
        )
        state = pg.evaluate(
            "() => ({ dist: _ae.dist, min: AE_TARGETS.earth.min, max: AE_TARGETS.earth.max, drawn: _ae.gl.hd.bodies[0].drawn.length })"
        )
        assert (
            state["dist"] is not None and state["min"] is not None
        ), state  # JSON turns NaN into null
        assert pg.evaluate(
            "isFinite(_ae.dist) && isFinite(AE_TARGETS.earth.min)"
        ), state
        pg.wait_for_timeout(1500)
        shot = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        w, h = shot.size
        box = shot.crop((w // 4, h // 3, 3 * w // 4, 2 * h // 3)).resize((50, 50))
        lit = sum(1 for p in box.getdata() if max(p) > 25) / 2500
        assert lit > 0.3, "the globe is black: %.0f%% of the middle is lit" % (
            100 * lit
        )
        assert errors == []
    finally:
        ctx.close()
        httpd.shutdown()
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


INSTALLED = dict(OFFER, installed=True, kind="hd", offer=None, offers={"max": {"size": 4_820_000_000}},
                 sizes={"hd": 1_983_068_162}, absent={})


def _remove_route(pg, after):
    """Answers the gear's remove with ``after`` (the server's new state) and records what was asked."""
    asked = []

    def answer(route):
        asked.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body=json.dumps(dict(after, can_change=True, freed=1_983_068_162)))

    pg.route("**/manage/almanac-hd", answer)
    return asked


def test_the_gear_says_the_space_a_size_takes_and_removing_it_asks_once(browser, served):
    with_hd, url, base = served
    if with_hd:
        pytest.skip("the status is the routed one")
    after = dict(OFFER, installed=False, kind=None, sizes={}, absent={})
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=INSTALLED)
    asked = _remove_route(pg, after)
    try:
        pg.wait_for_function("() => !!_ae.hdSt", timeout=20_000)
        _open_gear(pg)
        row = pg.inner_text("#ae-set-body .ae-set-hd")
        assert "Installed" in row and "2.0 GB" in row or "1.98 GB" in row or "1.9" in row, row
        box = pg.locator(".ae-hd-rm").bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
        pg.click(".ae-hd-rm")
        assert asked == []                                     # the first press only asks
        assert "free" in pg.inner_text(".ae-hd-rm-yes")
        pg.click(".ae-hd-rm-no")
        assert asked == [] and pg.is_visible(".ae-hd-rm")      # Cancel puts it back
        pg.click(".ae-hd-rm")
        pg.click(".ae-hd-rm-yes")
        pg.wait_for_timeout(600)
        assert asked == [{"remove": True, "kind": "hd"}], asked
        assert pg.locator(".ae-hd-rm").count() == 0            # nothing left to remove; the offer is there again
        assert pg.evaluate("_ae.hdSt.installed") is False and pg.evaluate("localStorage.getItem('zimi_alm_hd_later')") == "0"
    finally:
        ctx.close()


def test_a_viewer_who_may_not_download_may_not_remove(browser, served):
    with_hd, url, base = served
    if with_hd:
        pytest.skip("the status is the routed one")
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=dict(INSTALLED, can_change=False))
    try:
        pg.wait_for_function("() => !!_ae.hdSt", timeout=20_000)
        _open_gear(pg)
        assert pg.locator("#ae-set-body .ae-set-hd").count() == 0 and pg.locator(".ae-hd-rm").count() == 0   # (the downloads are in Manage, for the owner)
    finally:
        ctx.close()


def test_a_maximum_the_release_does_not_carry_is_said_in_the_gear(browser, served):
    with_hd, url, base = served
    if with_hd:
        pytest.skip("the status is the routed one")
    ctx, pg, _tiles = _open_earth(browser, url, route_hd=dict(INSTALLED, offers={}, absent={"max": "missing"}))
    try:
        pg.wait_for_function("() => !!_ae.hdSt", timeout=20_000)
        _open_gear(pg)
        kinds = pg.evaluate("Array.prototype.map.call(document.querySelectorAll('.ae-hd-kind'), r => [r.value, r.checked, r.disabled])")
        assert kinds == [["hd", True, False], ["max", False, True]], kinds
        assert "Not in this version" in pg.inner_text("#ae-set-body .ae-set-hd")
    finally:
        ctx.close()


def test_removing_the_installed_size_puts_the_standard_maps_back_without_a_reload(browser, served):
    with_hd, url, base = served
    if not with_hd or not base.endswith("/hd/"):
        pytest.skip("needs the flavour's tiles installed")
    after = dict(OFFER, installed=False, kind=None, sizes={}, absent={})
    ctx, pg, tiles = _open_earth(browser, url, route_hd=dict(INSTALLED, base=base, parts={}), base=base)
    asked = _remove_route(pg, after)
    try:
        pg.wait_for_function("() => _ae.gl.hd && _ae.gl.hd.bodies[0].drawn.length > 0", timeout=WAIT_MS, polling=200)
        assert pg.evaluate("_ae.gl.earth.material.stencilWrite") is True   # the one map gives way to the tiles where they are
        _open_gear(pg)
        pg.click(".ae-hd-rm")
        pg.click(".ae-hd-rm-yes")
        pg.wait_for_function("() => !_ae.gl.hd", timeout=20_000)
        assert asked == [{"remove": True, "kind": "hd"}]
        assert pg.evaluate("_ae.hdInstalled") is False
        assert pg.evaluate("_ae.gl.earth.material.visible && !_ae.gl.earth.material.stencilWrite") is True     # the one map again, all of it
        # ...and the base map's own closest stop (sharp texels), not the HD tiles' nearer one.
        _settle(pg, "() => AE_TARGETS.earth.min > AE_MIN_DIST_EARTH * 1.5")
        assert pg.evaluate("AE_TARGETS.earth.min") == pytest.approx(pg.evaluate("Math.max(AE_TARGETS.earth.floor, _aeSharpMin('earth', _ae.gl))"))
        seen = len(tiles)
        pg.wait_for_timeout(1500)
        assert len(tiles) == seen                                       # nothing asks for a tile any more
    finally:
        ctx.close()
