"""Shared by the modules that build on almanac hd browser: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 240_000
# A wait for tiles under software GL: frames are the point of these. The view's flights are skipped (reduced motion), so no
# wait depends on how fast frames come.
WAIT_MS = 60_000
INSERT = {"site": "apollo11", "lat": 0.67408, "lon": 23.47297, "z": 2, "x0": 4, "x1": 5, "y0": 0, "y1": 1}
LEVELS = {"earth/day": 2, "earth/night": 1, "moon/albedo": 1, "moon/relief": 1}


def _build_hd(folder, out, legacy=False):
    from PIL import Image

    from zimi import creator

    for layer, top in LEVELS.items():
        for z in range(top + 1):
            for x in range(2 ** (z + 1)):
                for y in range(2**z):
                    p = os.path.join(folder, layer, str(z), str(x))
                    os.makedirs(p, exist_ok=True)
                    Image.new("RGB", (64, 64), (60 + 60 * z, 120, 200)).save(
                        os.path.join(p, "%d.webp" % y), "WEBP"
                    )
    # An insert past the Moon's max, round the Apollo 11 site: level 2, the four tiles under level 1's (2, 0).
    for x in (4, 5):
        for y in (0, 1):
            p = os.path.join(folder, "moon/albedo", "2", str(x))
            os.makedirs(p, exist_ok=True)
            Image.new("RGB", (64, 64), (250, 250, 250)).save(os.path.join(p, "%d.webp" % y), "WEBP")
    layers = {k: {"max": v} for k, v in LEVELS.items()}
    layers["moon/albedo"]["inserts"] = [INSERT]
    with open(os.path.join(folder, "hd.json"), "w") as f:
        json.dump(
            {
                "version": 1,
                "tile": 512,
                "ext": "webp",
                "layers": layers,
            },
            f,
        )
    with open(os.path.join(folder, "index.html"), "w") as f:
        f.write("<!doctype html><title>Almanac HD</title><p>tiles</p>")
    with open(os.path.join(folder, "zimi.txt"), "w") as f:
        f.write(
            "Title: Almanac HD\nDescription: test tiles\nLanguage: eng\nCreator: test\nPublisher: test\n"
        )
    if legacy:
        # 1.15.3's tile ZIM as its builder wrote it: the Name that tells it from the HD flavour of the same file name.
        sys.path.insert(0, SCRIPTS)
        import build_almanac_hd

        Image.new("RGB", (48, 48), (40, 40, 60)).save(os.path.join(folder, "icon.png"))
        build_almanac_hd.pack_zim(folder, out)
    else:
        creator.create_folder_zim(folder, out_path=out, register=False)


#: The file a kind of flavour is written as: by the builder (current names) or renamed to (the older ones).
FLAVOUR_FILES = {"flavour": "zimi_almanac_hd_2026-11.zim", "flavour-1160-names": "zimi_almanac_maxi_2026-11.zim"}
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")


def _serve(tmp, kind, fresh=True):
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    (tmp / "zims").mkdir(exist_ok=not fresh)
    (tmp / "data").mkdir()
    if kind == "tiles-only":
        _build_hd(str(tmp / "stage"), str(tmp / "zims" / "zimi_almanac_hd_2026-11.zim"), legacy=True)
    elif kind in FLAVOUR_FILES:
        _build_hd(str(tmp / "stage"), str(tmp / "tiles.zim"))
        sys.path.insert(0, SCRIPTS)
        import build_almanac_maxi

        build_almanac_maxi.build(str(tmp / "tiles.zim"), str(tmp / "zims"), month="2026-11")
        built = tmp / "zims" / FLAVOUR_FILES["flavour"]
        if built.name != FLAVOUR_FILES[kind]:
            built.rename(tmp / "zims" / FLAVOUR_FILES[kind])
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@pytest.fixture(scope="module")
def browser():
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        yield br
        br.close()


def _open_earth(browser, url, route_hd=None, base="/w/zimi_almanac_"):
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        reduced_motion="reduce",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r);"
        " localStorage.removeItem('zimi_alm_hd_later'); } catch (e) {}" % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    tiles = []
    pg.on(
        "request",
        lambda r: (
            tiles.append(r.url)
            if base in r.url and r.url.endswith(".webp")
            else None
        ),
    )
    if route_hd is not None:
        # The offer rides on the satellites answer the view asks for as it opens.
        def with_offer(route):
            body = route.fetch().json()
            body["hd"] = {k: v for k, v in route_hd.items() if k != "can_change"}
            body["can_change"] = route_hd["can_change"]
            route.fulfill(
                status=200, content_type="application/json", body=json.dumps(body)
            )

        pg.route("**/almanac-satellites*", with_offer)
    pg.goto(url + "/#almanac", wait_until="load")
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
    return ctx, pg, tiles


def _settle(pg, js_true, ms=WAIT_MS):
    pg.wait_for_function(
        "() => { _ae.dirty = true; _aeKick(); return (" + js_true + ")(); }",
        timeout=ms,
        polling=250,
    )
