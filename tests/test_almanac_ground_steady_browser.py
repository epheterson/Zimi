"""Stand here's ground holds still while the head turns, and the sky card's scene choice offers the place's own terrain.

The ground is a function of the place alone, so a turn can only slide it across the screen, never make it swim: nothing it is drawn from depends on where the view
faces.

Run: pytest tests/test_almanac_ground_steady_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stand_support import _leave, _stand, page, served  # noqa: E402,F401

# Local gate: the ground held still while the head turns.
pytestmark = pytest.mark.local_gate

GROUND_STATE = """() => { const st = _ae.stand, g = st.ground, out = {};
  const plain = (v) => Array.isArray(v) ? v.map(plain) : (v && v.isTexture) ? 'tex:' + v.uuid : (v && typeof v === 'object' && 'x' in v) ? [v.x, v.y, v.z] : v;
  Object.keys(g).forEach(k => { if (k !== 'uTime' && g[k] && 'value' in g[k]) out[k] = plain(g[k].value); });
  const m = st.groundMesh; m.updateMatrixWorld(true);
  out.__matrix = Array.from(m.matrixWorld.elements);
  out.__verts = Array.from(m.geometry.attributes.position.array.slice(0, 60));
  return JSON.stringify(out); }"""
FIXED_INSTANT_MS = 1781978400000   # 2026-06-20 18:00 UTC
# Paused there too: at the live rate the instant runs on, and where frames are slow enough (software GL) the sky's light is worked out
# again between two samples at a later instant, a change no turn made.
FREEZE_AT = """(ms) => { const st = _ae.stand; _aeGoTo(ms); _almRate = 0; _almClockSync(); st.fr = null; st.dirty = true; _ae.dirty = true; _aeKick(); }"""
UNFREEZE = """() => { _almRate = 1; _almClockSync(); }"""
TURN_THE_HEAD ="""(a) => { const st = _ae.stand; st.userYaw = a; st.dirty = true; _ae.dirty = true; _aeStandDraw(performance.now()); }"""


def test_the_ground_is_drawn_from_the_place_not_from_where_the_head_faces(page):
    """Turning only slides the ground across the screen: its uniforms, its mesh and its vertices are the same at every heading, so its texture cannot swim."""
    _stand(page, "mars", at_once=True)
    try:
        # A fixed instant: on the live clock the sky is worked out again between samples, and a body that moved in the meantime moves the second light.
        page.evaluate(FREEZE_AT, FIXED_INSTANT_MS)
        page.evaluate(TURN_THE_HEAD, 0.0)
        base = page.evaluate(GROUND_STATE)
        assert "uCam" in base and "uPixAng" in base, "the ground's state was not read"
        for a in (0.4, 1.9, -2.6, 3.1):
            page.evaluate(TURN_THE_HEAD, a)
            assert page.evaluate(GROUND_STATE) == base, "the ground changed with a turn of the head to %r" % a
    finally:
        page.evaluate(UNFREEZE)
        _leave(page)


def test_the_ground_shader_never_reads_the_view_s_facing(page):
    """The ground's code has no heading, forward, right or up of the view in it: every pixel's colour is a function of the world point it shows."""
    page.evaluate("() => _aeStandReady()")
    src = page.evaluate("() => AE_ST_GROUND_FRAG")
    for name in ("uFwd", "uRight", "uUp", "uYaw", "uHeading", "uTan"):
        assert name not in src, "the ground's shader reads %s" % name


def test_the_scene_choice_offers_the_place_s_own_terrain(page):
    """The sky card's scene is chosen among the place's own terrain, the beach and the true horizon; the place's own is the default and names what it resolves to."""
    got = page.evaluate("""() => typeof SKY_SETTING_VALUES === 'undefined' ? null : { skin: SKY_SETTING_VALUES.skin,
        names: ['grass', 'broadleaf', 'conifer', 'desert', 'snow', 'tundra', 'beach'].every(k => SKY_LAND_NAMES.indexOf(k) >= 0),
        card: typeof _skySkinCardsHtml === 'function' && _skySkinCardsHtml().indexOf('data-sky-skin="local"') >= 0 }""")
    if got is None:
        pytest.skip("the sky card's settings are not loaded in this view")
    assert got["skin"][0] == "local" and got["names"] and got["card"], got


def test_a_built_ground_waits_for_the_flight_down_however_long_it_takes(page):
    """The way down gives up on a ground that never gets built, never on one that is built while the flight down is still on its way.
    At a second a frame that flight outlasted the wait: the ground was ready, the ask was dropped and the view stayed in orbit, nothing said."""
    from stand_support import GROUND_MS, SPOTS

    lat, lon = SPOTS["mars"]
    page.evaluate("([la, lo]) => _aeStandAt('mars', la, lo)", [lat, lon])
    # The flight down held open (a slow device's), until the ground is built and the ask is older than the wait.
    page.wait_for_function("() => !!_ae.standPending && !!_ae.fly", timeout=GROUND_MS, polling=50)
    page.evaluate("() => { _ae.fly.ms = 1e9; }")
    page.wait_for_function("() => !!_ae.standPending && _ae.standPending.ready", timeout=GROUND_MS, polling=100)
    page.evaluate("() => { _ae.standPending.t0 -= AE_STAND_GIVE_UP_MS + 1000; _ae.dirty = true; _aeKick(); }")
    page.wait_for_timeout(500)
    try:
        assert page.evaluate("() => !!_ae.standPending"), "the built ground was given up while the flight down was on its way"
        # The flight lands and the ground takes over; the fall that follows is not this test's subject, so it goes as reduced motion takes it
        # (eased a short step each frame, it runs past three minutes at a second a frame).
        page.emulate_media(reduced_motion="reduce")
        try:
            page.evaluate("() => { _ae.fly.ms = 1; _ae.dirty = true; _aeKick(); }")
            page.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'", timeout=GROUND_MS, polling=200)
        finally:
            page.emulate_media(reduced_motion="no-preference")
    finally:
        _leave(page)
