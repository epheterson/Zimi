"""The surface button with the UFO on takes the saucer down to the world, and the camera follows it the whole way: upright and side on, as it was when
it was turned on. Coming down, the craft pitches up as the world grows (the picture's turn is the craft's own), so the camera never rises over its top
nor drops under its belly. A world with ground (the Earth, Mars) and one with none (Jupiter, down to its cloud tops).

Run: pytest tests/test_almanac_ufo_dive_follow_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: the camera following the saucer down.
pytestmark = pytest.mark.local_gate

FOLLOW_DEG = 10    # the camera within this of the craft's own plane, over its dome or under its belly, all the way down
UPRIGHT_DEG = 20   # and the craft's top within this of the picture's up
# The craft against the drawn camera, each frame while the ship flies: the camera's height over the craft's plane and the craft's top against the picture's up (degrees).
SAMPLE = """(key) => { window.__u = []; window.__stop = false;
  (function s() { const sh = _ae.ship;
    if (sh && sh.dive) { const c = _ae.gl.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, p = [c.position.x, c.position.y, c.position.z], up = _aeNorm([e[4], e[5], e[6]]);
      const toCam = _aeNorm(_aeSub(p, sh.pos)), b = _afBody(_afBodies(_ae.scene), key), L = _aeNorm([-e[8], -e[9], -e[10]]), rel = _aeSub(b.pos, p), d = _aeLen(rel);
      const tv = Math.tan(_aeRad(c.fov) / 2), edge = Math.atan(tv * Math.max(1, c.aspect));   // (the limb out past the picture's widest half: the world is gone from it)
      window.__u.push({ over: Math.asin(_aeClamp(_aeDot(toCam, sh.up), -1, 1)) * 180 / Math.PI, tilt: Math.acos(_aeClamp(_aeDot(sh.up, up), -1, 1)) * 180 / Math.PI, alt: _afAt(b, sh.pos).alt,
        level: Math.acos(_aeClamp(_aeDot(sh.up, _aeNorm(_aeSub(sh.pos, b.pos))), -1, 1)) * 180 / Math.PI,
        out: (Math.acos(_aeClamp(_aeDot(L, _aeScale(rel, 1 / d)), -1, 1)) - Math.asin(Math.min(1, b.r / d))) / edge }); }
    if (!window.__stop) requestAnimationFrame(s); })(); }"""


def _go(pg, key):
    pg.evaluate("(t) => _aePreset(t)", key)
    pg.wait_for_function("(t) => !_ae.fly && _ae.target === t", arg=key, timeout=READY_MS, polling=300)
    pg.evaluate("() => new Promise(r => _aeLoadJsOnce(AE_FLY_JS, r))")
    pg.wait_for_timeout(1000)


def test_the_camera_follows_the_saucer_upright_all_the_way_down(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            bad = []
            for key in ("earth", "mars", "jupiter"):
                _go(pg, key)
                pg.evaluate("() => _afStart()")
                pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=20_000, polling=20)
                pg.wait_for_timeout(2500)
                pg.evaluate(SAMPLE, key)
                pg.evaluate("() => { _aeRimSync(true); _aeRimPress('ae-rim'); }")
                pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.dive", timeout=10_000, polling=20)
                pg.wait_for_function("() => !_ae.ship || !_ae.ship.dive", timeout=120_000, polling=100)
                u = pg.evaluate("() => { window.__stop = true; return window.__u; }")
                if len(u) < 20:
                    bad.append((key, "the way down was not sampled", len(u)))
                    continue
                hi = max(u, key=lambda x: x["over"])
                lo = min(u, key=lambda x: x["over"])
                tl = max(u, key=lambda x: x["tilt"])
                if hi["over"] > FOLLOW_DEG or lo["over"] < -FOLLOW_DEG or tl["tilt"] > UPRIGHT_DEG:
                    bad.append((key, "over the dome", hi, "under the belly", lo, "tipped", tl))
                # Against the world: its dome never turns past side on toward the ground (upside down), it comes down level, the world never leaves the picture.
                worst = max(u, key=lambda x: x["level"])
                if worst["level"] > 100 or u[-1]["level"] > 30:
                    bad.append((key, "the dome turned toward the world", worst, "at the end", u[-1]))
                gone = max(u, key=lambda x: x["out"])
                if gone["out"] > 1:
                    bad.append((key, "the world left the picture", gone))
                if u[-1]["alt"] > u[0]["alt"] * 0.05:
                    bad.append((key, "did not come down", u[0]["alt"], u[-1]["alt"]))
                pg.evaluate("() => { if (typeof _aeStandLeave === 'function' && _ae.stand) _aeStandLeave(); if (_ae.ship) _afStop(true); }")
                pg.wait_for_function("() => !_ae.stand && !_ae.standPending && !_ae.ship", timeout=120_000, polling=200)
            assert not bad, "\n".join(map(str, bad))
        finally:
            br.close()
