"""Go to a comet frames the comet, not the Earth.

A comet's framing stands the camera far out (wide enough for its tails), further than a near comet is from the Earth. Looked at from the Earth's side, as
a planet is, the camera stood behind the Earth and the Earth filled the middle of the picture in front of the comet. From beside its path round the Sun
the comet is in the middle, its tails across the picture, and no world is in front of it.

Run: pytest tests/test_almanac_comet_goto_browser.py -v   (-p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: a flight to a comet.
pytestmark = pytest.mark.local_gate

CENTRE_DEG = 3   # the comet this near the middle of the picture
# Where the comet and each world stand in the picture: degrees off its middle, their discs' radii, distances, and whether a world lies in front of the comet.
SEEN = """(key) => { const c = _ae.gl.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, p = [c.position.x, c.position.y, c.position.z], L = _aeNorm([-e[8], -e[9], -e[10]]);
  const deg = (x) => x * 180 / Math.PI, off = (q) => deg(Math.acos(_aeClamp(_aeDot(_aeNorm(_aeSub(q, p)), L), -1, 1)));
  const tv = Math.tan(_aeRad(c.fov) / 2), corner = deg(Math.atan(Math.hypot(tv, tv * c.aspect))), comet = _aeBodyPos(key), cd = _aeLen(_aeSub(comet, p));
  const worlds = _afBodies(_ae.scene).filter(b => b.key !== key).map(b => { const d = _aeLen(_aeSub(b.pos, p)), r = deg(Math.asin(Math.min(1, b.r / d)));
    return { key: b.key, off: off(b.pos), r: r, inPicture: off(b.pos) - r < corner, inFront: d < cd && off(b.pos) - r < off(comet) + 1 }; });
  return { comet: off(comet), blocked: worlds.filter(w => w.inFront).map(w => w.key), big: worlds.filter(w => w.inPicture && w.r > 2).map(w => w.key + ' ' + w.r.toFixed(1)) }; }"""


# How big the comet arrives: an awake one's longer tail drawn from its head (px), a sleeping one's nucleus (disc radius, px), and the picture's narrow side.
SIZE = """(key) => { const c = _ae.gl.camera; c.updateMatrixWorld(); const p = [c.position.x, c.position.y, c.position.z], b = SMC_BODIES[SMC_KEYS.indexOf(key)], el = SMC_EPH[b.eph];
  const jd = _ae.scene.ms / MS_PER_DAY + JD_UNIX_EPOCH, jde = jd + _aeDeltaTDays(jd), around = _smsAround((v) => _ephEclJ2000ToEqOfDate(v, jde)), sun = _aeSunShown(_ae.scene);
  const at = (v) => { const q = around(v); return [sun[0] + q[0], sun[1] + q[1], sun[2] + q[2]]; }, head = _aeProject(at(_smcPos(el, jd)));
  const px = (pts) => { if (!pts.length) return 0; const e = _aeProject(at(pts[pts.length - 1])); return e && head ? Math.hypot(e.x - head.x, e.y - head.y) : 0; };
  const d = _aeLen(_aeSub(_aeBodyPos(key), p)), r = b.km / AE_EARTH_RADIUS_KM;
  return { awake: _smcActivity(_smcLen(_smcPos(el, jd))) > 0, tail: Math.max(px(_smcIon(el, jd, 1)), px(_smcDust(el, jd, SMC_TAIL_POINTS))),
    disc: _aePxPerRad(c) * Math.asin(Math.min(1, r / d)), narrow: Math.min(_ae.w, _ae.h) }; }"""
TAIL_SHARE = 0.3    # an awake comet's tail reaches at least this share of the picture's narrow side from the head
NUCLEUS_SHARE = 0.05   # a sleeping comet's nucleus: a disc at least this share of the narrow side across its radius (not a speck)


def test_go_to_a_comet_arrives_on_the_comet_large_enough_to_see(served):
    """A sleeping comet arrives on its nucleus, an awake one on its tails; one fixed distance for both left each a speck or a stroke."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("() => _aePreset('planets')")
            pg.wait_for_function("() => typeof SMC_KEYS !== 'undefined' && !!AE_TARGETS[SMC_KEYS[0]] && !_ae.fly", timeout=READY_MS, polling=300)
            # The comets as they are on a fixed day (Encke awake, the six others asleep), and Halley ten days past its 1986 perihelion.
            days = [("2026-12-09", pg.evaluate("() => SMC_KEYS.slice()")), ("1986-02-19", ["halley"])]
            bad, seen = [], set()
            for day, keys in days:
                pg.evaluate("(d) => _aeGoTo(Date.parse(d + 'T12:00:00Z'))", day)
                pg.wait_for_timeout(300)
                for key in keys:
                    pg.evaluate("() => _aePreset('planets')")
                    pg.wait_for_function("() => !_ae.fly && _ae.preset === 'planets'", timeout=READY_MS, polling=300)
                    pg.evaluate("(t) => _aePreset(t)", key)
                    pg.wait_for_function("(t) => !_ae.fly && _ae.target === t", arg=key, timeout=READY_MS, polling=300)
                    pg.wait_for_timeout(300)
                    got = pg.evaluate(SIZE, key)
                    seen.add(got["awake"])
                    big = got["tail"] >= TAIL_SHARE * got["narrow"] if got["awake"] else got["disc"] >= NUCLEUS_SHARE * got["narrow"]
                    if not big or got["disc"] > 0.5 * got["narrow"]:
                        bad.append((day, key, got))
            assert seen == {True, False}, "both an awake and a sleeping comet were looked at"
            assert not bad, bad
        finally:
            br.close()


def test_go_to_a_comet_frames_the_comet_with_no_world_in_front_of_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate("() => new Promise(r => _aeLoadJsOnce(AE_FLY_JS, r))")   # (the worlds' spheres, read below, are the flight file's)
            pg.evaluate("() => _aePreset('planets')")   # the comets come with the planets view's own files
            pg.wait_for_function("() => typeof SMC_KEYS !== 'undefined' && !!AE_TARGETS[SMC_KEYS[0]] && !_ae.fly", timeout=READY_MS, polling=300)
            bad = []
            for key in pg.evaluate("() => SMC_KEYS.slice()"):
                pg.evaluate("(t) => _aePreset(t)", key)
                pg.wait_for_function("(t) => !_ae.fly && _ae.target === t", arg=key, timeout=READY_MS, polling=300)
                pg.wait_for_timeout(400)
                got = pg.evaluate(SEEN, key)
                if got["comet"] > CENTRE_DEG or got["blocked"] or got["big"]:
                    bad.append((key, got))
            assert not bad, bad  # each comet in the middle; no world in front of it, nor a big one anywhere in the picture
        finally:
            br.close()
