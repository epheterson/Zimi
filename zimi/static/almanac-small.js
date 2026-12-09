// ── Almanac: small bodies of the 3D view ──
// Point clouds of the near-Earth asteroids, the Jupiter Trojans and the Kuiper belt, and seven periodic comets with tails. A lazy
// file of its own (loaded by almanac-minor.js once the view looks at the planets), so the view's own file stays within its size
// budget. Every orbit here was fetched once at build time (scripts/build_small_bodies.py, JPL's Small-Body Database and
// Horizons) and shipped as data; nothing is asked of the network when the view runs.
//
// Clouds: earth/small-<name>-v1.bin, six 16-bit osculating elements a body at one epoch (the belt's format, asteroids-v1.bin),
// moved along each ellipse to the shown date by Kepler's laws and placed through the same squeeze the planets use. A layer is a
// switch kept with the person; the Kuiper belt is off until asked for.
//
// Comets: osculating elements at the same epoch (SMC_FIT), two-body motion from there. The orbits are the comets' own, so Halley
// (e 0.968) and Encke (e 0.847) need a Kepler solver that does not stall at high eccentricity: the Almanac's one solver (_solveKepler,
// almanac.js) starts Newton's method at E = pi, where the function is convex for 0 < M <= pi, so every step lands on the right of
// the root and the iteration never overshoots.
// Tails are two things drawn as glowing points on the view's point shader (no new shader):
//   ion tail   straight away from the Sun (the solar wind carries the ions along the radius), a length that grows as the comet
//              nears the Sun;
//   dust tail  the track of dust of one fixed radiation-pressure ratio (a syndyne): grains released earlier fall behind and are
//              pushed outward by the Sun's light, so the tail curves back along the orbit. Each grain's drift from the comet is
//              the sum over the way back of (time since release) x (outward push, beta mu / r^2) x (step): the double
//              integral of that push along the comet's own path.
// Both are nothing beyond SMC_ACTIVE_AU, grow towards the Sun and are never brighter than the orbits' own lines.
// The nucleus is drawn as the Almanac draws a dwarf planet (almanac-minor.js): a sphere of its real size, a name to tap, a facts
// sheet. Sizes are JPL's published diameters, spins published light-curve and spacecraft periods, each with its source.

/* SMALL_COMETS_BEGIN */
var SMC_FIT = {
 "borrelly": {
  "a": 3.608858,
  "des": "19P/Borrelly",
  "e": 0.637519011,
  "epoch": 2461200.5,
  "i": 29.3055495,
  "om": 74.2150541,
  "q": 1.308142431,
  "tp": 2462117.09086,
  "w": 352.0190623
 },
 "churyumov": {
  "a": 3.458886,
  "des": "67P/Churyumov-Gerasimenko",
  "e": 0.649561941,
  "epoch": 2461200.5,
  "i": 3.8664234,
  "om": 36.293625,
  "q": 1.212125269,
  "tp": 2461870.996466,
  "w": 22.2354257
 },
 "encke": {
  "a": 2.21782,
  "des": "2P/Encke",
  "e": 0.847297454,
  "epoch": 2461200.5,
  "i": 11.347738,
  "om": 334.0189075,
  "q": 0.338666687,
  "tp": 2461446.731353,
  "w": 187.2847258
 },
 "halley": {
  "a": 17.859077,
  "des": "1P/Halley",
  "e": 0.968020346,
  "epoch": 2461200.5,
  "i": 162.1787514,
  "om": 59.3603341,
  "q": 0.571127109,
  "tp": 2474043.952637,
  "w": 112.2600251
 },
 "hartley2": {
  "a": 3.476479,
  "des": "103P/Hartley 2",
  "e": 0.693146805,
  "epoch": 2461200.5,
  "i": 13.600634,
  "om": 219.7638614,
  "q": 1.066768584,
  "tp": 2460229.653087,
  "w": 181.3352009
 },
 "tempel1": {
  "a": 3.303736,
  "des": "9P/Tempel 1",
  "e": 0.465878909,
  "epoch": 2461200.5,
  "i": 10.4923331,
  "om": 66.8997114,
  "q": 1.76459485,
  "tp": 2461812.827976,
  "w": 184.5524011
 },
 "wirtanen": {
  "a": 3.093054,
  "des": "46P/Wirtanen",
  "e": 0.658497275,
  "epoch": 2461200.5,
  "i": 11.7477083,
  "om": 82.1664599,
  "q": 1.056286443,
  "tp": 2460449.550821,
  "w": 356.3646937
 }
};
/* SMALL_COMETS_END */

var SMS_KEY = SK.ALM_SMALL;
function _smsUrl(key) { return _almAsset('/static/earth/small-' + key + '-v1.bin'); }
var SMS_HEADER = 16, SMS_Q = 65535;
var SMS_PER_FRAME = 1200;                 // cloud bodies placed a frame (a Kepler solve each), shared by the layers
var SMS_GAUSS_K = 0.01720209895;          // radians a day at 1 AU (Kepler's third law)
// color, alpha, px: faint like the belt's dust; days: a layer is placed again when the shown date has moved this far.
var SMS_CLOUDS = [
  { key: 'neo', color: [0.98, 0.74, 0.5], alpha: 0.18, px: 1.0, days: 1, on: true },
  { key: 'trojans', color: [0.7, 0.8, 0.98], alpha: 0.22, px: 1.3, days: 5, on: true },
  { key: 'kuiper', color: [0.58, 0.72, 0.95], alpha: 0.3, px: 1.3, days: 20, on: false }
];
var SMS_LAYERS = SMS_CLOUDS.map(function (c) { return c.key; }).concat('comets');
var SMS_COMETS_DEFAULT_ON = true;

// ── The layers: which are on, kept with the person ──
// The key holds the layers that are on, comma-separated; nothing stored means each layer's own default.
function _smsOnList() {
  var raw = _rawGet(SMS_KEY);
  if (raw !== null) return raw.split(',');
  return SMS_CLOUDS.filter(function (c) { return c.on; }).map(function (c) { return c.key; }).concat(SMS_COMETS_DEFAULT_ON ? ['comets'] : []);
}
function _smsOn(key) { return _smsOnList().indexOf(key) >= 0; }
function _smsSet(key, on) {
  var list = _smsOnList().filter(function (k) { return k !== key && SMS_LAYERS.indexOf(k) >= 0; });
  if (on) list.push(key);
  _prefWrite(SMS_KEY, list.join(','));
  if (typeof _ae !== 'undefined' && _ae && _ae.dirty !== undefined) { _ae.dirty = true; _smsPaintChips(); if (typeof _aeKick === 'function') _aeKick(); }
}

// ── Clouds ──
var _sms = {};   // per layer: { n, epoch, el, cloud, at, fill, drawn, loading, failed }
function _smsLoad(c) {
  var L = _sms[c.key] || (_sms[c.key] = {});
  if (L.el || L.loading || typeof fetch !== 'function') return;
  L.loading = true;
  fetch(_smsUrl(c.key)).then(function (r) { if (!r.ok) throw new Error('small'); return r.arrayBuffer(); }).then(function (buf) {
    var dv = new DataView(buf), n = dv.getUint32(8, true), span = dv.getFloat32(12, true), q = new Uint16Array(buf.slice(SMS_HEADER, SMS_HEADER + n * 12));
    var el = new Float64Array(n * 6);
    for (var i = 0; i < n; i++) {
      el[i * 6] = q[i * 6] / SMS_Q * span;
      el[i * 6 + 1] = q[i * 6 + 1] / SMS_Q;
      el[i * 6 + 2] = _aeRad(q[i * 6 + 2] / SMS_Q * 180);
      for (var k = 3; k < 6; k++) el[i * 6 + k] = _aeRad(q[i * 6 + k] / SMS_Q * 360);
    }
    L.epoch = dv.getFloat64(0, true); L.n = n; L.el = el; L.loading = false;
    if (_ae) _aeRedraw();
  }).catch(function () { L.loading = false; L.failed = true; });
}
// A heliocentric place (AU, J2000 ecliptic) as the view draws it round the Sun: the same rotation and squeeze as the planets, with
// the rotation's three columns worked out once a frame instead of once a body.
function _smsAround(toScene) {
  var bx = toScene([1, 0, 0]), by = toScene([0, 1, 0]), bz = toScene([0, 0, 1]);
  return function (h) {
    var x = bx[0] * h[0] + by[0] * h[1] + bz[0] * h[2], y = bx[1] * h[0] + by[1] * h[1] + bz[1] * h[2], z = bx[2] * h[0] + by[2] * h[1] + bz[2] * h[2];
    var m = Math.sqrt(x * x + y * y + z * z) || 1, d = _aeShownDist(Math.sqrt(h[0] * h[0] + h[1] * h[1] + h[2] * h[2])) / m;
    return [x * d, y * d, z * d];
  };
}
// The scene's moment as the clouds and the tails are drawn at it: the day (UT and TT), the turn and squeeze round the Sun, where the Sun is shown.
function _smsFrame(sc) {
  var jd = sc.ms / MS_PER_DAY + JD_UNIX_EPOCH, jde = jd + _aeDeltaTDays(jd);
  return { jd: jd, jde: jde, around: _smsAround(function (v) { return _ephEclJ2000ToEqOfDate(v, jde); }), sunAt: _aeSunShown(sc) };
}
function _smsCloud(S, c, L, wide, jde, around, sunAt, budget) {
  var on = wide && _smsOn(c.key);
  if (on && !L.el) { _smsLoad(c); return budget; }
  if (!L.el) return budget;
  if (!L.cloud || L.cloud.parent !== S.scene) {   // a view built again (it gives the GPU back) gets its own
    L.at = null; L.fill = null; L.drawn = 0;
    L.cloud = _aePointCloud(S.THREE, L.n, S.dpr, false, { depthTest: true });
    S.scene.add(L.cloud);
  }
  L.cloud.visible = on;
  if (!on) return budget;
  L.cloud.position.set(sunAt[0], sunAt[1], sunAt[2]);
  if (L.fill == null) {
    if (L.at != null && Math.abs(jde - L.at) < c.days) return budget;
    L.at = jde; L.fill = 0;
  }
  var end = Math.min(L.n, L.fill + Math.max(budget, 0));
  for (var k = L.fill; k < end; k++) _aeSetPoint(L.cloud, k, around(_aeAstHelio(L.el, k, L.at, L.epoch)), c.color, c.alpha, c.px);
  L.drawn = Math.max(L.drawn || 0, end);
  _aeCommitPoints(L.cloud, L.drawn);
  budget -= end - L.fill;
  L.fill = end < L.n ? end : null;
  if (L.fill != null) _ae.dirty = true;
  return budget;
}

// ── Comets: the orbit ──
var SMC_MU = SMS_GAUSS_K * SMS_GAUSS_K;     // AU^3 a day^-2
function _smcMeanMotion(el) { return SMS_GAUSS_K / Math.pow(el.a, 1.5); }   // radians a day
// A comet's place from the Sun (AU, J2000 ecliptic) at a JD, from its perihelion time.
function _smcPos(el, jd) {
  var e = el.e, D = Math.PI / 180, E = _solveKepler(_smcMeanMotion(el) * (jd - el.tp), e);
  return _aeOrbitToEcl(el.a * (Math.cos(E) - e), el.a * Math.sqrt(1 - e * e) * Math.sin(E), el.w * D, el.om * D, el.i * D);
}
function _smcLen(v) { return Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

// ── Comets: the tails ──
var SMC_ACTIVE_AU = 3;            // the ice wakes inside this distance from the Sun; at 0.5 AU it is fully awake
var SMC_FULL_AU = 0.5;
var SMC_ION_AU = 0.8;             // the ion tail's length at full activity
var SMC_DUST_BETA = 0.6, SMC_DUST_DAYS = 40;   // radiation push over gravity of the grains drawn; the age of the oldest grain at full activity
var SMC_TAIL_FIT = 0.9;           // an awake comet is framed by its longer tail drawn from the middle: seen from the side and curving, it ends near the edge
var SMC_SLEEP_FIT = 2.5;          // a sleeping comet's nucleus is framed this many times further out than a world's disc is: a small rock in the dark, not a moon
var SMC_FRAME_MAX = 16000;        // Earth radii: as far out as a comet's view goes (Halley's tails at perihelion, about 1300 drawn, fit inside)
var SMC_TAIL_POINTS = 90;        // each tail
var SMC_COMET_CAPACITY = 1 + 2 * SMC_TAIL_POINTS;
var SMC_ION_COLOR = [0.5, 0.74, 1], SMC_DUST_COLOR = [1, 0.9, 0.72], SMC_COMA_COLOR = [0.85, 0.93, 1];
var SMC_ION_ALPHA = 0.4, SMC_DUST_ALPHA = 0.3, SMC_TAIL_PX = 5, SMC_COMA_PX = 7, SMC_COMA_ALPHA = 0.9;
// A sleeping comet's head, this share of an awake one's brightness: at a third it was one more faint dot among the asteroids', and of seven comets
// only the one inside the ice line could be seen.
var SMC_SLEEP_HEAD = 0.75;
// The comet in view, framed by its tails: the head is the brightest thing about a comet, a glow a few times the tails' width, and the tails' points
// grow and brighten so they run together into a stream (at the overview's size, seen this near, they were a row of beads).
var SMC_HELD = { comaPx: 30, tailPx: 2.4, tailAlpha: 1.6 };
// 0 beyond SMC_ACTIVE_AU, 1 inside SMC_FULL_AU, growing with the square of the distance left to cover between.
function _smcActivity(r) { var x = Math.min(1, Math.max(0, (SMC_ACTIVE_AU - r) / (SMC_ACTIVE_AU - SMC_FULL_AU))); return x * x; }
// The ion tail: points from the nucleus straight away from the Sun, heliocentric AU. Empty while the comet sleeps.
function _smcIon(el, jd, n) {
  var h = _smcPos(el, jd), r = _smcLen(h), act = _smcActivity(r), out = [];
  if (act <= 0) return out;
  for (var k = 1; k <= n; k++) { var s = k / n * SMC_ION_AU * act / r; out.push([h[0] * (1 + s), h[1] * (1 + s), h[2] * (1 + s)]); }
  return out;
}
// The dust tail: the syndyne of SMC_DUST_BETA, heliocentric AU. A grain released tau days ago drifts from the comet by the sum, over
// the way back, of (time since release) x (outward push there) x (step): the push is beta mu / r^2 along the radius at that time.
function _smcDust(el, jd, n) {
  var h = _smcPos(el, jd), r = _smcLen(h), act = _smcActivity(r), out = [];
  if (act <= 0) return out;
  var dt = SMC_DUST_DAYS * act / n, dx = 0, dy = 0, dz = 0;
  for (var k = 1; k <= n; k++) {
    var tau = k * dt, hs = _smcPos(el, jd - tau), rs = _smcLen(hs), a = SMC_DUST_BETA * SMC_MU / (rs * rs * rs) * tau * dt;
    dx += hs[0] * a; dy += hs[1] * a; dz += hs[2] * a;
    out.push([h[0] + dx, h[1] + dy, h[2] + dz]);
  }
  return out;
}

// ── The comets as bodies of the view ──
var SMC_G = 6.6743e-20;           // km^3 kg^-1 s^-2 (CODATA 2018), to turn JPL's GM into a mass
var SMC_SRC_SIZE = 'JPL Small-Body Database, nucleus diameter (the radius is half), ';
var SMC_COLOR = [0.3, 0.28, 0.26], SMC_HEX = '#b8c4d8';
var SMC_ORBIT_POINTS = 276;       // the orbit's vertices (almanac-earth.js AE_PLANET_ORBIT_POINTS), evenly spaced in eccentric anomaly so the hairpin at perihelion has them
// key, name in the view's own ephemeris names, radius km (half JPL's diameter), spin hours, who found it, where the size and the spin come from.
var SMC_BODIES = [
  { key: 'halley', eph: 'Halley', km: 5.5, rot: 52.8, found: ['Edmond Halley (its return predicted)', 1705], sizeSrc: 'diameter 11 km, Lamy et al. 2004 (Comets II); Giotto saw 14.9 × 8.2 km, Keller et al. 1987',
    rotSrc: 'Belton et al. 1991 (it tumbles; about 2.2 days, uncertain)' },
  { key: 'encke', eph: 'Encke', km: 2.4, rot: 11.083, found: ['Pierre Méchain', 1786], sizeSrc: 'diameter 4.8 km, Lamy et al. 2004 (Comets II)', rotSrc: 'Warner et al. 2009 (Lightcurve Database)' },
  { key: 'tempel1', eph: 'Tempel1', km: 3.0, rot: 40.7, found: ['Wilhelm Tempel', 1867], sizeSrc: 'diameter 6.0 km, A\'Hearn et al. 2005 (Deep Impact)', rotSrc: 'A\'Hearn et al. 2005 (Deep Impact)' },
  { key: 'borrelly', eph: 'Borrelly', km: 2.4, rot: 25, found: ['Alphonse Borrelly', 1904], sizeSrc: 'diameter 4.8 km, Lamy et al. 2004 (Comets II)', rotSrc: 'Mueller & Samarasinha 2002 (about 25 h, uncertain)' },
  { key: 'wirtanen', eph: 'Wirtanen', km: 0.6, rot: 9, found: ['Carl Wirtanen', 1948], sizeSrc: 'diameter 1.2 km, Lamy et al. 2004 (Comets II)', rotSrc: 'Farnham & Schleicher 1998 (about 9 h, uncertain)' },
  { key: 'churyumov', eph: 'Churyumov', km: 1.7, rot: 12.76129, found: ['Klim Churyumov, Svetlana Gerasimenko', 1969], sizeSrc: 'diameter 3.4 km, Sierks et al. 2015 (Rosetta)', rotSrc: 'Mottola et al. 2014 (Rosetta)',
    gm: 662.2e-9, massSrc: 'Pätzold et al. 2016 (Rosetta radio science, GM)' },
  { key: 'hartley2', eph: 'Hartley2', km: 0.8, rot: 18.1, found: ['Malcolm Hartley', 1986], sizeSrc: 'diameter 1.6 km, Lamy et al. 2004 (Comets II)', rotSrc: 'Warner et al. 2009 (Lightcurve Database; it changes as the comet outgasses)' }
];
var SMC_KEYS = SMC_BODIES.map(function (c) { return c.key; });
var SMC_EPH = {};   // the view's ephemeris name -> its elements
// The comet's elements as the orrery's row (almanac-orrery.js _PLANETS), so the year, the Constants and the orbit line read it as they read a dwarf's.
function _smcElements(c) {
  var f = SMC_FIT[c.key], n = _smcMeanMotion(f) * 180 / Math.PI;
  var ma = (((f.epoch - f.tp) * n) % 360 + 360) % 360;
  return { a: f.a, e: f.e, i: f.i, om: f.om, w: f.w, ma: ma, n: n, epoch: f.epoch, tp: f.tp, q: f.q };
}
function _smcInstall() {
  if (typeof AMN_ECL_NORTH === 'undefined' || SMC_KEYS.some(function (k) { return !SMC_FIT[k]; })) return;
  if (AE_PLANETS.some(function (b) { return b.comet; })) return;
  var after = 'sedna', at = -1;
  AE_PLANETS.forEach(function (b, i) { if (b.key === after) at = i; });
  SMC_BODIES.forEach(function (c) {
    var el = _smcElements(c);
    SMC_EPH[c.eph] = el;
    _PLANETS[c.eph] = _amnOrreryRow(el, SMC_HEX);
    var row = { key: c.key, eph: c.eph, track: 'kepler', amn: true, comet: true, km: c.km, color: SMC_COLOR, kep: el, rotSrc: c.rotSrc, sizeSrc: SMC_SRC_SIZE + c.sizeSrc, poleAssumed: true,
      pole: [AMN_ECL_NORTH[0], AMN_ECL_NORTH[1], 0, 360 * 24 / c.rot] };
    if (at < 0) AE_PLANETS.push(row); else AE_PLANETS.splice(++at, 0, row);
    _amnFacts(c.key, c.km, c.gm ? c.gm / SMC_G : null, c.found, c.massSrc || SMC_SRC_SIZE, c.gm ? null : { noSurface: true });
    AE_BODY_FACTS[c.key].comet = true;
  });
  if (typeof AE_REF_ORDER !== 'undefined') SMC_KEYS.forEach(function (k) { if (AE_REF_ORDER.indexOf(k) < 0) AE_REF_ORDER.push(k); });
  AE_GO_SECTION_PILL.alm_go_comets = 'small';
}
// A comet's place wherever the view asks for a body by its ephemeris name: the nucleus, its orbit line, the sheet's distances.
var _smcEphBodyBase = _ephBodyJ2000;
_ephBodyJ2000 = function (name, jd) { var el = SMC_EPH[name]; return el ? _smcPos(el, jd) : _smcEphBodyBase(name, jd); };
// The comets' own Go to section, out of the dwarf planets' (a comet is carried on the dwarfs' elements path but is not one).
var _smcGoGroupsBase = _aeGoGroups;
_aeGoGroups = function () {
  var out = [];
  _smcGoGroupsBase().forEach(function (g) {
    if (g[0] !== 'alm_go_dwarfs') { out.push(g); return; }
    var dwarfs = g[1].filter(function (k) { return SMC_KEYS.indexOf(k) < 0; });
    if (dwarfs.length) out.push([g[0], dwarfs]);
    out.push(['alm_go_comets', SMC_KEYS.slice()]);
  });
  return out;
};
// A comet is looked at from beside its path round the Sun, not from the Earth's side: its tails stream straight away from the Sun, so from the side they
// show their whole length. Framed for its tails the camera can stand further out than a near comet is from the Earth, and from the Earth's side it stood
// behind the Earth, the Earth filling the picture in front of the comet. Of the two sides, the one that keeps the Earth furthest from the middle of the picture.
var _smcViewFromBase = _aeBodyViewFrom;
_aeBodyViewFrom = function (name, at) {
  if (SMC_KEYS.indexOf(name) < 0) return _smcViewFromBase(name, at);
  var dist = _aeClampDist(_aeBodyFitDist(name), name), earth = _aeBodyPos('earth'), best = null, nearest = Infinity;
  [false, true].forEach(function (flip) {
    var way = _aeBesideSunPath(at, flip), cam = _aeAdd(at, _aeScale(way, dist)), toward = _aeDot(_aeNorm(_aeSub(earth, cam)), _aeScale(way, -1));
    if (toward < nearest) { nearest = toward; best = way; }
  });
  return best;
};
// A comet's orbit is a long thin ellipse: drawn through points even in eccentric anomaly (the planets' are even in time, which
// leaves Halley's perihelion a few corners). Full when it is the one in view; in the Planets view, while the comets' switch is on, fainter than a planet's
// thin line (a comet beyond the ice line has no tails, and its path is what tells it from the asteroids' dots); elsewhere by the Orbits setting.
var SMC_WIDE_ORBIT = 0.8;   // a comet's line in the Planets view: this share of a planet's thin one (at half, about 0.1 opacity, a phone barely showed it)
// And named there while the switch is on: a nameless point was one comet found out of seven (the awake one, by its tails).
_aeWideNamedExtra = function (b) { return !!(b && b.comet) && _smsOn('comets'); };
var _smcDrawOrbitBase = _aeDrawOrbit;
_aeDrawOrbit = function (p, jd, around, sunAt) {
  if (!p || !p.orbit || !p.b || !p.b.comet) { _smcDrawOrbitBase(p, jd, around, sunAt); return; }
  var el = SMC_EPH[p.b.eph], key = p.b.key;
  var held = _ae.target === key ? 1 : _aeWideView() ? (_smsOn('comets') ? AE_ORBIT_THIN * SMC_WIDE_ORBIT * _aeSunLineFade() : 0) : _aeOrbitShow(key);
  p.orbit.position.set(sunAt[0], sunAt[1], sunAt[2]);
  p.orbit.material.opacity = AE_PLANET_ORBIT_ALPHA * held * _aeFadeU.value;
  p.orbit.visible = held > 0;
  if (held <= 0 || (p.orbitAt != null && Math.abs(jd - p.orbitAt) < AE_ORBIT_REDRAW_DAYS) || !_aeMayRedraw()) return;
  p.orbitAt = jd;
  var arr = p.orbit.geometry.attributes.position.array, n = SMC_ORBIT_POINTS, D = Math.PI / 180;
  var b = Math.sqrt(1 - el.e * el.e);
  for (var k = 0; k < n; k++) {
    var E = k / n * 2 * Math.PI, q = around(_aeOrbitToEcl(el.a * (Math.cos(E) - el.e), el.a * b * Math.sin(E), el.w * D, el.om * D, el.i * D));
    arr[k * 3] = q[0]; arr[k * 3 + 1] = q[1]; arr[k * 3 + 2] = q[2];
  }
  p.orbit.geometry.attributes.position.needsUpdate = true;
  p.orbit.geometry.setDrawRange(0, n);
};
// The comets' tails and coma, one cloud for all seven.
var _smcCloud = null;
// A heliocentric place (AU) where the view draws it, round the Sun where the view shows it.
function _smcAt(around, sunAt) { return function (v) { var q = around(v); return [sunAt[0] + q[0], sunAt[1] + q[1], sunAt[2] + q[2]]; }; }
// How far an awake comet's longer tail reaches from its head as drawn (Earth radii, through the squeeze) at the view's moment; 0 while it sleeps.
function _smcSpan(key) {
  var c = SMC_BODIES[SMC_KEYS.indexOf(key)], el = c && SMC_EPH[c.eph], sc = _ae && _ae.scene;
  if (!el || !sc || typeof _ephEclJ2000ToEqOfDate !== 'function') return 0;
  var f = _smsFrame(sc), at = _smcAt(f.around, f.sunAt), head = at(_smcPos(el, f.jd)), ion = _smcIon(el, f.jd, 1), dust = _smcDust(el, f.jd, SMC_TAIL_POINTS);
  var reach = function (pts) { return pts.length ? _aeLen(_aeSub(at(pts[pts.length - 1]), head)) : 0; };
  return Math.max(reach(ion), reach(dust));
}
// A comet's own view: an awake one framed by its tails, the head in the middle; a sleeping one (no coma, no tails: beyond SMC_ACTIVE_AU) by its
// nucleus, as a small world is. One fixed distance for both (500 Earth radii of tail room) left a sleeping comet's few-kilometre nucleus a speck in
// the dark and an awake one's tails a short stroke. Nearer than the framing, the nucleus is the close stop.
var _smcFitBase = _aeBodyFitDist;
_aeBodyFitDist = function (name) {
  if (SMC_KEYS.indexOf(name) < 0) return _smcFitBase(name);
  var span = _smcSpan(name);
  return span > 0 ? _aeFitDist(span * SMC_TAIL_FIT) : _smcFitBase(name) * SMC_SLEEP_FIT;
};
var _smcStopCapBase = _aeStopCap;
_aeStopCap = function (key) { return SMC_KEYS.indexOf(key) >= 0 ? _smcFitBase(key) : _smcStopCapBase(key); };
function _smcTails(S, jd, around, sunAt, wide) {
  var on = _smsOn('comets'), cl = _smcCloud;
  if (!cl || cl.parent !== S.scene) {
    cl = _smcCloud = _aePointCloud(S.THREE, SMC_KEYS.length * SMC_COMET_CAPACITY, S.dpr, true, { depthTest: true });
    S.scene.add(cl);
  }
  cl.visible = on;
  if (!on) return;
  var count = 0;
  SMC_BODIES.forEach(function (c) {
    var p = S.planets[c.key], el = SMC_EPH[c.eph];
    if (!p || !p.pos || !p.mesh || !(wide || _ae.target === c.key)) return;
    var h = _smcPos(el, jd), act = _smcActivity(_smcLen(h)), at = _smcAt(around, sunAt), held = _ae.target === c.key && act > 0;
    var tailPx = SMC_TAIL_PX * (held ? SMC_HELD.tailPx : 1), tailA = act * (held ? SMC_HELD.tailAlpha : 1);
    _aeSetPoint(cl, count++, at(h), SMC_COMA_COLOR, SMC_COMA_ALPHA * (SMC_SLEEP_HEAD + (1 - SMC_SLEEP_HEAD) * act), (held ? SMC_HELD.comaPx : SMC_COMA_PX) * (0.6 + 0.4 * act));
    if (act <= 0) return;
    var ion = _smcIon(el, jd, SMC_TAIL_POINTS), dust = _smcDust(el, jd, SMC_TAIL_POINTS);
    for (var k = 0; k < ion.length; k++) _aeSetPoint(cl, count++, at(ion[k]), SMC_ION_COLOR, Math.min(1, SMC_ION_ALPHA * tailA) * (1 - k / ion.length), tailPx * (0.8 + 0.8 * k / ion.length));
    for (k = 0; k < dust.length; k++) _aeSetPoint(cl, count++, at(dust[k]), SMC_DUST_COLOR, Math.min(1, SMC_DUST_ALPHA * tailA) * (1 - k / dust.length), tailPx * (0.8 + 1.6 * k / dust.length));
  });
  _aeCommitPoints(cl, count);
}

// ── The layer switches: four round discs, in the Planets view only ──
// They stand as the corner's other layer switches do (Landmarks and Orbits over a world): a column of the HUD's small discs on the right edge, right over
// the locate button, and they go where it goes (a sheet or card up puts them away). Each says its name on hover and to a screen reader.
var SMS_CHIPS_ID = 'ae-small';
var SMS_GLYPH = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">';
var SMS_DOT = function (x, y, r) { return '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="currentColor" stroke="none"/>'; };
var SMS_ICONS = {
  neo: '<circle cx="15" cy="15" r="5.5"/><path d="M2.5 11.5C4 6 9 2.8 15 3.2" stroke-dasharray="0.1 3.4" stroke-width="2.6"/>',   // the Earth, and rocks streaming past it
  trojans: '<circle cx="12" cy="12" r="8"/>' + SMS_DOT(12, 4, 2.2) + SMS_DOT(5.1, 8, 1.3) + SMS_DOT(3.4, 10.9, 1.3) + SMS_DOT(6.3, 11.2, 1.3) + SMS_DOT(18.9, 8, 1.3) + SMS_DOT(20.6, 10.9, 1.3) + SMS_DOT(17.7, 11.2, 1.3),   // a planet on its path, and the two swarms that lead and trail it
  kuiper: SMS_DOT(12, 12, 1.6) + '<circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="9.5" stroke-dasharray="0.1 2.6" stroke-width="2.2"/>',   // past the last planet, a belt of small worlds
  comets: '<circle cx="7.5" cy="16.5" r="2.8"/><path d="M9.6 14.4L20 4M10.4 17.2L21 10M6.8 13.6L12 3"/>'   // a head and its tails
};
function _smsChips() {
  var row = _ae && _ae.el && _aeById('ah-row');
  if (!row) return null;
  var box = document.getElementById(SMS_CHIPS_ID);
  if (box && box.parentNode === row) return box;
  if (box) box.remove();
  box = document.createElement('div');
  box.id = SMS_CHIPS_ID; box.className = 'ae-small'; box.hidden = true;
  box.setAttribute('role', 'group'); box.setAttribute('aria-label', _aeT('alm_small_layers'));
  box.innerHTML = SMS_LAYERS.map(function (k) {
    var label = _almEsc(_aeT('alm_small_' + k));
    return '<button type="button" class="ae-btn ae-round ah-minor" id="' + SMS_CHIPS_ID + '-' + k + '" data-small="' + k + '" aria-pressed="false" aria-label="' + label + '" title="' + label + '">' + SMS_GLYPH + SMS_ICONS[k] + '</svg></button>';
  }).join('');
  box.onclick = function (ev) {
    var b = ev.target.closest && ev.target.closest('[data-small]');
    if (!b) return;
    var k = b.getAttribute('data-small'), on = !_smsOn(k);
    _smsSet(k, on);
    aeSaySwitch('alm_small_' + k, on);
  };
  _smsStyle();
  row.appendChild(box);
  return box;
}
function _smsPaintChips() {
  var box = _smsChips();
  if (!box) return;
  var show = _aeMode() === AH_SYSTEM && !_aeHudSheetUp() && !_ae.el.classList.contains('ae-static');   // the whole system's view only: not the Sun's, nor over the craft
  if (box.hidden === show) box.hidden = !show;
  if (!show) return;
  var on = _smsOnList();
  [].forEach.call(box.querySelectorAll('[data-small]'), function (b) {
    var v = String(on.indexOf(b.getAttribute('data-small')) >= 0);
    if (b.getAttribute('aria-pressed') !== v) b.setAttribute('aria-pressed', v);
  });
}
// The column stands on the row's inline end, over its first disc (the locate button), with the row's own gap: on a phone over the row, on a wide
// screen on top of the row standing up as a column.
var SMS_CSS = '.ae-small{position:absolute;inset-inline-end:0;bottom:calc(100% + ' + AH_GAP_PX + 'px);display:flex;flex-direction:column-reverse;align-items:center;gap:' + AH_GAP_PX + 'px;pointer-events:none}' +
  '.ae-small[hidden]{display:none}.ae-small>.ae-btn{pointer-events:auto}';
function _smsStyle() {
  if (document.getElementById('ae-small-css')) return;
  var s = document.createElement('style');
  s.id = 'ae-small-css'; s.textContent = SMS_CSS;
  document.head.appendChild(s);
}

// ── Each frame: after the planets are placed, the clouds, the tails and the switches ──
var _smsUpdatePlanetsBase = _aeUpdatePlanets;
_aeUpdatePlanets = function (sc) {
  _smsUpdatePlanetsBase(sc);
  var S = _ae && _ae.gl;
  if (!S || !S.planets || typeof _ephEclJ2000ToEqOfDate !== 'function') return;
  var f = _smsFrame(sc), wide = _aeAstWide();
  var budget = SMS_PER_FRAME;
  SMS_CLOUDS.forEach(function (c) { budget = _smsCloud(S, c, _sms[c.key] || (_sms[c.key] = {}), wide, f.jde, f.around, f.sunAt, budget); });
  _smcTails(S, f.jd, f.around, f.sunAt, wide);
  _smsPaintChips();
};

_smcInstall();
if (typeof _amnJoinView === 'function') _amnJoinView();
// An awake comet's framing is its tails' (_aeBodyFitDist above): further out than a world's view may go.
SMC_KEYS.forEach(function (k) { if (AE_TARGETS[k]) AE_TARGETS[k].max = SMC_FRAME_MAX; });
