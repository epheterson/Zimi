"""Turning the UFO on shows the saucer upright, seen from beside and a little behind, with the world it is at still in the picture.

From every body and every way the picture was turned (straight down at a world, past it, at a pole, rolled by a drag, as near as the view goes, the Sun,
a comet): the craft's top is the picture's up, the camera stands close to the craft's own plane (never over its top looking down on a disc, never under
its belly), and the world stays in the picture. Its nose lies along the world's horizon, so forward flies level and never into the world. Once it flies
the camera may rise over it to keep the world in the picture, never to a disc.

Run: pytest tests/test_almanac_ufo_upright_browser.py -v   (a real GPU; -p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: the UFO turned on from every way the picture was turned.
pytestmark = pytest.mark.local_gate

SETTLE_MS = 2500   # any move of the camera on entry is over by then
UPRIGHT_DEG = 20   # the craft's top within this of the picture's up
SIDE_DEG = 15      # the camera no higher than this over the craft's plane
FLYING_DEG = 45    # once it flies: the most the camera rises over the craft to keep a world in the picture
# The craft against the drawn camera: its top against the picture's up, the camera's height over the craft's plane (degrees, less than nothing: under its belly),
# and how far the world's limb lies from the middle (a share of the way to the picture's edge: above 1 it is out of the picture).
SEEN = """(key) => { const s = _ae.ship, c = _ae.gl.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, b = _afBody(_afBodies(_ae.scene), key);
  const p = [c.position.x, c.position.y, c.position.z], L = _aeNorm([-e[8], -e[9], -e[10]]), up = _aeNorm([e[4], e[5], e[6]]), right = _aeNorm(_aeCross(L, up));
  const toCam = _aeNorm(_aeSub(p, s.pos)), deg = (x) => Math.asin(_aeClamp(x, -1, 1)) * 180 / Math.PI;
  const rel = _aeSub(b.pos, p), d = _aeLen(rel), to = _aeScale(rel, 1 / d), off = Math.acos(_aeClamp(_aeDot(L, to), -1, 1)), disc = Math.asin(Math.min(1, b.r / d));
  const x = _aeDot(to, right), y = _aeDot(to, up), r = Math.hypot(x, y), cx = r > 1e-6 ? Math.abs(x / r) : 0, cy = r > 1e-6 ? Math.abs(y / r) : 1;
  const tv = Math.tan(_aeRad(c.fov) / 2), th = tv * c.aspect, edge = Math.atan(Math.min(cx ? th / cx : 1e9, cy ? tv / cy : 1e9));
  return { tilt: Math.acos(_aeClamp(_aeDot(s.up, up), -1, 1)) * 180 / Math.PI, over: deg(_aeDot(toCam, s.up)), limb: (off - disc) / edge }; }"""


def _go(pg, key):
    if not pg.evaluate("(t) => !!AE_TARGETS[t]", key):   # a comet comes with the planets view's own files
        pg.evaluate("() => _aePreset('planets')")
        pg.wait_for_function("(t) => !!AE_TARGETS[t] && !_ae.fly", arg=key, timeout=READY_MS, polling=300)
    pg.evaluate("(t) => _aePreset(t)", key)
    pg.wait_for_function("(t) => !_ae.fly && _ae.target === t", arg=key, timeout=READY_MS, polling=300)
    pg.evaluate("() => new Promise(r => _aeLoadJsOnce(AE_FLY_JS, r))")


def _pose(pg, key, az, el, k, twist=0.0, pan=(0.0, 0.0)):
    """The orbit view on a world from (az, el) at k times its framing distance, rolled by `twist` degrees (a drag's spin), slid by `pan` radii (up, right)
    in the picture: a world above, below or beside the middle, as a station's view or a Moment's leaves it."""
    pg.evaluate(
        """([t, az, el, k, tw, pu, pr]) => { _ae.az = az; _ae.el_ = el; _ae.twist = tw; _ae.dist = AE_TARGETS[t].surface * k; const f = _aeViewFrame(), r = AE_TARGETS[t].surface;
        _ae.pan = (pu || pr) ? _aeWholePan(t, [0, 1, 2].map(i => -(f[2][i] * pu + f[1][i] * pr) * r)) : null; _aeRedraw(); }""",
        [key, az, el, k, twist, pan[0], pan[1]],
    )
    pg.wait_for_timeout(500)


def _in_and_settle(pg):
    pg.evaluate("() => _afStart()")
    pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=20_000, polling=20)
    pg.wait_for_timeout(SETTLE_MS)


def _check(got, what):
    assert got["tilt"] < UPRIGHT_DEG, (what, got)  # its top is the picture's up
    assert -1 < got["over"] < SIDE_DEG, (what, got)  # seen from beside: not looked down on, never from under its belly
    assert got["limb"] <= 1, (what, got)  # the world is still in the picture


# (body, az, el, k, twist, pan): None for az keeps the view's own way in (the picture the view opened on, as a person sees it).
NONE = (0, 0)
CASES = [
    ("jupiter", None, None, None, 0, NONE),
    ("jupiter", 0.4, 1.45, 3, 0, NONE),         # straight down at a pole
    ("jupiter", 2.0, 0.1, 2, 70, NONE),         # rolled by a drag
    ("earth", None, None, None, 0, NONE),
    ("earth", 0.3, 0.3, 4, 0, (1.4, 0)),        # the world below the middle of the picture
    ("earth", 0.3, 0.3, 4, 0, (0, 1.4)),        # beside it
    ("earth", 2.0, -1.2, 3, 0, (1.3, -0.4)),
    ("earth", 1.0, 0.2, 2.2, 0, (-1.2, 0)),     # above it
    ("earth", 1.0, -1.3, 1.6, -120, NONE),      # past the south pole, rolled over
    ("earth", 0.8, 0.4, 0.5, 0, NONE),          # as near as the view goes
    ("moon", None, None, None, 0, NONE),
    ("mars", 3.0, -0.4, 2.5, 30, NONE),
    ("mars", 3.0, -1.3, 2.5, 0, NONE),          # past a pole, above and below the middle
    ("mars", 0.5, 1.35, 2.5, 0, NONE),
    ("mars", 1.0, 1.3, 3, 0, (1.3, 0)),
    ("saturn", None, None, None, 0, NONE),
    ("sun", None, None, None, 0, NONE),
    ("encke", None, None, None, 0, NONE),
]


def test_turning_the_ufo_on_shows_it_upright_from_beside_with_the_world_in_the_picture(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            bad = []
            for key, az, el, k, twist, pan in CASES:
                _go(pg, key)
                if az is not None:
                    _pose(pg, key, az, el, k, twist, pan)
                else:
                    pg.wait_for_timeout(1500)
                _in_and_settle(pg)
                got = pg.evaluate(SEEN, key)
                try:
                    _check(got, (key, az, el, k, twist, pan))
                except AssertionError as e:
                    bad.append(str(e))
                pg.evaluate("() => _afStop(true)")
            assert not bad, "\n".join(bad)
        finally:
            br.close()


# Forward from where the UFO was turned on: the nose against the world the craft is at (the share of it pointing down to the world's centre), and the
# craft's height from that world's middle (the Earth's flattened surface itself rises and falls under a level flight) as forward is held, a second at a time. Near the world, or where the picture looked into it, the nose lies along its
# horizon and forward never loses height; anywhere the nose never points into it.
LEVEL = """() => { const s = _ae.ship, b = _afOver(_afBodies(_ae.scene), s.pos, s.hold.key).body, hits = (v) => Math.acos(_aeClamp(_aeDot(v, to), -1, 1)) < Math.asin(Math.min(1, b.r / a0.d));
  const at = () => _afAt(b, _ae.ship.pos), a0 = at(), to = _aeNorm(_aeSub(b.pos, s.pos)), out = { key: b.key, near: a0.d < b.r * AF_UP_NEAR || hits(s.hold.look),
    down: _aeDot(s.view, to), misses: !hits(s.view), alts: [a0.d / b.r] };
  _afKeys.f = true;
  for (let i = 0; i < 3; i++) { _afAdvance(1); out.alts.push(at().d / b.r); }
  _afKeys = {};
  return out; }"""
LEVEL_NOSE = 0.05   # the most of the nose that may point down to the world's centre
HEIGHT_EPS = 1e-6   # radii: what counts as no height lost (going round, the height is put back each step)


def test_forward_from_where_the_ufo_was_turned_on_flies_level_never_into_the_world(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            bad = []
            for key, az, el, k, twist, pan in CASES:
                _go(pg, key)
                if az is not None:
                    _pose(pg, key, az, el, k, twist, pan)
                else:
                    pg.wait_for_timeout(1500)
                pg.evaluate("() => _afStart()")
                pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=20_000, polling=20)
                got = pg.evaluate(LEVEL)
                what = (key, az, el, k, twist, pan, got)
                if not got["misses"]:
                    bad.append(("the nose points into the world", what))
                if got["near"]:
                    if abs(got["down"]) > LEVEL_NOSE:
                        bad.append(("the nose is not along the horizon", what))
                    if any(b < a - HEIGHT_EPS for a, b in zip(got["alts"], got["alts"][1:])):
                        bad.append(("forward lost height", what))
                pg.evaluate("() => _afStop(true)")
            assert not bad, "\n".join(map(str, bad))
        finally:
            br.close()


def test_the_saucer_stays_upright_with_the_world_in_view_once_it_flies(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            for key in ("jupiter", "earth"):
                _go(pg, key)
                pg.wait_for_timeout(1500)
                _in_and_settle(pg)
                pg.keyboard.down("w")
                pg.wait_for_timeout(1500)
                pg.keyboard.up("w")
                pg.wait_for_timeout(1500)
                got = pg.evaluate(SEEN, key)
                # (diving at a world the camera rises over the craft to keep the world's edge in the picture: a saucer seen from above, never a disc)
                assert got["tilt"] < FLYING_DEG and -1 < got["over"] < FLYING_DEG and got["limb"] <= 1, (key, got)
                pg.evaluate("() => _afStop(true)")
        finally:
            br.close()
