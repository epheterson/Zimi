"""A launch's flame and smoke go one way: out of the rocket's tail along its axis, the smoke left along the path it flew.

The nose was drawn at the pitch program's angle, a dozen degrees ahead of the path the rocket really took, so the flame (thrown from the nose's
axis) and the smoke (left where the rocket had been) fanned apart through the pitch-over. The shown nose now follows the way it moves. At
several moments of the climb the direction from the engines to the live flame puffs, to the recent smoke and the opposite of the nose all agree.

Run: pytest tests/test_almanac_launch_plume_browser.py -v
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_sites_browser import _visit, page, served  # noqa: E402,F401
import pytest

# Local gate: a launch's flame and smoke along its path.
pytestmark = pytest.mark.local_gate

MAX_APART_DEG = 5.0
MOMENTS_S = (10, 10, 10, 15, 20)   # advanced one after another: the flight seconds the plume is read at (10, 20, 30, 45, 65)

# Unit vectors from the engines: to the young flame, to the smoke of the last few seconds (once clear of the pad's own cloud) and the way the nose points.
DIRS = """() => {
  const l = _ae.site.launch, s = _asLaunchAt(l.rows, Math.max(0, l.t)), base = [s.x, s.y, s.z];
  const unit = v => { const m = Math.hypot(...v) || 1; return v.map(x => x / m); };
  const mean = (P, ok) => { let a = [0, 0, 0], n = 0; for (let i = 0; i < P.max; i++) { if (P.life[i] <= 0 || !ok(P, i)) continue; for (let k = 0; k < 3; k++) a[k] += P.pos[i * 3 + k] - base[k]; n++; } return n ? unit(a) : null; };
  const nose = [Math.sin(s.tilt) * Math.sin(l.az), Math.sin(s.tilt) * Math.cos(l.az), Math.cos(s.tilt)];
  return { t: l.t, nose: nose, flame: mean(l.flame, (P, i) => P.age[i] < 0.3), smoke: mean(l.smoke, (P, i) => P.age[i] < 6 && P.pos[i * 3 + 2] > l.padZ + 40) };
}"""


def _apart(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))


def test_flame_and_smoke_share_the_rockets_axis_through_the_ascent(page):
    _visit(page, "earth", "Cape Canaveral")
    page.evaluate("() => document.getElementById('as-launch').click()")
    page.wait_for_function("() => !!_ae.site.launch", timeout=60_000, polling=250)
    page.evaluate("() => _aeSiteLaunchAdvance(5.2)")
    seen_smoke = 0
    for step in MOMENTS_S:
        for _ in range(step):
            page.evaluate("() => _aeSiteLaunchAdvance(1)")
        d = page.evaluate(DIRS)
        assert d["flame"], d
        tail = [-x for x in d["nose"]]
        assert _apart(d["flame"], tail) < MAX_APART_DEG, ("flame off the axis", d["t"], _apart(d["flame"], tail))
        if d["smoke"]:
            seen_smoke += 1
            assert _apart(d["smoke"], tail) < MAX_APART_DEG, ("smoke off the axis", d["t"], _apart(d["smoke"], tail))
            assert _apart(d["flame"], d["smoke"]) < MAX_APART_DEG, ("flame and smoke fan apart", d["t"], _apart(d["flame"], d["smoke"]))
    assert seen_smoke >= 3


FREEZE = """() => { const st = _ae.site; window._frozenStep = _asLaunchStep; window._frozenCam = st.camOverride; _asLaunchStep = function () {}; st.camOverride = function (s) { return window._frozenCam(s, 0); }; return !!st.launch.core; }"""
SHOW_CORE = "(on) => { _ae.site.launch.core.mesh.visible = on; _aeRedraw(); }"
# One frame drawn and read back in the same task: the flame and its core are the canvas's own pixels. A page screenshot waits on the
# compositor for a fresh frame, and on CI's software GL none came within 30 s of the plume filling a phone's screen.
DRAWN = "() => { _ae.dirty = true; _aeDraw(performance.now(), true); return _ae.gl.renderer.domElement.toDataURL('image/png'); }"


def _drawn(page):
    import base64

    return base64.b64decode(page.evaluate(DRAWN).split(",", 1)[1])


def _core_footprint(a, b):
    """Over the pixels the core changed between two screenshots of the same still frame: how many, and the lesser of red and green with it and without."""
    import io
    from PIL import Image
    ia, ib = Image.open(io.BytesIO(a)).convert("RGB"), Image.open(io.BytesIO(b)).convert("RGB")
    n = sa = sb = 0
    for pa, pb in zip(ia.getdata(), ib.getdata()):
        if abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) + abs(pa[2] - pb[2]) < 24:
            continue
        n += 1
        sa += min(pa[0], pa[1])
        sb += min(pb[0], pb[1])
    return {"px": n, "core": sa / n if n else 0, "plume": sb / n if n else 0}


def test_the_flames_core_is_a_bright_patch_inside_the_orange_plume_at_phone_size(page):
    _visit(page, "earth", "Cape Canaveral")
    page.evaluate("() => document.getElementById('as-launch').click()")
    page.wait_for_function("() => !!_ae.site.launch", timeout=60_000, polling=250)
    page.evaluate("() => _aeSiteLaunchAdvance(30)")
    page.wait_for_timeout(300)
    assert page.evaluate(FREEZE), "the flame has no core"
    try:
        page.evaluate(SHOW_CORE, False)
        without = _drawn(page)
        page.evaluate(SHOW_CORE, True)
        with_core = _drawn(page)
    finally:
        page.evaluate("() => { _asLaunchStep = window._frozenStep; _ae.site.camOverride = window._frozenCam; }")
    got = _core_footprint(with_core, without)
    assert got["px"] >= 40, got  # a core you can see at phone size
    assert got["core"] > got["plume"] + 20, got  # brighter than the plume it sits in
