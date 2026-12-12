"""Landing in two steps: a first tap on a place or a landing site comes close (an orbit's height over it, its name and the way down
showing), a second tap on the same place lands, and a tap elsewhere is a first tap again.

Run: pytest tests/test_almanac_tap_close_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from test_almanac_sites_browser import page, served  # noqa: E402,F401  (fixtures)
import pytest

# Local gate: landing in two taps.
pytestmark = pytest.mark.local_gate

HEIGHT = """() => { var t = AE_TARGETS[_ae.target]; return (_ae.dist - t.surface) / t.surface; }"""
SETTLE = "() => !_ae.fly"


def _to_site_wide(pg, name):
    """Out to the whole Moon with the named site in the middle, its card put away, and return the label's centre."""
    pg.evaluate(
        """(n) => {
          if (typeof _aeSiteLeave === 'function') _aeSiteLeave(true);
          _aePreset('moon'); _ae.lm = null; _ae.pick = null; _ae.close = null; _aeLmSetLayer(true);
          var b = _aeLmBodies(true).filter(x => x.key === 'moon')[0];
          var row = _aeLm.moon.filter(r => r[0] === n)[0];
          window._tapRow = row;
          _aeFlyTo('moon', _aeBodyFitDist('moon'), _aeAzElOf(_aeLmRowDir(b, row)));
        }""",
        name,
    )
    pg.wait_for_function(SETTLE, timeout=300_000, polling=250)
    pg.wait_for_timeout(1500)


def _label_centre(pg):
    return pg.evaluate(
        """() => {
          var el = Array.from(document.querySelectorAll('#ae-lms .ae-lm')).filter(x => !x.hidden && x._aeLm && x._aeLm.row === window._tapRow)[0];
          if (!el) return null;
          var q = el.getBoundingClientRect();
          return [q.left + Math.min(12, q.width / 2), q.top + q.height / 2];
        }"""
    )


def test_a_site_takes_two_taps_the_first_comes_close_the_second_lands(page):
    pg = page
    _to_site_wide(pg, "Apollo 11")
    at = _label_centre(pg)
    assert at, "the site's name is in the picture"
    far = pg.evaluate(HEIGHT)
    pg.touchscreen.tap(at[0], at[1])
    pg.wait_for_function(SETTLE, timeout=300_000, polling=250)
    h = pg.evaluate(HEIGHT)
    assert 0.05 < h < 2 and h < far / 3, ("an orbit's height over the spot", far, h)
    assert pg.evaluate("() => !_ae.site && !!_ae.lm && !!document.getElementById('as-visit')"), "the card shows its way down, nothing landed"
    assert pg.evaluate("() => document.getElementById('as-visit').offsetParent !== null")
    pg.wait_for_timeout(1200)
    at = _label_centre(pg)
    assert at, "the name is still in the picture, now in the middle"
    pg.touchscreen.tap(at[0], at[1])
    pg.wait_for_function("() => !!_ae.site", timeout=120_000, polling=250)
    assert not pg.errors, pg.errors


def test_a_tap_elsewhere_on_the_ground_is_a_first_tap_again(page):
    pg = page
    pg.evaluate("() => { if (typeof _aeSiteLeave === 'function') _aeSiteLeave(true); }")
    pg.evaluate("() => { _aePreset('moon'); _ae.lm = null; _ae.pick = null; _ae.close = null; _aeLmSetLayer(false); _aeRenderCard(); }")
    pg.wait_for_function(SETTLE, timeout=300_000, polling=250)
    pg.evaluate("() => _aeStandReady()")
    pg.wait_for_timeout(1500)
    w, h = pg.evaluate("() => [_ae.w, _ae.h]")
    pg.touchscreen.tap(w * 0.5, h * 0.4)
    pg.wait_for_function("() => !!_ae.pick && !_ae.fly", timeout=300_000, polling=250)
    first = pg.evaluate("() => [_ae.pick.lat, _ae.pick.lon]")
    height = pg.evaluate(HEIGHT)
    assert 0.05 < height < 2, height
    # elsewhere: re-targets (a new pick, nothing landed)
    pg.touchscreen.tap(w * 0.5, h * 0.2)
    pg.wait_for_function("() => !!_ae.pick && !_ae.fly", timeout=300_000, polling=250)
    second = pg.evaluate("() => [_ae.pick.lat, _ae.pick.lon, !!_ae.stand, !!_ae.standPending]")
    assert (abs(second[0] - first[0]) + abs(second[1] - first[1])) > 1e-3 and not second[2] and not second[3], (first, second)
    # the same spot again, which is now the middle of the picture: down
    pg.wait_for_timeout(1200)
    mid = pg.evaluate("() => { var s = _aeStPickScreen(_ae.pick); return [s.x, s.y]; }")
    pg.touchscreen.tap(mid[0], mid[1])
    pg.wait_for_function("() => !!_ae.stand || !!_ae.standPending", timeout=60_000, polling=250)
    assert not pg.errors, pg.errors
