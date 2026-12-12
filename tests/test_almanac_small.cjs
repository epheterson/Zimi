// The small bodies of the Almanac's 3D view (zimi/static/almanac-small.js): three point clouds (near-Earth asteroids, Jupiter Trojans,
// the Kuiper belt) from JPL's Small-Body Database, and seven comets with tails; the layers that switch them, and where they are.
//
// Counts are what scripts/build_small_bodies.py got from the SBDB Query API. Positions of a cloud's bodies are worked out here by an
// independent Kepler solve (bisection, not the view's Newton) from the file's own elements at JD 2461370.0 TDB (2026-11-25 12:00).
// Horizons vectors for the comets (queried at the same JD; heliocentric, J2000 ecliptic, AU):
//   1P Halley   -19.32521014   27.47473663   -9.84657743
//   67P          0.25133335    -4.26479214   -0.24236333
//   2P Encke     1.32787216     0.67763786    0.23898987
//   2P Encke at JD 2461446.0 (a day short of its perihelion): -0.31060197  0.13618849  -0.00273716
//
// Run: node tests/test_almanac_small.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
const store = {};
function stubStorage() { return { getItem: (k) => (k in store ? store[k] : null), setItem(k, v) { store[k] = String(v); }, removeItem(k) { delete store[k]; } }; }
const S = {
  console, Math, Date, Intl, Object, JSON, String, Number, Array, isNaN, isFinite, parseInt, parseFloat, Float64Array, Uint16Array, DataView,
  setTimeout, clearTimeout, requestAnimationFrame() {}, cancelAnimationFrame() {},
  window: { addEventListener() {} }, localStorage: stubStorage(), sessionStorage: stubStorage(),
  document: { getElementById: () => null, querySelector: () => null, addEventListener() {}, documentElement: { classList: { add() {}, remove() {} }, dir: '' }, body: {} },
  navigator: { language: 'en-GB' }, location: { hash: '' }, Image: function () {}, addEventListener() {},
  matchMedia() { return { matches: false, addEventListener() {} }; }
};
vm.createContext(S);
S._almAsset = (p) => p;
vm.runInContext(require('./sk.cjs')(), S);
vm.runInContext('var _currentLang = "en"; function t(k, v) { var s = k; if (v) for (var x in v) s += "|" + v[x]; return s; } function tPlural(b, n) { return n + " " + b; } var _almanacOpen = false;', S);
vm.runInContext(fs.readFileSync(path.join(STATIC, 'almanac-orrery.js'), 'utf8'), S);
vm.runInContext(require('./moon_model.cjs')(), S);
for (const f of ['almanac.js', 'almanac-3dmath.js', 'almanac-earth.js', 'almanac-minor.js', 'almanac-small.js', 'almanac-navdata.js', 'almanac-reference.js', 'almanac-tables.js']) {
  vm.runInContext(fs.readFileSync(path.join(STATIC, f), 'utf8'), S);
}
const ev = (src) => vm.runInContext(src, S);
ev('function _rawGet(k) { return localStorage.getItem(k); } function _prefWrite(k, v) { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, String(v)); }');
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const JD = 2461370.0;
const LANGS = ['en', 'de', 'es', 'fr', 'pt', 'ru', 'zh', 'ar', 'he', 'hi'];
const COMETS = ['halley', 'encke', 'tempel1', 'borrelly', 'wirtanen', 'churyumov', 'hartley2'];

// ── the clouds: counts, element ranges, and a few places ──
const FILES = { neo: [4801, 6], trojans: [7461, 6], kuiper: [3963, 50] };
const EXPECT = {   // body index -> heliocentric J2000 ecliptic AU at JD 2461370.0, by an independent solve
  neo: { 0: [0.563632, -1.671306, -0.090935], 1234: [-0.906887, 0.771117, -1.144335] },
  trojans: { 0: [-4.570053, -2.983673, -0.966706], 1234: [1.661220, 5.301390, -0.742702] },
  kuiper: { 0: [27.922845, 30.951678, 1.192392], 1234: [45.852077, 4.173603, -2.276342] }
};
const cloud = {};
for (const [name, [count, span]] of Object.entries(FILES)) {
  const buf = fs.readFileSync(path.join(STATIC, 'earth', 'small-' + name + '-v1.bin'));
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  const n = dv.getUint32(8, true);
  check(n === count && buf.length === 16 + 12 * n, name + ' holds ' + count + ' bodies (' + buf.length + ' bytes)');
  check(dv.getFloat32(12, true) === span && dv.getFloat64(0, true) === 2461200.5, name + ' has its span (' + span + ' AU) and the epoch JD 2461200.5');
  const q = new Uint16Array(buf.buffer.slice(buf.byteOffset + 16, buf.byteOffset + 16 + 12 * n));
  const a = (i) => q[i * 6] / 65535 * span, e = (i) => q[i * 6 + 1] / 65535;
  cloud[name] = { n, q, a, e };
  let ok = true;
  for (let i = 0; i < n; i++) if (!(a(i) > 0 && e(i) < 1)) { ok = false; break; }
  check(ok, name + ': every body has a > 0 and e < 1');
  // The view's own placement (the belt's Kepler step), one body.
  ev('var _t_el = new Float64Array(' + n * 6 + ');');
  const el = [];
  for (let i = 0; i < n; i++) {
    el.push(a(i), e(i), q[i * 6 + 2] / 65535 * Math.PI, q[i * 6 + 3] / 65535 * 2 * Math.PI, q[i * 6 + 4] / 65535 * 2 * Math.PI, q[i * 6 + 5] / 65535 * 2 * Math.PI);
  }
  S._t_arr = el;
  for (const [i, ref] of Object.entries(EXPECT[name])) {
    const p = ev('_aeAstHelio(Float64Array.from(_t_arr), ' + i + ', ' + JD + ', 2461200.5)');
    check(dist(p, ref) < 2e-4 * Math.max(1, span / 6), name + ' body ' + i + ' is ' + dist(p, ref).toExponential(1) + ' AU from the independent solve on 2026-11-25');
  }
}
// Each class is where its class lies.
const q1 = (c, i) => cloud[c].a(i) * (1 - cloud[c].e(i));
let neo = 0; for (let i = 0; i < cloud.neo.n; i++) if (q1('neo', i) <= 1.3 + 1e-3) neo++;
check(neo === cloud.neo.n, 'every near-Earth asteroid has a perihelion within 1.3 AU');
let tj = 0; for (let i = 0; i < cloud.trojans.n; i++) { const a = cloud.trojans.a(i); if (a > 4.8 && a < 5.6) tj++; }
check(tj > cloud.trojans.n * 0.99, 'the Trojans share Jupiter\'s distance (' + tj + ' of ' + cloud.trojans.n + ' between 4.8 and 5.6 AU)');
let kb = 0; for (let i = 0; i < cloud.kuiper.n; i++) { const a = cloud.kuiper.a(i); if (a > 30 && a < 50.01) kb++; }
check(kb === cloud.kuiper.n, 'every Kuiper-belt body has a between 30 and 50 AU');
// The Trojans lie 60 degrees ahead of or behind Jupiter (L4 and L5), placed by the view's own step.
{
  const els = [];
  const c = cloud.trojans;
  for (let i = 0; i < c.n; i++) els.push(c.a(i), c.e(i), c.q[i * 6 + 2] / 65535 * Math.PI, c.q[i * 6 + 3] / 65535 * 2 * Math.PI, c.q[i * 6 + 4] / 65535 * 2 * Math.PI, c.q[i * 6 + 5] / 65535 * 2 * Math.PI);
  S._t_arr = els;
  const jup = ev('_ephBodyJ2000("Jupiter", ' + JD + ')'), lj = Math.atan2(jup[1], jup[0]);
  let near = 0, ahead = 0, behind = 0;
  for (let i = 0; i < c.n; i++) {
    const p = ev('_aeAstHelio(Float64Array.from(_t_arr), ' + i + ', ' + JD + ', 2461200.5)');
    let d = (Math.atan2(p[1], p[0]) - lj) * 180 / Math.PI; d = ((d + 540) % 360) - 180;
    if (Math.abs(Math.abs(d) - 60) < 30) { near++; if (d > 0) ahead++; else behind++; }
  }
  check(near > c.n * 0.95, 'the Trojans stand 60 degrees (within 30) from Jupiter: ' + near + ' of ' + c.n);
  check(ahead > c.n * 0.3 && behind > c.n * 0.3, 'both swarms are there: ' + ahead + ' at L4, ' + behind + ' at L5');
}

// ── the Kepler solver: Halley's eccentricity and beyond ──
{
  let worst = 0;
  for (const e of [0, 0.0167, 0.5, 0.75, 0.847, 0.968, 0.97, 0.99, 0.9999]) {
    for (let k = 0; k <= 720; k++) {
      const M = k / 720 * 2 * Math.PI, E = ev('_solveKepler(' + M + ', ' + e + ')'), r = E - e * Math.sin(E) - M;
      worst = Math.max(worst, Math.abs(((r + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI));
    }
  }
  check(ev('typeof _smcSolveKepler') === 'undefined', 'there is one Kepler solver, not a second for the comets');
  check(worst < 1e-11, 'the one Kepler solver (planets, Nereid, comets) closes M = E - e sin E to ' + worst.toExponential(1) + ' for e up to 0.9999');
}

// ── the comets are bodies of the view ──
for (const k of COMETS) {
  const b = ev('_aePlanetBody("' + k + '")');
  check(!!b && b.comet && b.km > 0 && !!ev('_PLANETS["' + b.eph + '"]') && ev('_aeYearDays("' + b.eph + '")') > 0, k + ' is a body with a size, an orbit and a year');
  const f = ev('AE_BODY_FACTS["' + k + '"]');
  check(f && f.found && f.found.by && f.found.year > 1600, k + ' has a discoverer and a year');
  const rows = ev('_aeRefBodiesRows()').filter((r) => String(r[6]).startsWith(k + '.'));
  const ids = rows.map((r) => r[6].split('.')[1]);
  check(ids.includes('radius') && ids.includes('found') && ids.includes('orbit_period') && ids.includes('elements') && rows.every((r) => r[4] && String(r[4]).length > 3), k + ' has radius, discovery, period and elements rows, each with a source (' + ids.join(',') + ')');
}
ev('_ae = {}');
check(ev('AMN_KEYS.length') === 17, 'the comets stand apart from the minor bodies\' own list');
check(JSON.stringify(ev('_aeGoGroups().filter(function (g) { return g[0] === "alm_go_comets"; }).map(function (g) { return g[1]; })[0]')) === JSON.stringify(COMETS), 'the Go to list has a Comets section of the seven');
const dwarfsGroup = ev('_aeGoGroups().filter(function (g) { return g[0] === "alm_go_dwarfs"; })[0][1]');
check(dwarfsGroup.includes('eris') && dwarfsGroup.includes('sedna') && !dwarfsGroup.some((k) => COMETS.includes(k)), 'the dwarf planets keep their own section without them');
for (const lang of LANGS) {
  const j = JSON.parse(fs.readFileSync(path.join(STATIC, 'i18n', 'almanac', lang + '.json'), 'utf8'));
  const miss = COMETS.filter((k) => !j['alm_planet_' + k] || !j['alm_blurb_' + k]);
  const missLayers = ['neo', 'trojans', 'kuiper', 'comets', 'layers'].filter((k) => !j['alm_small_' + k]).concat(j.alm_go_comets ? [] : ['alm_go_comets']);
  check(!miss.length && !missLayers.length, lang + ' names and describes every comet, and names the layers' + (miss.length ? ': ' + miss : '') + (missLayers.length ? ' lacks ' + missLayers : ''));
}

// ── where the comets are, against Horizons ──
const HZ = { halley: [JD, [-19.32521014, 27.47473663, -9.84657743]], churyumov: [JD, [0.25133335, -4.26479214, -0.24236333]], encke: [JD, [1.32787216, 0.67763786, 0.23898987]] };
const TOL_AU = 0.01;   // two-body motion a few months from the elements' epoch (JD 2461200.5)
for (const [k, [jd, ref]] of Object.entries(HZ)) {
  const p = ev('_ephBodyJ2000("' + ev('_aePlanetBody("' + k + '").eph') + '", ' + jd + ')');
  check(dist(p, ref) < TOL_AU, k + ' is ' + dist(p, ref).toFixed(5) + ' AU from Horizons on 2026-11-25 (within ' + TOL_AU + ' AU)');
}
{
  const p = ev('_ephBodyJ2000("Encke", 2461446.0)'), ref = [-0.31060197, 0.13618849, -0.00273716];
  check(dist(p, ref) < TOL_AU, 'Encke, a day before perihelion at 0.34 AU, is ' + dist(p, ref).toFixed(5) + ' AU from Horizons (within ' + TOL_AU + ' AU)');
}

// ── the tails ──
const EL = (k) => 'SMC_EPH[_aePlanetBody("' + k + '").eph]';
{
  const jdPeri = ev(EL('encke') + '.tp');
  const len = (jd, fn) => { const pts = ev(fn + '(' + EL('encke') + ', ' + jd + ', 60)'); return pts.length ? dist(pts[pts.length - 1], ev('_smcPos(' + EL('encke') + ', ' + jd + ')')) : 0; };
  check(ev('_smcActivity(3.5)') === 0 && ev('_smcActivity(3)') === 0 && ev('_smcActivity(0.4)') === 1 && ev('_smcActivity(2)') > ev('_smcActivity(2.5)'), 'a comet is quiet beyond 3 AU and wakes as it comes in');
  const far = jdPeri + 600, mid = jdPeri + 150, at = jdPeri;
  const rFar = ev('Math.hypot.apply(null, _smcPos(' + EL('encke') + ', ' + far + '))'), rMid = ev('Math.hypot.apply(null, _smcPos(' + EL('encke') + ', ' + mid + '))');
  check(rFar > rMid && rMid > 0.34, 'Encke at 600 and 150 days from perihelion is at ' + rFar.toFixed(2) + ' and ' + rMid.toFixed(2) + ' AU');
  check(len(far, '_smcIon') < len(mid, '_smcIon') && len(mid, '_smcIon') < len(at, '_smcIon'), 'the ion tail grows towards perihelion: ' + [far, mid, at].map((j) => len(j, '_smcIon').toFixed(3)).join(' < ') + ' AU');
  check(len(far, '_smcDust') <= len(mid, '_smcDust') && len(mid, '_smcDust') < len(at, '_smcDust') && len(at, '_smcDust') > 0.05, 'the dust tail grows too: ' + [far, mid, at].map((j) => len(j, '_smcDust').toFixed(3)).join(' <= ') + ' AU');
  check(ev('_smcIon(' + EL('halley') + ', ' + JD + ', 60).length') === 0, 'Halley, 35 AU out in 2026, has no tail');
  // The ion tail points straight away from the Sun; the dust tail leaves the comet outward too and bends back along the orbit.
  for (const jd of [mid, at, jdPeri - 40]) {
    const h = ev('_smcPos(' + EL('encke') + ', ' + jd + ')'), r = Math.hypot(...h), u = h.map((x) => x / r);
    const ion = ev('_smcIon(' + EL('encke') + ', ' + jd + ', 60)'), tip = ion[ion.length - 1], d = tip.map((x, i) => x - h[i]), dl = Math.hypot(...d);
    const cos = (d[0] * u[0] + d[1] * u[1] + d[2] * u[2]) / dl;
    check(cos > 0.999999, 'the ion tail at ' + (jd - jdPeri).toFixed(0) + ' days points away from the Sun (cos ' + cos.toFixed(8) + ')');
    const dust = ev('_smcDust(' + EL('encke') + ', ' + jd + ', 90)'), dd = dust[dust.length - 1].map((x, i) => x - h[i]), ddl = Math.hypot(...dd);
    const cosd = (dd[0] * u[0] + dd[1] * u[1] + dd[2] * u[2]) / ddl;
    check(cosd > 0 && cosd < cos, 'the dust tail at ' + (jd - jdPeri).toFixed(0) + ' days leaves outward but curves off the radius (cos ' + cosd.toFixed(3) + ')');
  }
}

// ── one rotation from an orbit's plane to the ecliptic: _aeOrbitToEcl gives the very numbers the rotation written out in full gives ──
{
  const full = (xv, yv, w, om, i) => {   // the perifocal-to-ecliptic rotation as the asteroids, the comets and the comet orbits each wrote it
    const cw = Math.cos(w), sw = Math.sin(w), co = Math.cos(om), so = Math.sin(om), ci = Math.cos(i), si = Math.sin(i);
    const xp = xv * cw - yv * sw, yp = xv * sw + yv * cw;
    return [xp * co - yp * so * ci, xp * so + yp * co * ci, yp * si];
  };
  const same = (a, b) => a.length === 3 && a.every((x, k) => x === b[k]);
  let ok = true;
  for (let s = 0; s < 500 && ok; s++) {
    const xv = Math.sin(s * 1.7) * 40, yv = Math.cos(s * 0.9) * 30, w = s * 0.37, om = s * 0.91, i = (s % 37) / 37 * Math.PI;
    ok = same(ev('_aeOrbitToEcl(' + [xv, yv, w, om, i].join(',') + ')'), full(xv, yv, w, om, i));
  }
  check(ok, '_aeOrbitToEcl matches the full rotation exactly over 500 orbits');
  // The belt's body and a comet, through their own callers, against the same steps written out.
  const el = cloud.neo, n = 7, arr = [];
  for (let k = 0; k <= n; k++) arr.push(el.a(k), el.e(k), el.q[k * 6 + 2] / 65535 * Math.PI, el.q[k * 6 + 3] / 65535 * 2 * Math.PI, el.q[k * 6 + 4] / 65535 * 2 * Math.PI, el.q[k * 6 + 5] / 65535 * 2 * Math.PI);
  S._t_arr = arr;
  const a = arr[n * 6], e = arr[n * 6 + 1];
  let M = arr[n * 6 + 5] + ev('AE_AST_GAUSS_K') / Math.pow(a, 1.5) * (JD - 2461200.5), E = M;
  for (let k = 0; k < 5; k++) E -= (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
  check(same(ev('_aeAstHelio(Float64Array.from(_t_arr), ' + n + ', ' + JD + ', 2461200.5)'), full(a * (Math.cos(E) - e), a * Math.sqrt(1 - e * e) * Math.sin(E), arr[n * 6 + 4], arr[n * 6 + 3], arr[n * 6 + 2])),
    'an asteroid placed through _aeOrbitToEcl is the same number for number');
  const c = ev(EL('halley')), D = Math.PI / 180, Ec = ev('_solveKepler(_smcMeanMotion(' + EL('halley') + ') * (' + JD + ' - ' + c.tp + '), ' + c.e + ')');
  check(same(ev('_smcPos(' + EL('halley') + ', ' + JD + ')'), full(c.a * (Math.cos(Ec) - c.e), c.a * Math.sqrt(1 - c.e * c.e) * Math.sin(Ec), c.w * D, c.om * D, c.i * D)),
    'a comet placed through _aeOrbitToEcl is the same number for number');
}

// ── the layers: switches kept with the person ──
check(ev('_smsOn("neo") && _smsOn("trojans") && _smsOn("comets") && !_smsOn("kuiper")'), 'by default the near-Earth asteroids, the Trojans and the comets are on and the Kuiper belt is off');
ev('_smsSet("kuiper", true)');
check(ev('_smsOn("kuiper") && _smsOn("neo")') && store[ev('SK.ALM_SMALL')].split(',').includes('kuiper'), 'turning the Kuiper belt on is kept');
ev('_smsSet("neo", false)');
check(!ev('_smsOn("neo")') && ev('_smsOn("kuiper") && _smsOn("trojans") && _smsOn("comets")'), 'turning the near-Earth asteroids off leaves the rest');
ev('_smsSet("comets", false); _smsSet("trojans", false)');
check(ev('SMS_LAYERS.every(function (k) { return k === "kuiper" ? _smsOn(k) : !_smsOn(k); })'), 'every layer answers its own switch');

if (failures) { console.error(failures + ' failure(s)'); process.exit(1); }
console.log('all passed');
