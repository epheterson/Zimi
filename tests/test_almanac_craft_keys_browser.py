"""A spacecraft's model is orbited by W A S D (never the UFO's way in), and a spacecraft chosen from inside the UFO is gone to.

Run: pytest tests/test_almanac_craft_keys_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
import pytest

# Local gate: a craft orbited by W A S D.
pytestmark = pytest.mark.local_gate


def _tracks(pg, name):
    # the probes' table is fetched by what needs it: a probe is named once it is in
    pg.wait_for_function(
        "(n) => { _aeTracksLoad(); return !!_aeTracks && _aeIsProbe(n); }",
        arg=name,
        timeout=READY_MS,
        polling=300,
    )


def _arrived(pg, name):
    pg.wait_for_function(
        "(n) => { _ae.dirty = true; _aeKick(); return !_ae.fly && !_ae.ship && _ae.target === n; }",
        arg=name,
        timeout=READY_MS,
        polling=300,
    )


def _at_craft(pg, name):
    _tracks(pg, name)
    pg.evaluate("(n) => _aePreset(n)", name)
    _arrived(pg, name)


def test_wasd_orbit_a_spacecraft_model_and_never_open_the_ufo(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            _at_craft(pg, "gaia")
            pg.evaluate("document.getElementById('ae-canvas').focus()")
            az0 = pg.evaluate("_ae.az")
            pg.keyboard.down("d")
            pg.wait_for_timeout(600)
            pg.keyboard.up("d")
            assert not pg.evaluate("!!_ae.ship || !!_ae.shipParked"), "W A S D opened the UFO"
            assert pg.evaluate("_ae.target") == "gaia"
            assert abs(pg.evaluate("_ae.az") - az0) > 0.01, "D did not turn the view round the model"
            pg.keyboard.press("w")
            assert not pg.evaluate("!!_ae.ship || !!_ae.shipParked")
        finally:
            br.close()


def test_a_spacecraft_chosen_from_inside_the_ufo_is_gone_to(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            _tracks(pg, "gaia")
            pg.evaluate("_aePreset('gaia')")
            assert not pg.evaluate("!!_ae.ship"), "the UFO is left for the craft"
            _arrived(pg, "gaia")
            # and back: the UFO again, then the Sun is still a place it goes to
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            pg.evaluate("_aePreset('sun')")
            assert pg.evaluate("!!_ae.ship && _ae.ship.auto === 'sun'")
            pg.wait_for_function(
                "() => { _ae.dirty = true; _aeKick(); const c = _ae.ship && _ae.ship.craft; return !!c && c.root.visible && c.root.parent === _ae.gl.scene; }",
                timeout=READY_MS,
                polling=300,
            )
        finally:
            br.close()


def test_the_ufo_flown_far_out_is_still_inside_the_far_plane(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            # Forward alone goes round the world the UFO opened at, at its height; forward and up leave it.
            pg.evaluate("() => { _afKeys.f = true; _afKeys.up = true; _afAdvance(12); _afKeys = {}; }")
            pg.wait_for_function(
                """() => { _ae.dirty = true; _aeKick(); const sh = _ae.ship, c = _ae.gl.camera;
                  return Math.hypot(c.position.x - sh.pos[0], c.position.y - sh.pos[1], c.position.z - sh.pos[2]) < c.far && Math.hypot(...sh.pos) > 40000; }""",
                timeout=READY_MS,
                polling=300,
            )
            assert pg.evaluate("() => _ae.ship.craft.root.visible")
        finally:
            br.close()


def test_the_ufo_opened_over_a_world_flies_level_forward_never_down_into_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            out = pg.evaluate(
                """() => {
                  const alt = () => { const sh = _ae.ship; return _afNearest(_afBodies(_ae.scene), sh.pos).d; };   // (the height from the world's middle: over the Earth's flattened globe the surface itself rises and falls under a level flight)
                  const sh = _ae.ship, n = _afNearest(_afBodies(_ae.scene), sh.pos), to = _aeNorm(_aeSub(n.body.pos, sh.pos));
                  const out = { nose: _aeDot(sh.view, to), alts: [alt()] };
                  _afKeys.f = true;
                  for (let i = 0; i < 4; i++) { _afAdvance(1); out.alts.push(alt()); }
                  _afKeys = {};
                  return out;
                }"""
            )
            assert out["nose"] < 0.05, "the nose is along the horizon, not at the world: %r" % out
            assert all(b >= a * (1 - 1e-9) for a, b in zip(out["alts"], out["alts"][1:])), "forward never loses height: %r" % out   # (going round, the height is put back each step)
        finally:
            br.close()
