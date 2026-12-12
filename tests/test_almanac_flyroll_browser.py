"""Flying between bodies in the Almanac's 3D view does not roll the picture.

Every frame of a flight on an emulated iPhone: the picture's turn about its line of sight from one frame to the next (what is seen), and
where it lands against celestial north-up. Carrying up along the whole flight rolled the picture to 59 degrees by the middle of Earth to
Mars and unwound it over the rest; keeping north-up all the way turned the picture over while a body seen from high above its equator
filled it (north-up spins as a steep look swings round). Up is carried while the body left is in the picture, turned onto north-up in
the open sky between the bodies, and lands on it: the picture turns no further than the two ends ask for, and not while a body is seen.

Run: pytest tests/test_almanac_flyroll_browser.py -v
"""

import math
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS

GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402

# Local gate: every frame of a flight between bodies.
pytestmark = pytest.mark.local_gate
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 300_000
# Flights from one body to another, none through the Moon's own roll, then those with it.
STEADY = [("earth", "mars"), ("mars", "jupiter"), ("jupiter", "saturn"), ("earth", "sun"), ("sun", "venus"), ("jupiter", "io"), ("io", "europa")]
MOON = [("earth", "moon"), ("moon", "earth")]
LEVEL_DEG = 3.0   # the most the picture may be rolled off north-up on a flight that has no roll of its own to make
JUMP_DEG = 10.0   # the most the roll may change between two frames: a flight that passes the pole snaps the picture a half turn in one
# ...or this many degrees per whole flight, for two frames far apart in it: a slow frame (software GL draws one a second) carries a smooth
# turn as far as many fast frames do, so a step is judged against the share of the flight it covered. The steepest smooth turn (Earth to
# the Moon) runs about 520 a flight; a snap turns 180 in a step of a hundredth of one.
FLIGHT_TURN_DEG = 1000.0
MIN_FRAMES = 8   # a flight is seen in at least this many frames (about a dozen when software GL takes 300 ms over each)
EXTRA_DEG = 8.0   # the most roll a flight may make beyond the net change from its first frame to its last
SWAY_DEG = 30.0   # between bodies, north-up itself sways as the look swings round (Io to Europa there and back 12); keeping north-up all the way swayed 60
RECORD = """(k) => {
  window.__rec = []; window.__origLabels = window.__origLabels || _aeUpdateLabels;
  _aeUpdateLabels = function () {
    window.__origLabels.apply(this, arguments);
    var e = _ae.gl.camera.matrixWorld.elements;
    window.__rec.push({ f: [-e[8], -e[9], -e[10]], u: [e[4], e[5], e[6]], fly: !!_ae.fly,
                       p: _ae.fly ? (performance.now() - _ae.fly.start) / Math.max(_ae.fly.ms, 1) : 1 });
  };
  _aePreset(k);
}"""
DONE = "() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }"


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

    tmp = tmp_path_factory.mktemp("flyroll")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    try:
        srv.load_cache(force=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield "http://127.0.0.1:%d" % httpd.server_address[1]
        httpd.shutdown()
    finally:
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
        srv.load_cache(force=True)
        env.undo()


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _roll(frame):
    """The camera's turn about its line of sight from north-up, in degrees (None looking along the pole)."""
    f, u = frame["f"], frame["u"]
    n = [-f[2] * f[0], -f[2] * f[1], 1 - f[2] * f[2]]
    ln = math.sqrt(_dot(n, n))
    if ln < 1e-3:
        return None
    n = [x / ln for x in n]
    return math.degrees(math.atan2(_dot(u, _cross(n, f)), _dot(u, n)))



def _flights(served, pairs):
    from playwright.sync_api import sync_playwright

    out = {}
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script(
                "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
                % (PLACE, PLACE)
            )
            pg = ctx.new_page()
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=120_000)
            pg.evaluate("openAlmanacEarth({ target: 'earth' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly", timeout=READY_MS, polling=200)
            for a, b in pairs:
                pg.evaluate("(k) => _aePreset(k)", a)
                pg.wait_for_function(DONE, timeout=90_000, polling=200)
                pg.wait_for_timeout(400)
                pg.evaluate(RECORD, b)
                pg.wait_for_function(DONE, timeout=90_000, polling=100)
                pg.wait_for_timeout(200)
                out[(a, b)] = [fr for fr in pg.evaluate("window.__rec") if fr["fly"]]
        finally:
            br.close()
    return out


def _rolls(frames):
    return [r for r in (_roll(fr) for fr in frames) if r is not None]



def _seen_turns(frames):
    """The picture's turn about the line of sight from each frame to the next, in degrees (what is seen turn, whatever north does)."""
    out = []
    for a, b in zip(frames, frames[1:]):
        f, u, p = b["f"], b["u"], a["u"]
        p = [x - f[i] * _dot(p, f) for i, x in enumerate(p)]
        out.append(math.degrees(math.atan2(_dot(_cross(p, u), f), _dot(p, u))))
    return out


def test_flight_does_not_roll_the_picture(served):
    flights = _flights(served, MOON + STEADY)
    # The Moon is up the way it is at the observer: the picture turns from that to north-up (or back), and sways no more than any flight.
    for pair in STEADY + MOON:
        frames = flights[pair]
        assert len(frames) >= MIN_FRAMES, pair
        turns = _seen_turns(frames)
        for a, b, t in zip(frames, frames[1:], turns):
            assert abs(t) <= max(JUMP_DEG, FLIGHT_TURN_DEG * (b["p"] - a["p"])), (pair, "snapped between frames", t, b["p"] - a["p"])
        total, net = sum(abs(t) for t in turns), abs(sum(turns))
        assert total - net <= SWAY_DEG, (pair, "turned and turned back", total, net)
        if pair in STEADY:
            assert abs(_rolls(frames)[-1]) <= LEVEL_DEG, (pair, "landed off north-up", _rolls(frames)[-1])


# A flight away from a body seen from high above or below its equator, and one that passes the celestial pole: the picture's turn about the line of
# sight, frame to frame (what is seen), not its distance from north-up (north-up itself spins the picture as a steep look swings round).
TILTED = [("saturn", 2.0, -0.7), ("saturn", 4.0, 0.9), ("mars", None, None)]
SEEN_DEG = 5.0   # the most the picture may turn while the body left or the body arrived at is in it
SEEN_SIN = math.sin(math.radians(1.5))   # a body is in the picture while it looks this big (its radius) and stands in front
RATE_DEG_S = 360.0   # the fastest the picture may turn (a snap turns it half round in a frame or two)
PERCEIVED = """(from) => {
  window.__rec = []; window.__origLabels = window.__origLabels || _aeUpdateLabels; var prev = null;
  var bodyOf = function (k) { if (k === 'earth') return { pos: [0, 0, 0], r: 1 }; var p = _ae.gl.planets[k]; return { pos: p.pos, r: p.b.r }; };
  var seen = function (b, pos, look) { var to = _aeSub(b.pos, pos), d = _aeLen(to); return _aeDot(to, look) > 0 && b.r / d > %f; };
  _aeUpdateLabels = function () {
    window.__origLabels.apply(this, arguments);
    var e = _ae.gl.camera.matrixWorld.elements, u = [e[4], e[5], e[6]], f = [-e[8], -e[9], -e[10]], pos = [e[12], e[13], e[14]], roll = 0;
    if (prev) { var pu = _aeNorm(_aeSub(prev, _aeScale(f, _aeDot(prev, f)))); roll = Math.atan2(_aeDot(_aeCross(pu, u), f), _aeDot(pu, u)) * 180 / Math.PI; }
    prev = u;
    window.__rec.push({ roll: roll, fly: !!_ae.fly, seen: seen(bodyOf(from), pos, f) || seen(bodyOf('earth'), pos, f), t: performance.now() });
  };
  _ae.preset = 'earth';
  _aeFlyTo('earth', _aeFitDist(AE_FIT_EARTH), _aeAzElOf(_aeFixedToScene(_aeGeodeticToFixed(40, -100), _ae.scene.gast)));
}""" % SEEN_SIN


def _tilted(served):
    from playwright.sync_api import sync_playwright

    out = {}
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script(
                "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
                % (PLACE, PLACE)
            )
            pg = ctx.new_page()
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=120_000)
            pg.evaluate("openAlmanacEarth({ target: 'earth' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly", timeout=READY_MS, polling=200)
            for body, az, el in TILTED:
                pg.evaluate("(k) => _aePreset(k)", body)
                pg.wait_for_function(DONE, timeout=90_000, polling=200)
                if az is not None:
                    pg.evaluate("([a, e]) => { _ae.az = a; _ae.el_ = e; _aeRedraw(); }", [az, el])
                pg.wait_for_timeout(600)
                pg.evaluate(PERCEIVED, body)
                pg.wait_for_function(DONE, timeout=90_000, polling=100)
                pg.wait_for_timeout(200)
                out[(body, az, el)] = [fr for fr in pg.evaluate("window.__rec") if fr["fly"]][1:]
        finally:
            br.close()
    return out


def test_flight_from_a_tilted_view_turns_the_picture_only_between_bodies(served):
    for case, frames in _tilted(served).items():
        assert len(frames) > 20, case
        rolls = [fr["roll"] for fr in frames]
        seen = sum(abs(fr["roll"]) for fr in frames if fr["seen"])
        total, net = sum(abs(r) for r in rolls), abs(sum(rolls))
        rate = max(abs(b["roll"]) * 1000 / max(b["t"] - a["t"], 1) for a, b in zip(frames, frames[1:]))
        assert rate <= RATE_DEG_S, (case, "turned fast", rate)
        assert seen <= SEEN_DEG, (case, "turned while a body was in the picture", seen)
        assert total - net <= EXTRA_DEG, (case, "turned and turned back", total, net)
