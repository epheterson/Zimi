"""The walk button at a landing site goes down from where the camera is: the eye takes the picture over at the camera's own place,
height and look, and comes down to the ground from there. It never climbs to a stop above the camera first and comes back down
(a zoom out and in again). Headless Chromium at a phone's size.

Run: pytest tests/test_almanac_site_walk_from_camera_browser.py -v
"""

import pytest

from tests.kit_almanac_stand_sites_browser import _visit, page, served  # noqa: E402,F401

# Every frame the ground drew: the camera's height over the ground there, its place, heading and pitch (degrees), and the eye's state.
SAMPLE = """() => { window.__f = []; window.__stop = false;
  (function s() { var st = _ae.site, c = st && st.host && st.host.st && st.host.st.camera;
    if (c) { var d = c.getWorldDirection(new _ae.gl.THREE.Vector3()), e = st.eye;
      window.__f.push({ alt: c.position.z - _asGroundAt(st, c.position.x, c.position.y, false), x: c.position.x, y: c.position.y,
        hdg: Math.atan2(d.x, d.y) * 180 / Math.PI, pitch: Math.asin(d.z) * 180 / Math.PI, fov: c.fov,
        eye: e && e.on ? (e.drone ? (e.walking ? 'walk' : 'drone') : 'foot') : 'over' }); }
    if (!window.__stop) requestAnimationFrame(s); })(); }"""


def _ang(a, b):
    return abs((a - b + 180) % 360 - 180)


@pytest.mark.local_gate   # every frame of the eased way down is the subject: some seventy frames, past a minute where software GL draws a site frame in about a second
def test_the_walk_starts_where_the_camera_is_and_only_goes_down(page):
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.wait_for_timeout(1500)
    page.evaluate(SAMPLE)
    page.wait_for_timeout(400)
    page.tap("#as-eye")
    page.wait_for_timeout(1500)
    page.evaluate("() => { var e = _ae.site.eye; if (e && e.drone && !e.walking) document.getElementById('as-eye').click(); }")   # (a stop on the way: on down)
    page.wait_for_function("() => _aeHostFootOn(_ae.site)", timeout=60_000)
    page.wait_for_timeout(300)
    f = page.evaluate("() => { window.__stop = true; return window.__f; }")
    over = [x for x in f if x["eye"] == "over"]
    after = [x for x in f if x["eye"] != "over"]
    assert over and after, (len(over), len(after))
    was, first = over[-1], after[0]
    # The first frame of the eye is the camera's picture: no cut of place, height, heading, pitch or lens.
    assert abs(first["alt"] - was["alt"]) < 2.0, ("a jump of height when the walk began", was, first)
    assert abs(first["x"] - was["x"]) < 1.0 and abs(first["y"] - was["y"]) < 1.0, ("a jump of place", was, first)
    assert _ang(first["hdg"], was["hdg"]) < 2 and abs(first["pitch"] - was["pitch"]) < 2, ("a turn when the walk began", was, first)
    assert abs(first["fov"] - was["fov"]) < 0.5, (was, first)
    # Never above where it began, and only ever down; the look comes up to the level eye without a turn at the end.
    assert max(x["alt"] for x in after) <= was["alt"] + 0.5, ("climbed above the camera", was["alt"], max(x["alt"] for x in after))
    alts = [x["alt"] for x in after]
    assert all(b <= a + 0.05 for a, b in zip(alts, alts[1:])), "the way down went back up"
    steps = [abs(b["pitch"] - a["pitch"]) for a, b in zip(after, after[1:])]
    assert max(steps) < 4, ("the look jumped on the way down", max(steps))
    assert after[-1]["eye"] == "foot" and after[-1]["alt"] < 3, after[-1]
    assert not page.errors, page.errors
