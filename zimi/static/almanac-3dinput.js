// ── Almanac 3D: input ──
// What a finger, a wheel or a key does to the view, apart from what the view draws. Loaded before almanac-earth.js (one global
// scope); nothing here runs until the view binds its canvas, so the order costs nothing.
//
// What the rest of the view calls:
//   _aeBindCanvas(canvas)   pointers, touch (one finger turns, two pinch and twist, a tap picks) and the wheel
//   _aeBindKeys()           arrows and WASD turn, + and - zoom, [ ] k n step the clock, space and the rim key
//   _aeInputReset()         the canvas is replaced or the view reset: forget the held pointers and any drag or pinch
//   _aeTurnBy / _aePanBy / _aeZoomBy / _aeZoomPast   the four moves a gesture ends in
//   _aeStepKeyTurn(dt), _aeStepCatchUp(), _aeStepCoast(dt)   per-frame easing, called from the loop
// A gesture ends in one of those four moves; the camera (almanac-earth.js, the Camera section) owns what they change. The modes
// that take the camera over (Stand here, the UFO, the rover, the sites) bind their own touch layer and do not use this file.

// ── Input ──
// Zooming on in at the closest stop over a world with ground goes on down to it ("I should be able to keep
// scrolling and smoothly go down to the surface same as if I was in the UFO"): once the zoom asked for past the stop adds up to
// this (log distance: three or four wheel notches, a pinch's spread), the way in at the middle of the picture is taken, as the
// rim button takes it. Zooming out, or anything else, starts the count again.
var AE_PUSH_IN_LAND = 0.45;
function _aeZoomPast(factor, before) {
  if (factor > 1 || _ae.fly || !_ae.atStop || _ae.dist < before) { _ae.pushIn = 0; return; }
  _ae.pushIn = (_ae.pushIn || 0) - Math.log(factor);
  if (_ae.pushIn < AE_PUSH_IN_LAND) return;
  _ae.pushIn = 0;
  _aeRimPressKey();
}
function _aeZoomBy(factor, toward) {   // toward: the body the zoom is aimed at (a pinch's, the wheel's), if any
  _aeLetGo();
  _ae.coast = null;
  // Mid-flight, a zoom rescales the flight and lets it finish turning.
  var f = _ae.fly, before = _ae.dist;
  if (f) {
    f.toDist = _aeClampDist(f.toDist * factor);
    f.from.dist = _aeClampDist(f.from.dist * factor);
  } else _aeAimZoom(factor, toward);
  _ae.dist = _aeClampDist(_ae.dist * factor);
  _aeAimScaled(_ae.dist / before);
  _aeZoomPast(factor, before);
  if (factor > 1 && typeof _aeOrreryPullCheck === 'function') _aeOrreryPullCheck();   // the Planets view pulled out far enough settles onto the orrery
  if (_ae.preset !== 'planets') _ae.preset = null;   // closer or farther from a body is still that body (_aeMarkViews); the planets stay the planets
  _aeMarkViews();
  _aeRedraw();
}
// Two fingers (or a right or shift drag) slide the view across the body instead of turning it: the point looked at
// moves in the screen's plane, no further from the body's middle than its radius (a craft's half-span), so it can
// never be lost; it is let go as the view leaves the body (AE_PAN_NEAR..AE_PAN_FAR radii out) and when it flies on. A slide that holds a picture
// (whole: getting out of the UFO, the world where it was in the picture) is kept at any distance; it goes when the view flies on.
var AE_PAN_NEAR = 3, AE_PAN_FAR = 8;
function _aePanWeight() {
  var r = _ae.dist / AE_TARGETS[_ae.target].surface;
  return 1 - _aeSmoother((r - AE_PAN_NEAR) / (AE_PAN_FAR - AE_PAN_NEAR));
}
// `pos`, the target's place, moved by the slide that belongs to it (none while flying to something else).
function _aePanned(pos) {
  var p = _ae.pan;
  if (!p || p.t !== _ae.target || _ae.fly) return pos;
  if (p.aim) return _aeAimLook(p.aim) || pos;
  var w = p.whole ? 1 : _aePanWeight();
  return [pos[0] + p.v[0] * w, pos[1] + p.v[1] * w, pos[2] + p.v[2] * w];
}
// A move of the fingers' midpoint, in screen pixels: the body follows it, so the point looked at goes the other way.
function _aePanBy(dx, dy) {
  var focal = _aeFocalPx(), e = _ae.gl && _ae.gl.camera.matrixWorld.elements;
  if (!(focal > 0) || !e || _aeAim()) return;   // (aimed at a body, the zoom says where the view goes)
  var k = _ae.dist / focal, old = _ae.pan && _ae.pan.t === _ae.target ? _ae.pan : null, p = old ? old.v : [0, 0, 0];
  var v = [0, 1, 2].map(function (i) { return p[i] + (e[4 + i] * dy - e[i] * dx) * k; });
  var reach = Math.max(AE_TARGETS[_ae.target].surface, old && old.whole ? _aeLen(old.v) : 0), len = _aeLen(v);   // (a whole slide may already stand farther out: it is not pulled in)
  if (len > reach) v = _aeScale(v, reach / len);
  _ae.fly = null;
  _ae.pan = old && old.whole ? _aeWholePan(_ae.target, v) : { t: _ae.target, v: v };
  _aeRedraw();
}
// ── A zoom goes toward a body ──
// Most of the solar system view is empty space, so a zoom is aimed: at the body nearest the fingers (the cursor), and the point looked at goes over to that
// body as the view closes on it, so the body comes to the middle of the picture as it grows. One law both ways, a function of the distance alone, so nothing jumps and pulling out is the same road back:
//   looked at = B + s (H - B) + r     H the body the view began on, B the one aimed at, s from 1 (H) to 0 (B), r what a change of aim left over
// A zoom by f (new distance over old) takes s to s f^AE_AIM_PULL. At 1 the aimed body would stay under the fingers and never reach the middle; at 2 its
// distance from the middle goes as the camera's: twice the size, half as far off, so the body is at the middle by the time the view
// becomes its own. The aim rides on the slide (_ae.pan.aim), so whatever ends a slide (a flight, a site, a landing) ends it.
// From a body an aim reached, a zoom at another (Jupiter, then Io) is an aim of its own begun where the first stands (`up`, and H is the point that one looks at):
// back out, Io gives the view to Jupiter where it took it, and Jupiter to the Sun.
var AE_AIM_PULL = 2;
var AE_AIM_NEAR = 0.05;     // the aimed body this near the point looked at (in camera distances) has the view: its limits, its names, its moons
var AE_AIM_MOON_PX = 24;    // a moon is aimed at only beside a planet drawn at least this big (radius, a disc a thumb wide): smaller, the fingers meant the planet
var AE_AIM_REACH = 4;       // nothing further off than this many camera distances is aimed at (a planet lined up far behind this one)
var AE_AIM_DONE = 1e-6;     // this close to s = 1 the view is back where it began
function _aeAim() { var p = _ae.pan; return (!_ae.fly && p && p.t === _ae.target && p.aim) || null; }
function _aeAimLook(a) {
  var B = _aeBodyPos(a.b), H = a.up ? _aeAimLook(a.up) : _aeBodyPos(a.home);
  return B && H ? _aeAdd(_aeLerp3(B, H, a.s), a.r) : null;
}
// The aim moved to `b` with the point looked at left where it is.
function _aeAimAt(a, b) {
  var was = _aeAimLook(a);
  a.b = b; a.r = [0, 0, 0];
  var now = _aeAimLook(a);
  if (was && now) a.r = _aeSub(was, now);
}
// The body a zoom at (x, y) of the picture goes toward: the one whose disc's edge is nearest, of those that make sense at this scale. From the Sun's views the
// Sun, the Earth and the planets; a moon only beside its planet drawn big; nothing off the picture or far behind it. Null where a zoom is not aimed.
function _aeAimPick(x, y) {
  var a = _aeAim(), home = a ? a.home : _ae.target;
  if (_ae.fly || _ae.stand || _ae.spin || _ae.hand || !_ae.scene || !_ae.gl || !AE_TARGETS[home]) return null;
  var cam = _ae.gl.camera, eye = _aeXyz(cam.position), px = _aePxPerRad(cam), far = _ae.dist * AE_AIM_REACH, best = null, bestOff = Infinity, big = {};
  var see = function (key) {
    var at = _aeBodyPos(key), s = at && _aeProject(at), d = at && _aeLen(_aeSub(at, eye));
    if (!s || d > far || s.x < 0 || s.y < 0 || s.x > _ae.w || s.y > _ae.h) return;
    var disc = AE_TARGETS[key].surface / d * px, off = Math.hypot(s.x - x, s.y - y) - disc;
    big[key] = disc >= AE_AIM_MOON_PX;
    if (off < bestOff) { bestOff = off; best = key; }
  };
  (home === 'sun' ? ['sun', 'earth'] : [home]).forEach(see);
  if (home === 'sun') AE_PLANETS.forEach(function (b) { if (_aeNamedPlanet(b.key)) see(b.key); });   // the eight the view names, not the dwarfs and comets among them
  AE_PLANETS.forEach(function (b) { if (b.parent && big[b.parent]) see(b.key); });
  return best;
}
// Whether the view of `key` may stand `d` from it.
function _aeAimFits(key, d) { return _aeClampDist(d, key) === d; }
// Before a zoom by `factor`: the aim begun (going in, at a body that is not the view's own) or moved to `toward`, and the view handed to whichever of the two
// bodies it now belongs to: the aimed one once it is near the middle, or sooner where the other's view goes no closer (its nearest stop is not the end of the
// way to its moon). The picture is the same either side of the change; the planets' lines fade, not cut.
function _aeAimZoom(factor, toward) {
  var a = _aeAim(), p = _ae.pan;
  if (toward && factor < 1 && toward !== (a ? a.b : _ae.target)) {   // (going out, the way back is the one that was come by, wherever the fingers are)
    if (a && _ae.target !== a.b) _aeAimAt(a, toward);   // on the way to one body: the way bends to the other
    else {
      a = { home: _ae.target, b: toward, s: 1, r: !a && p && p.t === _ae.target ? _aeScale(p.v, _aePanWeight()) : [0, 0, 0], wide: _ae.preset === 'planets', up: a };
      _ae.pan = { t: _ae.target, v: [0, 0, 0], aim: a };
    }
  }
  if (!a) return;
  var want = _ae.dist * factor, L = _aeAimLook(a), B = _aeBodyPos(a.b), home = _aeAimFits(a.home, want);
  var near = !!L && !!B && _aeLen(_aeSub(L, B)) <= AE_AIM_NEAR * want;
  var t = (near || !home) && _aeAimFits(a.b, want) ? a.b : home ? a.home : _ae.target;
  if (t === _ae.target) return;
  _ae.orbitFly = { from: _ae.target, to: t, endAt: performance.now() };
  _ae.target = _ae.pan.t = t;
  _ae.preset = t === a.home && a.wide ? 'planets' : null;
  if (_ae.pinch) _ae.pinch.handed = true;
}
// After a zoom by `f` (new distance over old): the aim carried along by its law; back where it began, it is gone (and the one it began from goes on).
function _aeAimScaled(f) {
  var a = _aeAim();
  if (!a || !(f > 0) || f === 1) return;
  var g = Math.pow(f, AE_AIM_PULL), s = Math.min(1, a.s * g);
  a.r = _aeScale(a.r, f < 1 ? g : a.s < 1 ? (1 - s) / (1 - a.s) : 0);
  a.s = s;
  if (s <= 1 - AE_AIM_DONE || _ae.target !== a.home) return;
  if (a.up) _ae.pan.aim = a.up; else _ae.pan = null;
}
// The wheel is aimed at the body by the cursor, chosen again only once the cursor has moved (the body drifts from under a still one as it closes).
var _aeWheelAim = null;
function _aeAimWheel(e) {
  var w = _aeWheelAim, r = e.target.getBoundingClientRect();
  if (!w || w.x !== e.clientX || w.y !== e.clientY || !_aeAim()) w = _aeWheelAim = { x: e.clientX, y: e.clientY, b: _aeAimPick(e.clientX - r.left, e.clientY - r.top) };
  return w.b;
}
// A drag that lifts the hero Moon into the view: while the Moon travels from the disc's place to the view's it only travels (a turn
// on top of that read as the Moon sliding about, not turning), the finger's turn is held, and once it has arrived it turns in
// place, caught up over a few frames, not in one jump.
var AE_HAND_CATCHUP = 0.3, AE_HAND_CATCHUP_END_RAD = 0.002;   // the share of the held turn made each frame; below this much left, all of it
function _aeTurnBy(dAz, dEl) {
  _aeLetGo();
  var h = _ae.hand;
  if (h && h.dir > 0 && !h.orrery) {
    var held = h.held || (h.held = { az: 0, el: 0 });
    held.az += dAz; held.el += dEl;
    _aeRedraw();
    return;
  }
  _ae.fly = null;
  _ae.az += dAz;
  _ae.el_ = _aeClamp(_ae.el_ + dEl, -AE_MAX_ELEVATION, AE_MAX_ELEVATION);
  if (h) { h.daz += dAz; h.del += dEl; }   // mid-swap out: the turn is the Moon's at both ends of the way
  _aeRedraw();
}
// Held arrow keys (W A S D where they are no way in) turn the view like a drag, eased, by the clock. _ae.keyTurn = { held, vx, vy }.
function _aeKeyHeld(on, key) {
  var k = _ae.keyTurn || (_ae.keyTurn = { held: {}, vx: 0, vy: 0 });
  if (on) k.held[key] = true; else delete k.held[key];
}
function _aeKeysLetGo() { if (_ae && _ae.keyTurn) _ae.keyTurn.held = {}; }
function _aeTurnKey(e) { return AE_KEY_ARROWS[e.key] ? e.key : AE_KEY_WASD[(e.key || '').toLowerCase()]; }
function _aeStepKeyTurn(dt) {
  var k = _ae.keyTurn;
  if (!k) return false;
  if (_ae.ship || _ae.site || _ae.stand || _ae.spin) { k.vx = k.vy = 0; k.held = {}; return false; }
  var tx = 0, ty = 0, step = Math.min(dt, 100);
  Object.keys(k.held).forEach(function (n) { var a = AE_KEY_ARROWS[n]; tx += a[0]; ty += a[1]; });
  var f = 1 - Math.exp(-step / AE_KEY_EASE_MS);
  k.vx += (tx - k.vx) * f; k.vy += (ty - k.vy) * f;
  if (!tx && !ty && Math.abs(k.vx) + Math.abs(k.vy) < 0.01) { k.vx = k.vy = 0; return false; }
  var rate = AE_KEY_TURN_RATE * Math.min(1, _aeDragK() / AE_DRAG_RAD_PER_PX) * step / 1000;
  var turn = _aeDragTurn(k.vx, k.vy, _ae.roll, rate, _ae.el_, AE_KEY_TURN_RATE * step / 1000);
  _ae.coast = null;
  _aeTurnBy(turn.daz, turn.del);
  return true;
}
// One frame of the held turn being made; true while some is left.
function _aeStepCatchUp() {
  var c = _ae.catchUp;
  if (!c) return false;
  var last = Math.abs(c.az) + Math.abs(c.el) < AE_HAND_CATCHUP_END_RAD, az = last ? c.az : c.az * AE_HAND_CATCHUP, el = last ? c.el : c.el * AE_HAND_CATCHUP;
  c.az -= az; c.el -= el;
  if (last) _ae.catchUp = null;
  _aeTurnBy(az, el);
  return !last;
}
// A drag that began on the hero disc (almanac.js), carried on into the view.
function _aeHandDrag(dx, dy) {
  if (!_aeIsOpen || !_ae.gl) { _aeWaitDrag(dx, dy); return; }
  _aeDragBy(dx, dy);
}
// The view is not up yet (its parts are still being made): the disc is a picture, with nothing to turn, so it stays where it
// is (breathing, alm-moon-waking) and the drag so far is kept, to turn the Moon by once the view lifts it. It never slides
// under the finger: that read as the Moon being pushed across the page, not turned.
var _aeWaitDragPx = null;
function _aeWaitDrag(dx, dy) {
  if (_ae && _ae.failed) return;   // no view is coming (no WebGL here): nothing to keep the drag for
  var p = _aeWaitDragPx || (_aeWaitDragPx = { x: 0, y: 0 });
  p.x += dx; p.y += dy;
}
// The disc is let go (before the view lifts it, which reads where it stands); returns the drag kept, if any.
function _aeWaitDragRelease() {
  var p = _aeWaitDragPx;
  _aeWaitDragPx = null;
  return p;
}
// A finger's move, in screen pixels (right, down), as the camera's turn: the
// surface under the finger goes with it, so a drag turns the view
// in the direction the finger went and can be aimed on purpose.
// The screen is turned from celestial north by the view's roll (on the Moon,
// its tilt in the observer's sky), so the move is first turned back into the
// north-up frame the azimuth and elevation live in; then right is west of
// the camera (the globe turns right) and down is up (the globe turns down).
// Away from the equator a turn in azimuth runs round a smaller circle, so it
// is that much larger for the same move; with `cap` (radians a pixel) never
// larger than that. A hand's drag, a held key and a glide all pass the calm
// rate: looking down a pole, where following the finger would ask for many
// turns in a short move, the view turns as calmly as it tilts, wherever on
// the screen the finger is. A pinch's hold passes none: it solves for the
// exact place.
function _aeDragTurn(dx, dy, rollDeg, k, el, cap) {
  var r = _aeRad(rollDeg || 0), c = Math.cos(r), s = Math.sin(r);
  var nx = dx * c + dy * s, ny = dy * c - dx * s;
  var circle = Math.max(Math.cos(el || 0), Math.cos(AE_MAX_ELEVATION));
  var kAz = k / circle;
  return { daz: -nx * (cap > 0 ? Math.min(kAz, cap) : kAz), del: ny * k };
}
// Radians of turn per pixel that keep the point under the finger under it:
// a turn of a moves the near surface R*a across, seen from D - R away with a
// focal length of f pixels, so a = px * (D - R) / (R * f). Null where there is
// nothing to measure by.
function _aeFollowRadPerPx(dist, surface, focalPx) {
  if (!(focalPx > 0) || !(surface > 0)) return null;
  return Math.max(0, dist - surface) / (surface * focalPx);
}
// A drag's own rate: the following one close in, and from farther out, where a
// small disc (or the whole solar system) would spin wildly, the calm rate.
function _aeDragRadPerPx(dist, surface, focalPx) {
  var k = _aeFollowRadPerPx(dist, surface, focalPx);
  return k == null ? AE_DRAG_RAD_PER_PX : Math.min(AE_DRAG_RAD_PER_PX, k);
}
// The tangent of half a field of view (degrees), and a camera's pixels per radian at the view's height.
function _aeTanHalf(fovDeg) { return Math.tan(_aeRad(fovDeg) / 2); }
function _aePxPerRad(cam) { return _ae.h / 2 / _aeTanHalf(cam.fov); }
function _aeFocalPx() {
  var cam = _ae.gl && _ae.gl.camera;
  return cam && _ae.h ? _aePxPerRad(cam) : 0;
}
function _aeDragK() { return _aeDragRadPerPx(_ae.dist, AE_TARGETS[_ae.target].surface, _aeFocalPx()); }
function _aeFollowK() { var k = _aeFollowRadPerPx(_ae.dist, AE_TARGETS[_ae.target].surface, _aeFocalPx()); return k == null ? AE_DRAG_RAD_PER_PX : k; }
function _aeDragBy(dx, dy) {
  var turn = _aeDragTurn(dx, dy, _ae.roll, _aeDragK(), _ae.el_, AE_DRAG_RAD_PER_PX);
  _aeTurnBy(turn.daz, turn.del);
}
// A turn let go while the finger was moving glides on and eases out (_ae.coast = { vx, vy }, the finger's pixels a second). The glide is the same
// drag carried on, so it keeps the drag's rates and limits; it never starts faster than AE_COAST_MAX_DEG_S, and a touch, a zoom, a key or a
// flight ends it at once. `trail` is the drag's last moves ([{ t, x, y }], oldest first); `now` the moment the finger lifted.
var AE_COAST_HALF_MS = 200;      // the glide is half as fast every this long
var AE_COAST_MAX_DEG_S = 90;     // it never starts faster than this (the hardest flick glides about 26 degrees in all)
var AE_COAST_END_DEG_S = 3;      // and under this it has stopped (within a second of the hardest flick)
var AE_COAST_MIN_PX_S = 60;      // a finger slower than this as it lifts was placing the view, not throwing it
var AE_COAST_SAMPLE_MS = 100;    // the finger's speed is read over its last this long
var AE_COAST_REST_MS = 80;       // still for this long before lifting: no glide
var AE_COAST_STEP_MS = 50;       // the longest one frame's glide counts for (a stalled frame is not a jump)
function _aeCoastFrom(trail, now) {
  if (!trail || trail.length < 2 || _aeReduceMotion()) return null;
  var a = trail[0], b = trail[trail.length - 1], ms = b.t - a.t;
  if (!(ms > 0) || now - b.t > AE_COAST_REST_MS) return null;
  var vx = (b.x - a.x) / ms * 1000, vy = (b.y - a.y) / ms * 1000, v = Math.hypot(vx, vy);
  if (v < AE_COAST_MIN_PX_S) return null;
  var f = Math.min(1, _aeRad(AE_COAST_MAX_DEG_S) / (Math.max(_aeDragK(), 1e-12) * v));
  return { vx: vx * f, vy: vy * f };
}
// A drag's move kept for its speed: only the last AE_COAST_SAMPLE_MS of them.
function _aeTrailAdd(drag, t, x, y) {
  var tr = drag.trail || (drag.trail = []);
  tr.push({ t: t, x: x, y: y });
  while (tr.length > 2 && t - tr[0].t > AE_COAST_SAMPLE_MS) tr.shift();
}
function _aeCoastAllowed() { return !(_ae.fly || _ae.stand || _ae.spin || _ae.hand || _ae.ship || _ae.site || _ae.mission || _ae.drag || _ae.pinch); }
// One frame of the glide; true while it still moves.
function _aeStepCoast(dt) {
  var c = _ae.coast;
  if (!c) return false;
  if (!_aeCoastAllowed()) { _ae.coast = null; return false; }
  var step = Math.min(dt, AE_COAST_STEP_MS), k = _aeDragK();
  if (Math.hypot(c.vx, c.vy) * k < _aeRad(AE_COAST_END_DEG_S)) { _ae.coast = null; return false; }
  var turn = _aeDragTurn(c.vx * step / 1000, c.vy * step / 1000, _ae.roll, k, _ae.el_, AE_DRAG_RAD_PER_PX), slow = Math.pow(0.5, step / AE_COAST_HALF_MS);
  _aeTurnBy(turn.daz, turn.del);
  c.vx *= slow; c.vy *= slow;
  return true;
}
// Take over a drag that began on the hero disc, once the view is up: the
// pointer is captured by this canvas and becomes its own drag, so the same
// finger keeps turning the Moon however the page under it is hidden or
// redrawn (WebKit ends a capture held by an element that stops being drawn).
// False while the view is not open yet (the disc forwards the drag till then).
function _aeAdoptPointer(id, x, y) {
  var canvas = _aeById('ae-canvas');
  if (!_aeIsOpen || !_ae.gl || !canvas) return false;
  try { canvas.setPointerCapture(id); } catch (e) { return false; }
  _ae.pointers[id] = { x: x, y: y };
  _ae.drag = { x: x, y: y, x0: x, y0: y, moved: true };
  canvas.classList.add('ae-dragging');
  return true;
}
// Two fingers `span` px apart: the zoom is the one their spread since the pinch began asks for, not the product of each
// move's, so the order a frame's touches arrive in cannot change where it ends (a step clamped at the nearest the view
// goes, then the other finger's step out by its full ratio, ended a spreading pinch farther than it began). Mid-flight
// (the flight sets the distance) the step's own ratio rescales the flight, as before.
function _aePinchZoom(p, span) {
  var k = p.span0 / span;
  if (_ae.stand) {
    var st = _ae.stand;
    if (p.zoom0 != null && st.zoom > 0) _aeStandZoom(p.zoom0 * k / st.zoom); else _aeStandZoom(p.span / span);
  } else if (_ae.fly || !(_ae.dist > 0)) _aeZoomBy(p.span / span);
  else {
    // (Aimed, this view's stops are not the end: out past the far one is the way back to the body the aim began on, in past the near one the way on to the aimed one.)
    var before = _ae.dist, want = p.dist0 * k, a = _aeAim();
    _aeZoomBy((a && (want > before || _ae.target !== a.b) ? want : _aeClampDist(want)) / before, p.aim);
    _aeZoomPast(p.span / span, before);
  }   // (held at the stop the zoom asked is 1: the fingers' own step is what goes on down)
}
// A pinch that starts on the body looked at holds the ground under the fingers: the point of the body under their midpoint stays under it, and the height over the
// surface (not the distance from the middle) goes as the spread, so a place a finger is on stays under that finger the whole gesture. Close in, scaling the distance
// from the middle closed the height far faster than the fingers did (a jump in), and the zoom was about the picture's middle, so the place slid away from them.
var AE_PINCH_FIX_STEPS = 4;   // rounds of the turn that brings the held point back under the midpoint (each closes most of what is left)
var AE_PINCH_SPAN_STEPS = 3;  // rounds of the height that puts the two fingers' places their spread apart (the drawn size goes as one over the height, near enough)
// Where the ray through a pixel of the picture (canvas pixels) meets the sphere of `r` round `c`, or null.
function _aeRayHit(x, y, c, r) {
  var S = _ae.gl, cam = S.camera, v = new S.THREE.Vector3(x / _ae.w * 2 - 1, 1 - y / _ae.h * 2, 0.5).unproject(cam);
  var o = _aeXyz(cam.position), d = _aeNorm([v.x - o[0], v.y - o[1], v.z - o[2]]), oc = _aeSub(o, c);
  var b = _aeDot(oc, d), q = b * b - (_aeDot(oc, oc) - r * r);
  if (q < 0) return null;
  var t = -b - Math.sqrt(q);
  return t > 0 ? _aeAdd(o, _aeScale(d, t)) : null;
}
// The pinch's hold on the body: the points under each finger at its start (from the body's middle), or null when one is off the body (it zooms and slides as before).
function _aePinchHold(a, b) {
  if (_ae.fly || _ae.stand || _ae.spin || _ae.hand || !_ae.gl || !AE_TARGETS[_ae.target] || _ae.target === 'iss' || _ae.target === 'sun' || _ae.preset === 'planets' || _aeIsCraft(_ae.target)) return null;   // (a craft is slid across, the Sun and the Planets view zoomed, not held)
  var c = _aeTargetPos(), R = AE_TARGETS[_ae.target].surface, ha = _aeRayHit(a[0], a[1], c, R), hb = _aeRayHit(b[0], b[1], c, R);
  return ha && hb ? { a: _aeSub(ha, c), b: _aeSub(hb, c) } : null;
}
// The view turned until the fingers' two places stand either side of the midpoint again (their own midpoint on it: in a slanting view the place under the
// midpoint is not halfway between them), and turned about the line of sight until the line between them lies as the fingers' does (a turn of the view
// slants that line); answers how far apart they are drawn (px), or 0.
function _aePinchTurnTo(p, mx, my, ang) {
  var cam = _ae.gl.camera, sa, sb;
  for (var i = 0; i <= AE_PINCH_FIX_STEPS; i++) {
    _aePlaceCamera(); cam.updateMatrixWorld(true);
    var c = _aeTargetPos();
    sa = _aeProject(_aeAdd(c, p.hold.a)); sb = _aeProject(_aeAdd(c, p.hold.b));
    if (!sa || !sb || i === AE_PINCH_FIX_STEPS) break;
    var turn = _aeDragTurn(mx - (sa.x + sb.x) / 2, my - (sa.y + sb.y) / 2, _ae.roll, _aeFollowK(), _ae.el_), off = ang - Math.atan2(sb.y - sa.y, sb.x - sa.x);
    _ae.twist = (_ae.twist || 0) + _aeDeg(Math.atan2(Math.sin(off), Math.cos(off)));
    _ae.az += turn.daz;
    _ae.el_ = _aeClamp(_ae.el_ + turn.del, -AE_MAX_ELEVATION, AE_MAX_ELEVATION);
  }
  return sa && sb ? Math.hypot(sa.x - sb.x, sa.y - sb.y) : 0;
}
// One move of a held pinch: the height until the fingers' places stand their spread apart, the view turned each time to keep the midpoint's place under it.
function _aePinchHeld(p, span, mx, my, ang) {
  var R = AE_TARGETS[_ae.target].surface;
  if (_ae.preset !== 'planets') _ae.preset = null;
  for (var k = 0; k < AE_PINCH_SPAN_STEPS; k++) {
    var apart = _aePinchTurnTo(p, mx, my, ang);
    if (!(apart > 0)) break;
    var d = _aeClampDist(R + (_ae.dist - R) * apart / span), was = _ae.dist;
    if (Math.abs(d - was) < 1e-12) break;
    _ae.dist = d;
    _aeAimScaled(d / was);
  }
  _aePinchTurnTo(p, mx, my, ang);
  _aeMarkViews();
  _aeRedraw();
}
// Every finger forgotten: a mode change under a live touch can leave none to lift it. (Not the two whose own pinch handed the view from one body to
// another, _aeAimZoom: that change of mode is theirs, and they go on.)
function _aeInputReset() {
  if (_ae.pinch && _ae.pinch.handed) { _ae.pinch.handed = false; return; }
  _ae.pointers = {}; _ae.drag = null; _ae.pinch = null; _ae.coast = null;
  var c = _aeById('ae-canvas');
  if (c) c.classList.remove('ae-dragging');
}
// The canvas's own listeners: bound again to the fresh canvas that replaces
// one whose context was given back (_aeDisposeGl).
function _aeBindCanvas(canvas) {
  if (typeof ZimiCap !== 'undefined') ZimiCap.watchContext(canvas, _aeContextLost);   // a context taken away: rebuilt, or the plain line
  // A press on a name in the picture is the globe's: the names take no pointer at all (AE_SCENE_TAPS: pointer-events none), so every
  // touch lands on the canvas, the one element that holds its pointers. Rerouting a press that landed on a label (a synthetic pointerdown and
  // a capture moved to the canvas) worked with a mouse and Chromium's touch but not on an iPhone, where a touch stays with the element it
  // started on: the drag never reached the globe. A tap (no movement past AE_TAP_SLOP_PX) is the name's under the finger (_aeSceneTapAt); Enter on
  // a focused name still clicks it.
  canvas.addEventListener('pointerdown', function (e) {
    _aeLetGo();
    var caught = !!_ae.coast;   // a touch on a gliding view stops it where it is, and is not a tap on what it lands on
    _ae.coast = null;
    if (_ae.stand && typeof _aeStandWalkDown === 'function' && _aeStandWalkDown(e)) { canvas.setPointerCapture(e.pointerId); return; }   // on foot the left thumb is a stick
    // A touch that only puts a sheet away (its outside-tap handler runs first) does not put the controls away too.
    _ae.tapBare = _aeBareAllowed() && performance.now() - (_ae.sheetShutAt || -Infinity) > AE_SHEET_SHUT_MS;
    if (_ae.setOpen) _aeShowSettings(false);   // a touch on the globe puts the panel away
    if (_ae.spin) return;                       // side by side: nothing to turn
    _aeHideHint();                              // and the hint has done its job
    canvas.setPointerCapture(e.pointerId);
    Object.keys(_ae.pointers).forEach(function (id) { if (!canvas.hasPointerCapture(+id)) delete _ae.pointers[id]; });   // a finger the canvas no longer holds is gone, not a ghost second finger
    _ae.pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
    var ids = Object.keys(_ae.pointers);
    if (ids.length === 1) {
      // A right or shift drag with a mouse slides the view as two fingers do (never a tap).
      var slide = e.pointerType === 'mouse' && (e.button === 2 || e.shiftKey);
      _ae.drag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, moved: slide || caught, pan: slide, tag: _aeSceneTapAt(e.clientX, e.clientY) };
      if (_ae.drag.tag) _ae.drag.lm = _ae.drag.tag._aeLm || null;   // the place the label named as it was pressed (the labels are a pool, renamed as the globe turns)
    } else if (ids.length === 2) {
      var a = _ae.pointers[ids[0]], b = _ae.pointers[ids[1]];
      var span0 = Math.hypot(a.x - b.x, a.y - b.y);
      var cr = canvas.getBoundingClientRect();
      _ae.pinch = { span: span0, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2, span0: span0, dist0: _ae.dist, zoom0: _ae.stand ? _ae.stand.zoom : null, ang: Math.atan2(b.y - a.y, b.x - a.x), turned: 0,
        left: cr.left, top: cr.top, hold: _aePinchHold([a.x - cr.left, a.y - cr.top], [b.x - cr.left, b.y - cr.top]) };
      var aim = _aeAim();
      if (!_ae.pinch.hold) _ae.pinch.aim = _aeAimPick(_ae.pinch.mx - cr.left, _ae.pinch.my - cr.top);
      else if (aim && aim.b !== _ae.target) _aeAimAt(aim, _ae.target);   // both fingers on the body in view: it is the one meant
      _ae.drag = null;
    }
    canvas.classList.add('ae-dragging');
    _aeKick();
  });
  canvas.addEventListener('pointermove', function (e) {
    if (_ae.stand && typeof _aeStandWalkMove === 'function' && _aeStandWalkMove(e)) return;
    if (!_ae.pointers[e.pointerId]) { if (!_ae.spin) _aeHover(e); return; }
    _ae.pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
    var ids = Object.keys(_ae.pointers);
    if (_ae.pinch && ids.length >= 2) {
      var a = _ae.pointers[ids[0]], b = _ae.pointers[ids[1]];
      var span = Math.hypot(a.x - b.x, a.y - b.y), P = _ae.pinch;
      // Held on a body an aim came to, and pulled out to that body's far stop: the hold lets go, and the same fingers go on out the way the aim came in.
      if (P.hold && span < P.span && _aeAim() && _ae.dist >= AE_TARGETS[_ae.target].max) { P.hold = null; P.span0 = span; P.dist0 = _ae.dist; }
      if (P.hold && !_ae.fly && span > 0) {   // on the body: the ground under the fingers stays under them (their turn too: the picture turns with them, no dead zone)
        var heldFrom = _ae.dist;
        _aePinchHeld(P, span, (a.x + b.x) / 2 - P.left, (a.y + b.y) / 2 - P.top, Math.atan2(b.y - a.y, b.x - a.x));
        if (P.span > 0) _aeZoomPast(P.span / span, heldFrom);   // spread on at the closest stop: the same push down to the ground as an unheld pinch's
        P.span = span; P.mx = (a.x + b.x) / 2; P.my = (a.y + b.y) / 2;
        return;
      }
      if (span > 0 && _ae.pinch.span > 0) _aePinchZoom(_ae.pinch, span);
      if (!_ae.pinch) return;   // the zoom pulled the Planets view out onto the orrery: the view, and its pinch, are gone
      _ae.pinch.span = span;
      // The midpoint slides the view, whether or not the fingers also spread or close; not mid-flight, where a zoom
      // lets the flight finish (a pan would end it where it stands).
      var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      if (!_ae.fly && !_ae.stand) _aePanBy(mx - _ae.pinch.mx, my - _ae.pinch.my);
      _ae.pinch.mx = mx; _ae.pinch.my = my;
      _aeTwist(_ae.pinch, Math.atan2(b.y - a.y, b.x - a.x));
    } else if (_ae.drag) {
      var dx = e.clientX - _ae.drag.x, dy = e.clientY - _ae.drag.y;
      _ae.drag.x = e.clientX; _ae.drag.y = e.clientY;
      if (Math.hypot(e.clientX - _ae.drag.x0, e.clientY - _ae.drag.y0) > AE_TAP_SLOP_PX) _ae.drag.moved = true;
      if (_ae.stand) _aeStandLook(dx, dy);   // on the ground a drag turns the head
      else if (_ae.drag.pan) _aePanBy(dx, dy);
      else { _aeDragBy(dx, dy); _aeTrailAdd(_ae.drag, performance.now(), e.clientX, e.clientY); }
    }
  });
  canvas.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  function end(e) {
    if (typeof _aeStandWalkEnd === 'function' && _aeStandWalkEnd(e)) return;
    if (!_ae.pointers[e.pointerId]) return;
    delete _ae.pointers[e.pointerId];
    var left = Object.keys(_ae.pointers).length;
    if (left < 2) _ae.pinch = null;
    if (left === 0) canvas.classList.remove('ae-dragging');
    var tapped = _ae.drag && !_ae.drag.moved && left === 0 && e.type === 'pointerup' ? _ae.drag : null;
    var thrown = _ae.drag && _ae.drag.moved && left === 0 && e.type === 'pointerup' ? _ae.drag.trail : null;
    if (left === 0) _ae.drag = null;   // (let go before the tap acts: a tap that throws leaves nothing held)
    if (thrown && _aeCoastAllowed()) { _ae.coast = _aeCoastFrom(thrown, performance.now()); if (_ae.coast) _aeKick(); }
    if (tapped) {
      var r = canvas.getBoundingClientRect();
      if (tapped.lm) _aeLmTap(tapped.lm.b, tapped.lm.row);   // a tap on a name is that name's, as it was when the finger came down
      else if (tapped.tag) tapped.tag.click();
      else _aeTap(e.clientX - r.left, e.clientY - r.top);
    }
    if (left === 1) {
      var p = _ae.pointers[Object.keys(_ae.pointers)[0]];
      _ae.drag = { x: p.x, y: p.y, x0: p.x, y0: p.y, moved: true };
    }
  }
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('lostpointercapture', end);   // a capture ended without a pointerup (iOS, when what is under the finger stops being drawn): that finger is up
  canvas.addEventListener('wheel', function (e) {
    _aeLetGo();
    e.preventDefault();
    if (_ae.stand) _aeStandZoom(Math.exp(e.deltaY * AE_WHEEL_ZOOM));
    else if (!_ae.spin) _aeZoomBy(Math.exp(e.deltaY * AE_WHEEL_ZOOM), _aeAimWheel(e));
  }, { passive: false });
}
function _aeRimPressKey() {
  var b = _aeById('ae-rim'), st = b && !b.hidden && b._st;
  if (!st || st.kind !== 'enter') return false;
  _aeRimPress('ae-rim');
  return true;
}
// Space puts the controls away or brings them back from anywhere in the view (the canvas need not have been clicked), except in a
// field, or on a button, link or menu that has focus (they keep their own Space).
var AE_OWN_SPACE = 'input,textarea,select,button,a,summary,[contenteditable],[role=button],[role=switch],[role=checkbox],[role=radio],[role=menuitem],[role=option]';
function _aeSpaceKey(e) {
  if ((e.key !== 'h' && e.key !== 'H') || !_aeIsOpen || e.ctrlKey || e.metaKey || e.altKey) return;   // H hides the controls (Space is the vehicles': jump, hop, rise)
  var t = e.target;
  if (t && t.closest && t.closest(AE_OWN_SPACE)) return;
  e.preventDefault();
  e.stopPropagation();
  _aeBare(!_aeBareOn());
}
// Time from the keyboard, anywhere in the view: ] faster and [ slower, a stop of the slider at a time (through real time and backwards), K pause or
// play, N back to now. Said in the slider's tooltip and once, the first time the capsule opens on a machine with a keyboard.
var AE_TIME_KEYS = { ']': 'up', '[': 'down', k: 'pause', K: 'pause', n: 'now', N: 'now' }, AE_TIME_KEYS_SEEN = 'zimi_time_keys_seen';
function _aeTimeStep(dir) {
  var S = ALM_RATE_STOPS, pos = _almRate === 0 ? ALM_RATE_REAL : _almPosOfRate(_almRate);
  var i = _aeClamp(dir > 0 ? Math.floor(pos + 1e-6) + 1 : Math.ceil(pos - 1e-6) - 1, 0, S.length - 1);
  _almClockSetRate(i === ALM_RATE_REAL ? 1 : S[i]);
}
// A movement key pressed again within AE_DOUBLE_TAP_MS of being let go and held is at its fastest (a double tap and hold of W is full speed): the
// walk's run, the rover's push further, the UFO's boost, for as long as it is held. Every mover's key handler asks _aeMaxNote on a press and
// tells _aeMaxLetGo on a release; the movers read _aeMaxOn.
var AE_DOUBLE_TAP_MS = 350, _aeLetGoAt = {}, _aeMaxKeys = {};
function _aeMaxNote(e) {
  var k = (e.key || '').toLowerCase();
  if (!e.repeat && _aeLetGoAt[k] !== undefined && performance.now() - _aeLetGoAt[k] < AE_DOUBLE_TAP_MS) _aeMaxKeys[k] = true;
  return !!_aeMaxKeys[k];
}
function _aeMaxLetGo(e) { var k = (e.key || '').toLowerCase(); delete _aeMaxKeys[k]; _aeLetGoAt[k] = performance.now(); }
function _aeMaxOn() { for (var k in _aeMaxKeys) return true; return false; }
function _aeMaxClear() { _aeMaxKeys = {}; _aeLetGoAt = {}; }
// Whether a key goes to a field the person is typing in. Only a text field that is on the screen keeps its keys: a slider, a checkbox or a button
// that was clicked last (or a text field left hidden behind a closed sheet) must not swallow W A S D.
var AE_TEXT_INPUT_TYPES = /^(text|search|number|email|url|password|tel|date|datetime-local|time|month|week)$/;
function _aeTyping(t) {
  if (!t) return false;
  if (t.isContentEditable || t.tagName === 'SELECT') return true;
  if (t.tagName !== 'INPUT' && t.tagName !== 'TEXTAREA') return false;
  if (t.tagName === 'INPUT' && !AE_TEXT_INPUT_TYPES.test(t.type)) return false;
  return !!(t.getClientRects && t.getClientRects().length);
}
function _aeTimeKey(e) {
  var act = AE_TIME_KEYS[e.key], t = e.target;
  if (!act || !_aeIsOpen || e.ctrlKey || e.metaKey || e.altKey || _ae.mission || typeof _almClockSetRate !== 'function') return;   // (a mission's clock is its own bar's)
  if (_aeTyping(t)) return;
  e.preventDefault(); e.stopPropagation();
  if (act === 'up' || act === 'down') _aeTimeStep(act === 'up' ? 1 : -1);
  else if (act === 'pause') { if (_almRate === 0) _almClockSetRate(_ae.keyRate || 1); else { _ae.keyRate = _almRate; _almClockSetRate(0); } }   // a stop, and play again at the rate it had
  else _aeNow();
}
// The first time the capsule opens where there is a keyboard and a pointer, one line says the keys: in the capsule's own note
// line, under the time it is about, not in the view's caption slot (which floats over the world, apart from the clock).
function _aeTimeKeysOnce() {
  if (!(window.matchMedia && matchMedia('(hover:hover) and (pointer:fine)').matches) || _rawGet(AE_TIME_KEYS_SEEN) || typeof _almClockNote !== 'function') return;
  try { localStorage.setItem(AE_TIME_KEYS_SEEN, '1'); } catch (e) {}
  _almClockNote(_aeT('alm_time_keys'));
}
function _aeBindKeys() {
  document.addEventListener('keyup', function (e) { var k = _aeTurnKey(e); if (k && _ae && _ae.keyTurn) _aeKeyHeld(false, k); }, true);
  _aeOnFocusLost(_aeKeysLetGo);
  document.addEventListener('keydown', _aeSpaceKey, true);
  document.addEventListener('keydown', _aeTimeKey, true);
  _ae.el.addEventListener('keydown', function (e) {
    _aeLetGo();
    // Escape shuts the gear's panel first, then leaves this view only; the
    // Almanac underneath stays open.
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (_aeFullOn()) { _aeFullExit(); return; }
      if (_ae.site) { _aeSiteRise(); return; }
      if (_ae.info) { _aeCloseInfo(true); return; }
      if (_ae.setOpen) { _aeShowSettings(false); _aeById('ae-gear').focus({ preventScroll: true }); return; }
      var lv = _aeRimState();
      if (lv && lv.kind === 'leave' && !(_ae.stand || _ae.standPending)) { lv.run(); return; }   // one level back out of a mode that registered
      if (!(_ae.stand || _ae.standPending || _ae.spin)) _ae.closedByKey = true;
      _aeBack();
      return;
    }
    if (e.target !== _aeById('ae-canvas') || _ae.spin) return;   // side by side has no camera to move
    if (_ae.stand) { if (_aeStandKey(e)) e.preventDefault(); return; }
    if (/^[wasd]$/i.test(e.key) && !(e.ctrlKey || e.metaKey || e.altKey) && !_aeIsCraft(_ae.target) && _aeRimPressKey()) { e.preventDefault(); return; }   // W A S D while just looking: the rim button's way in (at a spacecraft's model they orbit it, as they turn a world)
    var handled = true, held = !(e.ctrlKey || e.metaKey || e.altKey || _ae.ship || _ae.site) && _aeTurnKey(e);
    // An arrow (or a letter with no way in to give) turns the globe as a drag that way on the screen would, for as long as it is held.
    if (held) { _aeKeyHeld(true, held); _aeRedraw(); }
    else if (e.key === '+' || e.key === '=') _aeZoomBy(1 / AE_KEY_ZOOM);
    else if (e.key === '-' || e.key === '_') _aeZoomBy(AE_KEY_ZOOM);
    else handled = false;
    if (handled) e.preventDefault();
  });
}

