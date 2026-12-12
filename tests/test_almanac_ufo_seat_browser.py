"""The UFO's seat: getting in and out changes where one sits, not what one sees.

Getting out keeps the world where it was in the picture (the view does not swing round to the world's middle when the held picture is let go);
R and F tip the nose and it stays; ? shows the keys and ? or Esc puts them away without leaving the craft.

Run: pytest tests/test_almanac_ufo_seat_browser.py -v   (a real GPU; -p no:xdist)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_almanac_padview_browser import GL_ARGS, READY_MS, _page, served  # noqa: E402,F401
import pytest

# Local gate: getting in and out of the UFO while it moves.
pytestmark = pytest.mark.local_gate

# Where a body's middle is in the picture (normalised device coordinates).
SCREEN = """(key) => { const S = _ae.gl, b = _afBody(_afBodies(_ae.scene), key); S.camera.updateMatrixWorld();
  const v = new S.THREE.Vector3(b.pos[0], b.pos[1], b.pos[2]).project(S.camera); return [v.x, v.y]; }"""
STILL = 0.02  # the world moves less than this share of the picture's half-width


def _at_mars(pg):
    pg.evaluate("_aePreset('mars')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'mars'", timeout=READY_MS, polling=300)
    pg.wait_for_timeout(1000)
    pg.evaluate("() => new Promise(r => _aeLoadJsOnce(AE_FLY_JS, r))")


def _pose(pg, az, el, k):
    pg.evaluate("([az, el, k]) => { _ae.az = az; _ae.el_ = el; _ae.twist = 0; _ae.pan = null; _ae.dist = AE_TARGETS.mars.surface * k; _aeRedraw(); }", [az, el, k])
    pg.wait_for_timeout(400)


def _ship(pg):
    pg.evaluate("() => _afStart()")
    pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.pose", timeout=20_000, polling=20)
    pg.wait_for_timeout(200)


def test_getting_out_keeps_the_world_where_it_was_in_the_picture(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            _at_mars(pg)
            for az, el, k, yaw in [(0.0, 0.3, 4, 0.2), (2.0, -0.6, 2.5, -0.25), (1.0, 0.9, 6, 0.3)]:
                _pose(pg, az, el, k)
                centre = pg.evaluate(SCREEN, "mars")  # where the orbit view puts the world it looks at
                _ship(pg)
                # fly a little way round so the world is off where the orbit view would put it
                pg.evaluate("(a) => { const s = _ae.ship; if (s.hold) _afRelease(s); _afYaw(s, a); _afPitchNose(s, -0.1); }", yaw)
                pg.wait_for_timeout(2000)
                pg.evaluate("() => _afStop(false)")
                pg.wait_for_timeout(200)
                held = pg.evaluate(SCREEN, "mars")
                assert max(abs(held[0] - centre[0]), abs(held[1] - centre[1])) > 4 * STILL, (held, centre)  # (else the test would prove nothing)
                pg.evaluate("() => _afExitRelease()")
                pg.wait_for_timeout(2000)
                after = pg.evaluate(SCREEN, "mars")
                assert pg.evaluate("() => !_ae.shipExit && _ae.target === 'mars'")
                assert max(abs(held[0] - after[0]), abs(held[1] - after[1])) < STILL, (az, el, k, held, after)
        finally:
            br.close()


def test_r_and_f_tip_the_nose_and_question_mark_shows_the_keys(served):
    from playwright.sync_api import sync_playwright

    errors = []
    nose = "() => { const s = _ae.ship, n = _afBody(_afBodies(_ae.scene), 'mars'); return _aeDot(s.view, _aeNorm(_aeSub(s.pos, n.pos))); }"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            _at_mars(pg)
            _pose(pg, 0.0, 0.3, 2.5)
            _ship(pg)
            pg.evaluate("() => { if (_ae.ship.hold) _afRelease(_ae.ship); }")
            n0 = pg.evaluate(nose)
            pg.keyboard.down("r")
            pg.wait_for_timeout(600)
            pg.keyboard.up("r")
            n1 = pg.evaluate(nose)
            assert n1 > n0 + 0.1, (n0, n1)  # the nose came up, away from the world
            pg.wait_for_timeout(2000)
            assert abs(pg.evaluate(nose) - n1) < 0.05  # and stays where it was left
            pg.keyboard.down("f")
            pg.wait_for_timeout(600)
            pg.keyboard.up("f")
            assert pg.evaluate(nose) < n1 - 0.1
            pg.keyboard.press("?")
            rows = pg.evaluate("() => { const e = document.getElementById('af-keys'); return e ? Array.from(e.querySelectorAll('dd')).map(d => d.textContent) : null; }")
            assert rows and len(rows) == 7 and all(r and not r.startswith("alm_") for r in rows), rows
            pg.keyboard.press("?")
            assert pg.evaluate("() => !document.getElementById('af-keys')")
            pg.keyboard.press("?")
            pg.keyboard.press("Escape")  # Esc puts the sheet away first; the craft flies on
            assert pg.evaluate("() => !document.getElementById('af-keys') && !!_ae.ship")
            assert errors == [], errors
        finally:
            br.close()


def test_a_drag_after_getting_out_turns_the_view_about_the_world(served):
    from playwright.sync_api import sync_playwright

    # the camera's distance from the world's middle: a turn about the world keeps it
    gap = "() => { _aePlaceCamera(); const c = _ae.gl.camera.position, b = _afBody(_afBodies(_ae.scene), 'mars').pos; return Math.hypot(c.x - b[0], c.y - b[1], c.z - b[2]); }"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served)
            _at_mars(pg)
            for az, el, k, yaw in [(2.0, -0.6, 2.5, -0.25), (1.0, 0.9, 6, 0.3)]:
                _pose(pg, az, el, k)
                _ship(pg)
                pg.evaluate("(a) => { const s = _ae.ship; if (s.hold) _afRelease(s); _afYaw(s, a); _afPitchNose(s, -0.1); }", yaw)
                pg.wait_for_timeout(2000)
                pg.evaluate("() => _afStop(false)")
                pg.wait_for_timeout(200)
                pg.evaluate("() => _afExitRelease()")
                pg.wait_for_timeout(2000)
                assert pg.evaluate("() => !_ae.shipExit && !!_ae.pan")  # (else the test would prove nothing: the view looks off the world's middle)
                before, d0, az0 = pg.evaluate(SCREEN, "mars"), pg.evaluate(gap), pg.evaluate("() => _ae.az")
                for dx, dy in [(40, 0), (40, 0), (0, 25), (-30, -15)]:  # a finger's drag, as it comes
                    pg.evaluate("([x, y]) => _aeDragBy(x, y)", [dx, dy])
                pg.wait_for_timeout(300)
                after, d1 = pg.evaluate(SCREEN, "mars"), pg.evaluate(gap)
                assert abs(pg.evaluate("() => _ae.az") - az0) > 0.05  # it turned
                assert abs(d1 - d0) < 1e-3 * d0, (az, el, d0, d1)  # about the world's middle, not a point off it
                assert max(abs(after[0] - before[0]), abs(after[1] - before[1])) < STILL, (az, el, before, after)  # which stays where it was in the picture
        finally:
            br.close()


def test_the_keys_sheet_is_made_of_the_sheet_tokens(served):
    """The keys sheet takes the sheet radius and the opaque sheet background the other 3D sheets use, not a radius and a black of its own."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            pg = _page(br, served, errors=errors)
            _at_mars(pg)
            _ship(pg)
            pg.keyboard.press("?")
            got = pg.evaluate(
                "() => { const e = document.getElementById('af-keys'), probe = document.createElement('div'); document.body.appendChild(probe);"
                " probe.style.cssText = 'background:var(--sheet-bg);border-radius:var(--r-sheet)'; const want = getComputedStyle(probe);"
                " const out = { bg: getComputedStyle(e).backgroundColor, radius: getComputedStyle(e).borderRadius, wantBg: want.backgroundColor, wantRadius: want.borderRadius }; probe.remove(); return out; }"
            )
            assert got["bg"] == got["wantBg"] and got["radius"] == got["wantRadius"], got
            assert not got["bg"].startswith("rgba"), got   # opaque
            assert errors == [], errors
        finally:
            br.close()
