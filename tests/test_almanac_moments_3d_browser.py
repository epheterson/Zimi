"""Moments in the 3D view: a train is drawn as points a day after a Starlink launch, and not before it.

In headless Chromium with software GL, at a phone's size. The Earth is opened, the Moments file is loaded as the Moments button
loads it, a Moment is set a day after the sample launch (Starlink L2, 2020-01-07 02:19:21 UTC), and one frame is driven.

Run: pytest tests/test_almanac_moments_3d_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from test_almanac_iss_browser import _browser, _open, served  # noqa: E402,F401

L2_LAUNCH_MS = 1578363561000
DAY_MS = 86400000
CITY = {"lat": 19.43, "lon": -99.13, "name": "Mexico City"}
SET = """async ([c, t]) => {
  _almLoadEarth().then(function () { openAlmanacGo('moments'); });
  await new Promise(function (ok) { var n = 0, w = setInterval(function () { if (typeof _momSet === 'function' || ++n > 600) { clearInterval(w); ok(); } }, 100); });
  _momClose();
  var ok = _momSet({ name: 'Starlink L2 train', place: c.name, lat: c.lat, lon: c.lon, t: t, launch: 'sl-l2' });
  await new Promise(function (ok2) { var n = 0, w = setInterval(function () { if ((_mom.lib && _mom.launches) || ++n > 900) { clearInterval(w); ok2(); } }, 100); });
  return ok && !!_mom.lib && !!_mom.launches;
}"""
FRAME = """() => {
  _ae.dirty = true; _aeKick();
  return new Promise(function (done) { var n = 0, w = setInterval(function () {
    var c = _mom.cloud;
    if ((c && c.visible && c._n > 0) || ++n > 100) { clearInterval(w); done(c && c.visible ? { n: c._n, alive: Array.prototype.filter.call(c.geometry.attributes.aAlpha.array, function (a) { return a > 0; }).length, r: Math.hypot.apply(null, Array.prototype.slice.call(c.geometry.attributes.position.array, 0, 3)) } : null); }
  }, 100); });
}"""


def test_a_train_is_drawn_in_the_3d_view_a_day_after_its_launch(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = _browser(pw)
        try:
            ctx, pg, errors = _open(br, served, "earth")
            pg.wait_for_function("() => !!_ae.scene", timeout=120_000, polling=300)
            assert pg.evaluate(SET, [CITY, L2_LAUNCH_MS + DAY_MS])
            got = pg.evaluate(FRAME)
            assert got and got["n"] == 60 and got["alive"] == 60, got
            assert 1.0 < got["r"] < 1.1, "on the Earth's scale, a few hundred km up (" + str(got) + ")"
            # Before the launch: nothing is drawn.
            pg.evaluate("(t) => { _almClockGoTo(new Date(t)); }", L2_LAUNCH_MS - DAY_MS)
            pg.evaluate("() => { _ae.dirty = true; _aeKick(); }")
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => !_mom.cloud || !_mom.cloud.visible"), "no train before the launch"
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
