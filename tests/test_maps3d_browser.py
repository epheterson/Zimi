"""A map for any place, and the installed map's roads and names on the 3D Earth.

a map for any place from every view (open the installed map that holds it, or offer the right one to
download), and maps in the 3D world (as the camera comes down, the map's streets and place names appear on the globe;
where no map holds what is looked at, a quiet hint to get one).

The library here has a Kiwix-shaped map of France and its neighbours, made in this file: real Mapbox Vector Tiles with a
``transportation`` layer (roads in four classes) and a ``place`` layer (Paris and towns), at every zoom the camera can
ask for round Paris. In headless Chromium at a phone's size:
  - the place card of Paris carries a map button that opens that map there, and one of Tokyo (no map here) offers the
    maps worth downloading, from the catalogs Zimi ships;
  - Go to's found rows carry the same button;
  - low over Paris the roads and names are laid on the globe (a screenshot, read by eye), and far out they are gone;
  - low over Tokyo, with no map there, the chip offers the map to get and nothing is drawn.

Run: pytest tests/test_maps3d_browser.py -v   (browser tests share two slots across runs)
"""

import json
import os
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_places_browser import GL_ARGS, PARIS, _type  # noqa: E402
from tests.kit_almanac_places_browser import _open as _open_view  # noqa: E402


def _open(browser, base):
    """The 3D view, in the app shell, with its maps on."""
    ctx, pg, errors = _open_view(browser, base)
    assert pg.evaluate("_aeMapsShell()")
    return ctx, pg, errors
from tests.kit_mapplaces import (
    EXTENT,
    _field,
    _tile_xy,
    _uint_field,
    _varint,
    _zigzag,
)  # noqa: E402
from tests.kit_place_autocomplete import _place_layer  # noqa: E402

NAME = "maps_en_demo_2026-06"
MAP = "maps_en_demo"
OSLO = (59.91, 10.75)  # the map's second centre, at 60 degrees, where geodetic and geocentric latitude differ most
BOUNDS = [[-5.0, 41.0], [15.0, 62.0]]
TOKYO = (35.68, 139.69)
Z_RANGE = range(2, 13)
AROUND = 3  # tiles each side of Paris's, at every zoom
SHOTS = os.environ.get("MAPS3D_SHOTS", "")  # a folder to keep the screenshots in
TOWNS = [
    ("city", {"name": "Paris", "rank": 1, "capital": 2}, PARIS),
    ("town", {"name": "Versailles"}, (48.804, 2.134)),
    ("town", {"name": "Saint-Denis"}, (48.936, 2.357)),
    ("town", {"name": "Meaux"}, (48.96, 2.88)),
    ("town", {"name": "Melun"}, (48.54, 2.66)),
    ("city", {"name": "Oslo", "rank": 2}, OSLO),
    ("city", {"name": "Orléans", "rank": 4}, (47.90, 1.909)),
    ("city", {"name": "Reims", "rank": 5}, (49.258, 4.032)),
]


def _road_layer(z):
    """A ``transportation`` layer: a motorway across the middle, a primary down it, more as the zoom allows."""
    keys, values, feats = ["class"], [], []
    lines = [("motorway", (0, 0.5), (1, 0.5)), ("primary", (0.5, 0), (0.5, 1))]
    if z >= 7:
        lines += [("secondary", (0, 0.2), (1, 0.8)), ("secondary", (0.2, 0), (0.8, 1))]
    if z >= 9:
        lines += [
            ("tertiary", (0, 0.75), (1, 0.75)),
            ("minor", (0.25, 0), (0.25, 1)),
            ("minor", (0.75, 0), (0.75, 1)),
        ]
    for cls, a, b in lines:
        values.append(_field(1, cls.encode()))
        ax, ay = round(a[0] * EXTENT), round(a[1] * EXTENT)
        bx, by = round(b[0] * EXTENT), round(b[1] * EXTENT)
        geom = [
            1 | (1 << 3),
            _zigzag(ax),
            _zigzag(ay),
            2 | (1 << 3),
            _zigzag(bx - ax),
            _zigzag(by - ay),
        ]
        feats.append(
            _field(2, b"".join(_varint(t) for t in (0, len(values) - 1)))
            + _uint_field(3, 2)
            + _field(4, b"".join(_varint(g) for g in geom))
        )
    layer = _uint_field(15, 2) + _field(1, b"transportation")
    layer += b"".join(_field(2, f) for f in feats)
    layer += b"".join(_field(3, k.encode()) for k in keys)
    layer += b"".join(_field(4, v) for v in values)
    layer += _uint_field(5, EXTENT)
    return _field(3, layer)


def _map_files(centre=PARIS, bounds=BOUNDS):
    files = {
        "content/config.json": json.dumps(
            {"boundingBox": bounds, "maxzoom": 12}
        ).encode()
    }
    for z in Z_RANGE:
        n = 2**z
        # The demo map also carries Oslo's tiles (a road at 60 degrees); a map of elsewhere carries its own centre only.
        for at in (PARIS, OSLO) if centre == PARIS else (centre,):
            cx, cy, _fx, _fy = _tile_xy(z, *at)
            for x in range(cx - AROUND, cx + AROUND + 1):
                for y in range(cy - AROUND, cy + AROUND + 1):
                    if not (0 <= x < n and 0 <= y < n):
                        continue
                    here = [t for t in TOWNS if _tile_xy(z, *t[2])[:2] == (x, y)] if centre == PARIS else []
                    files[f"tiles/{z}/{x}/{y}.pbf"] = _road_layer(z) + (
                        _place_layer(z, here) if here else b""
                    )
    return files


def _serve(root):
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi import mapplaces
    from zimi.http import ZimHandler

    zdir = root / "zims"
    zdir.mkdir()
    (root / "data").mkdir()
    import wiki_fixture
    from conftest_zim import build_fixture_zim

    wiki_fixture.build_library(str(zdir))
    build_fixture_zim(
        str(zdir / f"{NAME}.zim"),
        {"Scraper": "maps2zim v0.2.1"},
        files=_map_files(),
        main_path="content/config.json",
    )
    saved = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(zdir), str(root / "data")
    mapplaces._reset_for_tests()
    srv.load_cache(force=True)
    mapplaces.build_all()  # the towns of the map, so Go to finds them
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, saved


@pytest.fixture(scope="module")
def maplib(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    import zimi.server as srv

    httpd, saved = _serve(tmp_path_factory.mktemp("maps3d_lib"))
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
    env.undo()


def test_map_for_answers_with_the_installed_map_of_paris_and_offers_for_tokyo(maplib):
    import urllib.request

    get = lambda lat, lng: json.load(
        urllib.request.urlopen(f"{maplib}/map-for?lat={lat}&lng={lng}")
    )  # noqa: E731
    paris = get(*PARIS)
    assert [m["name"] for m in paris["installed"]] == [MAP]
    assert paris["offers"] == []
    tokyo = get(*TOKYO)
    assert tokyo["installed"] == []
    assert tokyo["offers"] and all(o["download_url"] for o in tokyo["offers"])


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name))


# Stands the camera over a place at a distance from the Earth's middle, drawn once.
PICK = "([lat, lon]) => _aePlacePick({ name: 'Spot', label: 'Spot', lat: lat, lon: lon, kind: 'town' })"
SET_DIST = "d => { _ae.dist = d; _ae.dirty = true; _aeKick(); }"


def _go_low(pg, lat, lon, dist):
    """Fly over the place (the camera must have arrived, or it looks at where it was), then to the distance."""
    pg.evaluate(PICK, [lat, lon])
    pg.wait_for_function("() => !_ae.fly", timeout=60_000, polling=200)
    pg.evaluate("() => { _ae.mapsAsk = true; }")  # (the person pushing in against the stop: what asks for the map)
    pg.evaluate(SET_DIST, dist)
    # Without Almanac HD the Earth's one map holds the camera far above the roads until the map under it is known
    # (_aeCloseStop): the person pinches again once the stop has given way, and so does this.
    pg.wait_for_function(
        "() => { _ae.dirty = true; _aeKick(); return !!window.AlmanacMaps && AlmanacMaps._known(); }",
        timeout=60_000,
        polling=200,
    )
    pg.evaluate(SET_DIST, dist)


# Open Paris's place card with the link stand-in recording what is opened.
STAND_IN = "() => { window.__opened = null; AlmanacLinks.openHit = function (h, o) { window.__opened = { hit: h, opts: o }; }; }"


def _settled(pg, ready=3):
    pg.wait_for_function(
        "n => window.AlmanacMaps && Object.values(AlmanacMaps._tiles()).filter(t => t.mesh && t.mesh.visible).length >= n",
        arg=ready,
        timeout=120_000,
        polling=300,
    )


def test_the_place_card_opens_the_installed_map_or_offers_one_to_get(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            pg.evaluate(STAND_IN)
            pg.evaluate(
                "p => _aePlacePick({ name: 'Paris', label: 'Paris', lat: p[0], lon: p[1], kind: 'town' })",
                list(PARIS),
            )
            pg.wait_for_selector(".ae-card-map:not([hidden])", timeout=60_000)
            pg.click(".ae-card-map")
            pg.wait_for_function("() => !!window.__opened", timeout=30_000)
            opened = pg.evaluate("window.__opened")
            assert opened["hit"]["zim"] == MAP
            assert (
                opened["opts"]["pos"].startswith("12/48.85")
                or "48.85" in opened["opts"]["pos"]
            ), opened
            # Tokyo: no map of it here; the maps worth getting are offered, smallest region first.
            pg.evaluate(
                "p => _aePlacePick({ name: 'Tokyo', label: 'Tokyo', lat: p[0], lon: p[1], kind: 'town' })",
                list(TOKYO),
            )
            pg.wait_for_selector(".ae-card-map:not([hidden])", timeout=60_000)
            pg.click(".ae-card-map")
            pg.wait_for_selector("#mh-sheet .mh-row", timeout=30_000)
            rows = pg.evaluate(
                "Array.from(document.querySelectorAll('#mh-sheet .mh-row')).map(r => r.textContent)"
            )
            assert 1 <= len(rows) <= 4 and any(
                "Japan" in r or "Asia" in r or "World" in r or "Planet" in r
                for r in rows
            ), rows
            _shot(pg, "tokyo-offers.png")
            # A download the server refuses leaves the sheet up, the row tappable, and no "started" toast.
            pg.evaluate("() => { window.downloadZim = function() { return Promise.resolve(false); }; window.__toasts = []; var s = window._showToast; window._showToast = function(m) { window.__toasts.push(m); return s && s.apply(this, arguments); }; }")
            pg.click("#mh-sheet .mh-row")
            pg.wait_for_timeout(500)
            assert pg.evaluate("!!document.getElementById('mh-sheet') && !document.querySelector('#mh-sheet .mh-busy')")
            assert pg.evaluate("window.__toasts.length") == 0
            pg.keyboard.press("Escape")
            assert pg.evaluate("!document.getElementById('mh-sheet')")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_go_to_rows_carry_the_map_button(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            pg.evaluate(STAND_IN)
            _type(pg, "Paris")
            pg.wait_for_selector("#ae-go-found .ae-go-row", timeout=90_000)
            html = pg.evaluate("document.getElementById('ae-go-found').innerHTML")
            assert "ae-go-map" in html, html
            pg.wait_for_selector("#ae-go-found .ae-go-map", timeout=10_000)
            pg.click("#ae-go-found .ae-go-map")
            pg.wait_for_function("() => !!window.__opened", timeout=30_000)
            assert pg.evaluate("window.__opened.hit.zim") == MAP
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_low_over_a_map_its_roads_and_names_are_on_the_globe_and_far_out_they_are_not(
    maplib,
):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, PARIS[0], PARIS[1], 1.12)
            _settled(pg)
            pg.wait_for_timeout(1500)
            assert pg.evaluate("AlmanacMaps._map().name") == MAP
            _shot(pg, "paris-1.12.png")
            # Nearer: over the map the camera may come down to its own limit.
            _go_low(pg, PARIS[0], PARIS[1], 1.01)
            pg.wait_for_function("() => _ae.dist < 1.05", timeout=30_000)
            pg.wait_for_timeout(3000)
            _shot(pg, "paris-1.01.png")
            low = pg.evaluate("_aeMapsMin()")
            assert low < 1.05, (
                low,
                pg.evaluate(
                    "() => JSON.stringify([AlmanacMaps._state(), _ae.target, _ae.spin, _ae.dist, !!_ae.fly])"
                ),
            )
            # The frame's cost with the map on.
            cost = pg.evaluate(
                "() => { var S = _ae.gl, t0 = performance.now(); for (var i = 0; i < 60; i++) AlmanacMaps.frame(S); return (performance.now() - t0) / 60; }"
            )
            assert cost < 2.0, cost
            # Far out: nothing of the map is drawn, nothing is asked for.
            # (above the Earth's one picture's sharp stop: the roads begin one decade over it)
            _go_low(pg, PARIS[0], PARIS[1], 8)
            pg.wait_for_timeout(1500)
            assert pg.evaluate(
                "Object.values(AlmanacMaps._tiles()).every(t => !t.mesh || !t.mesh.visible || t.mat.uniforms.opacity.value === 0)"
            )
            _shot(pg, "paris-far.png")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_low_over_a_place_the_camera_rides_the_ground_while_the_clock_runs_and_jumps(
    maplib,
):
    """The planet turns under a camera fixed in space: low down the view stays on the place (the terminator still sweeps)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, PARIS[0], PARIS[1], 1.04)
            _settled(pg)
            centre = (
                "() => { var c = AlmanacMaps._state().centre; return [c.lat, c.lon]; }"
            )
            sun = "() => _aeSubsolarPoint(_ae.scene).lon"
            lat0, lon0 = pg.evaluate(centre)
            sun0 = pg.evaluate(sun)
            # A jump of six hours: the Sun's overhead point moves a quarter of the way round, the view does not.
            pg.evaluate("() => _aeGoTo(_aeDisplayMs() + 6 * 3600 * 1000)")
            pg.wait_for_timeout(2500)
            lat1, lon1 = pg.evaluate(centre)
            moved = abs(((pg.evaluate(sun) - sun0 + 540) % 360) - 180)
            assert abs(lat1 - lat0) < 0.3 and abs(lon1 - lon0) < 0.3, (
                (lat0, lon0),
                (lat1, lon1),
            )
            assert moved > 60, moved
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_low_over_ground_no_installed_map_holds_a_quiet_chip_offers_the_map_to_get(
    maplib,
):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, TOKYO[0], TOKYO[1], 1.1)
            pg.wait_for_selector(
                "#ae-maps-chip:not([hidden]) .ae-maps-act", timeout=120_000
            )
            text = pg.inner_text("#ae-maps-chip")
            assert "MB" in text or "GB" in text, text
            assert pg.evaluate("Object.values(AlmanacMaps._tiles()).length") == 0
            _shot(pg, "tokyo-chip.png")
            pg.click("#ae-maps-chip .ae-maps-act")
            pg.wait_for_selector("#mh-sheet .mh-row", timeout=30_000)
            pg.keyboard.press("Escape")
            # Put away with its cross: it stays away from there.
            pg.click("#ae-maps-chip .ae-maps-x")
            assert pg.evaluate("document.getElementById('ae-maps-chip').hidden")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_almanacs_place_line_opens_the_map_of_its_place(maplib):
    from playwright.sync_api import sync_playwright

    place = json.dumps({"lat": PARIS[0], "lon": PARIS[1], "name": "Paris"})
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                has_touch=True,
                is_mobile=True,
                service_workers="block",
            )
            ctx.add_init_script(
                "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
                % (place, place)
            )
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(maplib + "/#almanac", wait_until="load")
            pg.wait_for_selector(
                "[onclick='_almMapHere()']", state="visible", timeout=120_000
            )
            pg.evaluate(STAND_IN)
            pg.wait_for_timeout(1000)
            _shot(pg, "almanac-place-line.png")
            pg.evaluate("_almMapHere()")
            try:
                pg.wait_for_function("() => !!window.__opened", timeout=30_000)
            except Exception:
                raise AssertionError(
                    pg.evaluate(
                        "() => JSON.stringify({ mh: !!window.ZimiMapHere, links: !!window.AlmanacLinks, open: typeof openArticle, loc: _getLocation() })"
                    )
                    + str(errors)
                )
            assert pg.evaluate("window.__opened.hit.zim") == MAP
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


TOKYO_BOUNDS = [[138.0, 34.5], [141.0, 37.0]]
TOKYO_MAP = "maps_en_tokyo_2026-06"


def test_over_a_map_the_floor_is_below_the_ground_band(maplib):
    """The camera reaches the ground band over a map: its floor is where the deepest tile is drawn at its own size."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, PARIS[0], PARIS[1], 1.12)
            _settled(pg)
            floor_km = pg.evaluate("(AlmanacMaps.floor() - 1) * AE_EARTH_RADIUS_KM")
            band_km = pg.evaluate("AE_FLY_REF.bandShare * AE_EARTH_RADIUS_KM")
            assert 0 < floor_km < band_km, (floor_km, band_km)
            # The globe's own stop is above it, and the camera really goes down to it.
            sharp_km = pg.evaluate("(_aeSharpMin('earth', _ae.gl) - 1) * AE_EARTH_RADIUS_KM")
            assert floor_km < sharp_km
            pg.evaluate(SET_DIST, 1.0)
            pg.wait_for_function("() => _ae.dist < 1.01", timeout=30_000)
            alt = pg.evaluate("(_ae.dist - 1) * AE_EARTH_RADIUS_KM")
            assert alt < band_km, (alt, band_km)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_no_chip_over_an_installed_map_only_the_credit(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, PARIS[0], PARIS[1], 1.05)
            _settled(pg)
            pg.wait_for_function(
                "() => { var c = document.getElementById('ae-maps-chip'); return c && !c.hidden; }",
                timeout=30_000,
            )
            pg.wait_for_timeout(1800)  # past the rest an offer would wait for
            assert pg.evaluate("document.querySelectorAll('#ae-maps-chip button').length") == 0
            assert "OpenStreetMap" in pg.inner_text("#ae-maps-chip")
            # Far out the roads are gone, and the credit with them.
            _go_low(pg, PARIS[0], PARIS[1], 8)
            pg.wait_for_function("() => document.getElementById('ae-maps-chip').hidden", timeout=30_000)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_chip_offers_a_map_only_at_the_floor(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            # Above the stop: what would let the camera lower is not yet the question.
            _go_low(pg, TOKYO[0], TOKYO[1], 7.8)
            pg.wait_for_timeout(2500)
            assert not pg.evaluate("_ae.atStop")
            assert pg.evaluate("(() => { var c = document.getElementById('ae-maps-chip'); return !c || c.hidden; })()")
            # At the floor with no map there: the offer.
            pg.evaluate(SET_DIST, 1.1)
            pg.wait_for_selector("#ae-maps-chip:not([hidden]) .ae-maps-act", timeout=120_000)
            assert pg.evaluate("_ae.atStop")
            text = pg.inner_text("#ae-maps-chip")
            assert "MB" in text or "GB" in text, text
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def _sun_at_place(pg, lon, noon):
    """Set the clock so the Sun is overhead (noon) or opposite (midnight) at a longitude."""
    pg.evaluate(
        "([lon, noon]) => { var sun = _aeSubsolarPoint(_ae.scene).lon; var h = ((sun - lon) / 15 + (noon ? 0 : 12) + 48) % 24;"
        " _aeGoTo(_aeDisplayMs() + h * 3600 * 1000); }",
        [lon, noon],
    )
    pg.wait_for_timeout(2500)


def _road_shot(pg):
    """The middle of the screen, where the roads of the place under the camera are, as grey values."""
    import io

    from PIL import Image

    pg.evaluate("() => { var n = document.querySelector('.ae-maps-names'); if (n) n.style.display = 'none'; }")   # (the names are text over the globe, not roads)
    box = pg.evaluate("() => ({ x: _ae.w / 2 - 40, y: _ae.h / 2 - 40, width: 80, height: 80 })")
    return list(Image.open(io.BytesIO(pg.screenshot(clip=box))).convert("L").getdata())


def _with_roads(pg, on):
    """Lay the roads on the globe or take them off (their opacity alone: the frame leaves it as it is)."""
    pg.evaluate(
        "on => Object.values(AlmanacMaps._tiles()).forEach(t => { if (t.mat) t.mat.uniforms.opacity.value = on ? AlmanacMaps._state().opacity : 0; })",
        on,
    )
    pg.wait_for_timeout(500)


def test_roads_are_dark_on_the_night_side(maplib):
    """By day the roads brighten the ground; by night they add no web of light (the night side is lit by its cities only)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, PARIS[0], PARIS[1], 1.02)
            _settled(pg)
            seen = {}
            for when, noon in ("day", True), ("night", False):
                _sun_at_place(pg, PARIS[1], noon)
                pg.wait_for_timeout(1500)
                _with_roads(pg, False)
                bare = _road_shot(pg)
                _with_roads(pg, True)
                on = _road_shot(pg)
                # The pixels the roads darken: by day a road's fill is white and only its edge is dark; by night the whole
                # road is dim, so it darkens the (city-lit) ground along its whole width.
                seen[when] = sum(1 for a, b in zip(on, bare) if a < b - 60)
            assert seen["night"] > 0.3 * 80 * 80, seen
            assert seen["night"] > 2 * seen["day"], seen
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_a_downloaded_map_lowers_the_floor_live(tmp_path):
    """A map that arrives in the library while the view is open takes effect on the library change, without a reload."""
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    import zimi.server as srv
    from conftest_zim import build_fixture_zim
    from playwright.sync_api import sync_playwright

    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    httpd, saved = _serve(tmp_path)
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(args=GL_ARGS)
            try:
                ctx, pg, errors = _open(br, base)
                _go_low(pg, TOKYO[0], TOKYO[1], 1.1)
                pg.wait_for_selector("#ae-maps-chip:not([hidden]) .ae-maps-act", timeout=120_000)
                stop = pg.evaluate("_ae.dist")
                assert stop > 5, stop  # held at the Earth's one picture's stop
                # The map arrives (the download's end) and the library change is heard.
                build_fixture_zim(
                    str(tmp_path / "zims" / f"{TOKYO_MAP}.zim"),
                    {"Scraper": "maps2zim v0.2.1"},
                    files=_map_files(TOKYO, TOKYO_BOUNDS),
                    main_path="content/config.json",
                )
                srv.load_cache(force=True)
                pg.evaluate("_libraryHeard()")
                pg.wait_for_function(
                    "() => { _ae.dirty = true; _aeKick(); return window.AlmanacMaps && AlmanacMaps._map() && AlmanacMaps._map().name; }",
                    timeout=60_000,
                    polling=300,
                )
                pg.evaluate(SET_DIST, 1.1)
                pg.wait_for_function("() => _ae.dist < 1.2", timeout=30_000)
                assert pg.evaluate("_ae.dist") < stop
                assert not errors, errors
                ctx.close()
            finally:
                br.close()
    finally:
        httpd.shutdown()
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
        env.undo()


# ── the ground: the same roads and names as the globe, standing on the terrain ──
GROUND_MS = 240_000
# The motorway's colour in the map's own style: the one orange nothing else in the ground's pictures has.
ROAD_ROWS = """() => {
  var st = _ae.stand, H = st.pics.hd, r = _ae.gl.renderer, rt = H.near.rt, N = rt.width, buf = new Uint8Array(N * N * 4), w = H.near.win, rows = {};
  r.readRenderTargetPixels(rt, 0, 0, N, N, buf);
  for (var j = 0; j < N; j++) for (var i = 0; i < N; i++) {
    var k = 4 * (j * N + i);
    if (buf[k] > 235 && buf[k + 1] > 150 && buf[k + 1] < 205 && buf[k + 2] < 110) rows[j] = (rows[j] || 0) + 1;
  }
  // Rows of the picture where a line runs along it (a run of road pixels across a good part of the width), as latitudes.
  var lats = [];
  Object.keys(rows).forEach(function (j) { if (rows[j] > N * 0.2) lats.push((w[1] + ((+j + 0.5) / N * 2 - 1) * w[3] - 0.5) * 180); });
  return { win: w, lats: lats, n: Object.keys(rows).length };
}"""
TILE_ROWS = "() => Object.values(AlmanacMaps._tiles()).filter(t => t.state === 'ready').map(t => ({ z: t.z, y: t.y, n: Math.pow(2, t.z) }))"


def _stand_over_paris_with_roads(pg):
    pg.evaluate("([la, lo]) => _aeStandAt('earth', la, lo)", list(PARIS))
    pg.wait_for_function(
        "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.pics && _ae.stand.pics.hd && !!_ae.stand.pics.hd.mapKey",
        timeout=GROUND_MS,
        polling=300,
    )


def test_stand_here_ground_carries_the_maps_roads(maplib):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _stand_over_paris_with_roads(pg)
            pg.wait_for_timeout(1500)
            got = pg.evaluate(ROAD_ROWS)
            assert got["n"] > 0 and got["lats"], got
            assert pg.evaluate("_ae.stand.ground.uHd.value") == 1
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


# Where the tile nearest the screen's middle has its motorway crossing its primary road (the middle of the tile, by the fixture's own roads):
# its latitude and longitude from the web map's rows, and its spot on the globe's screen.
GLOBE_CROSSING = """() => {
  var best = null, W = _ae.w, H = _ae.h;
  Object.values(AlmanacMaps._tiles()).forEach(function (t) {
    if (t.state !== 'ready' || !t.mesh || !t.mesh.visible) return;
    var n = Math.pow(2, t.z), lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * (t.y + 0.5) / n))) * 180 / Math.PI, lon = -180 + (t.x + 0.5) / n * 360;
    var v = _aeLatLonVec(lat, lon, AE_EARTH_FLATTENING), a = _aeXyz(new (_ae.gl.THREE.Vector3)(v[0], v[1], v[2]).applyMatrix4(_ae.gl.earth.matrixWorld)), p = _aeProject(a);
    if (!p || p.x < 30 || p.y < 30 || p.x > W - 30 || p.y > H - 30) return;
    var d = Math.hypot(p.x - W / 2, p.y - H / 2);
    if (!best || d < best.d) best = { d: d, lat: lat, lon: lon, x: p.x, y: p.y, z: t.z };
  });
  return best;
}"""
HIDE_MAP = "() => { Object.values(AlmanacMaps._tiles()).forEach(t => { if (t.mat) t.mat.uniforms.opacity.value = 0; }); _ae.dirty = true; _aeKick(); }"
TILE_LATS = "() => Object.values(AlmanacMaps._tiles()).filter(t => t.state === 'ready').map(t => Math.atan(Math.sinh(Math.PI * (1 - 2 * (t.y + 0.5) / Math.pow(2, t.z)))) * 180 / Math.PI)"


def _road_centroid(pg, x, y, half=14):
    """Where the map's roads are, within `half` CSS pixels of (x, y): the picture with the map's patches and the same without them, differenced."""
    import io

    from PIL import Image, ImageChops

    def shot():
        return Image.open(io.BytesIO(pg.screenshot())).convert("RGB")

    on = shot()
    pg.evaluate(HIDE_MAP)
    pg.wait_for_timeout(500)
    off = shot()
    scale = on.size[0] / pg.evaluate("_ae.w")
    box = tuple(int(round(v * scale)) for v in (x - half, y - half, x + half, y + half))
    diff = ImageChops.difference(on, off).crop(box).convert("L")
    w, h = diff.size
    px = diff.load()
    sx = sy = sm = 0.0
    for j in range(h):
        for i in range(w):
            m = px[i, j] if px[i, j] > 40 else 0
            sx += m * i
            sy += m * j
            sm += m
    assert sm > 0, "no road within reach of where the tile's crossing should be"
    return (box[0] + sx / sm) / scale, (box[1] + sy / sm) / scale


GROUND_LINES = """(which) => {
  var g = which === "ship" ? _ae.ship.gnd : _ae.stand.pics, st = g, H = g.hd, r = _ae.gl.renderer, rt = H.near.rt, N = rt.width, buf = new Uint8Array(N * N * 4), w = H.near.win, rows = new Array(N).fill(0);
  r.readRenderTargetPixels(rt, 0, 0, N, N, buf);
  for (var j = 0; j < N; j++) for (var i = 0; i < N; i++) {
    var k = 4 * (j * N + i);
    if (buf[k] > 235 && buf[k + 1] > 150 && buf[k + 1] < 205 && buf[k + 2] < 110) rows[j]++;
  }
  // Each run of rows with a line along it, as one latitude (weighted by how much road is in each row).
  var lines = [], run = null;
  rows.forEach(function (c, j) {
    if (c > N * 0.2) { run = run || { s: 0, m: 0 }; run.s += c * j; run.m += c; }
    else if (run) { lines.push((w[1] + ((run.s / run.m + 0.5) / N * 2 - 1) * w[3] - 0.5) * 180); run = null; }
  });
  // What a screen pixel is worth, in metres, looking down from the top of the ground's band.
  var top = _aeRigTopKm(st.key) * 1000;
  return { lines: lines, win: w, texelDeg: 2 * w[3] * 180 / N, metresPerPx: 2 * top * Math.tan((which === "ship" ? _ae.gl.camera.fov * Math.PI / 180 : _aeStandFov()) / 2) / _ae.h };
}"""


def _ground_error_px(pg, truth_lats, which="stand"):
    """How far, in screen pixels at the top of the ground's band, the picture's roads are from where the web map puts them."""
    got = pg.evaluate(GROUND_LINES, which)
    assert got["lines"], got
    worst, seen = 0.0, 0
    for lat in truth_lats:
        near = min(got["lines"], key=lambda v: abs(v - lat))
        if abs(near - lat) > 3 * got["texelDeg"]:
            continue  # another tile's road, or none yet
        seen += 1
        worst = max(worst, abs(near - lat) * 111_195 / got["metresPerPx"])
    assert seen, (got, truth_lats)
    return worst


def _wait_ground_roads(pg, where):
    pg.evaluate("([la, lo]) => _aeStandAt('earth', la, lo)", list(where))
    pg.wait_for_function(
        "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.pics && _ae.stand.pics.hd && !!_ae.stand.pics.hd.mapKey",
        timeout=GROUND_MS,
        polling=300,
    )
    pg.wait_for_timeout(2500)


# Stand here over a mapped city at software GL's second a frame: the ground with its HD heights and the map's tiles (painted one a frame)
# is not whole within Stand's give-up time, and the ask lapses with no ground. The subject is the roads to the pixel once it is.
@pytest.mark.local_gate
@pytest.mark.parametrize("where", [PARIS, OSLO], ids=["48deg", "60deg"])
def test_a_road_lands_on_the_same_place_on_globe_and_ground(maplib, where):
    """The same road, measured on the globe just above the ground's band and in the ground's picture just below it: both within 3 CSS px of the
    web map's own place for it (so of each other), at the latitudes where geodetic and geocentric latitude differ."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _go_low(pg, where[0], where[1], 1.012)
            _sun_at_place(pg, where[1], True)   # (the roads are told from the globe by their light: at night, in a polar winter, they are not)
            _settled(pg)
            # (a ready tile in the middle of the picture: the tiles are painted a few a frame, the ones in view among them)
            pg.wait_for_function(GLOBE_CROSSING, timeout=GROUND_MS, polling=300)
            pg.wait_for_timeout(1500)
            cross = pg.evaluate(GLOBE_CROSSING)
            assert cross, "no map tile in view"
            gx, gy = _road_centroid(pg, cross["x"], cross["y"])
            globe_px = ((gx - cross["x"]) ** 2 + (gy - cross["y"]) ** 2) ** 0.5
            assert globe_px < 3, (globe_px, cross)
            _wait_ground_roads(pg, where)
            ground_px = _ground_error_px(pg, pg.evaluate(TILE_LATS))
            assert ground_px < 3, ground_px
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


# Where Versailles stands on the ground's screen, worked out the long way: the local east/north the mesh's own height function would put it at
# (found by iterating its great-circle placement), its z from that same function, then the ground camera's own projection. `flat` leaves the height out.
NAME_SPOT = """([name, lat, lon]) => {
  var st = _ae.stand, R = st.b.km * 1000, V = _ae.gl.THREE.Vector3, x = 0, y = 0, d;
  var kmLat = Math.PI / 180 * R, kmLon = kmLat * Math.cos(st.lat * Math.PI / 180);
  x = (lon - st.lon) * kmLon; y = (lat - st.lat) * kmLat;
  for (var i = 0; i < 12; i++) {
    d = _aeDestination(st.lat, st.lon, Math.hypot(x, y) / R, Math.atan2(x, y));
    x += (d.lon - lon) * -kmLon; y += (d.lat - lat) * -kmLat;
  }
  var project = function (z) { var v = new V(x, y, z).project(st.camera); return { x: (v.x + 1) / 2 * _ae.w, y: (1 - v.y) / 2 * _ae.h, behind: v.z > 1 }; };
  var z = _aeTerrainLocal(st.key, st.lat, st.lon, st.h0, x, y, 0, null);
  var span = Array.from(document.querySelectorAll('.ae-maps-name')).filter(s => s.textContent === name && !s.hidden)[0], m = span && /translate\\(([-0-9.]+)px,\\s*([-0-9.]+)px\\)/.exec(span.style.transform);
  return { ground: project(z), flat: project(0), z: z, span: m ? { x: +m[1] + 4, y: +m[2] + 13 * 1.25 / 2 } : null };
}"""


def test_map_names_on_the_ground_sit_on_the_terrain(maplib):
    """A name stands where the ground's camera sees its place at the terrain's own height (the z the mesh has there), not where a flat ground or the sphere would put it."""
    from playwright.sync_api import sync_playwright

    town = ("Versailles", 48.804, 2.134)
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            _wait_ground_roads(pg, PARIS)
            # Face the town and look a little above the horizon: it is a day's walk off, and the terrain's height there is what is measured.
            pg.evaluate(
                "([la, lo]) => { var st = _ae.stand, dl = (lo - st.lon) * Math.cos(st.lat * Math.PI / 180), dp = la - st.lat; st.userYaw = Math.atan2(dl, dp) - st.yaw; st.userPitch = 0.1; st.dirty = true; _aeRedraw(); }",
                [town[1], town[2]],
            )
            pg.wait_for_function(
                "n => Array.from(document.querySelectorAll('.ae-maps-name')).some(s => s.textContent === n && !s.hidden)",
                arg=town[0],
                timeout=60_000,
                polling=300,
            )
            pg.wait_for_timeout(800)
            got = pg.evaluate(NAME_SPOT, list(town))
            assert got["span"] and not got["ground"]["behind"], got
            off = (
                (got["span"]["x"] - got["ground"]["x"]) ** 2
                + (got["span"]["y"] - got["ground"]["y"]) ** 2
            ) ** 0.5
            assert off < 2, (off, got)
            # ... and it is the terrain's height that does it: the place raised two kilometres puts its name higher up the screen.
            pg.evaluate(
                "() => { window.__height = _aeGroundHeight; window._aeGroundHeight = function (k, la, lo) { return 2000; }; _ae.stand.namesKey = ''; _ae.stand.dirty = true; _aeRedraw(); }"
            )
            pg.wait_for_function(
                "(y) => { var s = Array.from(document.querySelectorAll('.ae-maps-name')).filter(s => s.textContent === 'Versailles' && !s.hidden)[0], m = s && /translate\\(([-0-9.]+)px,\\s*([-0-9.]+)px\\)/.exec(s.style.transform); return !!m && +m[2] < y - 20; }",
                arg=got["span"]["y"],
                timeout=30_000,
                polling=200,
            )
            pg.evaluate("() => { window._aeGroundHeight = window.__height; }")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


# The craft set over Paris, 2% of the Earth's radius up, looking down.
UFO_OVER = """([la, lo]) => {
  const f = _aeStBodyNow('earth'), v = _aeStToScene(f, _aeStPlaceVec('earth', la, lo)), b = _afBody(_afBodies(_ae.scene), 'earth');
  const up = _aeNorm(_aeSub(v, b.pos)), p = _aeAdd(b.pos, _aeScale(up, b.r * 1.02));
  _afLinkPlace([p[0], p[1], p[2], -up[0], -up[1], -up[2], 0]); _afAdvance(0.1);
}"""


@pytest.mark.local_gate   # (the same grounds as the test above, the craft's as well, each painted one map tile a frame and read to the pixel)
def test_stand_here_ground_carries_hd_and_roads_like_the_ufo_ground(maplib):
    """One drape for every way down: the roads in the ground under the craft and in Stand here's ground, at the same place, are the same lines."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, maplib)
            pg.evaluate("() => _aeStandReady()")  # (Stand's files are fetched on first use: the craft's ground is theirs)
            pg.evaluate("() => _aeLmLoad()")
            pg.wait_for_function("() => !!_aeLm", timeout=60_000)
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.craft", timeout=GROUND_MS, polling=200)
            pg.evaluate(UFO_OVER, list(PARIS))
            pg.wait_for_function(
                "() => { const s = _ae.ship; s.lever = -1; _afAdvance(0.5); s.lever = 0; return !!s.gnd && s.gnd.live && !!s.gnd.hd && !!s.gnd.hd.mapKey; }",
                timeout=GROUND_MS,
                polling=400,
            )
            pg.wait_for_timeout(2500)
            truth = pg.evaluate(TILE_LATS)
            ship_px = _ground_error_px(pg, truth, "ship")
            ship_got = pg.evaluate(GROUND_LINES, "ship")
            ship_lines = ship_got["lines"]
            pg.evaluate("() => _afStop(true)")
            _wait_ground_roads(pg, PARIS)
            stand_px = _ground_error_px(pg, pg.evaluate(TILE_LATS), "stand")
            got = pg.evaluate(GROUND_LINES, "stand")
            stand_lines, win = got["lines"], got["win"]
            assert ship_px < 3 and stand_px < 3, (ship_px, stand_px)
            # Each picture is sized by its eye's height, so they are drawn from different tile levels (and a level has its own roads): both carry
            # the roads, each registered to the web map within 3 px (above).
            assert stand_lines and ship_lines, (stand_lines, ship_lines, win, ship_got["win"])
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
