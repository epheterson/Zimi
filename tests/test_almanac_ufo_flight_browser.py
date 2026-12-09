"""The UFO in flight: turned on again, its travel card, the surface button, the picture at the ISS, the down lever, orbiting at the lowest height and the rings and names.

Run: pytest tests/test_almanac_ufo_flight_browser.py -v
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import DIVE_MS, READY_MS, pin_the_hour, served  # noqa: E402,F401
import pytest

# Local gate: the UFO in flight.
pytestmark = pytest.mark.local_gate


def test_the_ufo_is_drawn_again_after_off_and_on(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('mars')")
            pg.wait_for_function(
                "() => !_ae.fly && _ae.target === 'mars'", timeout=READY_MS, polling=500
            )
            for _ in range(2):
                pg.evaluate("document.getElementById('ae-fly-btn').click()")
                pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
                pg.wait_for_function(
                    "() => { const c = _ae.ship.craft; return !!c && c.root.visible && c.root.parent === _ae.gl.scene; }",
                    timeout=READY_MS,
                    polling=300,
                )
                pg.evaluate("document.getElementById('ae-fly-btn').click()")
                pg.wait_for_function("() => !_ae.ship", timeout=READY_MS, polling=300)
        finally:
            br.close()


def test_light_span_is_short_and_rounded(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            got = pg.evaluate(
                "() => [1, 787, 3580, 7300, 90000, 1e9].map(_ahLightSpan)"
            )
            assert got == [
                "~1 light second",
                "~13 light minutes",
                "~1 light hour",
                "~2 light hours",
                "~1 light day",
                "~32 light years",
            ], got
        finally:
            br.close()


def test_card_clears_the_throttle(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            pg.evaluate(
                "() => { const el = document.createElement('div'); el.className = 'ah-info'; el.id = 'probe-info'; el.innerHTML = '<b>Sun → Jupiter</b><span>193 million mi · ×1,454 c</span><span>~13 light minutes</span>'; _ae.el.appendChild(el); }"
            )
            box = pg.evaluate(
                "() => { const a = document.getElementById('probe-info').getBoundingClientRect(), t = document.getElementById('af-throttle').getBoundingClientRect(); return { a: [a.left, a.top, a.right, a.bottom], t: [t.left, t.top, t.right, t.bottom] }; }"
            )
            a, t = box["a"], box["t"]
            apart = a[0] >= t[2] or a[2] <= t[0] or a[3] <= t[1] or a[1] >= t[3]
            assert apart, ("the card covers the throttle", box)
        finally:
            br.close()


def test_surface_button_on_jupiter_takes_the_ufo_down(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('jupiter')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'jupiter'", timeout=READY_MS, polling=500)
            pin_the_hour(pg)
            # (the button reads the world at the centre once the flight is over: for a frame it still says the UFO's own word)
            pg.wait_for_function("() => { const r = document.getElementById('ae-rim'); return !r.hidden && r.getAttribute('data-kind') === 'enter' && r.getAttribute('aria-label') === _aeT('alm_fly_down'); }", timeout=READY_MS, polling=100)
            pg.evaluate("document.getElementById('ae-rim').click()")
            pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.dive", timeout=DIVE_MS, polling=200)
            # a software renderer draws a frame a second: the flight is stepped on its own fixed 50 ms step
            res = pg.evaluate("""() => { const sh = _ae.ship; let n = 0;
              while ((sh.dive || sh.auto) && n++ < 20000) { const bodies = _afBodies(_ae.scene); _afInput(sh, 0.05); _afMove(sh, bodies, 0.05); }
              const near = _afOverShip(sh, _afBodies(_ae.scene)); return { n, dive: sh.dive, auto: !!sh.auto, key: near.body.key, alt: near.alt / near.body.r }; }""")
            assert res["dive"] is None and not res["auto"] and res["key"] == "jupiter" and res["alt"] < 0.05, res
            # a hand on the controls ends a way down
            pg.evaluate("() => { const sh = _ae.ship; sh.dive = 'jupiter'; sh.throttle = 0.5; _afInput(sh, 0.05); }")
            assert pg.evaluate("() => _ae.ship.dive") is None
        finally:
            br.close()


def test_a_way_down_to_jupiter_from_beside_io_goes_to_jupiter_not_io(served):
    """Jupiter's stop can leave a moon nearer than the planet: the lever's down is toward the dive's own world, so the craft is not held on Io's floor."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('jupiter')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'jupiter'", timeout=READY_MS, polling=500)
            pin_the_hour(pg)
            pg.wait_for_function("() => { const r = document.getElementById('ae-rim'); return !r.hidden && r.getAttribute('data-kind') === 'enter' && r.getAttribute('aria-label') === _aeT('alm_fly_down'); }", timeout=READY_MS, polling=100)
            pg.evaluate("document.getElementById('ae-rim').click()")
            pg.wait_for_function("() => !!_ae.ship && !!_ae.ship.dive", timeout=DIVE_MS, polling=200)
            res = pg.evaluate("""() => { const sh = _ae.ship; let bodies = _afBodies(_ae.scene);
              const io = _afBody(bodies, 'io'), jup = _afBody(bodies, 'jupiter');
              const out = _aeNorm(_aeSub(io.pos, jup.pos));
              sh.auto = sh.arrived = null; const side = _aeNorm(_aeCross(out, [0, 0, 1])); sh.pos = _aeAdd(io.pos, _aeScale(side, io.r * 3)); sh.vel = [0, 0, 0]; sh.dive = 'jupiter';
              let n = 0;
              while (sh.dive && n++ < 20000) { bodies = _afBodies(_ae.scene); _afInput(sh, 0.05); _afMove(sh, bodies, 0.05); }
              const near = _afOverShip(sh, _afBodies(_ae.scene)); return { n, dive: sh.dive, key: near.body.key, alt: near.alt / near.body.r, io: _aeLen(_aeSub(sh.pos, io.pos)) / io.r }; }""")
            assert res["dive"] is None and res["key"] == "jupiter" and res["alt"] < 0.05, res
        finally:
            br.close()


SEEN = """() => {
  const sh = _ae.ship, cam = _ae.gl.camera, c = sh.craft, e = cam.matrixWorld.elements;
  const look = [-e[8], -e[9], -e[10]], p = c.root.getWorldPosition(new _ae.gl.THREE.Vector3());
  const rel = [p.x - cam.position.x, p.y - cam.position.y, p.z - cam.position.z];
  const ahead = rel[0] * look[0] + rel[1] * look[1] + rel[2] * look[2];
  return { visible: c.root.visible, inScene: c.root.parent === _ae.gl.scene, ahead, near: cam.near, far: cam.far, cam: [cam.position.x, cam.position.y, cam.position.z] };
}"""


@pytest.mark.satellites  # the station is drawn only while its shipped elements are fresh: a clock near today
def test_the_ufo_at_the_iss_changes_nothing_and_is_in_front(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('iss')")
            pg.wait_for_function(
                "() => !_ae.fly && _ae.target === 'iss'", timeout=READY_MS, polling=500
            )
            pin_the_hour(pg)  # the ISS stays where it is, so the eye's place before and after can be told apart by the craft alone
            before = pg.evaluate(
                "() => { const p = _ae.gl.camera.position; return [p.x, p.y, p.z]; }"
            )
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function(
                "() => !!_ae.ship && !!_ae.ship.craft", timeout=READY_MS, polling=500
            )
            pg.wait_for_timeout(1500)
            seen = pg.evaluate(SEEN)
            assert seen["visible"] and seen["inScene"], seen
            assert seen["near"] < seen["ahead"] < seen["far"], (
                "the craft is past the near plane and inside the far one",
                seen,
            )
            moved = max(abs(a - b) for a, b in zip(before, seen["cam"]))
            assert moved < 0.01, (
                "getting in moves nothing (the hour is pinned, so the ISS does not move either)",
                before,
                seen,
            )
            # a hand on the view lets the held picture go: with no lever the craft stays where it is, in front of the eye (it used to circle the Earth by itself at 336 km/s)
            pg.evaluate("() => { _ae.ship.hold = null; _ae.ship.hand = true; }")
            pg.evaluate("() => _afAdvance(3)")
            later = pg.evaluate("() => [Math.hypot(..._ae.ship.vel), _ae.ship.hold]")
            assert later == [0, None], ("no lever, no motion", later)
        finally:
            br.close()


# From the floor with the nose level (or `pitch` degrees off it), the throttle f and the down lever `lev` held through the frame's own step (the ride, the
# flare, the hug) for 4 s at `dt` a frame: the highest it stood over the surface, in the world's radii (1e9 if it ended up over another world).
SCAN = """([key, f, lev, pitch, dt]) => {
  const sh = _ae.ship, bodies = _afBodies(_ae.scene), b = _afBody(bodies, key);
  const up = [0.3, 0.2, 0.93].map((v, i, a) => v / Math.hypot(...a)), side = [-up[1], up[0], 0], sl = Math.hypot(...side), t = side.map(v => v / sl);
  sh.hold = null; sh.auto = null; sh.dive = null; sh.landing = null; sh.rise = null; sh.landT = 0; sh.throttle = f; sh.lever = lev; sh.tilt = false; sh.lookDown = 0;
  sh.pos = [0, 1, 2].map(i => b.pos[i] + up[i] * (b.r + _afFloor(b)));
  const p = pitch * Math.PI / 180; sh.view = t.map((v, i) => v * Math.cos(p) + up[i] * Math.sin(p)); sh.up = up; sh.vel = [0, 0, 0];
  let top = 0;
  for (let i = 0; i < 4 / dt; i++) { _aeShipStep(_ae.scene, dt); const nb = _afOverShip(sh, bodies); top = Math.max(top, nb.body === b ? nb.alt / b.r : 1e9); }
  sh.lever = 0; sh.throttle = 0;
  return { top: top, floor: _afFloor(b) / b.r };
}"""


@pytest.mark.parametrize("key", ["sun", "mars", "neptune"])
def test_the_down_lever_under_throttle_keeps_a_hugging_craft_at_the_floor(served, key):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('%s')" % key)
            pg.wait_for_function("(k) => !_ae.fly && _ae.target === k", arg=key, timeout=READY_MS, polling=500)
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            left = []
            for dt in (1 / 60, 0.05):
                for f in (0.5, 1):
                    for lev in (-0.3, -1):
                        for pitch in (-10, 0, 5):
                            got = pg.evaluate(SCAN, [key, f, lev, pitch, dt])
                            if got["top"] > got["floor"] * 1.3 + 0.01:
                                left.append((round(dt, 3), f, lev, pitch, got))
            assert not left, ("the down lever took the craft off the floor", key, left[:4])
        finally:
            br.close()


MOVE = """([ask, secs, pitch]) => {
  const sh = _ae.ship, bodies = _afBodies(_ae.scene), near = _afOverShip(sh, bodies), b = near.body;
  sh.hold = null; sh.auto = null; sh.dive = null; sh.ask = ask;
  const away = [0, 1, 2].map(i => sh.pos[i] - b.pos[i]), l = Math.hypot(...away), up = away.map(v => v / l);
  // the nose level with the ground (or pitched up by `pitch` degrees), along the wing's cross with up
  const side = [up[1] * 0 - up[2] * 1, up[2] * 0 - up[0] * 0, up[0] * 1 - up[1] * 0], sl = Math.hypot(...side) || 1;
  const t = side.map(v => v / sl), p = pitch * Math.PI / 180;
  sh.view = t.map((v, i) => v * Math.cos(p) + up[i] * Math.sin(p));
  const rel = () => { const d = [0, 1, 2].map(i => sh.pos[i] - b.pos[i]); return { r: Math.hypot(...d), d }; };
  const a = rel(); _afMove(sh, bodies, secs); const c = rel();
  const cos = a.d.reduce((s, v, i) => s + v * c.d[i], 0) / (a.r * c.r);
  return { r0: a.r, r1: c.r, ang: Math.acos(Math.min(1, cos)) * 180 / Math.PI, alt: near.alt / b.r };
}"""


def _at_floor(pg, key):
    if not pg.evaluate("() => !!_ae.ship"):
        pg.evaluate(f"_aePreset('{key}')")
        pg.wait_for_function(
            f"() => !_ae.fly && _ae.target === '{key}'", timeout=READY_MS, polling=500
        )
        pg.evaluate("document.getElementById('ae-fly-btn').click()")
        pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
    pg.evaluate(
        f"""() => {{ const sh = _ae.ship, b = _afBody(_afBodies(_ae.scene), '{key}'), d = [0, 1, 2].map(i => sh.pos[i] - b.pos[i]), l = Math.hypot(...d);
      sh.hold = null; sh.pos = [0, 1, 2].map(i => b.pos[i] + d[i] / l * (b.r + _afFloor(b))); }}"""
    )


def test_the_ufo_circles_at_the_floor_only_under_throttle(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            _at_floor(pg, "mars")
            idle = pg.evaluate(MOVE, [{"f": 0, "t": 0, "u": 0}, 1.0, 0])
            assert idle["ang"] < 1e-3 and abs(idle["r1"] - idle["r0"]) < 1e-9, (
                "no lever, no motion",
                idle,
            )
            _at_floor(pg, "mars")
            fwd = pg.evaluate(MOVE, [{"f": 1, "t": 0, "u": 0}, 0.2, 0])
            assert (
                abs(fwd["r1"] - fwd["r0"]) / fwd["r0"] < 1e-9 and fwd["ang"] > 0.01
            ), ("throttling forward circles at the same height", fwd)
            up = pg.evaluate(MOVE, [{"f": 1, "t": 0, "u": 0}, 0.2, 45])
            assert up["r1"] > up["r0"] * 1.0000001, ("a nose pulled up leaves", up)
        finally:
            br.close()


REFS = """() => [...document.querySelectorAll('#af-refs .af-ref')].filter(e => !e.hidden).map(e => ({ ring: e.classList.contains('af-ring'), goal: e.classList.contains('af-goal'), text: e.textContent, key: e.dataset.key, w: e.style.width }))"""


def test_a_world_in_the_picture_is_ringed_not_named(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, _ = _open(pw, served, "")
        try:
            pg.evaluate("_aePreset('mars')")
            pg.wait_for_function(
                "() => !_ae.fly && _ae.target === 'mars'", timeout=READY_MS, polling=500
            )
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            # face Jupiter and fly there: it is in the picture and the goal
            pg.evaluate(
                """() => { const sh = _ae.ship, j = _afBody(_afBodies(_ae.scene), 'jupiter');
                  sh.hold = null; sh.free = true; sh.view = _aeNorm(_aeSub(j.pos, sh.pos)); sh.up = _aeNorm(_aeCross(_aeCross(sh.view, sh.up), sh.view)); sh.auto = 'jupiter'; _ae.dirty = true; }"""
            )
            pg.wait_for_function(
                "() => [...document.querySelectorAll('#af-refs .af-ref')].some(e => !e.hidden && e.dataset.key === 'jupiter')",
                timeout=30_000,
                polling=300,
            )
            if os.environ.get(
                "UFO_SHOTS"
            ):  # (a viewer looks at these; not part of the assertions)
                pg.wait_for_timeout(1500)
                pg.screenshot(path=os.path.join(os.environ["UFO_SHOTS"], "transit.png"))
            refs = pg.evaluate(REFS)
            goal = [r for r in refs if r["key"] == "jupiter"][0]
            assert (
                goal["ring"] and goal["goal"] and goal["text"] == "" and goal["w"]
            ), goal
            assert all(r["text"] == "" for r in refs if r["ring"]), refs
            assert all(
                r["text"] for r in refs if not r["ring"]
            ), refs  # off the picture: the arrow and the name stay
        finally:
            br.close()
