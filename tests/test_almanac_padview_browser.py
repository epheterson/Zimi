"""Stand at the pad: the launch pad view (zimi/static/almanac-padview.js) in the Almanac's 3D Earth.

The view loads only when asked for (opening the Earth requests none of its files); a mission's launch phase has the chip, the chip stands the person
at the pad at T minus 30 s with the count on screen, the vehicle is on screen and above the pad after the tower is cleared, the Back arrow names where it
goes and returns to the mission, and nothing in the page throws. A light device draws the flames and no cloud.

Run: pytest tests/test_almanac_padview_browser.py -v   (a real GPU; -p no:xdist)
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401

# Local gate: a launch followed from the pad.
pytestmark = pytest.mark.local_gate
PAD_FILE = "almanac-padview.js"
MIN_DRAWN_PX = 12  # the vehicle, or its glint far up, is at least this long on the screen (CSS pixels)
MIN_RISE_M = 150  # the middle of the vehicle this far over the ground three seconds after the tower is cleared






def _ready(pg):
    pg.wait_for_function(
        "() => typeof _pv !== 'undefined' && _pv && _pv.ready",
        timeout=READY_MS,
        polling=250,
    )


def test_opening_the_earth_requests_none_of_the_pad_view(served):
    from playwright.sync_api import sync_playwright

    requests = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, requests)
            pg.wait_for_timeout(3000)
            assert not [u for u in requests if PAD_FILE in u], [
                u for u in requests if PAD_FILE in u
            ]
            assert pg.evaluate(
                "() => typeof _aePadStart === 'undefined' && typeof _aePadOpen === 'function'"
            )
        finally:
            br.close()


def test_go_to_lists_each_pad_and_a_row_stands_the_person_there_from_a_cold_start(served):
    """"You say I can stand at a launch pad but I can't figure out how to get to a launch from this list."
    Go to has a Stand at the pad group; its row opens the pad with no site file loaded before (the exhaust's shader is the
    sites' own), and Back returns to the Earth."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            assert pg.evaluate("() => typeof _asPointVert === 'undefined'")   # a cold start: no site visit has loaded its files
            pg.click("#ae-find")
            pg.click("[data-ae-tab=moments]")
            pg.wait_for_selector("#ae-go-groups h4[data-pill='ride']", timeout=60_000)
            rows = pg.evaluate(
                "Array.from(document.querySelectorAll('#ae-go-groups [data-ae-go^=\"pad:\"]')).map(b => b.getAttribute('data-ae-go'))"
            )
            assert rows == ["pad:apollo11", "pad:perseverance"], rows
            pg.click("#ae-go [data-ae-go='pad:apollo11']")
            _ready(pg)
            assert pg.evaluate("() => _pv.id === 'apollo11' && !!_ae.site && document.getElementById('ae-go').hidden")
            pg.click("#ae-back")
            pg.wait_for_function("() => !_ae.site && !document.getElementById('pv-hud') && _ae.target === 'earth'", timeout=60_000, polling=200)
            assert errors == [], errors
        finally:
            br.close()


def test_search_reaches_go_to_from_the_pad(served):
    """At the pad the search circle is where it is in every other view, and Go to from there leaves the pad for the
    place picked, with the clock the pad found."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            pg.evaluate("() => _aeGoPad('apollo11')")
            _ready(pg)
            assert pg.is_visible("#ae-find")
            pg.click("#ae-find")
            pg.wait_for_function("() => !document.getElementById('ae-go').hidden", timeout=10_000, polling=100)
            pg.click("#ae-go [data-ae-go='mars']")
            pg.wait_for_function("() => !_pv && !_ae.site && _ae.target === 'mars' && !document.getElementById('pv-hud')", timeout=60_000, polling=200)
            assert pg.evaluate("() => _almRate === 1 && Math.abs(_aeDisplayMs() - Date.now()) < 60000")
            assert errors == [], errors
        finally:
            br.close()


@pytest.mark.parametrize(
    "mission,name", [("apollo11", "Apollo 11"), ("perseverance", "Perseverance")]
)
def test_the_launch_phase_stands_the_person_at_the_pad_and_back_returns(
    served, mission, name
):
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            pg.evaluate(
                "(id) => { ZimiCap.set('full'); _aeMissionStart(id); }", mission
            )
            pg.wait_for_function(
                "() => !!_ae.mission && !!document.getElementById('am-pad')",
                timeout=READY_MS,
                polling=250,
            )
            pg.click("#am-pad")
            _ready(pg)
            # the arrow's words follow the view's next paint of its controls
            pg.wait_for_function("(n) => (document.getElementById('ae-back').getAttribute('aria-label') || '').indexOf(n) >= 0", arg=name, timeout=10_000, polling=100)
            state = pg.evaluate(
                """() => ({ mission: !!_ae.mission, site: !!_ae.site, back: document.getElementById('ae-back').getAttribute('aria-label'),
                  clock: document.getElementById('pv-clock').textContent, t: (_aeDisplayMs() - _pv.zeroMs) / 1000, dist: _pv.eye.dist,
                  eye: Math.hypot(_ae.site.eye.x, _ae.site.eye.y), rate: _almRate })"""
            )
            assert not state["mission"] and state["site"], state
            assert name in state["back"], state  # the arrow names where it goes
            assert state["clock"].startswith(
                "T−0:"
            ), state  # the count, T minus about thirty seconds
            assert -31 <= state["t"] <= -20, state
            assert abs(state["eye"] - state["dist"]) < 1, state  # the viewing spot
            assert state["rate"] == 1, state
            # After the tower is cleared the vehicle is on screen and above the pad.
            pg.evaluate(
                "() => { _aeGoTo(_pv.zeroMs + (_pv.P.clearS + 3) * 1000); _almClockSetRate(0); }"
            )
            pg.wait_for_timeout(2500)
            at = pg.evaluate(
                """() => ({ up: _pv.follow[2] - _asGroundAt(_ae.site, 0, 0, false), live: Object.keys(_pv.parts).filter(k => _pv.parts[k].live).length,
                  count: document.getElementById('pv-clock').textContent })"""
            )
            assert at["up"] > MIN_RISE_M, at
            assert at["live"] >= 3 and at["count"].startswith("T+"), at
            # Time controls: back to T minus 30, paused and played.
            pg.click("#pv-restart")
            assert pg.evaluate("() => (_aeDisplayMs() - _pv.zeroMs) / 1000") < -25
            pg.click("#pv-play")
            assert pg.evaluate("() => _almRate") == 0
            pg.click("#ae-back")   # the one way out steps back to the mission
            pg.wait_for_function(
                "() => !!_ae.mission && !_ae.site && !document.getElementById('pv-hud')",
                timeout=60_000,
                polling=200,
            )
            assert errors == [], errors
        finally:
            br.close()



def test_a_light_device_draws_the_flames_and_no_cloud(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("() => { ZimiCap.set('light'); _aePadOpen('apollo11'); }")
            _ready(pg)
            pg.evaluate("() => { _aeGoTo(_pv.zeroMs + 6000); }")
            pg.wait_for_timeout(2500)
            fx = pg.evaluate("() => ({ smoke: !!_pv.fx.smoke, flame: !!_pv.fx.flame })")
            assert fx == {"smoke": False, "flame": True}, fx
        finally:
            br.close()


def test_the_view_keeps_following_the_vehicle_far_up(served):
    """(Apollo 11, Jul 16 1969) the camera stopped following the Saturn V once it was far up."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("(id) => { ZimiCap.set('full'); _aeMissionStart(id); }", "apollo11")
            pg.wait_for_function("() => !!_ae.mission && !!document.getElementById('am-pad')", timeout=READY_MS, polling=250)
            pg.click("#am-pad")
            _ready(pg)
            probe = """(s) => { _aeGoTo(_pv.zeroMs + s * 1000); _almClockSetRate(0);
              var st = _ae.site, c; for (var i = 0; i < 40; i++) c = _pvCamera(st, 0.25);
              var f = _pv.follow, d = [c.focus[0] - c.pos[0], c.focus[1] - c.pos[1], c.focus[2] - c.pos[2]], w = [f[0] - c.pos[0], f[1] - c.pos[1], f[2] - c.pos[2]];
              var dot = d[0] * w[0] + d[1] * w[1] + d[2] * w[2], n = Math.hypot(d[0], d[1], d[2]) * Math.hypot(w[0], w[1], w[2]);
              return { off: Math.acos(Math.min(1, dot / n)) * 180 / Math.PI, fov: c.fov, up: f[2] }; }"""
            for s in (30, 90, 160, 300, 500, 650):
                r = pg.evaluate(probe, s)
                pg.wait_for_timeout(600)
                assert r["off"] < r["fov"] * 0.3, (s, r)   # near the middle of the picture, not just inside it
                r["px"] = pg.evaluate("() => _pv.drawnPx")
                assert r["px"] is not None and r["px"] >= MIN_DRAWN_PX, (s, r)   # and drawn large enough to find, at any range
        finally:
            br.close()


# Every frame: the camera's distance from the Earth's centre (Earth radii) and the launch's second, while the view moves between the flight and the pad.
_CAM_LOG = """() => { window.__cam = []; var f = function () {
  var p = _ae.gl.camera.position, s = _ae.mission, v = window._pv;
  window.__cam.push({ r: Math.hypot(p.x, p.y, p.z), t: s ? s.t : v ? (_aeDisplayMs() - v.zeroMs) / 1000 : null });
  if (window.__cam.length < 3000) requestAnimationFrame(f); }; requestAnimationFrame(f); }"""
ORBIT_R = 1.05  # the camera never leaves the ground's neighbourhood for orbit between the flight and the pad (Earth radii from the centre)


def _to_pad_and_check(pg, at_s):
    pg.evaluate(_CAM_LOG)
    pg.click("#am-pad")
    _ready(pg)
    log = pg.evaluate("() => window.__cam")
    far = max(e["r"] for e in log)
    assert far < ORBIT_R, far  # one scene: the camera moves from the flight's view down to the pad, no zoom out to the whole Earth
    times = [e["t"] for e in log if e["t"] is not None]
    assert min(times) >= at_s - 1, (at_s, min(times))  # the launch goes on from the same second: never back to the count
    assert pg.evaluate("() => (_aeDisplayMs() - _pv.zeroMs) / 1000") >= at_s - 1


def test_the_flight_and_the_pad_are_one_scene_and_one_launch(served):
    """Stand at the pad while following the flight moves the camera down to the pad at the same second; Follow the flight and Stand at the pad again
    go back and forth without starting the launch over; the follow control says what it does and stands as tall as the row's discs."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            pg.evaluate("(id) => { ZimiCap.set('full'); _aeMissionStart(id); }", "apollo11")
            pg.wait_for_function("() => !!_ae.mission && !!document.getElementById('am-pad')", timeout=READY_MS, polling=250)
            pg.evaluate("() => { _ae.mission.paused = false; _amJump(_amMission(), 20); }")
            pg.wait_for_timeout(1200)
            _to_pad_and_check(pg, 20)
            assert pg.evaluate("() => _almRate") > 0  # it was playing, it plays on
            pg.evaluate("() => _aeGoTo(_pv.zeroMs + 40000)")
            pg.wait_for_selector("#pv-follow:not([hidden])", timeout=20_000)
            fol = pg.evaluate(
                "() => { var b = document.getElementById('pv-follow'), r = b.getBoundingClientRect(), d = document.getElementById('pv-closer').getBoundingClientRect(); return { text: b.textContent.trim(), h: r.height, dh: d.height }; }"
            )
            assert fol["text"], fol  # its words, not an arrow alone
            assert abs(fol["h"] - fol["dh"]) < 1, fol  # as tall as the discs beside it
            pg.click("#pv-follow")
            pg.wait_for_function("() => !!_ae.mission && !_ae.site && !!document.getElementById('am-pad')", timeout=60_000, polling=200)
            t = pg.evaluate("() => _ae.mission.t")
            assert t >= 39, t  # the flight at the pad's second
            _to_pad_and_check(pg, t)
            assert errors == [], errors
        finally:
            br.close()


@pytest.mark.parametrize("where", ["pad", "flight"])
def test_now_during_a_launch_leaves_it_for_the_earth_today(served, where):
    """Now during a launch (at the pad or following the flight) leaves the launch for the Earth as it is now: never a black screen of a launch with no vehicle."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            pg.evaluate("(id) => { ZimiCap.set('full'); _aeMissionStart(id); }", "apollo11")
            pg.wait_for_function("() => !!_ae.mission && !!document.getElementById('am-pad')", timeout=READY_MS, polling=250)
            pg.evaluate("() => _amJump(_amMission(), 20)")
            if where == "pad":
                pg.click("#am-pad")
                _ready(pg)
            pg.evaluate("() => _aeNow()")
            pg.wait_for_function(
                "() => !_ae.mission && !_ae.site && !window._pv && !document.getElementById('pv-hud') && _ae.target === 'earth'", timeout=10_000, polling=100
            )
            assert pg.evaluate("() => _aeIsNowMs(_aeDisplayMs(), Date.now()) && _almRate === 1")  # now, and running
            assert errors == [], errors
        finally:
            br.close()


# Every frame of the move down to the pad: the visit's phase, and whether the pad's vehicle is drawn.
_DROP_LOG = """() => { window.__drop = []; const orig = _aeUpdateLabels;
  _aeUpdateLabels = function () { orig.apply(this, arguments); const st = _ae.site, v = window._pv;
    if (st) window.__drop.push({ phase: st.phase, drawn: !!(v && v.parts && Object.keys(v.parts).some(k => v.parts[k].live)) }); }; }"""


def test_the_vehicle_stays_drawn_on_the_way_down_to_the_pad(served):
    """Stand at the pad while following the flight: the camera's move down to the pad shows the vehicle all the way, not an empty pad until it lands."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("(id) => { ZimiCap.set('full'); _aeMissionStart(id); }", "apollo11")
            pg.wait_for_function("() => !!_ae.mission && !!document.getElementById('am-pad')", timeout=READY_MS, polling=250)
            pg.evaluate("() => { _ae.mission.paused = false; _amJump(_amMission(), 20); }")
            pg.wait_for_timeout(1200)
            pg.evaluate(_DROP_LOG)
            pg.click("#am-pad")
            _ready(pg)
            pg.wait_for_timeout(300)
            log = pg.evaluate("() => window.__drop")
            drop = [e for e in log if e["phase"] == "drop"]
            assert len(drop) > 5, log[:5]  # (else the test would prove nothing: the move down was seen)
            bare = sum(1 for e in drop if not e["drawn"])
            assert bare <= max(2, len(drop) // 5), (bare, len(drop))  # the first frames while its model is fetched, never the whole move
        finally:
            br.close()
