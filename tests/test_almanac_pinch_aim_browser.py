"""A pinch in the solar system view goes toward a body, never into the empty space between them.

On the shipped files, served by Zimi, in headless Chromium with software GL at an iPhone's size (390 x 844, touch,
mobile), two fingers sent as a phone sends them. The view of every planet is mostly empty space with the Sun in the
middle: a zoom about the middle ended in the Sun, and one beside a planet left the planet behind.

Run: pytest tests/test_almanac_pinch_aim_browser.py -v
"""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_phone_defects_browser import (
    READY_MS,
    _page,
    browser,
    served,
)  # noqa: E402,F401

# Local gate: a pinch moving the camera toward a body.
pytestmark = pytest.mark.local_gate

OPEN = "() => typeof _aeIsOpen !== 'undefined' && _aeIsOpen && _aeReady() && !_ae.fly"
FRAME_MS = 16
MOON_AT = "2026-12-04T12:00:00Z"
NEAR = 5  # px off a moon that the fingers' midpoint lands
# The body a pinch with its midpoint at this screen point would aim at.
PICK_NEAR = """([x, y]) => {
  _aePlaceCamera(); _ae.gl.camera.updateMatrixWorld(true);
  const r = document.getElementById('ae-canvas').getBoundingClientRect();
  return _aeAimPick(x - r.left, y - r.top);
}"""
# Where two fingers can land on the picture and nothing else: clear of the header and of the bars at the foot.
SAFE = {"x0": 110, "x1": 280, "y0": 300, "y1": 560}
# One body in the picture: where its middle is drawn, how far that is from the picture's middle, how big its disc is.
SEEN = """(key) => {
  _aePlaceCamera(); _ae.gl.camera.updateMatrixWorld(true);
  const cam = _ae.gl.camera, at = _aeBodyPos(key), s = at && _aeProject(at), r = document.getElementById('ae-canvas').getBoundingClientRect();
  const d = at ? _aeLen(_aeSub(at, _aeXyz(cam.position))) : null;
  const mid = _aeProject(_aePanned(_aeTargetPos()));   // the picture's middle is where the point looked at is drawn (the bars shift it off the screen's)
  return { x: s ? s.x + r.left : null, y: s ? s.y + r.top : null, off: s ? Math.hypot(s.x - mid.x, s.y - mid.y) : null,
    disc: at ? AE_TARGETS[key].surface / d * _aePxPerRad(cam) : null, target: _ae.target, preset: _ae.preset, dist: _ae.dist,
    aim: _ae.pan && _ae.pan.aim ? _ae.pan.aim.b : null };
}"""
# The bodies a pinch in the solar system view may choose, with where each is drawn.
CHOICES = """() => {
  _aePlaceCamera(); _ae.gl.camera.updateMatrixWorld(true);
  const r = document.getElementById('ae-canvas').getBoundingClientRect();
  return ['sun', 'earth'].concat(AE_PLANETS.filter((b) => !b.parent && !b.track).map((b) => b.key)).map((k) => {
    const at = _aeBodyPos(k), s = at && _aeProject(at);
    return s ? { key: k, x: s.x + r.left, y: s.y + r.top } : null;
  }).filter(Boolean);
}"""


def _open(pg, preset):
    pg.wait_for_function("() => typeof _aeLoadThree === 'function'", timeout=60_000)
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(OPEN, timeout=READY_MS, polling=200)
    pg.evaluate("(t) => _aePreset(t)", preset)
    pg.wait_for_timeout(400)
    pg.wait_for_function("() => !_ae.fly", timeout=120_000, polling=200)
    pg.wait_for_timeout(300)


def _turn_into_reach(pg, key, clear_of=None):
    """The view turned about the point looked at until `key` is drawn where two fingers can land beside it (and, asked, clear of another body's disc).

    Clear of a big disc, the place a moon can be reached is a narrow arc of its path round the view: a turn of a degree
    at a time, so a five-degree step (about 20 px for Io) cannot jump over it."""
    steps = 360 if clear_of else 72
    for step in range(steps):
        seen = pg.evaluate(SEEN, key)
        other = pg.evaluate(SEEN, clear_of) if clear_of else None
        clear = not other or math.hypot(seen["x"] - other["x"], seen["y"] - other["y"]) > other["disc"] + 25
        # ...and no other moon drawn nearer the fingers than this one.
        clear = clear and (not other or pg.evaluate(PICK_NEAR, [seen["x"] + NEAR, seen["y"] + NEAR]) == key)
        if clear and SAFE["x0"] <= seen["x"] <= SAFE["x1"] and SAFE["y0"] <= seen["y"] <= SAFE["y1"]:
            return seen
        pg.evaluate("(n) => { _ae.az += 2 * Math.PI / n; _aeRedraw(); }", steps)
        pg.wait_for_timeout(40 if steps == 72 else 10)
    raise AssertionError("%s never came where a pinch can reach it" % key)


class _Fingers:
    """Two fingers on the screen, through the browser's own touch input."""

    def __init__(self, ctx, pg):
        self.cdp = ctx.new_cdp_session(pg)
        self.pg = pg

    def _send(self, kind, pts):
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})

    @staticmethod
    def _pts(mx, my, half):
        return [{"x": mx, "y": my - half, "id": 1}, {"x": mx, "y": my + half, "id": 2}]

    def pinch(self, mx, my, half0, half1, steps=16, each=None):
        """Two fingers either side of (mx, my), `half0` px from it, moved until they are `half1` from it."""
        self._send("touchStart", self._pts(mx, my, half0)[:1])
        self._send("touchStart", self._pts(mx, my, half0))
        for i in range(1, steps + 1):
            self._send("touchMove", self._pts(mx, my, half0 + (half1 - half0) * i / steps))
            self.pg.wait_for_timeout(FRAME_MS)
            if each:
                each()
        self._send("touchEnd", [])
        self.pg.wait_for_timeout(120)


IN = (25, 100)  # the fingers' half spread, start and end: a zoom of four times
OUT = (100, 25)


def _pinch_at(pg, fingers, key, spread, each=None):
    """A pinch with its midpoint a little off `key`, wherever that is drawn now (kept where fingers can land)."""
    seen = pg.evaluate(SEEN, key)
    mx = min(max(seen["x"] + 14, 110), 280)
    my = min(max(seen["y"] + 10, 200 + spread[0]), 580 - spread[0])  # both fingers come down on the picture, not on a bar
    fingers.pinch(mx, my, spread[0], spread[1], each=each)
    return pg.evaluate(SEEN, key)


def _pinch_until_there(pg, fingers, key):
    """Pinch after pinch beside `key` until the view is that body's own."""
    for _ in range(6):
        seen = _pinch_at(pg, fingers, key, IN)
        if seen["target"] == key:
            return seen
    raise AssertionError("the view never became %s's: %r" % (key, seen))


def test_a_pinch_beside_jupiter_brings_jupiter_bigger_and_toward_the_middle_without_a_jump(
    browser, served
):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        before = _turn_into_reach(pg, "jupiter")
        assert before["off"] > 40, "Jupiter starts well off the middle"
        path = [before]
        after = _pinch_at(
            pg, fingers, "jupiter", IN, each=lambda: path.append(pg.evaluate(SEEN, "jupiter"))
        )
        assert after["aim"] == "jupiter", after
        assert after["disc"] > before["disc"] * 3, (before["disc"], after["disc"])
        assert after["off"] < before["off"] * 0.7, (before["off"], after["off"])
        # Every step moves Jupiter a little: it eases over, it is not thrown.
        steps = [math.hypot(b["x"] - a["x"], b["y"] - a["y"]) for a, b in zip(path, path[1:])]
        assert max(steps) < 25, steps
        # On in, pinch after pinch: the view becomes Jupiter's own, Jupiter in the middle of it.
        after = _pinch_until_there(pg, fingers, "jupiter")
        assert after["preset"] is None, after
        assert after["off"] < 25, after
        assert after["disc"] > 20, after
        assert not errors, errors
    finally:
        ctx.close()


def test_a_pinch_in_the_empty_space_between_orbits_goes_to_the_nearest_body(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        saturn = _turn_into_reach(pg, "saturn")
        jupiter = pg.evaluate(SEEN, "jupiter")
        # Between the two orbits, a third of the way from Saturn to Jupiter: on neither, nearest Saturn.
        mx = saturn["x"] + (jupiter["x"] - saturn["x"]) / 3
        my = saturn["y"] + (jupiter["y"] - saturn["y"]) / 3
        mx, my = min(max(mx, 110), 280), min(max(my, 300), 560)
        nearest = min(
            pg.evaluate(CHOICES), key=lambda c: math.hypot(c["x"] - mx, c["y"] - my)
        )
        assert math.hypot(nearest["x"] - mx, nearest["y"] - my) > 12, "the fingers are on nothing"
        before = pg.evaluate(SEEN, nearest["key"])
        sun = pg.evaluate(SEEN, "sun")
        fingers.pinch(mx, my, *IN)
        after = pg.evaluate(SEEN, nearest["key"])
        assert after["aim"] == nearest["key"], (after, nearest)
        assert after["off"] < before["off"] * 0.7, (before["off"], after["off"])
        assert pg.evaluate(SEEN, "sun")["off"] > sun["off"] + 20, "the Sun gives up the middle"
        assert not errors, errors
    finally:
        ctx.close()


def test_pinching_back_out_returns_to_the_whole_system_round_the_sun(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        start = _turn_into_reach(pg, "jupiter")
        near = _pinch_until_there(pg, fingers, "jupiter")
        assert near["off"] < start["off"] / 3, (start["off"], near["off"])
        path = [near]
        for _ in range(8):
            back = _pinch_at(
                pg, fingers, "jupiter", OUT, each=lambda: path.append(pg.evaluate(SEEN, "jupiter"))
            )
            if back["aim"] is None:
                break
        assert back["target"] == "sun" and back["preset"] == "planets", back
        assert back["aim"] is None, back
        assert pg.evaluate(SEEN, "sun")["off"] < 1.5, "the Sun is in the middle again"
        assert back["dist"] >= start["dist"] * 0.98, (start["dist"], back["dist"])
        # Jupiter is where it was in the system (its place in the picture goes as the picture's scale).
        assert abs(back["off"] / back["disc"] / (start["off"] / start["disc"]) - 1) < 0.02, (start, back)
        steps = [math.hypot(b["x"] - a["x"], b["y"] - a["y"]) for a, b in zip(path, path[1:])]
        assert max(steps) < 25, steps
        assert not errors, errors
    finally:
        ctx.close()


def test_a_moon_is_chosen_only_beside_a_planet_drawn_big(browser, served):
    ctx, pg, errors = _page(browser, served)
    # Where Io stands on its orbit decides where it is drawn beside Jupiter: one instant, the same every run.
    pg.clock.set_fixed_time(MOON_AT)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        _turn_into_reach(pg, "jupiter")
        pick_at = """(key) => {
          const r = document.getElementById('ae-canvas').getBoundingClientRect(), s = _aeProject(_aeBodyPos(key));
          return s ? _aeAimPick(s.x, s.y) : null;
        }"""
        # Part of the way in Jupiter is a dot with its moons on top of it: a zoom right at Io is a zoom at Jupiter.
        _pinch_at(pg, fingers, "jupiter", IN)
        small = _pinch_at(pg, fingers, "jupiter", IN)
        assert small["disc"] < pg.evaluate("AE_AIM_MOON_PX"), small
        assert pg.evaluate(pick_at, "io") == "jupiter"
        # Jupiter's own view, Jupiter a disc: the moon beside the fingers is the one meant, and the view goes over to it.
        big = _pinch_until_there(pg, fingers, "jupiter")
        assert big["disc"] >= pg.evaluate("AE_AIM_MOON_PX"), big
        # (Seen from lower over its orbit, Io passes close enough to Jupiter to be in reach of two fingers.)
        pg.evaluate("() => { _ae.el_ = 0.35; _aeRedraw(); }")
        before = _turn_into_reach(pg, "io", clear_of="jupiter")
        assert pg.evaluate(pick_at, "io") == "io"
        fingers.pinch(before["x"] + NEAR, before["y"] + NEAR, 20, 80)
        after = pg.evaluate(SEEN, "io")
        assert after["aim"] == "io", after
        assert after["off"] < before["off"] * 0.75, (before["off"], after["off"])
        assert after["disc"] > before["disc"] * 2, (before["disc"], after["disc"])
        # And on in: the view is Io's own, Io in the middle of it.
        there = _pinch_until_there(pg, fingers, "io")
        assert there["off"] < 10, there
        # Back out, Io gives the view to Jupiter and Jupiter to the Sun: the whole system again.
        seen_at = []
        for _ in range(12):
            back = _pinch_at(pg, fingers, "io", OUT)
            seen_at.append(back["target"])
            if back["aim"] is None:
                break
        assert "jupiter" in seen_at, seen_at
        assert back["target"] == "sun" and back["preset"] == "planets" and back["aim"] is None, back
        assert pg.evaluate(SEEN, "sun")["off"] < 1.5
        assert not errors, errors
    finally:
        ctx.close()


def test_a_tap_on_the_body_part_of_the_way_in_flies_on_from_where_the_view_is(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        _turn_into_reach(pg, "jupiter")
        _pinch_at(pg, fingers, "jupiter", IN)
        part = _pinch_at(pg, fingers, "jupiter", IN)
        assert part["target"] == "sun" and part["aim"] == "jupiter", part
        # How far the camera stands from Jupiter, frame by frame, from the tap to the end of the flight.
        away = "() => _aeLen(_aeSub(_aeXyz(_ae.gl.camera.position), _aeBodyPos('jupiter')))"
        start = pg.evaluate(away)
        pg.evaluate("() => _aePreset('jupiter')")
        seen = []
        for _ in range(400):
            pg.wait_for_timeout(30)
            seen.append(pg.evaluate(away))
            if not pg.evaluate("() => !!_ae.fly"):
                break
        assert not pg.evaluate("() => !!_ae.fly"), "the flight ends"
        assert abs(seen[0] / start - 1) < 0.1, (start, seen[:3])  # no leap back to the Sun's view first
        assert max(seen) < start * 1.15, (start, max(seen))  # and no swing out on the way
        assert pg.evaluate(SEEN, "jupiter")["off"] < 2
        assert not errors, errors
    finally:
        ctx.close()


def test_two_fingers_on_a_planet_reached_by_a_pinch_hold_the_place_under_them(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        fingers = _Fingers(ctx, pg)
        _turn_into_reach(pg, "jupiter")
        seen = _pinch_until_there(pg, fingers, "jupiter")
        assert seen["disc"] > 24, seen
        # The place on Jupiter under a point of the picture, as longitude and latitude in its own turning frame.
        under = """([x, y]) => {
          _aePlaceCamera(); _ae.gl.camera.updateMatrixWorld(true);
          const r = document.getElementById('ae-canvas').getBoundingClientRect(), c = _aeTargetPos();
          const hit = _aeRayHit(x - r.left, y - r.top, c, AE_TARGETS.jupiter.surface);
          return hit ? _aeNorm(_aeSub(hit, c)) : null;
        }"""
        mx, my = seen["x"] + 4, seen["y"] - 4
        was = pg.evaluate(under, [mx, my])
        assert was, "the midpoint is on the disc"
        fingers.pinch(mx, my, 12, 30, steps=10)
        now = pg.evaluate(under, [mx, my])
        assert now, "and still is"
        apart = math.degrees(math.acos(max(-1, min(1, sum(a * b for a, b in zip(was, now))))))
        assert apart < 5, apart  # (a pixel of this disc is two degrees of Jupiter)
        assert pg.evaluate(SEEN, "jupiter")["disc"] > seen["disc"] * 1.8
        assert not errors, errors
    finally:
        ctx.close()


def test_the_wheel_goes_toward_the_body_by_the_cursor_and_back(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open(pg, "planets")
        before = _turn_into_reach(pg, "jupiter")
        pg.mouse.move(before["x"] + 10, before["y"] + 8)
        for _ in range(10):
            pg.mouse.wheel(0, -200)
            pg.wait_for_timeout(30)
        after = pg.evaluate(SEEN, "jupiter")
        assert after["aim"] == "jupiter", after
        assert after["disc"] > before["disc"] * 3, (before["disc"], after["disc"])
        assert after["off"] < before["off"] * 0.5, (before["off"], after["off"])
        for _ in range(10):
            pg.mouse.wheel(0, 200)
            pg.wait_for_timeout(30)
        back = pg.evaluate(SEEN, "jupiter")
        assert back["aim"] is None and back["target"] == "sun" and back["preset"] == "planets", back
        assert pg.evaluate(SEEN, "sun")["off"] < 1.5
        assert not errors, errors
    finally:
        ctx.close()
