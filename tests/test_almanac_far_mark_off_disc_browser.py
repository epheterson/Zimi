"""A far body's mark is never drawn over a nearer body's disc.

A mark's painted dot is wider than the point it stands for, and its name hangs toward the middle of the screen: a planet
just past the limb of the world in view had its dot over the limb and its name across the disc (Jupiter on Venus' night
side, from a landing site's whole-world view). The dot touching a nearer disc is behind it, and no name is laid on the
body in view.

Run: pytest tests/test_almanac_far_mark_off_disc_browser.py -v   (-p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401

# Venus from Venera 7's whole-world view at an instant when Jupiter stands just past Venus' limb in the picture.
AT = "2026-12-09T07:03:00Z"
VENUS_SITE = """(at) => {
  _aeGoTo(Date.parse(at)); _aePreset('venus');
}"""
OPEN_SITE = """() => { var row = _aeLm.venus.filter(function (r) { return /Venera 7/.test(r[0]); })[0]; _aeLmOpen('venus', row); _aeLmFly('venus', row, 'wide'); }"""
# Venus' disc on the screen; Jupiter's name box when shown; and a point standing for a far body just past the limb, its dot
# (Jupiter's painted size) overlapping the disc by a few px: behind it or not.
SEEN = """() => {
  var cam = _ae.gl.camera, eye = _aeXyz(cam.position), pv = _aeBodyPos('venus'), sv = _aeProject(pv), dv = _aeLen(_aeSub(pv, eye));
  var pxr = _aePxPerRad(cam), r = AE_TARGETS.venus.surface / dv * pxr;
  var el = _aeById('ae-bm-jupiter'), b = el && !el.hidden && el.querySelector('b'), box = null;
  if (b && getComputedStyle(b).visibility !== 'hidden' && +getComputedStyle(el).opacity > 0) { var q = b.getBoundingClientRect(); box = [q.left, q.top, q.right, q.bottom]; }
  var toV = _aeNorm(_aeSub(pv, eye)), side = _aeNorm(_aeCross(toV, [0, 0, 1])), ang = (r + _aeMarkDiscR('jupiter') - 3) / pxr;
  var far = _aeAdd(eye, _aeScale(_aeNorm(_aeAdd(_aeScale(toV, Math.cos(ang)), _aeScale(side, Math.sin(ang)))), dv * 300));
  return { disc: { x: sv.x, y: sv.y, r: r }, name: box, touching: _aeBehindAny('jupiter', far, true) };
}"""


def _box_meets_disc(box, d):
    nx = min(max(d["x"], box[0]), box[2])
    ny = min(max(d["y"], box[1]), box[3])
    return (nx - d["x"]) ** 2 + (ny - d["y"]) ** 2 < d["r"] ** 2


def test_a_far_planets_mark_stays_off_the_disc_of_the_world_in_view(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            pg.evaluate(VENUS_SITE, AT)
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'venus'", timeout=READY_MS, polling=300)
            pg.evaluate("() => _aeLmLoad()")
            pg.wait_for_function("() => !!_aeLm && !!_aeLm.venus", timeout=60_000, polling=300)
            pg.evaluate(OPEN_SITE)
            pg.wait_for_timeout(800)
            pg.wait_for_function("() => !_ae.fly", timeout=READY_MS, polling=300)
            pg.wait_for_timeout(1200)
            got = pg.evaluate(SEEN)
            assert got["touching"], ("a dot overlapping the nearer disc is behind it", got)
            assert got["name"] is None or not _box_meets_disc(got["name"], got["disc"]), ("Jupiter's name lies on Venus' disc", got)
        finally:
            br.close()
