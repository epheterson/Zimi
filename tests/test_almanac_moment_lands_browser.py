"""A Moment chosen in the 3D view takes the view to what it is about, and the strip along the top never stacks.

On the shipped files, served by Zimi, in headless Chromium with software GL at an iPhone's size (390 x 844, touch,
mobile). The view starts on the whole solar system, where a Moment used to change the date and leave the picture
on the planets' dots.

Run: pytest tests/test_almanac_moment_lands_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_phone_defects_browser import (
    READY_MS,
    _page,
    browser,
    served,
)  # noqa: E402,F401
import pytest

# Local gate: a Moment flying the view to what it is about.
pytestmark = pytest.mark.local_gate

OPEN = "() => typeof _aeIsOpen !== 'undefined' && _aeIsOpen && _aeReady() && !_ae.fly"
# The first eclipse of each kind from a fixed day, as the Moments tab lists them: the total eclipse of the Sun of 2024-04-08 and
# the total eclipse of the Moon of 2025-03-14.
ECLIPSE = """(solar) => {
  var e = _momEclipses(solar ? Date.UTC(2024, 3, 1) : Date.UTC(2025, 2, 1), 6).filter(function (x) { return !!x.solar === solar; })[0];
  _momSet(_momEclipseMoment(e));
  return { t: e.t, lat: e.lat, lon: e.lon, type: e.type };
}"""


def _solar_system_with_moments(pg):
    pg.wait_for_function("() => typeof _aeLoadThree === 'function'", timeout=60_000)
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(OPEN, timeout=READY_MS, polling=200)
    pg.evaluate("() => _aePreset('planets')")
    pg.wait_for_timeout(400)
    pg.wait_for_function("() => !_ae.fly && _ae.preset === 'planets'", timeout=120_000, polling=200)
    pg.evaluate("() => { _aeShowGo(true); _aeGoSetTab('moments'); }")
    pg.wait_for_function("() => typeof _momSet === 'function' && typeof _aeLandOn === 'function'", timeout=60_000, polling=200)
    pg.evaluate("() => _aeShowGo(false)")
    pg.wait_for_timeout(300)


def _land(pg, solar):
    e = pg.evaluate(ECLIPSE, solar)
    pg.wait_for_timeout(500)
    pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=200)
    pg.wait_for_function("(t) => Math.abs(_aeDisplayMs() - t) < 120000", arg=e["t"], timeout=60_000, polling=200)
    pg.wait_for_timeout(600)
    return e


def test_an_eclipse_of_the_sun_lands_on_the_earth_over_the_moons_shadow(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        e = _land(pg, True)
        got = pg.evaluate(
            """() => {
              var sc = _ae.scene, hit = _aeSolarShadow(sc).hit, at = hit && _aeProject(_aeFixedToScene(_aeGeodeticToFixed(hit.lat, hit.lon), sc.gast));
              var tr = _mom.track, line = tr && tr.line;
              return { target: _ae.target, preset: _ae.preset, hit: hit, at: at && { x: at.x, y: at.y }, w: _ae.w, h: _ae.h, shift: _ae.infoShift || 0,
                disc: _aePxPerRad(_ae.gl.camera) / Math.sqrt(_ae.dist * _ae.dist - 1),
                line: !!line && line.visible && line.parent === _ae.gl.scene ? line.geometry.drawRange.count : 0 };
            }"""
        )
        assert got["target"] == "earth" and got["preset"] == "earth", got
        assert got["hit"], "the shadow's middle is on the ground at that instant"
        # Under the camera: within a small part of the Earth's drawn radius of the picture's centre.
        off = ((got["at"]["x"] - got["w"] / 2) ** 2 + (got["at"]["y"] - (got["h"] / 2 - got["shift"])) ** 2) ** 0.5
        assert off < 0.2 * got["disc"], (off, got)
        assert got["disc"] * 2 <= got["w"], "the whole Earth is in the picture"
        assert got["line"] > 40, got  # the shadow's way across the ground is drawn
        # Back to now: the line goes with the Moment.
        pg.evaluate("() => _momReset(true)")
        pg.wait_for_timeout(600)
        assert pg.evaluate("() => !_mom.track"), "the line goes with the Moment"
        assert not errors, errors
    finally:
        ctx.close()


def test_an_eclipse_of_the_moon_lands_on_the_moon_from_the_earths_side(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        _land(pg, False)
        got = pg.evaluate(
            """() => {
              var sc = _ae.scene, off = _aeNorm(_aeCameraOffset(_ae.az, _ae.el_, 1)), toEarth = _aeNorm(_aeScale(sc.moon, -1));
              return { target: _ae.target, preset: _ae.preset, facing: _aeDot(off, toEarth), umbral: _aeLunarShadow(sc).umbralMag, track: !!_mom.track };
            }"""
        )
        assert got["target"] == "moon" and got["preset"] == "moon", got
        assert got["facing"] > 0.99, got
        assert got["umbral"] > 1, "the whole Moon is in the Earth's shadow at that instant"
        assert not got["track"], "no line on the ground for an eclipse of the Moon"
        assert not errors, errors
    finally:
        ctx.close()


def test_a_persons_own_moment_lands_on_the_earth_close_over_its_place(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        pg.evaluate("() => _momSet({ name: 'A night', place: 'Paris', lat: 48.8566, lon: 2.3522, t: Date.UTC(2021, 10, 13, 21, 0) })")
        pg.wait_for_timeout(500)
        pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=200)
        pg.wait_for_function("() => Math.abs(_aeDisplayMs() - Date.UTC(2021, 10, 13, 21, 0)) < 120000", timeout=60_000, polling=200)
        got = pg.evaluate(
            """() => {
              var under = _aeFixedToGeodeticDirection(_aeSceneToFixed(_aeCameraOffset(_ae.az, _ae.el_, 1), _aeSceneAt(Date.UTC(2021, 10, 13, 21, 0)).gast));
              return { target: _ae.target, dist: _ae.dist, place: _aeClampDist(AE_PLACE_DIST), lat: under.lat, lon: under.lon };
            }"""
        )
        assert got["target"] == "earth" and abs(got["dist"] - got["place"]) < 1e-6, got
        assert abs(got["lat"] - 48.86) < 0.5 and abs(got["lon"] - 2.35) < 0.5, got
        assert not errors, errors
    finally:
        ctx.close()


def test_a_moment_chosen_during_a_mission_or_at_a_pad_keeps_its_own_instant(browser, served):
    """A ride or a pad is left before the clock goes to the Moment: left after, its put-back clock (now) won and dropped the Moment."""
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        for start in ("() => _aeMissionStart('voyager2')", "() => _aeGoPad('apollo11')"):
            pg.evaluate(start)
            pg.wait_for_function("() => !!(_ae.mission || _ae.site)", timeout=60_000, polling=200)
            pg.wait_for_timeout(1500)
            e = pg.evaluate(ECLIPSE, True)
            pg.wait_for_timeout(500)
            pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=200)
            pg.wait_for_timeout(1000)
            got = pg.evaluate("() => ({ ms: _aeDisplayMs(), mom: !!_mom.active, mission: !!_ae.mission, site: !!_ae.site, target: _ae.target })")
            assert abs(got["ms"] - e["t"]) < 120_000, (start, got, e)
            assert got["mom"] and not got["mission"] and not got["site"] and got["target"] == "earth", (start, got)
            pg.evaluate("() => _momReset(true)")
            pg.wait_for_timeout(400)
        assert not errors, errors
    finally:
        ctx.close()


# The strip along the top: the time capsule (a Moment's line, then the date, the time and Now), the eclipse's line.
STRIP = """() => {
  var box = function (e) { var r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
  var shown = function (e) { return !!e && !e.hidden && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  var parts = {}, add = function (name, e) { if (shown(e)) parts[name] = box(e); };
  add('capsule', document.querySelector('#ae-pin .alm-pin-clock'));
  add('status', document.getElementById('ae-status').textContent ? document.getElementById('ae-status') : null);
  Array.prototype.forEach.call(document.querySelectorAll('#ae-back, .ae-view > button, .ae-view .ae-circle'), function (c, i) { var b = shown(c) && box(c); if (b && b.t < 120) parts['button' + i] = b; });
  var inside = {};
  ['.alm-ck-moment', '.alm-ck-l'].forEach(function (q) { var e = document.querySelector('#ae-pin ' + q); if (shown(e)) inside[q] = box(e); });
  return { parts: parts, inside: inside, status: document.getElementById('ae-status').textContent, w: innerWidth };
}"""


def _overlaps(a, b):
    return a["l"] < b["r"] - 0.5 and b["l"] < a["r"] - 0.5 and a["t"] < b["b"] - 0.5 and b["t"] < a["b"] - 0.5


def _assert_strip_clear(got):
    names = sorted(got["parts"])
    hits = [(m, n) for i, m in enumerate(names) for n in names[i + 1 :] if _overlaps(got["parts"][m], got["parts"][n])]
    assert not hits, (hits, got)
    cap = got["parts"]["capsule"]
    for name, b in got["inside"].items():
        assert b["l"] >= cap["l"] - 0.5 and b["r"] <= cap["r"] + 0.5, (name, b, cap)
    for name, b in got["parts"].items():
        assert b["l"] >= 0 and b["r"] <= got["w"], (name, b)


def test_the_top_strip_never_stacks_with_a_moment_and_an_eclipse_line(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        plain = pg.evaluate(STRIP)
        assert "capsule" in plain["parts"], plain
        _assert_strip_clear(plain)
        _land(pg, True)  # the Earth, the Moment's line in the capsule, the eclipse's line under it
        at_earth = pg.evaluate(STRIP)
        assert at_earth["status"] and ".alm-ck-moment" in at_earth["inside"], at_earth
        _assert_strip_clear(at_earth)
        pg.evaluate("() => _aePreset('planets')")  # and back out to the planets with the Moment still set: both at once
        pg.wait_for_timeout(400)
        pg.wait_for_function("() => !_ae.fly && _ae.preset === 'planets'", timeout=120_000, polling=200)
        pg.wait_for_timeout(1500)
        all_three = pg.evaluate(STRIP)
        assert all_three["status"] and ".alm-ck-moment" in all_three["inside"], all_three
        _assert_strip_clear(all_three)
        assert not errors, errors
    finally:
        ctx.close()


def test_the_almanacs_head_has_no_moments_button(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        assert pg.evaluate("() => !!document.querySelector('#almanac-head .alm-clock') && !document.querySelector('.alm-ck-mom')")
        assert not errors, errors
    finally:
        ctx.close()


def test_no_place_name_runs_under_the_moons_shadow_label(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _solar_system_with_moments(pg)
        _land(pg, True)
        pg.evaluate("() => { _aeLmSetLayer(true); _aeRedraw(); }")
        pg.wait_for_function("() => document.querySelectorAll('#ae-lms .ae-lm:not([hidden])').length > 2", timeout=60_000, polling=200)
        pg.wait_for_timeout(800)
        got = pg.evaluate(
            """() => {
              var box = function (e) { var r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, name: e.textContent }; };
              var sh = document.getElementById('ae-lbl-shadow');
              return { shadow: sh.hidden ? null : box(sh), names: Array.from(document.querySelectorAll('#ae-lms .ae-lm')).filter(function (e) { return !e.hidden && e.offsetParent; }).map(box) };
            }"""
        )
        assert got["shadow"], "the shadow is named where it falls"
        under = [n["name"] for n in got["names"] if _overlaps(n, got["shadow"])]
        assert not under, (under, got["shadow"])
        assert not errors, errors
    finally:
        ctx.close()
