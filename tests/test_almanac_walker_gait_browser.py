"""On foot at a site the walker has a body that steps: its legs swing in time with the distance walked, the knee folds as a leg comes
forward, and at rest it stands straight with both boots on the ground; the keys' hint shows once and goes at the first step.

Headless Chromium at a phone's size, software GL.

Run: pytest tests/test_almanac_walker_gait_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_stand_sites_browser import _on_foot, _visit, page, served  # noqa: E402,F401
import pytest

# Local gate: the walker stepping on foot.
pytestmark = pytest.mark.local_gate

PROBE = """() => {
  var st = _ae.site, e = st.eye, L = st.walker.limbs, out = {};
  var boot = function (k) { var m = L[k].model.elements; return [m[12], m[13], m[14]]; };
  var stride = function () { var a = boot('bootL'), b = boot('bootR'), f = [Math.sin(e.yaw), Math.cos(e.yaw)]; return (a[0] - b[0]) * f[0] + (a[1] - b[1]) * f[1]; };
  var place = function () { _aeHostEyeCam(st, 0.016); };
  e.x = 0; e.y = 0; e.yaw = 0; e.v = 0; e.gait = 0; e.gaitAmp = 0; e.goto = null; e.run = false; e.keys = {}; st.input.sx = st.input.sy = 0;
  place();
  var g = _asGroundAt(st, e.x, e.y, false);
  out.rest = { stride: stride(), low: Math.min(boot('bootL')[2], boot('bootR')[2]) - g, shown: L.bootL.timeOn };
  var run = function (keys, secs) {
    e.keys = keys; var wide = 0, g0 = e.gait, steps = Math.round(secs / 0.05);
    for (var i = 0; i < steps; i++) { _aeHostEyeWalk(st, e, 0.05); place(); wide = Math.max(wide, Math.abs(stride())); }
    e.keys = {};
    return { wide: wide, steps: e.gait - g0 };
  };
  out.walk = run({ f: true }, 4);
  e.x = 0; e.y = 0; e.gait = 0; e.gaitAmp = 0; e.v = 0;
  out.walkAgain = run({ f: true }, 4);
  for (var j = 0; j < 80; j++) { _aeHostEyeWalk(st, e, 0.05); }   // let go: the gait dies away
  place();
  out.stopped = { stride: stride(), amp: e.gaitAmp };
  return out;
}"""


HINTS = """() => Array.from(document.querySelectorAll('.ae-walk-hint')).map(h => ({ id: h.id, shown: !h.hidden, site: h.classList.contains('at-site') }))"""


def _on_the_ground(page):
    """The eye button's first tap holds at the drone's height; the next walks on down to the ground, where the walker is."""
    _on_foot(page)


def test_the_walker_steps_in_time_with_the_ground_covered_and_stands_still_at_rest(page):
    _visit(page, "moon", "Apollo 17")
    _on_the_ground(page)
    page.evaluate("() => _aeKick()")
    page.wait_for_function("() => _ae.site.walker && _ae.site.walker.on", timeout=30_000)
    got = page.evaluate(PROBE)
    assert abs(got["rest"]["stride"]) < 0.02 and got["rest"]["shown"] is True, got  # standing: the boots side by side
    assert abs(got["rest"]["low"]) < 0.12, got  # on the ground, not in it nor over it
    assert got["walk"]["wide"] > 0.25, got  # a stride the boots show
    assert abs(got["walk"]["steps"] - got["walkAgain"]["steps"]) < 0.5, got  # the same ground, the same steps
    assert got["walk"]["steps"] > 4, got
    assert got["stopped"]["amp"] < 0.02 and abs(got["stopped"]["stride"]) < 0.03, got  # still again when the walk ends


def test_the_keys_hint_shows_once_and_goes_at_the_first_step(page):
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.evaluate("() => { if (_ae.site.eye && _ae.site.eye.on) document.getElementById('as-eye').click(); }")
    page.evaluate("() => { try { localStorage.removeItem('zimi_walk_hint_seen'); } catch (e) {} _aeHintOut = {}; }")
    page.evaluate("() => document.getElementById('as-eye').click()")
    page.wait_for_function("() => _ae.site.eye && _ae.site.eye.on", timeout=30_000)
    shown = page.evaluate("() => { var h = document.getElementById('ae-walk-hint'); return h && !h.hidden && h.textContent; }")
    assert shown, shown
    _on_foot(page)  # nothing walks at the drone stop: the first step is on the ground
    page.evaluate("() => { var st = _ae.site, e = st.eye; e.keys = { f: true }; _aeHostEyeWalk(st, e, 0.05); e.keys = {}; }")
    assert page.evaluate("() => { var h = document.getElementById('ae-walk-hint'); return !h || h.hidden; }")
    page.evaluate("() => document.getElementById('as-eye').click()")  # eye off
    page.wait_for_function("() => !_ae.site.eye.on", timeout=30_000)
    page.evaluate("() => document.getElementById('as-eye').click()")
    page.wait_for_function("() => _ae.site.eye.on", timeout=30_000)
    assert page.evaluate("() => { var h = document.getElementById('ae-walk-hint'); return !h || h.hidden; }")  # once


def test_a_site_left_with_the_eye_on_takes_the_walk_hint_with_it(page):
    """Leaving a site before the first step left the keys' hint behind: still over the globe until its time ran out, and the next
    visit's hint came second under the same id, so it never moved up under the top bar and a first step never took it away."""
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.evaluate("() => { if (_ae.site.eye && _ae.site.eye.on) document.getElementById('as-eye').click(); }")
    page.evaluate("() => { try { localStorage.removeItem('zimi_walk_hint_seen'); } catch (e) {} _aeHintOut = {}; }")
    page.evaluate("() => document.getElementById('as-eye').click()")
    assert page.evaluate(HINTS) == [{"id": "ae-walk-hint", "shown": True, "site": True}]
    page.evaluate("() => _aeSiteLeave(true)")
    assert page.evaluate(HINTS) == [], "the hint stayed after the site went"
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.evaluate("() => { if (_ae.site.eye && _ae.site.eye.on) document.getElementById('as-eye').click(); }")
    page.evaluate("() => { try { localStorage.removeItem('zimi_walk_hint_seen'); } catch (e) {} _aeHintOut = {}; }")
    page.evaluate("() => document.getElementById('as-eye').click()")
    assert page.evaluate(HINTS) == [{"id": "ae-walk-hint", "shown": True, "site": True}]
    _on_foot(page)
    page.evaluate("() => { var st = _ae.site, e = st.eye; e.keys = { f: true }; _aeHostEyeWalk(st, e, 0.05); e.keys = {}; }")
    assert page.evaluate(HINTS) == [], "the first step takes the hint away"
    assert not page.errors, page.errors


JOINTS = """() => {
  var st = _ae.site, e = st.eye, L = st.walker.limbs, THREE = _ae.gl.THREE, worst = { neck: 9, hipL: 9, hipR: 9 };
  var at = function (k, lz) { var v = new THREE.Vector3(0, 0, lz).applyMatrix4(L[k].model); return v.z; };   // a box's end along its length (-0.5 its top, where it hangs from; 0.5 its far end), in the world
  e.x = 0; e.y = 0; e.yaw = 0; e.v = 0; e.gait = 0; e.gaitAmp = 0; e.goto = null; e.keys = {}; st.input.sx = st.input.sy = 0;
  for (var i = 0; i < 120; i++) {   // run in place through whole strides: every phase of the gait
    e.gait += 0.04; e.gaitAmp = Math.min(1, e.gaitAmp + 0.05); _aeHostEyeCam(st, 0.016);
    worst.neck = Math.min(worst.neck, at('torso', -0.5) - at('head', 0.5));     // the torso's top above the head's bottom
    worst.hipL = Math.min(worst.hipL, at('thighL', -0.5) - at('torso', 0.5));    // a thigh's top above the torso's bottom
    worst.hipR = Math.min(worst.hipR, at('thighR', -0.5) - at('torso', 0.5));
  }
  return worst;
}"""
MIN_OVERLAP_M = 0.02   # how far one box must reach into the next, at every moment of the stride


def test_the_walkers_head_and_hips_overlap_the_body_through_the_whole_stride(page):
    _visit(page, "moon", "Apollo 17")
    _on_the_ground(page)
    page.evaluate("() => _aeKick()")
    page.wait_for_function("() => _ae.site.walker && _ae.site.walker.on", timeout=30_000)
    got = page.evaluate(JOINTS)
    for joint, gap in got.items():
        assert gap > MIN_OVERLAP_M, (joint, gap, got)  # no seam: the head reaches into the torso, the thighs into the hips


SPECKLE = """() => {
  var st = _ae.site, e = st.eye, L = st.walker.limbs, THREE = _ae.gl.THREE, worst = { body: 0, white: 0, frac: 0 };
  e.x = 0; e.y = 0; e.yaw = 0; e.v = 0; e.gait = 0; e.gaitAmp = 0; e.goto = null; e.keys = {}; st.input.sx = st.input.sy = 0;
  _aeHostEyeCam(st, 0.016);
  var cv = document.createElement('canvas'); cv.width = 160; cv.height = 240;
  var r = new THREE.WebGLRenderer({ canvas: cv, antialias: false, alpha: true, preserveDrawingBuffer: true });
  r.setClearColor(0x000000, 0); r.setSize(160, 240, false);
  var scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 160 / 240, 0.1, 100);
  var keep = {}, sun = st.shared.sun.value.clone(), lit = st.shared.lit.value, amb = st.shared.ambient.value, fade = st.shared.fade.value;
  // a fixed light 45 degrees up: no face of a box takes more than 0.71 of it, so a pixel near white is a wrong normal
  st.shared.sun.value.set(0.5, 0.5, 0.7071); st.shared.lit.value = 1; st.shared.ambient.value = 0; st.shared.fade.value = 1;
  var vis = {};   // (the whole figure, seen from outside: the eye's own picture leaves out the parts round it)
  Object.keys(L).forEach(function (k) { keep[k] = L[k].holder.parent; vis[k] = L[k].holder.visible; L[k].holder.visible = true; scene.add(L[k].holder); });
  var g = _asGroundAt(st, e.x, e.y, false), tmp = document.createElement('canvas'); tmp.width = 160; tmp.height = 240;
  var c2 = tmp.getContext('2d');
  for (var az = 0; az < 16; az++) [3, 6, 12, 24, 48].forEach(function (dist) {
    var a = az * Math.PI / 8;
    cam.up.set(0, 0, 1); cam.position.set(Math.sin(a) * dist, -0.3 + Math.cos(a) * dist, g + 1.8); cam.lookAt(0, -0.3, g + 0.9);
    r.render(scene, cam);
    c2.clearRect(0, 0, 160, 240); c2.drawImage(cv, 0, 0);
    var d = c2.getImageData(0, 0, 160, 240).data, body = 0, white = 0;
    for (var i = 0; i < d.length; i += 4) { if (d[i + 3] > 0) { body++; if (Math.min(d[i], d[i + 1], d[i + 2]) > 225) white++; } }
    if (body && white / body >= worst.frac) worst = { body: body, white: white, frac: white / body, az: az, dist: dist, png: cv.toDataURL() };
  });
  Object.keys(L).forEach(function (k) { L[k].holder.visible = vis[k]; if (keep[k]) keep[k].add(L[k].holder); });
  st.shared.sun.value.copy(sun); st.shared.lit.value = lit; st.shared.ambient.value = amb; st.shared.fade.value = fade;
  r.dispose();
  return worst;
}"""


def test_the_walkers_left_facing_sides_carry_no_white_speckle(page):
    _visit(page, "moon", "Apollo 17")
    _on_the_ground(page)
    page.evaluate("() => _aeKick()")
    page.wait_for_function("() => _ae.site.walker && _ae.site.walker.on", timeout=30_000)
    got = page.evaluate(SPECKLE)
    assert got["body"] > 60, got  # the figure drew
    assert got["frac"] < 0.005, got  # no side takes much of this light, so none shows white


LOOK_DOWN = """(pitch) => new Promise(function (done) {
  var st = _ae.site, e = st.eye, L = st.walker.limbs, THREE = _ae.gl.THREE, W = 195, H = 422;
  e.x = 0; e.y = 0; e.yaw = 0; e.v = 0; e.gait = 0; e.gaitAmp = 0; e.goto = null; e.keys = {}; st.input.sx = st.input.sy = 0;
  e.pitch = pitch;   // a finger's drag tips the view down
  _aeKick();
  var frames = 0, next = function () {
    if (++frames < 4) { _aeKick(); requestAnimationFrame(next); return; }
    // The figure as the frame left it (each part drawn or not), from the eye itself: what of the body is in the picture.
    var pose = _aeHostEyeCam(st, 0), cv = document.createElement('canvas'); cv.width = W; cv.height = H;
    var r = new THREE.WebGLRenderer({ canvas: cv, antialias: false, alpha: true, preserveDrawingBuffer: true });
    r.setClearColor(0x000000, 0); r.setSize(W, H, false);
    var scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(pose.fov, W / H, 0.05, 100), keep = {}, shown = {};
    cam.up.set(0, 0, 1); cam.position.set(pose.pos[0], pose.pos[1], pose.pos[2]); cam.lookAt(pose.focus[0], pose.focus[1], pose.focus[2]);
    Object.keys(L).forEach(function (k) { shown[k] = L[k].holder.visible; keep[k] = L[k].holder.parent; scene.add(L[k].holder); });
    r.render(scene, cam);
    Object.keys(L).forEach(function (k) { if (keep[k]) keep[k].add(L[k].holder); });
    var c2 = document.createElement('canvas'); c2.width = W; c2.height = H;
    var g = c2.getContext('2d'); g.drawImage(cv, 0, 0);
    var d = g.getImageData(0, 0, W, H).data, body = 0, lower = 0;
    for (var i = 3; i < d.length; i += 4) if (d[i] > 0) { body++; if (i >= d.length / 2) lower++; }
    r.dispose();
    done({ all: body / (W * H), lower: lower / (W * H / 2), shown: shown, headShadow: L.head.shadow.visible, legShadow: L.thighL.shadow.visible });
  };
  requestAnimationFrame(next);
})"""


def test_looking_down_on_foot_the_eye_sees_its_legs_not_the_inside_of_its_head(page):
    # The eye stands inside the figure's head, just over the torso's top. Drawn, the head's faces seen from within filled the lower part of the
    # picture with one flat grey under a straight edge as soon as the view tipped down, and straight down the torso's top was a flat slab. Both
    # are left out of the eye's picture (their shadows stay); the legs and boots are what one sees looking down.
    _visit(page, "moon", "Apollo 17")
    _on_the_ground(page)
    page.evaluate("() => _aeKick()")
    page.wait_for_function("() => _ae.site.walker && _ae.site.walker.on", timeout=30_000)
    tipped = page.evaluate(LOOK_DOWN, -0.5)
    assert tipped["lower"] < 0.1, tipped  # the lower half of the picture is the ground, not the figure from inside
    down = page.evaluate(LOOK_DOWN, -1.5)
    assert 0 < down["all"] < 0.4, down  # straight down: the legs and boots over the ground (the torso's top from just over it filled nearly all of it)
    for got in (tipped, down):
        assert got["shown"]["head"] is False and got["shown"]["torso"] is False, got
        assert all(got["shown"][k] for k in ("thighL", "thighR", "bootL", "bootR", "armL", "armR")), got  # the rest of the body is still drawn
        assert got["headShadow"] == got["legShadow"], got  # and the head's shadow stays with the body's


def test_the_walkers_shading_takes_each_faces_own_normal_not_screen_derivatives():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static", "almanac-standhost.js")).read()
    start = src.index("var AS_WALKER_VERT")
    frag = src[start:src.index("function _aeWalkerBuild")]
    assert "dFdx" not in frag and "dFdy" not in frag, "derivative normals fleck at a box's edges under software GL"
    assert "setAttribute('normal'" in src[src.index("function _aeBoxGeometry"):start]


def test_the_figure_shows_on_foot_and_is_gone_with_its_shadow_once_the_rover_is_called_to_the_eye(page):
    _visit(page, "moon", "Apollo 17", drive=True)
    page.wait_for_function("() => _ae.site.drive && _ae.site.rover", timeout=120_000)
    assert page.evaluate("() => _asGetOut(_ae.site)"), "out of the seat onto the ground"
    page.wait_for_function("() => _ae.site.walker && _ae.site.walker.on", timeout=60_000)
    shown = page.evaluate("""() => { var L = _ae.site.walker.limbs; return Object.keys(L).every(function (k) { return L[k].timeOn; }); }""")
    assert shown, "on foot the figure is drawn"
    page.evaluate("() => _asDriveAtEye(_ae.site)")  # the rover is called to where one stands: the drive takes the view and nobody stands in it
    page.wait_for_function("() => _ae.site.drive && !_ae.site.walker.on", timeout=30_000)
    got = page.evaluate("""() => { var L = _ae.site.walker.limbs, bad = [];
      Object.keys(L).forEach(function (k) { if (L[k].timeOn || L[k].holder.visible || L[k].shadow.visible) bad.push(k); }); return bad; }""")
    assert got == [], got  # no limb and no limb's shadow is left standing
