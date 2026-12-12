"""At a site, the thing the visit is for (the lander, Venera 7 on Venus) off the picture or cut by its edge has the directions' pill pointing to it,
with its name and how far; a tap turns the view to it and the pill goes.

Run: pytest tests/test_almanac_sites_find_browser.py -v
"""

import math
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit_almanac_sites_browser import _visit, page, served  # noqa: E402,F401

PILL = """() => { var p = document.getElementById('as-findpill'); if (!p || p.hidden) return null;
  var r = p.getBoundingClientRect(), a = p.querySelector('.as-dirarrow');
  return { text: p.textContent, w: r.width, h: r.height, x: r.x, y: r.y, turn: a && a.style.transform }; }"""


def test_the_lander_off_the_picture_has_the_pill_pointing_to_it(page):
    st = _visit(page, "venus", "Venera 7")
    assert st["find"] is None   # arriving, the lander is in the middle: nothing points
    assert page.evaluate(PILL) is None
    page.evaluate("() => _asLookToward(_ae.site, -300, 120)")   # looking away over the plain: the lander is behind and below
    page.wait_for_function("() => { var s = _aeSiteState(); return s.find && !s.find.front || s.find && s.find.y > _ae.h; }", timeout=60_000, polling=250)
    pill = page.wait_for_function(PILL, timeout=30_000, polling=250).json_value()
    assert pill["h"] >= 36 and pill["w"] > 60, pill   # a finger's size
    assert "rotate(" in pill["turn"], pill
    find = page.evaluate("() => _aeSiteState().find")
    assert 90 <= abs(find["angle"]) <= 180, find   # it points down and round: the lander is below the picture
    page.locator("#as-findpill").click()   # a real click: the pill is on top and takes it
    page.wait_for_function("() => { var s = _aeSiteState(); return !s.find; }", timeout=60_000, polling=250)
    assert page.evaluate(PILL) is None
    assert not page.errors, page.errors


# On foot: the pill's arrow against the lander's true bearing from the way the head faces (degrees, clockwise, -180 to 180),
# after a fresh tick of the pill. `seen` is the share of the lander's bounds on the picture.
FOOT = """() => { var st = _ae.site, e = st.eye; st.findAt = 0; _asFindTick(st); var p = _asFindPart(st), sc = _asPartScreen(st, p);
  var t = Math.atan2(p.x - e.x, p.y - e.y) - e.yaw, pill = document.getElementById('as-findpill');
  return { yaw: e.yaw, truth: Math.atan2(Math.sin(t), Math.cos(t)) * 180 / Math.PI, angle: st.findNow ? st.findNow.angle : null,
    shown: !!pill && !pill.hidden, seen: _asFindSeen(sc) }; }"""
ANGLE_TOL_DEG = 3
TURN_S = 300  # the longest a held key may take to turn the head round (software GL: about a second a frame)
STALL_S = 30  # the key held and the head not turning for this long is a fault, not a slow frame
FRAMES = "() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))))"


def _wrap(a):
    return (a + 180) % 360 - 180


def _on_foot(page):
    _visit(page, "venus", "Venera 7")
    page.evaluate("() => document.getElementById('as-eye').click()")
    page.wait_for_function("() => _ae.site.eye && _ae.site.eye.on", timeout=30_000)
    page.evaluate("() => document.getElementById('as-eye').click()")
    page.wait_for_function("() => _aeHostFootOn(_ae.site) && !_ae.site.eye.walking", timeout=120_000, polling=250)
    page.evaluate("() => { var st = _ae.site, p = _asFindPart(st); st.eye.yaw = Math.atan2(p.x - st.eye.x, p.y - st.eye.y); _aeKick(); }")   # facing the lander
    page.wait_for_function("() => { _aeKick(); return !_aeSiteState().find; }", timeout=30_000, polling=250)


def _turn(page, key, until):
    """Hold a turning key until `until` (a JS condition on FOOT's state) holds, sampling the pill all the way; returns the samples."""
    page.evaluate("() => { document.activeElement && document.activeElement.blur(); }")
    seen = []
    page.keyboard.down(key)
    try:
        # The turn is made per frame, so it takes as long as the frames do (seconds each under software GL): a clock, not a count of
        # samples, bounds it, and a head that stops turning while the key is held fails at once.
        end, moved_at, last = time.monotonic() + TURN_S, time.monotonic(), None
        while time.monotonic() < end and time.monotonic() - moved_at < STALL_S:
            s = page.evaluate(FOOT)
            seen.append(s)
            if page.evaluate("(s) => (" + until + ")", s):
                break
            if last is None or s["yaw"] != last:
                last, moved_at = s["yaw"], time.monotonic()
            page.wait_for_timeout(40)
        else:
            # (whether the page still holds the key: a window blur lets every held key go, _aeOnFocusLost)
            held = page.evaluate("() => ({ held: Object.keys((_ae.keyTurn || {}).held || {}), focus: document.hasFocus(), vis: document.visibilityState })")
            raise AssertionError("the turn never reached its end: %r %r" % (seen[-3:], held))
    finally:
        page.keyboard.up(key)
    return seen


def _check_bearing(samples):
    for s in samples:
        if s["shown"]:
            assert abs(_wrap(s["angle"] - s["truth"])) < ANGLE_TOL_DEG, s   # the arrow is the lander's bearing, wherever it is


@pytest.mark.local_gate  # walking and turning at a site
def test_on_foot_the_arrow_follows_the_landers_bearing_turning_both_ways(page):
    """Turning right takes the lander off to the left: the arrow points left, then round behind as the turn goes on; turning back the
    other way it comes round again, and the pill goes once the lander is back on the picture. The old arrow was the lander's screen point,
    which beside or behind the camera only ever said left (or right) and never followed the turn."""
    _on_foot(page)
    right = _turn(page, "ArrowRight", "s.truth > -175 && s.truth < -150")   # turned right until the lander is behind, a little to the left
    shown = [s for s in right if s["shown"]]
    assert shown, right[-3:]
    _check_bearing(right)
    assert min(s["angle"] for s in shown) < -150 and max(s["angle"] for s in shown) > -100, [s["angle"] for s in shown]   # it went round with the turn
    back = _turn(page, "ArrowLeft", "s.truth > -5 && !s.shown")   # back the other way until the lander is ahead and the pill is gone
    _check_bearing(back)
    assert any(s["shown"] and s["angle"] < -150 for s in back) and any(s["shown"] and -100 < s["angle"] < -10 for s in back), [s["angle"] for s in back]
    over = _turn(page, "ArrowLeft", "s.truth > 120")   # on round: the lander goes off to the right, and the arrow flips to the right
    _check_bearing(over)
    assert any(s["shown"] and s["angle"] > 90 for s in over), [s["angle"] for s in over]
    assert not page.errors, page.errors


def test_the_pill_waits_until_the_lander_is_mostly_off_the_picture(page):
    """A lander half on the picture at its edge is in view: no pill. The pill shows once less than half of it is on the picture,
    and goes again when it is back."""
    _on_foot(page)
    y0 = page.evaluate("() => _ae.site.eye.yaw")
    rows = []
    for d in range(0, 61, 2):
        page.evaluate("(y) => { _ae.site.eye.yaw = y; _aeKick(); }", y0 + math.radians(d))
        page.evaluate(FRAMES)   # the camera's pose is the drawn frame's
        rows.append(page.evaluate(FOOT))
    half = [r for r in rows if 0.5 <= r["seen"] < 1]
    mostly = [r for r in rows if r["seen"] < 0.5]
    assert half and mostly, [(round(r["seen"], 2), r["shown"]) for r in rows]
    assert not any(r["shown"] for r in half), [(round(r["seen"], 2), r["shown"]) for r in half]
    assert all(r["shown"] for r in mostly), [(round(r["seen"], 2), r["shown"]) for r in mostly]


def test_the_pill_is_worked_out_a_few_times_a_second_with_no_layout_reads(page):
    """The pill is in the render loop: it is worked out every AS_PILL_TICK_MS, not every frame, and reads no element's box (a forced layout a frame)."""
    _on_foot(page)
    page.evaluate("() => { var st = _ae.site, p = _asFindPart(st); st.eye.yaw = Math.atan2(p.x - st.eye.x, p.y - st.eye.y) + Math.PI * 0.75; _aeKick(); }")
    page.evaluate(FRAMES)   # turned away: the lander is behind
    n = page.evaluate(
        """() => { var st = _ae.site, calls = 0, real = Element.prototype.getBoundingClientRect;
          Element.prototype.getBoundingClientRect = function () { calls++; return real.call(this); };
          try {
            st.findAt = 0; _asFindTick(st);
            var first = st.findNow && st.findNow.angle;
            st.eye.yaw += 0.6; _asFindTick(st);   // the same tick: nothing is worked out again
            var same = st.findNow && st.findNow.angle;
            for (var i = 0; i < 30; i++) { st.findAt = 0; _asFindTick(st); }
            return { first: first, same: same, calls: calls };
          } finally { Element.prototype.getBoundingClientRect = real; } }"""
    )
    assert n["first"] is not None and n["first"] == n["same"], n
    assert n["calls"] == 0, n
