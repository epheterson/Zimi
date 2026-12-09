"""The surface/space button's lit dot follows the move, one way only: down to the Earth's surface (through the drone's stop, which is on
the surface side: the button goes back up from there), on down to the ground, and back out to space. It never jumps back part way
(the orbit view drawn under the fall used to end the dot's reading for a frame, and its CSS ease ran on its own) and never stops in the
middle (the drone's height read as half way). Headless Chromium at a phone's size.

Run: pytest tests/test_almanac_rim_dot_browser.py -v
"""

import os
import sys

import pytest  # noqa: F401

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stand_support import GROUND_MS, page, served  # noqa: E402,F401

# Local gate: the lit dot followed through the move down and back out.
pytestmark = pytest.mark.local_gate

# Every frame: the dot's place as drawn (its computed transform, so a CSS transition shows), and the move's state.
SAMPLE = """() => { window.__d = []; window.__ds = false;
  (function s() { var lit = document.querySelector('#ae-rim .ae-rim-lit'), m = lit ? new DOMMatrix(getComputedStyle(lit).transform) : null, st = _ae.stand;
    window.__d.push([m ? m.e : null, st ? st.mode : (_ae.standPending ? 'pend' : '-'), st ? st.altKm : null]);
    if (!window.__ds) requestAnimationFrame(s); })(); }"""


def _back_steps(rows, sign):
    return [(a, b) for a, b in zip(rows, rows[1:]) if a[0] is not None and b[0] is not None and sign * (b[0] - a[0]) < -0.05]


def test_the_rim_dot_goes_down_through_the_drone_stop_and_back_out_one_way(page):
    page.evaluate("() => _aeStandReady()")
    page.evaluate("() => { _aeNow(); _aePreset('earth'); }")
    page.wait_for_function("() => !_ae.stand && !_ae.fly && _ae.target === 'earth'", timeout=GROUND_MS, polling=200)
    page.wait_for_timeout(800)
    page.evaluate("() => _aeRimSync(true)")
    page.evaluate(SAMPLE)
    page.evaluate("() => _aeRimPress('ae-rim')")
    page.wait_for_function("() => _ae.stand && _ae.stand.mode === 'drone'", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(1200)
    at_drone = page.evaluate("() => window.__d[window.__d.length - 1]")
    assert abs(at_drone[0] - 10) < 0.05, ("the dot at the drone's stop is not at the surface end", at_drone)
    page.evaluate("() => _aeStandWalk()")
    page.wait_for_function("() => _ae.stand && _ae.stand.mode === 'ground'", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(500)
    down = page.evaluate("() => { var d = window.__d; window.__d = []; return d; }")
    page.evaluate("() => _aeRimPress('ae-rim')")
    page.wait_for_function("() => !_ae.stand && !_ae.standPending && !_ae.fly", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(2600)   # (longer than the glyph's own ease: anything it would still do shows)
    up = page.evaluate("() => { window.__ds = true; return window.__d; }")
    assert len([r for r in down if r[1] in ("pend", "descend")]) > 10, "the way down was sampled"
    assert not _back_steps(down, 1), ("the dot went back on the way down", _back_steps(down, 1)[:3])
    assert not _back_steps(up, -1), ("the dot went back on the way up", _back_steps(up, -1)[:3])
    assert abs(down[-1][0] - 10) < 0.05 and abs(up[-1][0]) < 0.05, (down[-1], up[-1])
    assert not page.errors, page.errors


@pytest.mark.local_gate   # every frame of Stand here's fall and eased walk down is the subject: frame-count bound, minutes under software GL
def test_the_walk_down_from_the_drone_never_looks_further_down_than_the_stop(page):
    """From the drone's stop the walk on down keeps the horizon: the view never tips below the stop's own pitch (pitched by height alone
    it looked straight down at the ground's texture magnified), and it is up at the walker's own pitch by half way down."""
    page.evaluate("() => { if (_ae.stand) _aeStandLeave(); }")
    page.wait_for_function("() => !_ae.stand && !_ae.standPending", timeout=GROUND_MS, polling=200)
    page.evaluate("() => { _aeNow(); _aePreset('earth'); }")
    page.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=GROUND_MS, polling=200)
    # The rim's button says what it does only once it is synced to the view: pressed before, it still held its last meaning (none, alone).
    page.wait_for_function("() => { _aeRimSync(true); var b = document.getElementById('ae-rim'); return !!(b && b._st && b._st.kind === 'enter'); }", timeout=GROUND_MS, polling=200)
    page.evaluate("() => _aeRimPress('ae-rim')")
    page.wait_for_function("() => _ae.stand && _ae.stand.mode === 'drone'", timeout=GROUND_MS, polling=100)
    page.wait_for_timeout(600)
    page.evaluate(
        """() => { var st = _ae.stand; window.__p = { from: st.pitch, look: st.userPitch + _aeRad(AE_STAND_PITCH_DEG), rows: [] }; window.__ps = false;
          (function s() { var t = _ae.stand; if (t && t.mode === 'descend') window.__p.rows.push([t.prog, t.pitch]); if (!window.__ps) requestAnimationFrame(s); })();
          _aeStandWalk(); }"""
    )
    page.wait_for_function("() => _ae.stand && _ae.stand.mode === 'ground'", timeout=GROUND_MS, polling=100)
    got = page.evaluate("() => { window.__ps = true; return window.__p; }")
    rows = got["rows"][1:]   # (the first is read before the fall's first frame: the stop's own reading)
    assert len(rows) > 10, got
    low = min(p for _, p in rows)
    assert low >= min(got["from"], got["look"]) - 1e-3, ("the walk looked further down than the stop", got["from"], low)
    late = [p for u, p in rows if u >= 0.5]
    assert late and all(abs(p - got["look"]) < 0.02 for p in late), (got["look"], late[:3])
    _leave_stand = page.evaluate("() => { _aeStandLeave(); return true; }")
    assert _leave_stand and not page.errors, page.errors
