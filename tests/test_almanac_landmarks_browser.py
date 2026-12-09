"""Landmarks on the Moon: named at their true places, a card each, and Fly there to the spot.

Eric, 2026-11-03: "I want to fly right to the moon landing spot". In headless Chromium at a phone's size: the Moon
view names the Apollo 11 site where the Sea of Tranquility is, its card offers Fly there, and the flight ends over
it, looking straight down, as near as the view allows.

Run: pytest tests/test_almanac_landmarks_browser.py -v
"""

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


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("lm")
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


LABELS = "() => Array.from(document.querySelectorAll('#ae-lms .ae-lm')).filter(b => !b.hidden).map(b => b.textContent)"

APOLLO = {"Apollo 11", "Apollo 12", "Apollo 14", "Apollo 15", "Apollo 16", "Apollo 17"}


def test_fly_to_the_apollo_11_site(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(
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
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function(
                "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
                timeout=120_000,
            )
            pg.evaluate("openAlmanacEarth({ target: 'moon' })")
            pg.wait_for_function(
                "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
                timeout=READY_MS,
                polling=200,
            )
            pg.evaluate("_aePreset('moon')")
            # Landmarks are off until turned on: the Moon names nothing, its landing sites included.
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && !!_aeLm; }", timeout=60_000, polling=200)
            pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")   # let a frame draw the names
            assert pg.evaluate(LABELS) == []
            # The pin turns them on, pressed and remembered on this device.
            pg.evaluate("() => document.getElementById('ae-lm-btn').click()")   # (its button stays in the page, unseen: the name pill's sheet presses it)
            assert pg.evaluate("localStorage.getItem('zimi_alm_landmarks')") == "1"
            assert pg.get_attribute("#ae-lm-btn", "aria-pressed") == "true"
            # Seen from the Earth's side, the near side faces us: its landings are named.
            pg.wait_for_function(
                "() => { _ae.dirty = true; _aeKick(); return ("
                + LABELS
                + ")().indexOf('Apollo 11') >= 0; }",
                timeout=60_000,
                polling=250,
            )
            labels = pg.evaluate(LABELS)
            assert len(labels) <= 18, labels
            assert (
                "Chang'e 4" not in labels
            ), "the far side's landing is behind the Moon"
            pg.evaluate(
                "Array.from(document.querySelectorAll('#ae-lms .ae-lm')).find(b => b.textContent === 'Apollo 11').click()"
            )
            card = pg.inner_text("#ae-card")
            assert "Apollo 11" in card, card   # (the site card is its face, name, year and two verbs)
            pg.evaluate("_aeLmFly(_ae.lm.body, _ae.lm.row)")   # as Go to flies to a site (the card has no button for it)
            pg.wait_for_function(
                "() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }",
                timeout=30_000,
                polling=100,
            )
            # There: no way there any more, and the card is a small thing at the bottom (a quarter of the screen at most;
            # with the row under it, the view keeps most of the screen).
            assert not pg.query_selector("#ae-lm-fly")
            box = pg.evaluate("""() => { var c = document.getElementById('ae-card').getBoundingClientRect(), v = document.getElementById('ae-views').getBoundingClientRect(),
                t = document.getElementById('ae-pin').getBoundingClientRect(); return { card: c.height, top: Math.min(c.top, v.top), pinBottom: t.bottom, cardTop: c.top }; }""")
            assert box["card"] <= 0.25 * VIEW["height"] + 1, box
            assert box["top"] >= 0.6 * VIEW["height"], box
            assert box["pinBottom"] <= box["cardTop"], box   # the strip stands along the top: a card at the foot never meets it
            # Over the site, as near as allowed, the site at the middle of the picture (which stands a little above the
            # screen's middle, over the controls along the foot).
            spot = pg.evaluate("""() => {
                var b = _aeLmBodies()[0], d = _aeLmDir(b, 0.67408, 23.47297);
                var p = [b.center[0] + d[0] * b.r, b.center[1] + d[1] * b.r, b.center[2] + d[2] * b.r];
                _aePlaceCamera(); _ae.gl.camera.updateMatrixWorld();
                var s = _aeProject(p);
                return { x: s.x / _ae.w, y: (s.y + (_ae.infoShift || 0)) / _ae.h, dist: _ae.dist, min: AE_TARGETS.moon.min, target: _ae.target };
            }""")
            assert spot["target"] == "moon"
            assert spot["dist"] == pytest.approx(spot["min"], rel=1e-6)
            assert abs(spot["x"] - 0.5) < 0.03 and abs(spot["y"] - 0.5) < 0.03, spot
            # Off again, a landing site chosen in Go to: the flight there shows that one name and its card, alone.
            pg.evaluate("_aeLmSetLayer(false); _ae.lm = null; _aeRenderCard(); window._almReduceMotion = function () { return true; }; _aePreset('earth'); window._almReduceMotion = undefined;")
            pg.click("#ae-find")
            pg.fill("#ae-go-q", "Apollo 11")   # (no tab lists the sites: the search reaches each one)
            pg.click("#ae-go [data-ae-go^='lm:moon:']:has-text('Apollo 11')")
            pg.wait_for_function(
                "() => { _ae.dirty = true; _aeKick(); return !_ae.fly && _ae.target === 'moon' && (" + LABELS + ")().length > 0; }",
                timeout=60_000,
                polling=200,
            )
            assert "Apollo 11" in pg.evaluate(LABELS) and set(pg.evaluate(LABELS)) <= APOLLO
            assert "Apollo 11" in pg.inner_text("#ae-card")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


FADE_SWEEP = """async () => {
  var out = [], frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  for (var a = 0; a < 360; a += 10) {
    _ae.az = a * Math.PI / 180; _ae.dirty = true; _aeKick();
    await frame();
    document.querySelectorAll('#ae-lms .ae-lm').forEach(function (b) {
      if (!b.hidden) out.push({ a: a, name: b.textContent, op: b.style.opacity === '' ? 1 : +b.style.opacity, pe: getComputedStyle(b).pointerEvents });
    });
  }
  return out;
}"""


def test_names_past_the_limb_show_dimmed_through_the_body_and_do_not_pop(served):
    """A name round the limb fades to a dim level (a third of full) and is not for tapping, then is gone further round: turning
    the Moon, every name that comes into view has been dim first, and the fade is continuous in how squarely it faces us."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=2, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script(
                "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE)
            )
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=120_000)
            pg.evaluate("openAlmanacEarth({ target: 'moon' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
            pg.evaluate("_aePreset('moon')")
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && !!_aeLm; }", timeout=60_000, polling=200)
            pg.evaluate("() => document.getElementById('ae-lm-btn').click()")
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return document.querySelectorAll('#ae-lms .ae-lm:not([hidden])').length > 0; }", timeout=60_000, polling=250)
            # the fade itself: whole at the limb's near side, dim just past it, none far round, never rising as it goes round
            fades = pg.evaluate("() => { var o = []; for (var f = 1; f >= -1; f -= 0.01) o.push(_aeLmFade(f)); return o; }")
            assert fades[0] == 1 and fades[-1] == 0, fades
            assert all(b <= a + 1e-9 for a, b in zip(fades, fades[1:])), "a name never brightens as it goes round the limb"
            assert max(a - b for a, b in zip(fades, fades[1:])) < 0.1, "no pop: no step of the fade is more than a tenth"
            dim = pg.evaluate("() => _aeLmFade(AE_LM_FACING - 0.1)")
            assert abs(dim - 0.35) < 1e-9, dim
            # turning the Moon: some name stands dim, not tappable, between full and gone
            pg.evaluate("() => { _ae.dist = 3.8; _ae.dirty = true; }")   # (the whole Moon in view, its limb inside the screen)
            sweep = pg.evaluate(FADE_SWEEP)
            dimmed = [s for s in sweep if s["op"] < 1]
            assert dimmed, "no name was ever drawn dimmed through the body"
            assert all(0 < s["op"] < 1 and s["pe"] == "none" for s in dimmed), dimmed[:3]
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
