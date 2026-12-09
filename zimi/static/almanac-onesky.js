// ── Almanac: one sky ──
// The live sky card, Look and Stand here are three windows on one thing: a body, a place, a height, an instant and a way of
// facing. This file is what they share, small enough to load with the sky:
//   the definition    { body, lat, lon, heightM, tMs, heading, pitch, fov }   (degrees; heading from north clockwise; tMs in ms)
//   the photometry    _osSkyState(def): the Sun's and the Moon's places and light, how bright the sky is and so the exposure and
//                     the faintest star (almanac-skygl.js's own functions, called once, here)
//   the sky's objects _osSkySource(src): satellites, trains, rockets, plumes register once and every window draws them
// almanac-oneair.js puts the card's atmosphere into Stand here's Earth; almanac-sky.js paints the objects on the card.

var OS_BODY_EARTH = 'earth';
var OS_DEFAULT_FOV_DEG = 70;
var OS_ASK_EVERY_MS = 1000;     // a source with an `ask` is asked about this often (never overlapping itself)
var OS_ASK_JUMP_MS = 4000;      // ... and at once when the displayed instant moved this far from the one it was asked about
var OS_STATE_CACHE_MS = 1000;   // the photometry is worked out again when the instant has moved this much (or the place has)

// The way a view faces when nothing has said: toward the Sun's side of the sky, south in the northern hemisphere and north in the southern.
// The card, Look and Stand here all start here (almanac-stand.js takes it when it is opened with no heading).
function _osDefaultHeading(lat) {
  var face = typeof _momFacing === 'function' ? _momFacing() : null;   // at a Starlink Moment: toward the train (almanac-moments.js)
  return face !== null ? face : lat >= 0 ? 180 : 0;
}

// How high a view looks when nothing has said (degrees): the fallback, or the Moment's pitch (a launch's climb, an eclipse's body).
function _osDefaultPitch(fallback) {
  var p = typeof _momPitch === 'function' ? _momPitch() : null;
  return p !== null ? p : fallback;
}

// The one definition: whatever a caller leaves out takes the plainest value (Earth, the ground, now, facing north and level).
function _osDef(o) {
  o = o || {};
  var n = function (v, d) { return isFinite(v) && v !== null ? Number(v) : d; };
  return { body: o.body || OS_BODY_EARTH, lat: n(o.lat, 0), lon: n(o.lon, 0), heightM: n(o.heightM, 0), tMs: n(o.tMs != null ? o.tMs : o.ms, Date.now()),
    heading: ((n(o.heading, 0) % 360) + 360) % 360, pitch: Math.max(-90, Math.min(90, n(o.pitch, 0))), fov: n(o.fov, OS_DEFAULT_FOV_DEG) };
}

// ── The photometry ──
// The light of the Earth's sky at a place and an instant: the sky scene's own ephemeris, brightness and light numbers
// (almanac-sky.js _skyFrame, _skyBrightness, _skyLightParams) and the shaders' values for them (almanac-skygl.js
// _sgLightValues). {eph, moonData, now, p: light parameters, lv: lux/exposure/glow, lm: faintest star, lum}.
var _osStateCache = null;
function _osSkyState(def) {
  var c = _osStateCache;
  if (c && c.lat === def.lat && c.lon === def.lon && Math.abs(c.t - def.tMs) < OS_STATE_CACHE_MS && c.dial === _skySetting('dial')) return c.state;
  var now = new Date(def.tMs), f = _skyFrame(now, def.lat, def.lon);
  var s = { eph: f.eph, moonData: f.moonData, now: now, lat: def.lat, lon: def.lon };
  _skyBrightness(s);
  var p = _skyLightParams(s);
  var state = { eph: s.eph, moonData: s.moonData, now: now, p: p, lv: _sgLightValues(p), lm: s.lm, lum: s.lum, obsc: s.obsc, sunShare: s.sunShare, skyShare: s.skyShare, moonShare: s.moonShare };
  _osStateCache = { lat: def.lat, lon: def.lon, t: def.tMs, dial: p.dial, state: state };
  return state;
}

function _osMulberry(a) {
  return function () {
    a = (a + 0x6D2B79F5) | 0;
    var t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// The card's and Look's canvas pixel ratio: the device's own, always. The card is cheap (the 3D view's cap, and the governor's steps for the
// 3D scenes, are not the card's to take): only the lowest level (skyQuality 0, a plain machine) lowers it, to the 3D view's cap.
function _osDpr() {
  var d = window.devicePixelRatio || 1;
  if (typeof ZimiCap !== 'undefined' && ZimiCap && typeof ZimiCap.get === 'function' && typeof ZimiCap.dprCap === 'function' && ZimiCap.get('skyQuality') === 0) {
    var c = ZimiCap.dprCap('earth');
    if (c > 0) d = Math.min(d, c);
  }
  return d;
}
// A drawn frame, for the governor that steps quality down when frames run long.
function _osFrame(now) { if (typeof ZimiCap !== 'undefined' && ZimiCap && typeof ZimiCap.frame === 'function') ZimiCap.frame('sky', now); }
// When the governor steps, or the person changes the setting, the card draws again with the new level (once; ZimiCap may arrive late or never).
var _osCapListening = false;
function _osCapListen() {
  if (_osCapListening || typeof ZimiCap === 'undefined' || !ZimiCap || typeof ZimiCap.on !== 'function') return;
  _osCapListening = true;
  ZimiCap.on(function (evt) {
    var st = typeof _skyState !== 'undefined' ? _skyState : null;
    if (st) { st.baseDirty = true; if (typeof _skyKick === 'function') _skyKick(); }
    if (typeof _ae !== 'undefined' && _ae && _ae.stand) { _ae.stand.dirty = true; _ae.dirty = true; }
  });
}

// ── An eclipse of the Sun ──
// What a window needs to draw one: how much of the Sun's disc the Moon covers (the card's own two-circle overlap), where each stands and
// how big each is, and the corona's strength (it comes out in the last tenth before totality). The light it takes from the sky is already
// in _osSkyState (sunShare, the lux and the exposure); this is for the discs.
var OS_CORONA_FROM = 0.9;
function _osEclipse(def) {
  var S = _osSkyState(def), e = S.eph;
  return { obsc: S.obsc, sunShare: S.sunShare, sunAz: e.sun.az, sunAlt: e.sun.alt, moonAz: e.moon.azimuth, moonAlt: e.moon.altitude,
    sunSemiDeg: SKY_SUN_SEMI_DEG, moonSemiDeg: _skyMoonSemi(S.now, e.moon.altitude),
    corona: S.obsc > OS_CORONA_FROM ? Math.pow((S.obsc - OS_CORONA_FROM) / (1 - OS_CORONA_FROM), 3) : 0 };
}

// ── The sky's objects ──
// One registry for what things put in the sky (satellites, trains, rockets, plumes): the card paints them, Stand here draws them.
// A source is either
//     { ask(lat, lon, tMs) -> Promise | answer,   about once a second, never overlapping itself, off the main thread if it likes
//       at(answer, tMs) -> [object] }             at every picture: move things by their rates, drop what has set (cheap, no I/O)
// or, for what is cheap to work out anywhere, a plain function  fn(body, lat, lon, tMs) -> [object]  at every picture.
// An object is
//     { az, el,           degrees: azimuth from north clockwise, elevation over the horizon
//       mag,              apparent magnitude (smaller is brighter; a plume may be -6 or less)
//       kind,             'sat' | 'train' | 'rocket' | 'plume' | 'gps': a point, a point with its trail, a large soft glow, a ring
//       rgb,              optional [r, g, b] 0..1 (white by default)
//       trail,            optional path behind it, [{az, el, mag?}, ...] (or [[az, el], ...]); a point's own mag dims the tail there
//       name }            optional: what a tap on it says
// Only the Earth has any: another body's sky asks for none.
var _osSources = [];
var _osPlace = null;   // the last place objects were asked for: { lat, lon }
function _osSkySource(src) {
  var entry = typeof src === 'function' ? { fn: src } : { ask: src.ask, at: src.at, answer: null, pending: false, askedAt: 0, askedMs: 0, askedPlace: '' };
  _osSources.push(entry);
  _osChanged();
  return function () {
    var k = _osSources.indexOf(entry);
    if (k >= 0) _osSources.splice(k, 1);
    _osChanged();
  };
}
var _osListeners = [];
// Whoever draws the sky asks to be told when the set of sources, or an answer, changes (a window repaints).
function _osOnChange(fn) { _osListeners.push(fn); return function () { var k = _osListeners.indexOf(fn); if (k >= 0) _osListeners.splice(k, 1); }; }
function _osChanged() { _osListeners.slice().forEach(function (fn) { try { fn(); } catch (e) { /* a window that is gone */ } }); }
function _osAskAll(lat, lon, tMs) {
  var now = performance.now(), place = lat.toFixed(4) + ',' + lon.toFixed(4);
  _osSources.forEach(function (e) {
    if (!e.ask || e.pending) return;
    var stale = now - e.askedAt >= OS_ASK_EVERY_MS || Math.abs(tMs - e.askedMs) > OS_ASK_JUMP_MS || e.askedPlace !== place;
    if (!stale) return;
    e.pending = true; e.askedAt = now; e.askedMs = tMs; e.askedPlace = place;
    var done = function (a) { e.answer = a; e.pending = false; _osChanged(); };
    try { Promise.resolve(e.ask(lat, lon, tMs)).then(done, function () { e.pending = false; }); } catch (x) { e.pending = false; }
  });
}
// The objects for a body, a place and an instant: asks what needs asking, moves what has been answered. [] when there are none.
function _osObjects(body, lat, lon, tMs) {
  if (body !== OS_BODY_EARTH || !_osSources.length) return [];
  _osPlace = { lat: lat, lon: lon };
  _osAskAll(lat, lon, tMs);
  var list = [];
  _osSources.forEach(function (e) {
    try {
      var r = e.fn ? e.fn(body, lat, lon, tMs) : (e.at && e.answer ? e.at(e.answer, tMs) : null);
      if (r && r.length) for (var i = 0; i < r.length; i++) list.push(r[i]);
    } catch (x) { /* a source that fails draws nothing */ }
  });
  return list;
}
function _osHasSources() { return _osSources.length > 0; }

// ── Whether the 3D view can run here ──
// Stand here, There and then's ground and Look's way down all need the 3D view, which needs WebGL2. The answer is asked for when a person taps
// (or after the card's first picture), never before it: a context costs. A page whose 3D view has found it cannot run says so itself.
var _osGl2 = null, _osButtonsSynced = false;
function _os3DAvailable() {
  if (typeof window.openAlmanacEarth === 'function' && window.openAlmanacEarth.unsupported) return false;
  if (_osGl2 === null) {
    try { _osGl2 = !!document.createElement('canvas').getContext('webgl2'); } catch (e) { _osGl2 = false; }
  }
  return _osGl2;
}
// The buttons that lead to the ground are not shown where it cannot be drawn.
function _osSync3DButtons() {
  var ok = _os3DAvailable();
  Array.prototype.forEach.call(document.querySelectorAll('.alm-sky-stand, #look-stand, .alm-sky-open3d'), function (b) { b.hidden = !ok; });
}

// ── The card to Stand here, and back ──
// The card's place, instant and facing, as the hand-off Stand here takes (almanac-stand.js _aeStandOpen).
function _osHandoffFrom(def, back) {
  return { body: def.body, lat: def.lat, lon: def.lon, ms: def.tMs, heading: def.heading, pitch: def.pitch, back: back };
}

// The card's definition: the Almanac's place, the instant it shows (the time machine's, or now) and the way the panorama faces.
var OS_CARD_PITCH_DEG = 8;   // the card's horizon sits low in the picture: Stand here looks a little over it
function _osCardDef() {
  var s = typeof _skyState !== 'undefined' ? _skyState : null;
  if (!s || !isFinite(s.lat) || !isFinite(s.lon)) return null;
  return _osDef({ lat: s.lat, lon: s.lon, tMs: _skyLive() ? Date.now() : s.nowTime, heading: s.center, pitch: OS_CARD_PITCH_DEG });
}
// "Stand here" on the card: the 3D view's ground at the Almanac's place, at the same instant, facing the same way; its Back returns the
// page as it was (the scroll, the card painting again).
function _osStandHere() {
  var def = _osCardDef();
  if (!def) return Promise.resolve(false);
  var y = window.pageYOffset || 0, still = _osStill();
  return _osStandOpen(def, function () { window.scrollTo(0, y); if (typeof _skyResume === 'function' && typeof _skyState !== 'undefined' && _skyState) _skyResume(); }, still ? { direct: true, still: still } : null)
    .then(function (ok) { if (!ok && still) still.remove(); return ok; });
}
// The card's picture held over the 3D view while it opens, so the page never shows a globe, and the move is one picture becoming the next:
// it grows out of the card to fill the screen (the page dissolving behind it), its horizon about where the ground's will stand, and keeps
// moving in a little while the ground is made; when Stand's first live ground picture is drawn (h.firstFrame), or after OS_STILL_MAX_MS if
// that never comes, it goes on in to the ground's own scale and horizon as it fades, so the two line up. What lies under the card's horizon
// (its sea, its sand) goes first, so the ground comes up under a sky still the card's; then the sky fades. Its own compositor animations:
// the page's work while the 3D view loads does not stop them. Look's picture already fills the screen: it is held as it is and fades.
var OS_STILL_MAX_SIDE_PX = 2800, OS_STILL_MAX_MS = 6000, OS_STILL_FADE_MS = 600, OS_STILL_GROUND_FADE_MS = 180, OS_STILL_GROW_MS = 420;
var OS_STILL_HORIZON_SHARE = 0.58;   // where the ground view's horizon falls on a phone at the card's pitch, as a share of the height
var OS_STILL_DRIFT = 1.4;            // how much further in the held picture moves while the ground is made: slow, but seen to move
var OS_STILL_EASE = 'cubic-bezier(0.4, 0, 0.2, 1)', OS_STILL_DRIFT_EASE = 'cubic-bezier(0.2, 0.3, 0.6, 1)';   // (the drift moves from its first moment, and slows as the wait grows long)
var OS_STILL_SKY_FEATHER = 0.01;     // the sky's own layer ends this share of the card's height under its horizon, softly
var OS_STILL_LAYER = 'position:absolute;inset:0;width:100%;height:100%';
function _osStill(canvas) {
  var s = typeof _skyState !== 'undefined' ? _skyState : null, src = canvas || (s && s.canvas);
  if (!src || !src.isConnected || !src.width || !src.height) return null;
  try {
    var r = src.getBoundingClientRect(), W = window.innerWidth, H = window.innerHeight;
    if (!(r.width > 0 && r.height > 0)) return null;
    var el = document.createElement('canvas'), q = Math.min(1, OS_STILL_MAX_SIDE_PX / Math.max(src.width, src.height)), g = el.getContext('2d');
    el.width = Math.round(src.width * q); el.height = Math.round(src.height * q);
    g.drawImage(src, 0, 0, el.width, el.height);
    el.className = 'os-still'; el.style.cssText = OS_STILL_LAYER;
    var wrap = document.createElement('div'), back = document.createElement('div'), pic = document.createElement('div');
    wrap.className = 'os-still-wrap'; wrap.setAttribute('aria-hidden', 'true');
    wrap.style.cssText = 'position:fixed;inset:0;overflow:hidden;z-index:10040;pointer-events:none';
    back.style.cssText = 'position:absolute;inset:0';
    pic.className = 'os-still-pic';
    pic.style.cssText = 'position:absolute;left:' + r.left + 'px;top:' + r.top + 'px;width:' + r.width + 'px;height:' + r.height + 'px;transform-origin:0 0';
    // Where the card's centre (its heading) and its horizon stand within its picture, CSS px, and its scale (CSS px a degree across).
    var card = !canvas && s && s.W && s.span ? { cx: r.width / 2, hy: _skyYh(s) / s.H * r.height, ppd: r.width / s.span } : null;
    var sky = card ? _osStillSky(el, card.hy / r.height) : null;
    pic.appendChild(el); if (sky) pic.appendChild(sky);
    wrap.appendChild(back); wrap.appendChild(pic);
    document.body.appendChild(wrap);
    var hold = card ? { k: Math.max(W / r.width, H * OS_STILL_HORIZON_SHARE / card.hy), y: H * OS_STILL_HORIZON_SHARE } : { k: Math.max(W / r.width, H / r.height), y: H / 2 };
    var at = card || { cx: r.width / 2, hy: r.height / 2 };
    back.style.background = _osStillFoot(g, el.width, el.height, (hold.y + hold.k * (r.height - at.hy)) / H);   // below the card's foot: its ground's colour
    wrap._os = { pic: pic, el: el, sky: sky, back: back, r: r, at: at, card: card, hold: hold };
    if (!_osStillMoves() || !pic.animate) { pic.style.transform = _osStillTransform(wrap._os, hold.k, hold.y); return wrap; }
    var grow = OS_STILL_GROW_MS / (OS_STILL_GROW_MS + OS_STILL_MAX_MS);
    back.animate([{ opacity: 0 }, { opacity: 1 }], { duration: OS_STILL_GROW_MS, easing: OS_STILL_EASE, fill: 'forwards' });
    wrap._os.move = pic.animate([
      { transform: _osStillTransform(wrap._os, 1, null), easing: OS_STILL_EASE },
      { transform: _osStillTransform(wrap._os, hold.k, hold.y), offset: grow, easing: OS_STILL_DRIFT_EASE },
      { transform: _osStillTransform(wrap._os, hold.k * OS_STILL_DRIFT, hold.y) }
    ], { duration: OS_STILL_GROW_MS + OS_STILL_MAX_MS, fill: 'forwards' });
    return wrap;
  } catch (e) { return null; }
}
// The picture's sky alone, a layer over the whole one: everything under the horizon (at `share` of the height) cleared, with a soft edge.
function _osStillSky(el, share) {
  var c = document.createElement('canvas'), g = c.getContext('2d'), y = share * el.height, f = OS_STILL_SKY_FEATHER * el.height;
  c.width = el.width; c.height = el.height; c.className = 'os-still-sky'; c.style.cssText = OS_STILL_LAYER;
  g.drawImage(el, 0, 0);
  var grad = g.createLinearGradient(0, y, 0, y + f);
  grad.addColorStop(0, 'rgba(0,0,0,0)'); grad.addColorStop(1, '#000');
  g.globalCompositeOperation = 'destination-out';
  g.fillStyle = grad; g.fillRect(0, y, c.width, c.height - y);
  return c;
}
function _osStillMoves() { return !(typeof _almReduceMotion === 'function' && _almReduceMotion()); }
// The picture scaled by k about the card's centre and horizon, that point put at the screen's centre and height y (null: where it is on the card).
function _osStillTransform(o, k, y) {
  var W = window.innerWidth, tx = W / 2 - o.r.left - k * o.at.cx, ty = y == null ? 0 : y - o.r.top - k * o.at.hy;
  if (y == null) tx = 0;
  return 'translate(' + tx.toFixed(2) + 'px,' + ty.toFixed(2) + 'px) scale(' + k.toFixed(4) + ')';
}
// What fills the screen under the card's foot once the card has grown: the average colour of its bottom row from where the foot stands
// (`from`, a share of the screen's height), darkening toward the screen's foot as near ground does, soon.
var OS_STILL_FOOT_DARK = 0.55, OS_STILL_FOOT_FALL = 0.15;
function _osStillFoot(g, w, h, from) {
  try {
    var d = g.getImageData(0, h - 1, w, 1).data, c = [0, 0, 0];
    for (var i = 0; i < d.length; i += 4) { c[0] += d[i]; c[1] += d[i + 1]; c[2] += d[i + 2]; }
    var n = d.length / 4, rgb = function (k) { return 'rgb(' + c.map(function (v) { return Math.round(v / n * k); }).join(',') + ')'; };
    var at = Math.min(1, Math.max(0, from));
    return 'linear-gradient(' + rgb(1) + ' ' + Math.round(at * 100) + '%,' + rgb(OS_STILL_FOOT_DARK) + ' ' + Math.round(Math.min(1, at + OS_STILL_FOOT_FALL) * 100) + '%)';
  } catch (e) { return '#000'; }
}
// Where the ground view's picture puts the card's horizon and at what scale: the 3D canvas's lens and Stand's pitch (null before it is up).
function _osStillGround(o) {
  var st = typeof _ae !== 'undefined' && _ae ? _ae.stand : null, cv = st && _ae.gl && _ae.gl.renderer && _ae.gl.renderer.domElement;
  if (!o.card || !cv || typeof _aeStandFov !== 'function' || typeof st.pitch !== 'number') return null;
  var b = cv.getBoundingClientRect(), f = b.height / 2 / Math.tan(_aeStandFov() / 2);
  if (!(f > 0)) return null;
  return { k: f * DEG_TO_RAD / o.card.ppd, y: b.top + b.height / 2 + f * Math.tan(st.pitch) };
}
function _osStillFade(el, ms) {
  return el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, easing: 'ease-in-out', fill: 'forwards' });
}
function _osStillRelease(wrap) {
  if (!wrap || !wrap.isConnected) return;
  var o = wrap._os, done = function () { wrap.remove(); };
  setTimeout(done, OS_STILL_FADE_MS + 150);
  if (!o || !wrap.animate) { done(); return; }
  var to = _osStillMoves() ? _osStillGround(o) : null, split = !!(to && o.sky);
  // Lined up with the ground: what is under the horizon goes first and the sky after it; otherwise the whole picture fades as one.
  _osStillFade(o.back, split ? OS_STILL_GROUND_FADE_MS : OS_STILL_FADE_MS);
  _osStillFade(o.el, split ? OS_STILL_GROUND_FADE_MS : OS_STILL_FADE_MS);
  if (o.sky) _osStillFade(o.sky, OS_STILL_FADE_MS).onfinish = done;
  if (!to) return;
  var now = getComputedStyle(o.pic).transform;   // from wherever the held picture has got to
  if (o.move) o.move.cancel();
  o.pic.animate([{ transform: now === 'none' ? _osStillTransform(o, o.hold.k, o.hold.y) : now }, { transform: _osStillTransform(o, to.k, to.y) }],
    { duration: OS_STILL_FADE_MS, easing: OS_STILL_EASE, fill: 'forwards' });
}
// Stand here at a definition (the 3D view's files load on the first ask), then `back` when its own way back is taken.
function _osStandOpen(def, back, opts) {
  if (!_os3DAvailable()) return Promise.resolve(false);
  if (typeof _aeStandOpen !== 'function' && typeof _almLoadEarth !== 'function') return Promise.resolve(false);
  // A picture growing out of the card grows first: the 3D view's files and its opening are work the page would stop that move for, and
  // the view opening behind a picture still the card's size would cut the page away.
  var grown = new Promise(function (res) { setTimeout(res, opts && opts.still && _osStillMoves() ? OS_STILL_GROW_MS : 0); });
  var ready = grown.then(function () { return typeof _aeStandOpen === 'function' ? null : _almLoadEarth().then(function () { return _aeStandReady(); }); });
  var h = _osHandoffFrom(def, back);
  _osNightLoad();   // Stand's sky needs the place's dial too
  if (opts && opts.direct) {
    h.direct = true;
    h.firstFrame = new Promise(function (res) { h._firstFrame = res; });
    Promise.race([h.firstFrame, new Promise(function (res) { setTimeout(res, OS_STILL_MAX_MS); })]).then(function () { _osStillRelease(opts.still); });
  }
  return ready.then(function () { return _aeStandOpen(h); }).catch(function () { return false; });
}

// Look's way down to the ground: the same place, instant and facing, and the phone still turning the view if it was (Stand here reads the
// phone through the same sensors, and the person's choice is the one Look kept); its way back opens Look again where it was.
var OS_LOOK_BACK_MS = 700;   // the longest Look waits for the browser's step back before it opens anyway
var OS_MOTION_KEY = 'zimi_ae_stand_motion';   // almanac-standlook.js AE_MOTION_KEY: whether the phone turns the ground view
function _osStandFromLook() {
  var S = typeof _look !== 'undefined' ? _look : null;
  if (!S) return Promise.resolve(false);
  var place = S.place, view = S.view, sensing = S.mode === 'sensor', ms = typeof _almFocusInstant === 'function' ? _almFocusInstant().getTime() : Date.now();
  var lookCv = document.querySelector('.look-wrap canvas'), still = _osStill(lookCv);   // Look's own picture, held over the view as the card's is
  _lookClose();
  if (sensing) { try { localStorage.setItem(OS_MOTION_KEY, '1'); } catch (e) { /* private window */ } }
  var def = _osDef({ lat: place.lat, lon: place.lon, tMs: ms, heading: view.az, pitch: Math.max(0, view.alt) });
  // Closing the 3D view takes the browser a step back; Look opens after that step has landed, or its own would be taken back with it.
  return _osStandOpen(def, function () {
    var done = false, open = function () {
      if (done) return;
      done = true;
      if (typeof _lookOpen === 'function') _lookOpen({ lat: place.lat, lon: place.lon, name: place.name });
    }, onPop = function () { window.removeEventListener('popstate', onPop); setTimeout(open, 0); };
    window.addEventListener('popstate', onPop);
    setTimeout(function () { window.removeEventListener('popstate', onPop); open(); }, OS_LOOK_BACK_MS);
  }, still ? { direct: true, still: still } : null).then(function (ok) { if (!ok && still) still.remove(); return ok; });
}

// ── The place's own night ──
// The light-pollution dial's starting point, from a one-degree night-lights grid (zimi/static/earth/nightlights-v1.bin, 5.8 KB, from the Black
// Marble: scripts/build_nightlights.py): a city under its glow, a desert under none. The person's own choice of dial wins (almanac-sky.js).
var OS_NIGHT_URL = _almAsset('/static/earth/nightlights-v1.bin'), OS_NIGHT_MAGIC = 'ZNLT', OS_NIGHT_HEADER = 10, OS_NIGHT_MAX_DIAL = 1;
var _osPlaceDial = null, _osNight = null, _osNightLoading = false;
function _osNightParse(buf) {
  if (!buf || buf.byteLength < OS_NIGHT_HEADER) return null;
  var u8 = new Uint8Array(buf), v = new DataView(buf);
  if (String.fromCharCode(u8[0], u8[1], u8[2], u8[3]) !== OS_NIGHT_MAGIC || u8[4] !== 1) return null;
  var w = v.getUint16(6, true), h = v.getUint16(8, true), n = w * h, cells = new Uint8Array(n), k = 0, pos = OS_NIGHT_HEADER;
  while (k < n && pos + 1 < buf.byteLength) {
    var len = u8[pos + 1];
    if (!len || k + len > n) return null;
    cells.fill(u8[pos], k, k + len);
    k += len; pos += 2;
  }
  return k === n ? { w: w, h: h, cells: cells } : null;
}
// The dial for a place (0 a dark site to 1 a city), or null while the grid is not in.
function _osNightDial(lat, lon) {
  var g = _osNight;
  if (!g || !isFinite(lat) || !isFinite(lon)) return null;
  var x = Math.min(g.w - 1, Math.max(0, Math.floor((((lon + 180) % 360) + 360) % 360 / 360 * g.w))), y = Math.min(g.h - 1, Math.max(0, Math.floor((90 - lat) / 180 * g.h)));
  return Math.min(OS_NIGHT_MAX_DIAL, g.cells[y * g.w + x] / 255);
}
function _osNightLoad() {
  if (_osNight || _osNightLoading) return;
  _osNightLoading = true;
  fetch(OS_NIGHT_URL).then(function (r) { if (!r.ok) throw new Error('night'); return r.arrayBuffer(); }).then(function (b) {
    _osNight = _osNightParse(b);
    var st = typeof _skyState !== 'undefined' ? _skyState : null;
    if (st) _osSetPlaceDial(st);
  }).catch(function () { /* the dial stays where it was */ });
}
// The place's dial into effect (and remembered with the place), repainting the sky if it moved.
function _osSetPlaceDial(s) {
  var d = _osNightDial(s.lat, s.lon);
  if (d === null || d === _osPlaceDial) return;
  _osPlaceDial = d;
  if (s.land) _osLandRemember(_osLandKey(s), s.land);
  if (s.eph && typeof _skyBrightness === 'function') _skyBrightness(s);
  s.baseDirty = true;
  if (typeof _skyKick === 'function') _skyKick();
}

// ── What the card stands on ──
// The foreground of the live sky is the place's own land (almanac-skyland.js, from the one grid: almanac-oneland.js). Until the grid is in
// it is a plain horizon, never the palms; the grid and the painter load after the card's first picture, and the answer for a place is
// kept (a place is the same land next time) so a return visit paints it at once.
var OS_LAND_KEY = 'zimi_sky_land', OS_LAND_SRCS = [_almAsset('/static/almanac-oneland.js'), _almAsset('/static/almanac-skyland.js')];
var _osLandLoading = false, _osLandFailed = false;
function _osLandKey(s) { return Math.floor(s.lat) + ',' + Math.floor(s.lon); }
function _osLandRemembered(key) {
  try { var r = JSON.parse(localStorage.getItem(OS_LAND_KEY)); return r && r.k === key ? r : null; } catch (e) { return null; }
}
function _osLandRemember(key, land) {
  try { localStorage.setItem(OS_LAND_KEY, JSON.stringify({ k: key, cls: land.cls, coast: land.coast, rgb: land.rgb, dial: _osPlaceDial })); } catch (e) { /* private window */ }
}
// The scene to draw: 'plain' | 'beach' | a land class ('broadleaf', 'conifer', 'grass', 'desert', 'snow', 'tundra').
function _osCardScene(s) {
  if (s.hosted) return 'beach';   // Look's own sphere keeps what it had
  if (!_osButtonsSynced) { _osButtonsSynced = true; if (typeof requestIdleCallback === 'function') requestIdleCallback(_osSync3DButtons, { timeout: 3000 }); else setTimeout(_osSync3DButtons, 1500); }
  if (_skySetting('skin') === 'beach') return 'beach';   // the beach wherever the person is, chosen
  return _osPlaceScene(s);
}
// The place's own scene, whatever scene is chosen: what the Local card says and wears.
function _osPlaceScene(s) {
  var key = _osLandKey(s);
  if (s.landKey !== key) {
    s.landKey = key; s.land = _osLandRemembered(key);
    if (s.land && typeof s.land.dial === 'number') _osPlaceDial = s.land.dial;   // a return visit starts at the place's own dial
    if (_osNight) _osSetPlaceDial(s);
  }
  if (!s.land) { _osLandKick(s, key); return 'plain'; }
  // The sea where the grid says sea or a coast, except where ice or tundra holds the shore: that is an ice shore, not a beach.
  return s.land.cls === 'sea' || (s.land.coast && s.land.cls !== 'snow' && s.land.cls !== 'tundra') ? 'beach' : s.land.cls;
}
function _osLandKick(s, key) {
  if (_osLandLoading || _osLandFailed || typeof _loadScript !== 'function') return;
  _osLandLoading = true;
  var go = function () {
    _osSync3DButtons();
    _osNightLoad();
    _osCapListen();
    Promise.all(OS_LAND_SRCS.map(function (src) { return _loadScript(src); })).then(function (ok) {
      if (!ok.every(Boolean) || typeof _osLandCoverLoad !== 'function') return false;
      return _osLandCoverLoad();
    }).then(function (ok) {
      _osLandLoading = false;
      if (!ok) _osLandFailed = true;   // the plain horizon stays; not retried every picture
      var st = typeof _skyState !== 'undefined' ? _skyState : null;
      if (!ok || !st || _osLandKey(st) !== key) return;
      st.land = _osLandCover(st.lat, st.lon);
      if (st.land) _osLandRemember(key, st.land);
      st.baseDirty = true;
      if (typeof _skyKick === 'function') _skyKick();
    });
  };
  // Only once the card has been scrolled into view (the page opening, or the 3D view opening from the Almanac, does not pay for it), then after
  // the card's picture and the page's own work, when the person is not touching the screen.
  var later = function () { if (typeof requestIdleCallback === 'function') requestIdleCallback(go, { timeout: 2500 }); else setTimeout(go, 400); };
  var cv = s && s.canvas;
  if (!cv || typeof IntersectionObserver !== 'function') { later(); return; }
  var io = new IntersectionObserver(function (es) {
    if (!es.some(function (e) { return e.isIntersecting; })) return;
    io.disconnect();
    later();
  });
  io.observe(cv);
}

// ── The objects on the card ──
// What _osObjects holds for the place, drawn on the sky's canvas (the panorama or a lens): a point's glow by its magnitude, its trail
// fading by the magnitude of each step, a rocket's plume as a soft glow, the GPS satellites as rings. Hidden when the sky is brighter
// than the object, as the stars are; named beside the first of each name, and each one a tap target (s.bodies).
var OS_POINT_R_PX = [1.4, 3.4], OS_POINT_ALPHA = [0.6, 1], OS_POINT_MAG_SPAN = 6;   // a point's radius (CSS px) and opacity, faint to bright
var OS_PLUME_R_PX = 9, OS_PLUME_ALPHA = 0.35, OS_TRAIL_ALPHA = 0.7, OS_TRAIL_PX = 1.4;
var OS_LABEL_PX = 11, OS_LABEL_GAP_PX = 6, OS_RING_PX = 4, OS_GPS_RGB = [140, 215, 255];
var OS_DEFAULT_RGB = [255, 250, 235];
function _osRgb255(o) { return o.rgb ? o.rgb.map(function (c) { return Math.round(c * 255); }) : OS_DEFAULT_RGB; }
function _osPaintObjects(ctx, s) {
  if (!_osHasSources() || !s.eph) return;
  var ms = _skyLive() ? Date.now() : s.nowTime, list = _osObjects(OS_BODY_EARTH, s.lat, s.lon, ms), dpr = s.dpr, drawn = false, named = {};
  list.forEach(function (o) {
    var mag = o.mag === undefined ? 3 : o.mag;
    if (o.kind !== 'gps' && o.kind !== 'plume' && s.lm - mag <= 0) return;
    var p = _skyScreen(s, o.az, o.el, 4);
    if (!p.visible) return;
    var rgb = _osRgb255(o), near = _skyClamp(1 - mag / OS_POINT_MAG_SPAN, 0.25, 1), x = p.x, y = p.y;
    if (o.kind === 'gps') {
      ctx.strokeStyle = _skyRgb(OS_GPS_RGB, 0.85); ctx.lineWidth = 1.2 * dpr;
      ctx.beginPath(); ctx.arc(x, y, OS_RING_PX * dpr, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = _skyRgb(OS_GPS_RGB, 0.9); ctx.font = (10 * dpr) + 'px sans-serif';
      ctx.fillText(String(o.name || '').replace(/^GPS\s*/, ''), x + 7 * dpr, y + 3 * dpr);
      drawn = true;
      return;
    }
    if (o.trail && o.trail.length) {
      var px = x, py = y;
      ctx.lineCap = 'round';
      for (var k = 0; k < o.trail.length; k++) {
        var q = o.trail[k], qaz = q.az !== undefined ? q.az : q[0], qel = q.el !== undefined ? q.el : q[1], qm = q.mag !== undefined ? q.mag : mag;
        var qp = _skyScreen(s, qaz, qel, 0);
        if (Math.abs(qp.x - px) > s.W / 2) break;   // across the panorama's seam
        ctx.strokeStyle = _skyRgb(rgb, OS_TRAIL_ALPHA * near * Math.pow(10, -0.4 * Math.max(0, qm - mag)));
        ctx.lineWidth = dpr * OS_TRAIL_PX * (1 - 0.6 * k / o.trail.length);
        ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(qp.x, qp.y); ctx.stroke();
        px = qp.x; py = qp.y;
      }
    }
    if (o.kind === 'plume') _skyLight(ctx, x, y, OS_PLUME_R_PX * dpr, rgb, OS_PLUME_ALPHA);
    else _skyLight(ctx, x, y, _skyLerp(OS_POINT_R_PX[0], OS_POINT_R_PX[1], near) * dpr, rgb, _skyLerp(OS_POINT_ALPHA[0], OS_POINT_ALPHA[1], near));
    if (o.name && !named[o.name]) {
      named[o.name] = true;
      ctx.fillStyle = 'rgba(255,250,235,.8)'; ctx.font = (OS_LABEL_PX * dpr) + 'px sans-serif';
      var lw = ctx.measureText(o.name).width, lx = x + OS_LABEL_GAP_PX * dpr, edge = OS_LABEL_GAP_PX * dpr;
      if (lx + lw > ctx.canvas.width - edge) lx = x - OS_LABEL_GAP_PX * dpr - lw;   // a label that would run off the picture goes to the object's other side
      ctx.fillText(o.name, Math.max(edge, lx), y - OS_LABEL_GAP_PX * dpr);
    }
    if (s.bodies && o.kind !== 'plume') s.bodies.push({ type: o.kind === 'rocket' ? 'rocket' : 'sat', named: true, name: o.name || '', x: x / dpr, y: y / dpr, r: 5, alt: o.el, az: o.az, km: o.km || 0 });
    drawn = true;
  });
  if (drawn) s.issUp = true;   // the sky repaints twice a second while one is up (its ISS timer)
}
// An answer that came in, or a source that came or went, is a reason for the card to paint again.
_osOnChange(function () { if (typeof _skyKick === 'function' && typeof _skyState !== 'undefined' && _skyState) _skyKick(); });
