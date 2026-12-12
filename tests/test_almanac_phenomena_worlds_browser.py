"""Phenomena on other worlds, in the page (Titan's sea shore, Io's plumes, Saturn's rings from the UFO). Headless Chromium at a phone's size, software GL.
The numbers are tests/test_almanac_titan.cjs, test_almanac_plumes.cjs and test_almanac_rings.cjs; here the page shows them.

Run: pytest tests/test_almanac_phenomena_worlds_browser.py -v   (ZIMI_SHOTS=<dir> keeps the screenshots)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stand_support import GROUND_MS, _leave, _stand_anywhere, page, served  # noqa: E402,F401
import pytest

# Local gate: Io and Titan seen from orbit and then from the ground.
pytestmark = pytest.mark.local_gate

SHOTS = os.environ.get("ZIMI_SHOTS")


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _grab(pg):
    import io
    from PIL import Image
    return Image.open(io.BytesIO(pg.screenshot())).convert("RGB")


def _differing(a, b, tol=12):
    """How many pixels differ between two frames by more than tol in any channel, and their mean colour in the first."""
    pa, pb = a.load(), b.load()
    n, s = 0, [0, 0, 0]
    for y in range(a.height):
        for x in range(a.width):
            p, q = pa[x, y], pb[x, y]
            if max(abs(p[i] - q[i]) for i in range(3)) > tol:
                n += 1
                for i in range(3):
                    s[i] += p[i]
    return {"n": n, "mean": [v / max(n, 1) for v in s]}


def test_titans_sea_shore_is_a_mirror_calm_dark_sea_under_an_orange_sky(page):
    page.evaluate("() => _aeStandReady()")
    page.evaluate("() => _aeTerrainLoad('titan')")
    _stand_anywhere(page, "titan", 68.0, 50.0)   # (Kraken Mare's own centre: the visit moves to its shore)
    info = page.evaluate(
        """() => { var st = _ae.stand; return { lat: st.lat, lon: st.lon, d: _aeLakeDistKm('titan', st.lat, st.lon),
          wet: !!_aeTerrainHeight('titan', st.lat - 0.1, st.lon, 0).sea, wave: st.ground.uWave.value, deep: st.ground.uDeep.value,
          sky: st.atmo.diffuse.sky, sea: Array.prototype.some.call(st.groundMesh.geometry.getAttribute('aSea').array, v => v > 0.5) }; }"""
    )
    yaw = page.evaluate("() => (_ae.stand.yaw + _ae.stand.userYaw) % (2 * Math.PI)")
    assert abs(yaw - 3.14159) < 0.05, yaw   # (facing south, across the sea)
    assert info["lat"] > 68 and info["wet"] and info["sea"] and 0 <= info["d"] < 0.01, info
    assert info["wave"] < 0.005 and max(info["deep"]) < 0.01, info
    page.wait_for_function("() => !document.querySelector('.ae-stand-still')", timeout=60_000, polling=200)
    page.evaluate("() => { _ae.stand.dirty = true; _aeRedraw(); }")
    page.wait_for_timeout(1500)
    _shot(page, "titan-shore")
    _leave(page)
    assert not page.errors, page.errors[:3]


def _sunlit_at_pele(pg):
    """Move the clock on, an hour at a time, to an instant when the Sun is well up at Pele (a plume's dust is lit by day only, and
    Io's day comes round once in about 1.8 Earth days)."""
    t0 = pg.evaluate("() => Date.now()")
    for h in range(0, 49):
        pg.evaluate("(ms) => _aeGoTo(ms)", t0 + h * 3600_000)
        pg.wait_for_timeout(600)
        if pg.evaluate("() => { var st = _ae.stand, u = st.plumes[0].uni.uU.value, s = st.fr.sun; return s[0] * u.x + s[1] * u.y + s[2] * u.z > 0.7; }"):
            return
    raise AssertionError("the Sun never stood high over Pele in two days")


def test_io_plumes_stand_over_their_vents_from_orbit_and_from_the_ground(page):
    page.evaluate("() => _aeStandReady()")
    page.evaluate("() => _aeNow()")
    page.evaluate("() => _aePreset('io')")
    page.wait_for_function("() => !_ae.fly", timeout=120_000, polling=250)
    page.wait_for_function("() => { var p = _ae.gl.planets.io; return !!p && !!p.plumes && p.plumes.length === 2; }", timeout=120_000, polling=250)
    orbit = page.evaluate(
        """() => { var p = _ae.gl.planets.io, E = p.mesh.matrix.elements, out = [], sc = _ae.scene, B = _aeStBodies(sc).io;
          p.plumes.forEach(function (P) {
            var u = P.uni.uU.value, w = [E[0] * u.x + E[4] * u.y + E[8] * u.z, E[1] * u.x + E[5] * u.y + E[9] * u.z, E[2] * u.x + E[6] * u.y + E[10] * u.z];
            var s = _aeStToScene(B, _aeUnitVec(P.vent.lat, P.vent.lon)), n = Math.hypot(s[0], s[1], s[2]);
            out.push({ key: P.vent.key, h: P.uni.uH.value * AE_EARTH_RADIUS_KM, off: Math.hypot(w[0] - s[0] / n, w[1] - s[1] / n, w[2] - s[2] / n), kids: p.mesh.children.length });
          }); return out; }"""
    )
    assert [o["key"] for o in orbit] == ["pele", "prometheus"], orbit
    assert abs(orbit[0]["h"] - 300) < 0.01 and abs(orbit[1]["h"] - 100) < 0.01, orbit
    assert all(o["off"] < 1e-3 for o in orbit), orbit   # (the sphere's frame and the stand's agree on where a vent is)
    # (the camera to the side of Pele, so the umbrella stands against the limb)
    page.evaluate(
        """() => { var B = _aeStBodies(_ae.scene).io, s = _aeStToScene(B, _aeUnitVec(-18.71, 104.72)), c = _aeNorm(_aeCross(s, [0, 0, 1])), sun = _ae.gl.planets.io.sun; if (c[0] * sun[0] + c[1] * sun[1] + c[2] * sun[2] < 0) c = [-c[0], -c[1], -c[2]];
          _aeFlyTo('io', 1.0, _aeAzElOf(c), false, 1); }"""
    )
    page.wait_for_function("() => !_ae.fly", timeout=60_000, polling=250)
    page.wait_for_timeout(1500)
    _shot(page, "io-orbit")
    _stand_anywhere(page, "io", -18.71, 120.4)   # about 500 km from Pele
    page.wait_for_function("() => !!_ae.stand.plumes", timeout=60_000, polling=250)
    info = page.evaluate(
        "() => _ae.stand.plumes.map(P => ({ key: P.vent.key, km: P.km, h: P.uni.uH.value / 1000, vis: P.mesh.visible, lit: P.uni.uLitK.value }))"
    )
    assert info[0]["key"] == "pele" and 450 < info[0]["km"] < 560 and abs(info[0]["h"] - 300) < 0.01 and info[0]["vis"], info
    _sunlit_at_pele(page)
    # (the eye turned to Pele's column, a third of the way up: the stand's pitch eases to its own, so it is set as well)
    page.evaluate(
        """() => { var st = _ae.stand, w = st.walk || { x: 0, y: 0 }, P = st.plumes[0], u = P.uni.uU.value, C = P.uni.uC.value, R = P.uni.uR.value + P.uni.uH.value / 3;
          var d = [C.x + u.x * R - w.x, C.y + u.y * R - w.y, C.z + u.z * R - (st.altKm * 1000)];
          st.userYaw = Math.atan2(d[0], d[1]) - st.yaw; st.pitch = Math.asin(d[2] / Math.hypot(d[0], d[1], d[2])); st.userPitch = st.pitch - _aeRad(AE_STAND_PITCH_DEG);
          st.dirty = true; _aeRedraw(); }"""
    )
    page.wait_for_timeout(5000)
    _shot(page, "io-pele-ground")
    with_plume = _grab(page)
    page.evaluate("() => { _ae.stand.plumes.forEach(P => { P.uni.uFade.value = 0; }); _ae.stand.dirty = true; _aeRedraw(); }")   # (the same frame, repainted without the plumes)
    page.wait_for_timeout(5000)
    without = _grab(page)
    page.evaluate("() => { _ae.stand.plumes.forEach(P => { P.uni.uFade.value = 1; }); _ae.stand.dirty = true; _aeRedraw(); }")
    lit = _differing(with_plume, without)
    assert lit["n"] > 2000, lit   # the umbrella is drawn: thousands of pixels change when it is taken away
    assert lit["mean"][0] >= lit["mean"][2] and lit["mean"][0] > 20 and lit["mean"][2] < lit["mean"][0] * 0.85, lit   # warm sulphur dust, not a neutral or blue-grey one
    _leave(page)
    assert not page.errors, page.errors[:3]
