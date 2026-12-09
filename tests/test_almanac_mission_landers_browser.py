"""A mission's landers stand on their feet, carry every stage they had, and never go under the ground.

On the shipped files, served by Zimi, in headless Chromium with software GL at an iPhone's size. Apollo 11's Lunar Module comes down upright
with both stages (and the ascent stage is the one that leaves, at the real time); Perseverance's rover and the pieces that fall away lie on
Mars, never below it; every model a mission uses is fetched, not only the first one asked for.

Run: pytest tests/test_almanac_mission_landers_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from browser_slots import WEBGL_ARGS  # noqa: E402,F401
from tests.test_almanac_missions_browser import _open_mission, served  # noqa: E402,F401
import pytest

# Local gate: landers coming down and lifting off.
pytestmark = pytest.mark.local_gate

JUMP = "(t) => { const m = _amMission(); _ae.mission.paused = true; _amJump(m, t); _amSyncPlay(); }"
SETTLED = "(t) => !!_ae.mission && !!_ae.mission.state && Math.abs(_ae.mission.t - t) < 2 && Object.keys(_ae.mission.state).length > 0"
# Per vehicle: the height of its hull's own up over the body's up (1 is standing), the way it points against that up (0 is level), its
# height over the body's drawn radius (km), and the parts it is drawing (the model's name and whether it is in the picture).
STATE = """() => {
  const s = _ae.mission, m = _amMission(), out = {};
  m.vehicles.forEach(v => {
    const st = s.state[v.id]; if (!st) return;
    const leg = st.leg, c = leg.centre || (leg.ref === 'moon' ? _ae.scene.moon : [0, 0, 0]);
    const n = _aeNorm(_aeSub(st.pos, c)), b = _amBasis(st);
    out[v.id] = {
      z: _aeDot(b.z, n), y: _aeDot(b.y, n), over: _aeLen(_aeSub(st.pos, c)) * AE_EARTH_RADIUS_KM - _amGroundKm(leg), ground: _amGroundKm(leg),
      parts: v.parts.map((p, pi) => { const I = s.parts[v.id + ':' + pi]; return [p.m, !!I, !!I && I.root.visible]; }).filter(p => (p[0].indexOf('site-') === 0 || p[0].indexOf('m20') >= 0)),
    };
  });
  return out;
}"""


def _at(pg, t):
    pg.evaluate(JUMP, t)
    pg.wait_for_function(SETTLED, arg=t, timeout=90_000, polling=200)
    pg.wait_for_timeout(1500)
    return pg.evaluate(STATE)


def _event(pg, key):
    return pg.evaluate("(k) => _amMission().events.filter(e => e.k === k)[0].t", key)


def test_every_model_of_a_mission_is_fetched_and_built(served):
    """Opening a mission asks for all of its models at once: each one's data arrives (they were dropped but the first while the file that reads them loaded), and the lander's two stages are both built."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            assert errors == [], errors
        finally:
            br.close()


def test_apollo_lander_comes_down_upright_with_both_stages_and_stays_over_the_ground(served):
    """Through the powered descent to the touchdown the lunar module's up is the Moon's up (it was lying on its side, its top in the ground), both stages are drawn, and it is never below the surface."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            land = _event(pg, "alm_ms_ev_touchdown")
            for lead in (150, 60, 25, 8, 2):
                got = _at(pg, land - lead)["eagle"]
                if lead <= 60:   # the braking burn leans it far over; the last minute is the hover and the drop onto its feet
                    assert got["z"] > 0.96, (lead, got)   # standing, within a few degrees of the thrust's lean
                    assert abs(got["y"]) < 0.3, (lead, got)   # facing along the ground, never down into it
                assert got["over"] >= -1e-6, (lead, got)
                assert [p[2] for p in got["parts"]] == [True, True], (lead, got)   # the descent stage and the ascent stage on it
            assert errors == [], errors
        finally:
            br.close()


def test_the_ascent_stage_stays_on_the_surface_until_the_liftoff_and_is_the_one_that_goes(served):
    """On the surface the lander is both stages; from the lift-off the descent stage stays alone and the ascent stage climbs away, upright at the start and over the ground."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            lift = _event(pg, "alm_ms_ev_liftoff_moon")
            pg.evaluate("() => openAlmanacMission('apollo11', 'liftoff_moon')")   # opened at the lift-off: no hand-off to the site visit on the way
            pg.wait_for_function("(t) => !!_ae.mission && _ae.mission.follow && Math.abs(_ae.mission.t - t) < 30", arg=lift, timeout=120_000, polling=200)
            before = _at(pg, lift - 10)
            assert set(before) >= {"eagle_surface"} and "eagle_asc" not in before and "eagle_base" not in before, list(before)
            assert [p[1] for p in before["eagle_surface"]["parts"]] == [True, True], before["eagle_surface"]
            assert pg.evaluate("() => _ae.mission.follow.vehicle.id") == "eagle_surface"   # the camera is on the lander standing there, not on whatever else is flying
            for after_s in (1, 6, 20):
                after = _at(pg, lift + after_s)
                assert "eagle_surface" not in after, (after_s, list(after))
                assert [p[0] for p in after["eagle_base"]["parts"]] == ["site-lm"], after["eagle_base"]   # what stays
                assert [p[0] for p in after["eagle_asc"]["parts"]] == ["site-lm-ascent"], after["eagle_asc"]   # what goes
                assert after["eagle_asc"]["over"] >= -1e-6 and after["eagle_base"]["over"] >= -1e-6, after
            assert _at(pg, lift + 1)["eagle_asc"]["z"] > 0.9
            assert pg.evaluate("() => _ae.mission.follow.vehicle.id") == "eagle_asc"   # and goes with the stage that goes
            assert errors == [], errors
        finally:
            br.close()


def test_perseverance_stands_on_mars_and_what_falls_away_lies_on_it(served):
    """Down the last minutes at Jezero the sky crane, the rover, the heat shield and the backshell are upright on Mars (up is the planet's, not the Earth's) and never below its surface."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "perseverance")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            land = _event(pg, "alm_ms_ev_m20_touchdown")
            seen = set()
            for lead in (110, 80, 45, 20, 8, 5.5):
                for vid, got in _at(pg, land - lead).items():
                    if vid in ("hs", "bs", "sky"):
                        seen.add(vid)
                        assert got["z"] > 0.9, (lead, vid, got)
                        assert got["over"] >= -1e-6, (lead, vid, got)
            assert seen == {"hs", "bs", "sky"}, seen
            assert errors == [], errors
        finally:
            br.close()


def test_the_sky_crane_lowers_the_rover_on_three_cables_and_the_stage_stays_above_it(served):
    """From the moment the rover is let down, three cables run from the descent stage to the rover and the stage pays out higher above it as the rover nears the ground; before that there are none."""
    from playwright.sync_api import sync_playwright

    read = (
        "() => { const s = _ae.mission, m = _amMission(), v = m.vehicles.filter(x => x.id === 'sky')[0], st = s.state.sky, b = _amBasis(st);"
        " const L = Object.keys(s.cables).map(k => s.cables[k]).filter(l => l.visible);"
        " const stage = _amPartPose(v.parts[0], s.t).at[2];"
        " return { cables: L.length, stage, longest: Math.max(0, ...L.map(l => { const a = l.geometry.attributes.position.array; return Math.hypot(a[0] - a[3], a[1] - a[4], a[2] - a[5]) / AM_MRE; })) }; }"
    )
    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "perseverance")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            land = _event(pg, "alm_ms_ev_m20_touchdown")
            _at(pg, land - 40)
            before = pg.evaluate(read)
            _at(pg, land - 24)
            mid = pg.evaluate(read)
            _at(pg, land - 7)
            late = pg.evaluate(read)
            assert before["cables"] == 0, before
            assert mid["cables"] == 3 and late["cables"] == 3, (mid, late)
            assert late["stage"] > mid["stage"] + 5, (mid, late)   # the stage stands off higher as the rover goes down
            assert late["longest"] > mid["longest"] + 5, (mid, late)
            assert errors == [], errors
        finally:
            br.close()


def test_the_moments_list_offers_apollo_11_but_not_the_mars_landing_that_does_not_yet_look_right(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.evaluate("() => { _aeShowGo(true); _aeGoSetTab('moments'); }")
            pg.wait_for_function("() => document.querySelector('.alm-mom-ride')", timeout=60_000, polling=200)
            rides = pg.evaluate("() => [...document.querySelectorAll('.alm-mom-ride .alm-mom-go')].map(b => b.getAttribute('data-ae-go'))")
            assert "ms:apollo11" in rides and "ms:perseverance" not in rides, rides
            assert errors == [], errors
        finally:
            br.close()


def test_the_last_seconds_of_the_descent_show_the_height_dropping(served):
    """From the ground the camera stands still while the lunar module comes down: it is lower on the screen each time, and the camera does not follow it."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            land = _event(pg, "alm_ms_ev_touchdown")
            ys = []
            for lead in (45, 30, 12, 6):
                _at(pg, land - lead)
                ys.append(pg.evaluate("() => { const p = _aeProject(_ae.mission.state.eagle.pos); return p ? p.y : null; }"))
            assert all(y is not None for y in ys), ys
            assert all(b > a + 8 for a, b in zip(ys, ys[1:])), ys   # each a little lower on the screen than the one before
            assert ys[-1] - ys[0] > 80, ys
            assert errors == [], errors
        finally:
            br.close()


SHADOW = "() => { const h = _ae.mission.shadow; return h ? { on: h.visible, r: h.scale.x, k: h.material.uniforms.k.value } : null; }"


def test_the_lander_throws_a_contact_shadow_that_tightens_and_darkens_as_it_nears_the_ground(served):
    """On the last stretch of the descent a dark blob lies on the ground under the lander: nearer the ground it is smaller and darker, and far above it there is none."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _open_mission(pw, served, "apollo11")
        try:
            pg.emulate_media(reduced_motion="reduce")
            pg.evaluate("() => { clearInterval(window.__samp); window.__samp = setInterval(() => { _ae.dirty = true; _aeKick(); }, 30); }")
            pg.wait_for_function("() => _amMission().models.every(k => !!_aeCraftData(k))", timeout=120_000, polling=250)
            land = _event(pg, "alm_ms_ev_touchdown")
            _at(pg, land - 400)
            far = pg.evaluate(SHADOW)
            assert far is None or not far["on"], far
            _at(pg, land - 30)
            high = pg.evaluate(SHADOW)
            _at(pg, land - 4)
            low = pg.evaluate(SHADOW)
            assert high and high["on"] and low and low["on"], (high, low)
            assert low["r"] < high["r"] and low["k"] > high["k"], (high, low)
            assert errors == [], errors
        finally:
            br.close()
