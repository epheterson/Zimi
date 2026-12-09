"""The UFO keeps a world in the picture, and a drag turns the view.

On an emulated iPhone, with the browser's own touch input: a drag on the view turns the picture (it never turns the craft's nose behind the picture, so the
throttle never flies the craft at the camera); whatever the hands do, the world the craft is near stays in the picture, and low over it so do its horizon and a strip of sky.

Run: pytest tests/test_almanac_ufo_hold_browser.py -v   (a real GPU; -p no:xdist)
"""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401

# Local gate: the UFO turned by a drag.
pytestmark = pytest.mark.local_gate

FRAME_MS = 24
# The camera as drawn: its place, its way of looking and its up, and the craft's place.
CAM = """() => { const S = _ae.gl, c = S.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, s = _ae.ship;
  return { pos: [c.position.x, c.position.y, c.position.z], look: _aeNorm([-e[8], -e[9], -e[10]]), up: [e[4], e[5], e[6]], craft: s ? s.pos.slice() : null }; }"""
# What of a world the picture shows: how far its limb lies from the middle of the picture, as a share of the way to the picture's edge on that side
# (0: the limb crosses the middle; above 1: the world is out of the picture; below -1: no limb in it, the world fills it).
LIMB = """(key) => { const S = _ae.gl, c = S.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, b = _afBody(_afBodies(_ae.scene), key);
  const p = [c.position.x, c.position.y, c.position.z], L = _aeNorm([-e[8], -e[9], -e[10]]), up = _aeNorm([e[4], e[5], e[6]]), right = _aeNorm(_aeCross(L, up));
  const rel = _aeSub(b.pos, p), d = _aeLen(rel), to = _aeScale(rel, 1 / d), off = Math.acos(_aeClamp(_aeDot(L, to), -1, 1)), disc = Math.asin(Math.min(1, b.r / d));
  const x = _aeDot(to, right), y = _aeDot(to, up), r = Math.hypot(x, y), cx = r > 1e-6 ? Math.abs(x / r) : 0, cy = r > 1e-6 ? Math.abs(y / r) : 1;
  const tv = Math.tan(_aeRad(c.fov) / 2), th = tv * c.aspect, edge = Math.atan(Math.min(cx ? th / cx : 1e9, cy ? tv / cy : 1e9));
  return (off - disc) / edge; }"""
# The craft's nose in the picture's own frame (right, up, into the picture).
NOSE = """() => { const c = _ae.gl.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, v = _ae.ship.view;
  return [_aeDot(v, [e[0], e[1], e[2]]), _aeDot(v, [e[4], e[5], e[6]]), -_aeDot(v, [e[8], e[9], e[10]])]; }"""
# Out past AF_UP_NEAR radii any world in the picture will do: the share for the one most in it.
ANY_LIMB = "() => Math.min(..._afBodies(_ae.scene).map(b => (%s)(b.key)))" % LIMB.replace("\n", " ")


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))


class _Touch:
    """Fingers on the screen, through the browser's own touch input."""

    def __init__(self, pg):
        self.cdp = pg.context.new_cdp_session(pg)
        self.pg = pg

    def send(self, kind, pts):
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})

    def drag(self, x0, y0, dx, dy, steps=16, each=None):
        self.send("touchStart", [{"x": x0, "y": y0, "id": 1}])
        for i in range(1, steps + 1):
            self.send("touchMove", [{"x": x0 + dx * i / steps, "y": y0 + dy * i / steps, "id": 1}])
            self.pg.wait_for_timeout(FRAME_MS)
            if each:
                each()
        self.pg.wait_for_timeout(150)
        self.send("touchEnd", [])

    def pinch(self, cx, cy, g0, g1, steps=16, each=None):
        pts = lambda g: [{"x": cx - g / 2, "y": cy, "id": 1}, {"x": cx + g / 2, "y": cy, "id": 2}]  # noqa: E731
        self.send("touchStart", pts(g0))
        for i in range(1, steps + 1):
            self.send("touchMove", pts(g0 + (g1 - g0) * i / steps))
            self.pg.wait_for_timeout(FRAME_MS)
            if each:
                each()
        self.send("touchEnd", [])

    def hold(self, x, y):
        self.send("touchStart", [{"x": x, "y": y, "id": 1}])

    def lift(self):
        self.send("touchEnd", [])


def _pose(pg, key, az, el, k, pan_up=0.0, pan_right=0.0):
    """The orbit view on a world, looking from (az, el) at k radii; a pan slides the point looked at off its middle (in radii, along the picture's up and right)."""
    pg.evaluate(
        """([t, az, el, k, pu, pr]) => { _ae.az = az; _ae.el_ = el; _ae.twist = 0; _ae.dist = AE_TARGETS[t].surface * k; const f = _aeViewFrame(), r = AE_TARGETS[t].surface;
        _ae.pan = (pu || pr) ? _aeWholePan(t, [0, 1, 2].map(i => -(f[2][i] * pu + f[1][i] * pr) * r)) : null; _aeRedraw(); }""",
        [key, az, el, k, pan_up, pan_right],
    )
    pg.wait_for_timeout(500)


def _go(pg, key):
    if key != "earth":
        pg.evaluate("(t) => _aePreset(t)", key)
    pg.wait_for_function("(t) => !_ae.fly && _ae.target === t", arg=key, timeout=READY_MS, polling=300)   # (the view's own way in, or the flight there, is over)
    pg.evaluate("() => new Promise(r => _aeLoadJsOnce(AE_FLY_JS, r))")


def _ship(pg):
    pg.evaluate("() => _afStart()")
    pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=20_000, polling=20)
    pg.wait_for_timeout(250)


def _lever(pg, which, end):
    """The middle of a lever's slot near one end (+1 its top, -1 its foot)."""
    return pg.evaluate(
        "([id, e]) => { const r = document.getElementById(id).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2 - e * (r.height / 2 - 8)]; }",
        [which, end],
    )


def test_a_drag_turns_the_view_and_the_throttle_never_flies_the_craft_at_the_camera(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            _go(pg, "earth")
            _pose(pg, "earth", 0.3, 0.3, 4)  # the orbit view on the Earth's middle
            _ship(pg)
            t = _Touch(pg)
            a, na = pg.evaluate(CAM), pg.evaluate(NOSE)
            t.drag(200, 300, 0, 160)  # a finger down the view: the nose comes up, toward where the camera is
            t.drag(60, 420, 270, 0)
            b, nb = pg.evaluate(CAM), pg.evaluate(NOSE)
            turned = max(_ang(a["look"], b["look"]), _ang(a["up"], b["up"]))
            assert turned > 15, (a, b)  # the picture turned with the finger
            assert _ang(na, nb) < 20, (na, nb)  # and the nose with it: it points where it did in the picture (give or take the framing's lean toward the world, AF_FRAME_SHIFT)
            x, y = _lever(pg, "af-throttle", 1)
            c0 = pg.evaluate(CAM)
            t.hold(x, y)
            pg.wait_for_timeout(250)
            c1 = pg.evaluate(CAM)
            t.lift()
            mv = [p - q for p, q in zip(c1["craft"], c0["craft"])]
            to_cam = [p - q for p, q in zip(c0["pos"], c0["craft"])]
            n, m = math.sqrt(sum(v * v for v in mv)), math.sqrt(sum(v * v for v in to_cam))
            assert n > 0 and sum(u * v for u, v in zip(mv, to_cam)) / n / m < 0.3, (mv, to_cam)  # the craft goes into the picture, or across it: never back at the camera
        finally:
            br.close()


def _in_picture(pg, key, what, got):
    v = pg.evaluate(LIMB, key)
    got.append((what, round(v, 2)))
    return v


@pytest.mark.local_gate   # the subject is every frame of the camera following a craft flown by the keys for set wall times: frame-rate bound
def test_whatever_the_hands_do_the_world_stays_in_the_picture(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            _go(pg, "earth")
            _pose(pg, "earth", 0.3, 0.3, 4)
            _ship(pg)
            t, got, out = _Touch(pg), [], []

            def look(what):
                fill = _in_picture(pg, "earth", what, got)
                near = pg.evaluate("() => _ae.ship.near.body.key === 'earth' && _ae.ship.near.d < _ae.ship.near.body.r * AF_UP_NEAR")
                shown = fill if near else pg.evaluate(ANY_LIMB)  # near the Earth: the Earth; out past it, any world
                out.append((what, near, round(shown, 2)))

            for dx, dy in [(300, 0), (300, 0), (0, 380), (0, 380), (-300, -200), (0, -380), (0, -380), (-300, 0)]:
                t.drag(200 - dx / 2, 420 - dy / 2, dx, dy, each=lambda: look("drag"))
            t.pinch(200, 420, 80, 300, each=lambda: look("pinch"))
            t.pinch(200, 420, 300, 60, each=lambda: look("pinch"))
            for key, ms in [("d", 2500), ("r", 2000), ("w", 2500), ("f", 2500), ("a", 2500), ("s", 3000)]:
                pg.keyboard.down(key)
                for _ in range(ms // 250):
                    pg.wait_for_timeout(250)
                    look(key)
                pg.keyboard.up(key)
            assert all(v <= 1 for _, _, v in out), [g for g in out if g[2] > 1]  # never out of the picture
            assert all(v >= -1 for _, v in got), [g for g in got if g[1] < -1]  # and the Earth never fills it
        finally:
            br.close()


def test_coming_down_to_the_earth_never_loses_the_horizon(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            _go(pg, "earth")
            for how in ("lever", "button"):
                pg.evaluate("() => { if (_ae.ship) _afStop(true); if (_ae.stand) _aeStandLeave(); }")
                pg.wait_for_function("() => !_ae.stand && !_ae.standPending && !_ae.fly", timeout=60_000, polling=200)
                _pose(pg, "earth", 1.1, 0.2, 3)  # looking down at the Earth's middle: the picture the craft opens in looks straight at it
                _ship(pg)
                t, got = _Touch(pg), []
                if how == "lever":
                    x, y = _lever(pg, "af-lever", -1)
                    t.hold(x, y)
                else:
                    pg.evaluate("() => _afRimWay().run()")  # the way down to the surface
                for _ in range(120):
                    pg.wait_for_timeout(150)
                    if not pg.evaluate("() => !!(_ae.ship && _ae.ship.pose)"):
                        break
                    alt = pg.evaluate("() => _ae.ship.near.alt")
                    if alt < 0.3:  # under two thousand kilometres: the Earth is the picture's lower part, its horizon in it
                        _in_picture(pg, "earth", how + " %.4f" % alt, got)
                if how == "lever":
                    t.lift()
                assert len(got) > 5, (how, got)
                assert all(-1 <= v <= 1 for _, v in got), (how, [g for g in got if not -1 <= g[1] <= 1])
        finally:
            br.close()
