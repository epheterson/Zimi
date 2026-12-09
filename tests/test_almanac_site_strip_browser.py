"""The strip of what stands at a landing site: each thing is a small picture of its own model (drawn once and kept), the things are
those standing at the shown time, and two fingers pan, turn and zoom the view of the site.

Run: pytest tests/test_almanac_site_strip_browser.py -v
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from test_almanac_sites_browser import _site, _visit, page, served  # noqa: E402,F401  (fixtures and helpers)

STRIP = """() => Array.from(document.querySelectorAll('#as-strip .as-item')).map(b => ({
  model: b._part ? b._part.model : null, pic: (b.querySelector('.as-pic') || {}).getAttribute ? b.querySelector('.as-pic').getAttribute('style') || '' : ''
})).filter(x => x.model)"""
STRIP_READY = "() => Array.from(document.querySelectorAll('#as-strip .as-item')).length > 0 && Array.from(document.querySelectorAll('#as-strip .as-pic')).every(i => /data:image\\/png/.test(i.getAttribute('style') || '') || i.classList.contains('as-crater'))"


def _models(pg):
    return sorted(x["model"] for x in pg.evaluate(STRIP))


def test_strip_things_are_pictures_of_their_models_drawn_once(page):
    pg = page
    site = _site("Apollo 11")
    _visit(pg, "moon", "Apollo 11", at=site["ms"] + 3 * 3600 * 1000)
    pg.wait_for_function(STRIP_READY, timeout=60_000, polling=250)
    rows = pg.evaluate(STRIP)
    assert rows and all("data:image/png" in r["pic"] for r in rows), rows
    first = pg.evaluate("() => _asPicRenders")
    assert first >= 1
    pg.evaluate("() => _aeSiteLeave(true)")
    _visit(pg, "moon", "Apollo 11", at=site["ms"] + 3 * 3600 * 1000)
    pg.wait_for_function(STRIP_READY, timeout=60_000, polling=250)
    assert pg.evaluate("() => _asPicRenders") == first, "the second visit draws nothing again"
    assert not pg.errors, pg.errors


def test_strip_shows_what_stood_at_the_shown_time(page):
    pg = page
    site = _site("Apollo 11")
    _visit(pg, "moon", "Apollo 11", at=site["ms"] - 6 * 3600 * 1000)
    pg.wait_for_timeout(1500)
    before = _models(pg)
    assert "lm" not in before and "flag" not in before, before
    pg.evaluate("(ms) => { _aeGoTo(ms); _aeKick(); }", site["ms"] + 3 * 3600 * 1000)
    pg.wait_for_function("() => Array.from(document.querySelectorAll('#as-strip .as-item')).some(b => b._part && b._part.model === 'lm')", timeout=60_000, polling=250)
    during = _models(pg)
    assert "lm" in during and "flag" in during and "flag-down" not in during, during
    pg.evaluate("(ms) => { _aeGoTo(ms); _aeKick(); }", site["liftoff"] + 3600 * 1000)
    pg.wait_for_function("() => Array.from(document.querySelectorAll('#as-strip .as-item')).some(b => b._part && b._part.model === 'flag-down')", timeout=60_000, polling=250)
    after = _models(pg)
    assert "flag" not in after and "lm-ascent" not in after and "lm" in after, after
    assert not pg.errors, pg.errors


CDP = """async ([cdp]) => 0"""


def _touch(cdp, kind, points):
    cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(points)]})


@pytest.mark.local_gate  # two fingers moving the camera
def test_two_fingers_pan_turn_and_zoom_the_site(page):
    pg = page
    site = _site("Apollo 11")
    _visit(pg, "moon", "Apollo 11", at=site["ms"] + 3 * 3600 * 1000)
    pg.evaluate("() => _asWholeSite(_ae.site)")
    pg.wait_for_timeout(1500)
    cdp = pg.context.new_cdp_session(pg)
    w, h = pg.evaluate("() => [_ae.w, _ae.h]")
    cx, cy = w / 2, h * 0.4
    read = "() => { var s = _ae.site; return { az: s.camera.az, dist: s.camera.dist, x: s.focusXY[0], y: s.focusXY[1] }; }"
    a0 = pg.evaluate(read)
    import math

    def two(r, ang, dx=0, dy=0):
        return [(cx + dx + r * math.cos(ang), cy + dy + r * math.sin(ang)), (cx + dx - r * math.cos(ang), cy + dy - r * math.sin(ang))]

    _touch(cdp, "touchStart", two(60, 0))
    for k in range(1, 9):
        _touch(cdp, "touchMove", two(60, k * 0.1))   # the fingers turn about their middle
    _touch(cdp, "touchEnd", [])
    a1 = pg.evaluate(read)
    assert abs(a1["az"] - a0["az"]) > 0.3, ("the view turned with the fingers", a0, a1)
    assert abs(a1["dist"] - a0["dist"]) / a0["dist"] < 0.05, "a pure turn does not zoom"
    _touch(cdp, "touchStart", two(60, 0))
    for k in range(1, 9):
        _touch(cdp, "touchMove", two(60, 0, dx=k * 8))   # both slide: the ground moves under them
    _touch(cdp, "touchEnd", [])
    a2 = pg.evaluate(read)
    assert math.hypot(a2["x"] - a1["x"], a2["y"] - a1["y"]) > 0.05, ("the centre moved", a1, a2)
    _touch(cdp, "touchStart", two(40, 0))
    for k in range(1, 9):
        _touch(cdp, "touchMove", two(40 + k * 12, 0))   # spread
    _touch(cdp, "touchEnd", [])
    a3 = pg.evaluate(read)
    assert a3["dist"] < a2["dist"] * 0.8, ("spreading closes in", a2, a3)
    assert not pg.errors, pg.errors
