"""One sky: the live sky card and Stand here draw the same sky (almanac-onesky.js, almanac-oneair.js), in headless Chromium at a phone's size.

The card (AlmanacSkyView, almanac-skygl.js) and the ground view on the Earth (almanac-stand.js, with the card's air from
almanac-oneair.js) are put at one place, one instant and one heading, and the sky's colour is read at a grid of directions
(altitude 15 to 65 degrees, 20 degrees either side of the heading) with the Sun at 35, 3, -6, -12 and -18 degrees: day, sunset,
civil twilight, nautical and astronomical night. The median colour of each view must agree, by channel, within a tolerance, and
the tolerance is the point: before the card's air was given to the ground view it was 30 percent too warm by day and five times
too dark at night.

Run: pytest tests/test_almanac_onesky_browser.py -v
"""

import base64
import io
import json
import os
import re
import sys
import threading
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
LAT, LON = 40.71, -74.0  # New York
PLACE = json.dumps({"lat": LAT, "lon": LON, "name": "New York"})
DAY = "2026-09-11"
SUN_ALTS = [35, 3, -6, -12, -18]
HEADING, PITCH = 90.0, 35.0
SAMPLE_DIRS = [
    (HEADING + da, al) for da in (-20, 0, 20) for al in (15, 25, 35, 45, 55, 65)
]
# The median stand/card ratio of each channel: close to 1 by day and at dusk; at night the card's own dither and the display's rounding
# are a good part of ten levels, so the night is compared in levels, not in ratio.
DAY_RATIO = (0.88, 1.14)
NIGHT_LEVELS = 3.0
READY_MS = 240_000


def _ms(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("onesky")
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
    env.undo()


@pytest.fixture(scope="module")
def browser(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        yield br
        br.close()


def _context(browser):
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        "DeviceOrientationEvent.requestPermission = function () { return Promise.resolve('granted'); };"
        % (PLACE, PLACE)
    )
    return ctx


def _medians(png, points):
    import numpy as np
    from PIL import Image

    im = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(float)
    out = []
    for x, y in points:
        x, y = int(round(x)), int(round(y))
        if 4 <= x < im.shape[1] - 4 and 4 <= y < im.shape[0] - 4:
            out.append(im[y - 3 : y + 4, x - 3 : x + 4].reshape(-1, 3))
    return np.median(np.concatenate(out), axis=0), len(out)


@pytest.fixture(scope="module")
def times(browser, served):
    ctx = _context(browser)
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyEphemeris === 'function' && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    out = {}
    for a in SUN_ALTS:
        out[a] = pg.evaluate(
            """([day, lat, lon, target]) => {
              const alt = ms => _skyEphemeris(new Date(ms), lat, lon).sunGeoAlt;
              let lo = Date.parse(day + 'T17:00:00Z'), hi = Date.parse(day + 'T23:59:00Z');
              for (let i = 0; i < 50; i++) { const m = (lo + hi) / 2; if (alt(m) > target) lo = m; else hi = m; }
              return Math.round(lo); }""",
            [DAY, LAT, LON, a],
        )
    ctx.close()
    return out


@pytest.fixture(scope="module")
def card(browser, served, times):
    ctx = _context(browser)
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof AlmanacSkyView !== 'undefined' && _skyState && _skyState.eph",
        timeout=120_000,
    )
    pg.evaluate(
        "() => { const h = document.createElement('div'); h.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#000'; document.body.appendChild(h); window._osh = h; }"
    )
    out = {}
    for sa, ms in times.items():
        pg.evaluate(
            "(ms) => { _almClockSetRate(0); _almScrubSettle(new Date(ms)); }", ms
        )
        pg.wait_for_timeout(500)
        pg.evaluate(
            "([la, lo, az, alt]) => { AlmanacSkyView.mount(_osh, { lat: la, lon: lo, name: '' }); AlmanacSkyView.setView(_osh, az, alt, 70); }",
            [LAT, LON, HEADING, PITCH],
        )
        pg.wait_for_function(
            "() => _sgReady() && _sg.starCount === 9096 && _sg.mwReady",
            timeout=60_000,
            polling=250,
        )
        pg.wait_for_timeout(1500)
        pts = pg.evaluate(
            "(ds) => ds.map(([az, alt]) => { const p = AlmanacSkyView.screenOf(_osh, az, alt); return [p.x, p.y]; })",
            SAMPLE_DIRS,
        )
        out[sa] = _medians(pg.screenshot(), pts)
        pg.evaluate("() => AlmanacSkyView.unmount(_osh)")
    ctx.close()
    return out


@pytest.fixture(scope="module")
def stand(browser, served, times):
    ctx = _context(browser)
    pg = ctx.new_page()
    pg.warnings = []
    pg.on(
        "console",
        lambda m: (
            pg.warnings.append(m.text) if m.type in ("error", "warning") else None
        ),
    )
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
        timeout=120_000,
    )
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly",
        timeout=READY_MS,
        polling=250,
    )
    pg.evaluate("([la, lo]) => _aeStandAt('earth', la, lo)", [LAT, LON])
    pg.wait_for_function(
        "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.fr",
        timeout=READY_MS,
        polling=250,
    )
    pg.wait_for_timeout(1500)
    pg.air_on = pg.evaluate("() => !!_ae.stand.airOn")
    out = {}
    prev_sa = None
    for sa, ms in times.items():
        pg.evaluate(
            """([ms, head, pitch]) => { _aeGoTo(ms); const st = _ae.stand; st.userYaw = head * Math.PI / 180 - st.yaw;
              st.userPitch = pitch * Math.PI / 180 - _aeRad(AE_STAND_PITCH_DEG); st.dirty = true; st.fr = null; _ae.dirty = true; _aeKick(); }""",
            [ms, HEADING, PITCH],
        )
        # The new time's frame (st.fr), not a fixed pause: a software-GL runner can take longer than any pause to draw it.
        pg.wait_for_function("() => !!(_ae.stand && _ae.stand.fr)", timeout=60_000, polling=100)
        pg.wait_for_timeout(500)
        pts = pg.evaluate(
            """(ds) => { const st = _ae.stand, V = _ae.gl.THREE.Vector3;
              return ds.map(([az, alt]) => { const d = _aeStandSkyDir(az, alt); const p = new V(d[0] * 1e4, d[1] * 1e4, d[2] * 1e4).project(st.camera); return [(p.x + 1) / 2 * _ae.w, (1 - p.y) / 2 * _ae.h]; }); }""",
            SAMPLE_DIRS,
        )
        data = pg.evaluate(
            "() => { const st = _ae.stand; _ae.gl.renderer.render(st.scene, st.camera); return _ae.gl.renderer.domElement.toDataURL('image/png'); }"
        )
        out[sa] = _medians(base64.b64decode(data.split(",")[1]), pts)
        # The provider reads its three radiances back from the GPU without stopping the frame: until the answer for this Sun height is in,
        # it returns the last one (nothing at all for the first), so wait for an answer that is not the previous height's.
        prev = json.dumps(out.get(("amb", prev_sa)))
        pg.wait_for_function(
            """(prev) => { const a = _aeStandAir.ambient(_ae.stand, _ae.stand.fr); return !!a && JSON.stringify(a) !== prev; }""",
            arg=prev,
            timeout=60_000,
            polling=200,
        )
        pg.wait_for_timeout(300)
        out[("amb", sa)] = pg.evaluate(
            "() => _aeStandAir.ambient(_ae.stand, _ae.stand.fr)"
        )
        prev_sa = sa
    out["air_on"] = pg.air_on
    out["warnings"] = pg.warnings
    ctx.close()
    return out


def test_the_ground_view_is_drawn_with_the_cards_air(stand):
    """The provider built (it needs half-float targets and the card's shader text) and the sky pass uses it; a failed build falls back silently."""
    assert stand["air_on"], stand["warnings"][-5:]
    assert not [w for w in stand["warnings"] if "oneair" in w], stand["warnings"]


@pytest.mark.parametrize("sun", [35, 3, -6])
def test_by_day_and_through_dusk_the_two_skies_have_one_colour(card, stand, sun):
    """Day, sunset and civil twilight: the median colour agrees per channel within the tolerance."""
    c, n_c = card[sun]
    s, n_s = stand[sun]
    assert n_c >= 6 and n_s >= 6, (n_c, n_s)
    for k, name in enumerate("RGB"):
        ratio = (s[k] + 1) / (c[k] + 1)
        assert (
            DAY_RATIO[0] <= ratio <= DAY_RATIO[1]
        ), "sun %+d %s: card %.1f stand %.1f" % (sun, name, c[k], s[k])


@pytest.mark.parametrize("sun", [-12, -18])
def test_at_night_the_two_skies_are_as_dark_as_each_other(card, stand, sun):
    """Nautical and astronomical night: within a few levels of 255 (the sky's glow and airglow, the eye's exposure)."""
    c, _ = card[sun]
    s, _ = stand[sun]
    for k, name in enumerate("RGB"):
        assert abs(s[k] - c[k]) <= NIGHT_LEVELS, "sun %+d %s: card %.1f stand %.1f" % (
            sun,
            name,
            c[k],
            s[k],
        )


@pytest.mark.local_gate  # the move down to the ground and back
def test_one_tap_from_the_card_stands_at_its_place_instant_and_facing_and_back_returns(
    browser, served, times
):
    """The card's Stand here button opens the ground view at the Almanac's place, at the instant the card shows, facing the way its
    panorama faces; the view's own way back closes it and the card is where it was."""
    ctx = _context(browser)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof _osStandHere === 'function' && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    ms = times[3]
    pg.evaluate(
        "(ms) => { _almClockSetRate(0); _almScrubSettle(new Date(ms)); document.querySelector('.almanac-sky-wrap').scrollIntoView({ behavior: 'instant', block: 'center' }); }",
        ms,
    )
    pg.wait_for_function(
        "(t) => _skyState && _skyState.nowTime === t && !_skyState.moonAnim",
        arg=ms,
        timeout=60_000,
        polling=200,
    )
    center = pg.evaluate("() => _skyState.center")
    y = pg.evaluate("() => Math.round(window.pageYOffset)")
    assert pg.query_selector(".alm-sky-bar .alm-sky-stand"), "the button is on the card"
    pg.click(".alm-sky-bar .alm-sky-stand")
    assert pg.query_selector("canvas.os-still"), "the card's picture is held over the view while it opens"
    pg.wait_for_function(
        "() => typeof _ae !== 'undefined' && _ae && _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'",
        timeout=READY_MS,
        polling=250,
    )
    pg.wait_for_function(
        "() => !document.querySelector('canvas.os-still')", timeout=15_000, polling=250
    )
    assert pg.evaluate("() => _ae.stand.handoff.direct === true"), "no flight down from the globe"
    got = pg.evaluate(
        """() => { const st = _ae.stand, head = (((st.yaw + st.userYaw) * 180 / Math.PI) % 360 + 360) % 360; return { lat: st.lat, lon: st.lon, ms: _aeDisplayMs(), head: head, key: st.key }; }"""
    )
    assert got["key"] == "earth"
    assert abs(got["lat"] - LAT) < 1e-3 and abs(got["lon"] - LON) < 1e-3, got
    assert abs(got["ms"] - ms) < 120_000, got["ms"] - ms
    diff = abs(((got["head"] - center) + 540) % 360 - 180)
    assert diff < 2, (got["head"], center)
    pg.evaluate("() => _aeStandClose()")
    pg.wait_for_function(
        "() => !_ae.stand && !_ae.standPending && !_aeIsOpen",
        timeout=60_000,
        polling=250,
    )
    assert abs(pg.evaluate("() => Math.round(window.pageYOffset)") - y) <= 2
    assert not errors, errors
    ctx.close()


MOVE_WATCH = """() => {
  const card = _skyState.canvas.getBoundingClientRect();
  const W = window.__move = { card: [card.left, card.top, card.width, card.height], t0: performance.now(), copies: 0, flew: false, openAt: null, fade: null };
  new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes) if (n.classList && n.classList.contains('ae-stand-still')) W.copies++; })
    .observe(document.body, { childList: true, subtree: true });
  (function f() {
    if (typeof _ae !== 'undefined' && _ae && _ae.standPending && _ae.fly) W.flew = true;
    if (W.openAt === null && typeof _aeIsOpen !== 'undefined' && _aeIsOpen) W.openAt = performance.now() - W.t0;
    const wrap = document.querySelector('.os-still-wrap');
    const whole = wrap && wrap.querySelector('canvas.os-still'), sky = wrap && wrap.querySelector('canvas.os-still-sky');
    if (wrap && !W.fade && whole.getAnimations().length && _ae && _ae.stand) {
      const st = _ae.stand, cam = st.camera, pic = wrap.querySelector('.os-still-pic'), b = _ae.gl.renderer.domElement.getBoundingClientRect();
      const yaw = st.yaw + st.userYaw, p = new _ae.gl.THREE.Vector3(cam.position.x + 1e4 * Math.sin(yaw), cam.position.y + 1e4 * Math.cos(yaw), cam.position.z).project(cam);
      const end = pic.getAnimations().map((a) => a.effect.getKeyframes()).filter((k) => k.length === 2).pop();
      const lasts = (el) => el.getAnimations()[0].effect.getTiming().duration;
      W.fade = { trees: !!st.treesSettled, horizon3d: b.top + (1 - p.y) / 2 * b.height, end: end && end[1].transform, ground: _osStillGround(wrap._os), top: wrap._os.r.top, hy: wrap._os.at.hy,
        underFirst: !!sky && lasts(whole) < lasts(sky) };
    }
    if (!W.fade) requestAnimationFrame(f);
  })();
}"""


# The subject is the hand-over at the ground's first picture, which must come within OS_STILL_MAX_MS: with slower frames the ground is
# still being made when that time is up, and the card's picture fades by its time limit, not lined up with a ground (as designed).
@pytest.mark.local_gate
def test_the_card_grows_into_the_ground_view_and_its_horizon_meets_the_grounds(browser, served, times):
    """The move from the card to Stand here is one picture becoming the next: the card's picture starts at the card's own place and
    size and grows from there (the 3D view opens only once it has grown), nothing flies or shows a globe under it, and when it fades
    the ground's trees are in and the picture has gone on in to the ground's horizon, where the 3D camera puts it."""
    ctx = _context(browser)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof _osStandHere === 'function' && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    ms = times[-12]
    pg.evaluate(
        "(ms) => { _almClockSetRate(0); _almScrubSettle(new Date(ms)); document.querySelector('.almanac-sky-wrap').scrollIntoView({ behavior: 'instant', block: 'center' }); }",
        ms,
    )
    pg.wait_for_function("(t) => _skyState && _skyState.nowTime === t && !_skyState.moonAnim", arg=ms, timeout=60_000, polling=200)
    pg.evaluate(MOVE_WATCH)
    pg.click(".alm-sky-bar .alm-sky-stand")
    start = pg.evaluate(
        """() => { const el = document.querySelector('.os-still-pic'), a = el && el.getAnimations()[0];
          if (!a) return null; a.pause(); a.currentTime = 0; const r = el.getBoundingClientRect(); a.play();
          return { rect: [r.left, r.top, r.width, r.height], grow: OS_STILL_GROW_MS }; }"""
    )
    assert start, "the card's picture moves: it grows out of the card"
    card = pg.evaluate("() => window.__move.card")
    assert all(abs(a - b) < 1 for a, b in zip(start["rect"], card)), (start["rect"], card)
    pg.wait_for_function("() => window.__move.fade", timeout=READY_MS, polling=250)
    got = pg.evaluate("() => window.__move")
    assert got["openAt"] >= start["grow"] - 20, "the 3D view opens once the picture has grown, not behind a card-sized one"
    assert not got["flew"], "no flight under the card's picture"
    assert got["copies"] == 0, "no copy of the globe under the card's picture"
    fade = got["fade"]
    assert fade["trees"], "the trees are in before the ground is shown"
    assert fade["underFirst"], "what lies under the card's horizon goes before its sky: the ground comes up under the card's sky"
    assert fade["ground"] and abs(fade["ground"]["y"] - fade["horizon3d"]) < 3, fade
    ty = float(re.search(r"translate\([-\d.]+px,\s*([-\d.]+)px\)", fade["end"]).group(1))
    k = float(re.search(r"scale\(([\d.]+)\)", fade["end"]).group(1))
    assert abs(fade["top"] + ty + k * fade["hy"] - fade["horizon3d"]) < 3, (fade["end"], fade["horizon3d"])
    pg.wait_for_function("() => !document.querySelector('.os-still-wrap')", timeout=15_000, polling=250)
    assert not errors, errors
    ctx.close()


def test_the_air_gives_the_ground_its_light_at_every_sun_height(stand):
    """provider.ambient: three radiances (the ground's light from above, the horizon, the zenith) in the view's units, finite at every
    Sun height; a hundred times brighter by day than at night, and the zenith bluer than the horizon by day.
    """
    import math

    for sa in SUN_ALTS:
        a = stand[("amb", sa)]
        assert a and set(a) == {"amb", "horizon", "zenith"}, (sa, a)
        assert all(math.isfinite(x) and x >= 0 for k in a for x in a[k]), (sa, a)
    lum = lambda rgb: 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    assert lum(stand[("amb", 35)]["amb"]) > 100 * lum(stand[("amb", -18)]["amb"])
    day = stand[("amb", 35)]
    assert day["zenith"][2] / day["zenith"][0] > day["horizon"][2] / day["horizon"][0]


FOREGROUNDS = [
    ("Freudenstadt", 48.46, 8.41, "conifer"),
    ("Salina", 38.84, -97.61, "grass"),
    ("Ghat", 25.0, 10.0, "desert"),
    ("Greenland", 72.0, -40.0, "snow"),
    ("Tiksi", 71.6, 128.9, "tundra"),  # a tundra shore is tundra, not a beach
    ("Cairo", 30.04, 31.24, "desert"),  # the Nile valley in a dry cell
    ("McMurdo", -77.85, 166.67, "snow"),  # an ice shore, not a beach
    ("Lisbon", 38.72, -9.14, "beach"),
    ("Sydney", -33.87, 151.21, "beach"),
]


@pytest.mark.parametrize(
    "name,lat,lon,scene", FOREGROUNDS, ids=[f[0] for f in FOREGROUNDS]
)
def test_the_cards_foreground_is_the_places_own_land(
    browser, served, name, lat, lon, scene
):
    """Forest, grass, desert and snow where the one grid says so; the sea only where it says there is a coast."""
    place = json.dumps({"lat": lat, "lon": lon, "name": name})
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); } catch (e) {}" % place
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph && _skyState.land",
        timeout=120_000,
        polling=250,
    )
    assert pg.evaluate("() => _osCardScene(_skyState)") == scene
    assert not errors, errors
    ctx.close()


def test_the_card_is_a_plain_horizon_until_the_grid_is_in_and_stays_so_without_it(
    browser, served
):
    """Never the palms by default: with the grid unreachable the card paints a plain horizon, quietly, and does not ask again and again."""
    place = json.dumps({"lat": 36.7, "lon": -4.4, "name": "Malaga"})
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); localStorage.removeItem('zimi_sky_land'); } catch (e) {}"
        % place
    )
    asked = []
    # The asset URL carries the build's version (a query), so the route matches the name, not the whole URL.
    ctx.route(re.compile(r"landcover-v1\.bin"), lambda route: (asked.append(1), route.abort())[1])
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph",
        timeout=120_000,
    )
    pg.wait_for_timeout(4000)
    assert pg.evaluate("() => _osCardScene(_skyState)") == "plain"
    assert not pg.evaluate("() => !!_skyState.land")
    assert len(asked) <= 1, asked
    assert not errors, errors
    ctx.close()


def _patch_spread(png, points):
    """Per point, how much the picture varies inside a 21 px square round it (levels): a clear sky is a smooth gradient, a cloud is not."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(float)
    out = []
    for x, y in points:
        x, y = int(round(x)), int(round(y))
        if 10 <= x < a.shape[1] - 10 and 10 <= y < a.shape[0] - 10:
            out.append(float(a[y - 10 : y + 11, x - 10 : x + 11].std(axis=(0, 1)).max()))
    return out


SKY_DIRS = [(180 + da, al) for da in (-25, 0, 25) for al in (25, 40, 55)]
CLEAR_SKY_SPREAD_LEVELS = 4.0   # the median of nine places: the Sun's bloom or a name's ring may be in one or two of them
HEAVY_DAY = {
    "place": {"lat": 47.8, "lon": 8.2, "name": "Black Forest"},
    "ms": 1790076432000,  # a day whose old generated deck covered nearly the whole sky at noon
}


def test_the_card_and_the_ground_view_draw_a_clear_sky(browser, served):
    """No cloud is invented: on a day the old generated deck covered nearly the whole sky, both views are a smooth sky."""
    cplace, cms = HEAVY_DAY["place"], HEAVY_DAY["ms"]
    place = json.dumps(cplace)

    def context():
        c = browser.new_context(
            viewport=VIEW,
            device_scale_factor=1,
            has_touch=True,
            is_mobile=True,
            service_workers="block",
        )
        c.add_init_script(
            "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
            % (place, place)
        )
        return c

    # The card, through the look-around host.
    ctx = context()
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof AlmanacSkyView !== 'undefined' && _skyState && _skyState.eph && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    pg.evaluate(
        "() => { const h = document.createElement('div'); h.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#000'; document.body.appendChild(h); window._osh = h; }"
    )
    pg.evaluate("(ms) => { _almClockSetRate(0); _almScrubSettle(new Date(ms)); }", cms)
    pg.wait_for_timeout(500)
    pg.evaluate(
        "([la, lo, az, alt]) => { AlmanacSkyView.unmount(_osh); AlmanacSkyView.mount(_osh, { lat: la, lon: lo, name: '' }); AlmanacSkyView.setView(_osh, az, alt, 70); }",
        [cplace["lat"], cplace["lon"], 180, 40],
    )
    pg.wait_for_function(
        "() => _sgReady() && _sg.starCount === 9096 && _sg.mwReady",
        timeout=60_000,
        polling=250,
    )
    pg.wait_for_timeout(1200)
    shot = pg.screenshot()
    pts = pg.evaluate(
        "(ds) => ds.map(([az, alt]) => { const p = AlmanacSkyView.screenOf(_osh, az, alt); return [p.x, p.y]; })",
        SKY_DIRS,
    )
    card = _patch_spread(shot, pts)
    ctx.close()
    assert len(card) >= 7 and sorted(card)[len(card) // 2] < CLEAR_SKY_SPREAD_LEVELS, card

    # The ground view.
    ctx = context()
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
        timeout=120_000,
    )
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly",
        timeout=READY_MS,
        polling=250,
    )
    pg.evaluate(
        "([la, lo]) => _aeStandAt('earth', la, lo)",
        [cplace["lat"], cplace["lon"]],
    )
    pg.wait_for_function(
        "() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.fr",
        timeout=READY_MS,
        polling=250,
    )
    pg.evaluate(
        """([ms, head, pitch]) => { _aeGoTo(ms); const st = _ae.stand; st.userYaw = head * Math.PI / 180 - st.yaw;
          st.userPitch = pitch * Math.PI / 180 - _aeRad(AE_STAND_PITCH_DEG); st.dirty = true; st.fr = null; _ae.dirty = true; _aeKick(); }""",
        [cms, 180, 40],
    )
    pg.wait_for_timeout(3000)
    data = pg.evaluate(
        "() => { const st = _ae.stand; _ae.gl.renderer.render(st.scene, st.camera); return _ae.gl.renderer.domElement.toDataURL('image/png'); }"
    )
    pts = pg.evaluate(
        """(ds) => { const st = _ae.stand, V = _ae.gl.THREE.Vector3;
          return ds.map(([az, alt]) => { const d = _aeStandSkyDir(az, alt); const p = new V(d[0] * 1e4, d[1] * 1e4, d[2] * 1e4).project(st.camera); return [(p.x + 1) / 2 * _ae.w, (1 - p.y) / 2 * _ae.h]; }); }""",
        SKY_DIRS,
    )
    stand = _patch_spread(base64.b64decode(data.split(",")[1]), pts)
    ctx.close()
    assert len(stand) >= 7 and sorted(stand)[len(stand) // 2] < CLEAR_SKY_SPREAD_LEVELS, stand


@pytest.mark.local_gate  # the move down to the ground and back
def test_look_goes_down_to_the_ground_facing_the_same_way_and_comes_back(
    browser, served
):
    """Look's ground button opens Stand here at its place, at the page's instant, facing where Look faced; Stand's way back opens Look again."""
    ctx = _context(browser)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacLook === 'function' && typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    pg.evaluate("() => openAlmanacLook()")
    pg.wait_for_function(
        "() => !!document.getElementById('look-stand') && !!_look && _look.skyMounted",
        timeout=60_000,
    )
    pg.evaluate(
        "() => { _look.target = { az: 130, alt: 25, roll: 0 }; _look.view = { az: 130, alt: 25, roll: 0 }; }"
    )
    pg.click("#look-stand")
    assert pg.query_selector("canvas.os-still"), "Look's picture is held over the view while it opens"
    pg.wait_for_function(
        "() => typeof _ae !== 'undefined' && _ae && _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'",
        timeout=READY_MS,
        polling=250,
    )
    assert pg.evaluate("() => !_look"), "Look is closed while the ground is open"
    head = pg.evaluate(
        "() => (((_ae.stand.yaw + _ae.stand.userYaw) * 180 / Math.PI) % 360 + 360) % 360"
    )
    assert abs(((head - 130) + 540) % 360 - 180) < 2, head
    pg.evaluate("() => _aeStandClose()")
    pg.wait_for_function("() => !!_look", timeout=60_000, polling=250)
    assert not errors, errors
    ctx.close()


def test_in_totality_the_sky_is_deep_twilight_and_venus_and_jupiter_are_drawn(
    browser, served
):
    """Kerrville, 8 April 2024, mid-totality: the faintest star shown is about +3, and Venus (west of the Sun) and Jupiter (east) are
    each a visible point in the ground view against the sky round them."""
    import numpy as np
    from PIL import Image

    ctx = _context(browser)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _aeStandOpen === 'function' && typeof _osEclipse === 'function' && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    ms = _ms("2024-04-08T18:33:15Z")  # the Stand clock runs on while the test works: start early in the four minutes
    pg.evaluate(
        "(ms) => _aeStandOpen({ body: 'earth', lat: 30.0474, lon: -99.1403, ms: ms, heading: 180, pitch: 20, direct: true })",
        ms,
    )
    pg.wait_for_function(
        "() => _ae && _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.fr && _ae.stand.photo",
        timeout=READY_MS,
        polling=250,
    )
    pg.evaluate("(ms) => { _almClockSetRate(0); _aeGoTo(ms); }", ms)
    try:
        pg.wait_for_function(
            "(ms) => _ae.stand.photo && _ae.stand.photo.lim > 1.0",
            arg=ms,
            timeout=60_000,
            polling=250,
        )
    except Exception:
        raise AssertionError(
            pg.evaluate(
                "(ms) => ({ d: _aeDisplayMs() - ms, lim: _ae.stand.photo && _ae.stand.photo.lim, air: _ae.stand.airOn, w: Array.from(window.__w || []) })",
                ms,
            )
        )
    lim = pg.evaluate("() => _ae.stand.photo.lim")
    assert 1.0 < lim < 2.2, lim
    for planet in ("venus", "jupiter"):
        found = pg.evaluate(
            """([name, ms]) => { const st = _ae.stand, e = _skyEphemeris(new Date(ms), 30.0474, -99.1403), o = e.planets.find(x => x.name.toLowerCase() === name);
              if (!o) return null;
              st.userYaw = o.az * Math.PI / 180 - st.yaw; st.userPitch = o.alt * Math.PI / 180 - _aeRad(AE_STAND_PITCH_DEG);
              st.dirty = true; st.fr = null; _ae.dirty = true; _aeKick();
              return { mag: o.mag, az: o.az, alt: o.alt, sunAz: e.sun.az, sunAlt: e.sunGeoAlt }; }""",
            [planet, ms],
        )
        assert found and found["mag"] < lim and found["alt"] > 5, (planet, found)
        pg.wait_for_function(
            "() => _ae.stand.fr && _ae.stand.photo", timeout=60_000, polling=250
        )
        pg.wait_for_timeout(1500)
        xy = pg.evaluate(
            """([az, alt]) => { const V = _ae.gl.THREE.Vector3, st = _ae.stand, a = az * Math.PI / 180, h = alt * Math.PI / 180, p = new V(Math.sin(a) * Math.cos(h) * 10, Math.cos(a) * Math.cos(h) * 10, Math.sin(h) * 10).project(st.camera);
              const r = _ae.gl.renderer.domElement.getBoundingClientRect();
              return [r.left + (p.x + 1) / 2 * r.width, r.top + (1 - p.y) / 2 * r.height]; }""",
            [found["az"], found["alt"]],
        )
        img = np.asarray(
            Image.open(io.BytesIO(pg.screenshot())).convert("L")
        ).astype(float)
        x, y = int(round(xy[0])), int(round(xy[1]))
        core = img[max(0, y - 70) : y + 71, max(0, x - 70) : x + 71].max()  # the projection is good to a few tens of pixels
        ring = np.median(img[max(0, y - 90) : y + 91, max(0, x - 90) : x + 91])
        assert core > ring + 8, (planet, xy, core, ring)
    assert not errors, errors
    ctx.close()


def test_totality_overhead_looks_like_a_sun_at_minus_6_5_twilight_and_a_minute_before_is_three_times_brighter(
    browser, served
):
    """The sky at totality goes through the twilight's own path: the overhead sky within 20 percent of the same view with the real Sun 6.5 degrees
    below the horizon, and a minute before totality at least three times brighter than totality."""
    import numpy as np
    from PIL import Image

    ctx = _context(browser)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _aeStandOpen === 'function' && typeof _skyEphemeris === 'function' && typeof _jdToJulianCentury === 'function'",
        timeout=120_000,
    )
    twilight = pg.evaluate(
        """() => { let lo = Date.parse('2024-04-09T01:00:00Z'), hi = Date.parse('2024-04-09T03:00:00Z');
          for (let i = 0; i < 30; i++) { const mid = (lo + hi) / 2; if (_skyEphemeris(new Date(mid), 30.0474, -99.1403).sunGeoAlt > -6.5) lo = mid; else hi = mid; }
          return Math.round(lo); }"""
    )
    pg.evaluate(
        "(ms) => _aeStandOpen({ body: 'earth', lat: 30.0474, lon: -99.1403, ms: ms, heading: 0, pitch: 80, direct: true })",
        twilight,
    )
    pg.wait_for_function(
        "() => _ae && _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground' && _ae.stand.fr && _ae.stand.photo",
        timeout=READY_MS,
        polling=250,
    )

    def look_up(ms):
        pg.evaluate(
            """(ms) => { const st = _ae.stand; _aeGoTo(ms); st.userYaw = 0 - st.yaw; st.userPitch = (85 * Math.PI / 180) - _aeRad(AE_STAND_PITCH_DEG); st.dirty = true; st.fr = null; _ae.dirty = true; _aeKick(); }""",
            ms,
        )
        pg.wait_for_timeout(4000)
        img = np.asarray(Image.open(io.BytesIO(pg.screenshot())).convert("L")).astype(float)
        h, w = img.shape
        return float(np.median(img[h // 2 - 60 : h // 2 + 60, w // 2 - 60 : w // 2 + 60]))

    ref = look_up(twilight)
    total = look_up(_ms("2024-04-08T18:34:50Z"))
    before = look_up(_ms("2024-04-08T18:31:20Z"))
    assert abs(total - ref) <= 0.2 * ref + 1, (total, ref)
    assert before >= 3 * total, (before, total)
    assert not errors, errors
    ctx.close()


LAZY_PARTS = ("almanac-oneland.js", "almanac-skyland.js", "landcover-v1.bin", "nightlights-v1.bin")


def test_the_land_files_wait_for_the_sky_card_to_be_seen_not_for_the_almanac_or_the_earth(
    browser, served
):
    """Opening the Almanac and then the Earth, without scrolling to the sky card, requests none of the four land files; scrolling the
    card into view does."""
    ctx = _context(browser)
    pg = ctx.new_page()
    pg.set_viewport_size({"width": 390, "height": 560})  # the sky card is below the first screen
    seen = []
    pg.on("request", lambda r: seen.append(r.url))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof openAlmanacEarth === 'function'",
        timeout=120_000,
    )
    assert pg.evaluate(
        "() => { const r = document.querySelector('.almanac-sky-wrap').getBoundingClientRect(); return r.top > innerHeight; }"
    ), "the sky card is below the first screen"
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
        timeout=READY_MS,
        polling=250,
    )
    pg.wait_for_timeout(5000)
    early = [u for u in seen if any(p in u for p in LAZY_PARTS)]
    assert not early, early
    pg.evaluate("() => { if (typeof _aeClose === 'function') _aeClose(); }")
    pg.evaluate(
        "() => document.querySelector('.almanac-sky-wrap').scrollIntoView({ behavior: 'instant', block: 'center' })"
    )
    pg.wait_for_function("() => typeof _osLandCover === 'function'", timeout=60_000)
    pg.wait_for_timeout(3000)
    assert any("landcover-v1.bin" in u for u in seen), seen[-5:]
    ctx.close()


def _card_at_dsf3(browser, served, init=""):
    ctx = browser.new_context(
        viewport=VIEW, device_scale_factor=3, has_touch=True, is_mobile=True, service_workers="block"
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        % (PLACE, PLACE) + init
    )
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof _almScrubSettle === 'function'",
        timeout=120_000,
    )
    pg.evaluate(
        "() => { _almClockSetRate(0); _almScrubSettle(new Date('2026-06-21T18:00:00Z')); document.querySelector('.almanac-sky-wrap').scrollIntoView({ behavior: 'instant', block: 'center' }); }"
    )
    pg.wait_for_timeout(4000)
    return ctx, pg


def _canvas_png(pg):
    import base64

    url = pg.evaluate("() => _skyState.canvas.toDataURL('image/png')")
    return base64.b64decode(url.split(",", 1)[1])


@pytest.mark.parametrize(
    "init",
    [
        "",
        # a phone-class capability at the 'standard' level and a governor already stepped down: the card is not the 3D view's to cap
        "window.ZimiCap = { get: function (k) { return k === 'skyQuality' ? 1 : 2; }, dprCap: function () { return 1; }, frame: function () {}, on: function () {}, lowPower: function () { return false; }, still: function () { return false; }, level: function () { return 'standard'; }, paintedFrame: function () {}, textureOk: function () { return true; } };",   # (what the page asks of the real one since capability.js grew)
    ],
    ids=["no-capability", "capped-3d-view"],
)
def test_on_a_device_ratio_3_phone_the_card_is_drawn_at_three_device_pixels_a_css_pixel_and_its_horizon_is_crisp(
    browser, served, init
):
    """The card canvas's backing store is its CSS size times 3 (Auto on a capable machine), and the sky/sea horizon is a line, not a smear: its
    transition is no wider than 2 device pixels."""
    import numpy as np
    from PIL import Image

    ctx, pg = _card_at_dsf3(browser, served, init)
    size = pg.evaluate(
        "() => { const c = _skyState.canvas, r = c.getBoundingClientRect(); return { w: c.width, h: c.height, cw: r.width, ch: r.height, dpr: devicePixelRatio }; }"
    )
    assert size["dpr"] == 3
    assert abs(size["w"] - size["cw"] * 3) <= 1 and abs(size["h"] - size["ch"] * 3) <= 1, size
    img = np.asarray(Image.open(io.BytesIO(_canvas_png(pg))).convert("L")).astype(float)
    h, w = img.shape
    cols = img[:, int(w * 0.35) : int(w * 0.65)]
    prof = np.median(cols, axis=1)
    step = np.abs(np.diff(prof))
    y = int(np.argmax(step[int(h * 0.3) : int(h * 0.9)])) + int(h * 0.3)
    total = abs(prof[min(h - 1, y + 7)] - prof[max(0, y - 6)])
    two_px = max(abs(prof[k + 2] - prof[k]) for k in range(max(0, y - 2), min(h - 2, y + 2)))
    assert total > 6, ("no horizon found", y, total)
    assert two_px >= 0.7 * total, ("the horizon is wider than 2 device pixels", y, total, two_px)
    ctx.close()
