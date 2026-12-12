// The 3D view's small maths lives once (almanac-3dmath.js, almanac-onesky.js) and the files that once carried their own copy now call it.
// Each copy is kept below verbatim as the oracle, and the shared helper, called the way its new caller calls it, must give the same numbers:
//
//   1. The great circle: a ground's spot (almanac-standhost.js _aeGroundSpot) and a vent's angle and bearing (almanac-plumes.js _apVentFrom) used an
//      arccosine of the dot product; _aeGreatCircle is the haversine, which agrees to well under a millimetre on any world and is better at short range.
//   2. The cylinder of a world's shadow: the facts sheet's (Earth radii, the Sun any length) and Moments' (km, its {x, y, z}) are _aeInShadow.
//   3. The dust devils' generator is mulberry32, the same as _osMulberry, bit for bit.
//   4. The devils' day count is _aeDaysJ2000.
//   5. A vector in a basis carried out of it (_aeBasisApply) is the hand-written multiply the stand, sites, padview and missions files had.
//
// Run: node tests/test_almanac_shared_math.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', f), 'utf8');
const grab = (src, re) => { const m = src.match(re); if (!m) throw new Error(String(re) + ' not found'); return m[0]; };
const math = read('almanac-3dmath.js');

const ctx = { Math };
vm.createContext(ctx);
vm.runInContext('var MS_PER_DAY = 86400000, JD_UNIX_EPOCH = 2440587.5, JD_J2000 = 2451545.0, DEG_TO_RAD = Math.PI / 180;', ctx);
for (const re of [/function _aeRad\(x\) \{[^\n]*\}/, /function _aeDaysJ2000\(ms\) \{[^\n]*\}/, /function _aeGreatCircle\([\s\S]*?\n\}\n/, /function _aeInShadow\(rel, sun, R\) \{[^\n]*\}/,
  /function _aeBasisApply\(f, v\) \{[^\n]*\}/, /function _aeDot\(a, b\) \{[^\n]*\}/, /function _aeScale\(a, s\) \{[^\n]*\}/, /function _aeLen\(a\) \{[^\n]*\}/,
  /function _aeNorm\(a\) \{[^\n]*\}/, /function _aeSub\(a, b\) \{[^\n]*\}/, /function _aeClamp\(x, lo, hi\) \{[^\n]*\}/]) vm.runInContext(grab(math, re), ctx);
vm.runInContext(grab(read('almanac-onesky.js'), /function _osMulberry\(a\) \{[\s\S]*?\n\}\n/), ctx);
const run = (c) => vm.runInContext(c, ctx);

// The removed copies, as they were.
run(`
function oldSpot(lat0, lon0, lat, lon) {
  var la0 = _aeRad(lat0), la = _aeRad(lat), dl = _aeRad(lon - lon0);
  var sg = Math.acos(_aeClamp(Math.sin(la0) * Math.sin(la) + Math.cos(la0) * Math.cos(la) * Math.cos(dl), -1, 1));
  var th = Math.atan2(Math.sin(dl) * Math.cos(la), Math.cos(la0) * Math.sin(la) - Math.sin(la0) * Math.cos(la) * Math.cos(dl));
  return [sg, th];
}
function oldInfoShadow(pos, sun) {
  var s = _aeNorm(sun), along = _aeDot(pos, s);
  return along < 0 && _aeLen(_aeSub(pos, _aeScale(s, along))) < 1;
}
function oldMomLit(posKm, sun, R) {
  var along = posKm.x * sun[0] + posKm.y * sun[1] + posKm.z * sun[2];
  if (along >= 0) return true;
  var px = posKm.x - sun[0] * along, py = posKm.y - sun[1] * along, pz = posKm.z - sun[2] * along;
  return Math.sqrt(px * px + py * py + pz * pz) > R;
}
function oldDevilRng(seed) { var a = seed >>> 0; return function () { a = (a + 0x6D2B79F5) >>> 0; var t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
function oldBasis(b, v) { return [b.x[0] * v[0] + b.y[0] * v[1] + b.z[0] * v[2], b.x[1] * v[0] + b.y[1] * v[1] + b.z[1] * v[2], b.x[2] * v[0] + b.y[2] * v[1] + b.z[2] * v[2]]; }
`);

// A fixed pseudo-random spread of inputs (not the generator under test).
let s = 12345;
const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };

// 1. The great circle: angle and bearing, over far pairs and pairs a few metres apart on a world the Earth's size.
{
  const R_M = 6371000;
  let worstM = 0, worstBrg = 0;
  for (let i = 0; i < 4000; i++) {
    const lat0 = rnd() * 170 - 85, lon0 = rnd() * 360 - 180;
    const near = i % 2 === 0, lat = near ? lat0 + (rnd() - 0.5) * 0.02 : rnd() * 170 - 85, lon = near ? lon0 + (rnd() - 0.5) * 0.02 : rnd() * 360 - 180;
    const [sg, th] = run(`oldSpot(${lat0}, ${lon0}, ${lat}, ${lon})`);
    const gc = run(`_aeGreatCircle(${lat0}, ${lon0}, ${lat}, ${lon}, 1)`);
    worstM = Math.max(worstM, Math.abs(gc.d - sg) * R_M);
    if (gc.d * R_M > 1) worstBrg = Math.max(worstBrg, Math.abs(Math.atan2(Math.sin(gc.bearing - th), Math.cos(gc.bearing - th))));
  }
  assert.ok(worstM < 0.5, 'the arc agrees to under half a metre on the Earth (the arccosine\'s own error at short range): ' + worstM);
  assert.ok(worstBrg < 1e-9, 'the bearing is the same formula (degrees to radians rounded once instead of twice): ' + worstBrg);
}

// 2. The shadow cylinder, both old callers.
{
  for (let i = 0; i < 20000; i++) {
    const pos = [(rnd() - 0.5) * 6, (rnd() - 0.5) * 6, (rnd() - 0.5) * 6], sun = [(rnd() - 0.5) * 3, (rnd() - 0.5) * 3, (rnd() - 0.5) * 3];
    const want = run(`oldInfoShadow(${JSON.stringify(pos)}, ${JSON.stringify(sun)})`);
    assert.strictEqual(run(`_aeInShadow(${JSON.stringify(pos)}, _aeNorm(${JSON.stringify(sun)}), 1)`), want, 'the facts sheet\'s shadow at ' + pos);
    const R = 6378.137, km = pos.map((x) => x * R), sunU = run(`_aeNorm(${JSON.stringify(sun)})`);
    const lit = run(`oldMomLit({ x: ${km[0]}, y: ${km[1]}, z: ${km[2]} }, ${JSON.stringify(sunU)}, ${R})`);
    assert.strictEqual(!run(`_aeInShadow(${JSON.stringify(km)}, ${JSON.stringify(sunU)}, ${R})`), lit, 'Moments\' lit test at ' + km);
  }
}

// 3. The generator, bit for bit, over the seeds the devils make (seed * 7919 + slot * 104729 + gen * 1299709).
{
  for (const seed of [1, 2, 9001, 10800]) for (let slot = 0; slot < 8; slot++) for (const gen of [0, 1, 7, 5000]) {
    const k = seed * 7919 + slot * 104729 + gen * 1299709;
    const a = run(`(function () { var r = oldDevilRng(${k}), o = []; for (var i = 0; i < 12; i++) o.push(r()); return o; })()`);
    const b = run(`(function () { var r = _osMulberry(${k}), o = []; for (var i = 0; i < 12; i++) o.push(r()); return o; })()`);
    assert.deepStrictEqual(Array.from(b), Array.from(a), 'seed ' + k);
  }
}

// 4. The day count.
for (const ms of [0, 946728000000, 1613681700000, 1795716000000, -2208988800000]) {
  assert.strictEqual(run(`_aeDaysJ2000(${ms})`), ms / 86400000 + 2440587.5 - 2451545.0, 'days since J2000 at ' + ms);
}

// 5. The basis multiply.
for (let i = 0; i < 200; i++) {
  const b = { x: [rnd(), rnd(), rnd()], y: [rnd(), rnd(), rnd()], z: [rnd(), rnd(), rnd()] }, v = [rnd() * 9 - 4, rnd() * 9 - 4, rnd() * 9 - 4];
  assert.deepStrictEqual(Array.from(run(`_aeBasisApply(${JSON.stringify(b)}, ${JSON.stringify(v)})`)), Array.from(run(`oldBasis(${JSON.stringify(b)}, ${JSON.stringify(v)})`)));
}

console.log('almanac shared math: ok');
