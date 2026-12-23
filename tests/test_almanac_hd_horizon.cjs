// Which of a world's sharp tiles are in view (almanac-earth.js _aeHdSelect) with the eye in low ground: under the world's mean level,
// where a valley or a crater floor lies (Hadley on the Moon is 2 km under it, Gale on Mars 4.5 km), the world still has a horizon.
// Without one every tile of the world was in view: over 500 at once, some 400 MB on the GPU.
//
//   node tests/test_almanac_hd_horizon.cjs
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const EARTH = fs.readFileSync(path.join(STATIC, 'almanac-earth.js'), 'utf8'), EPHEM = fs.readFileSync(path.join(STATIC, 'almanac-ephem.js'), 'utf8');
let failures = 0;
function check(ok, what) { console.log((ok ? 'ok: ' : 'FAIL: ') + what); if (!ok) failures++; }

function fn(src, name) {
  const at = src.indexOf('\nfunction ' + name + '('), line = src.slice(at + 1, src.indexOf('\n', at + 1));
  return /\}\s*(\/\/.*)?$/.test(line) && line.includes('{') && !line.trim().endsWith('{') ? line : src.slice(at + 1, src.indexOf('\n}', at + 1) + 2);
}
const constants = EARTH.match(/^var AE_HD_[A-Z_]+ = [-\d.e]+;/gm).join('\n');

const PHONE = { w: 390, h: 844, dpr: 3 }, FOV = 50;
class V { constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; }
  clone() { return new V(this.x, this.y, this.z); } applyMatrix4() { return this; }
  add(o) { this.x += o.x; this.y += o.y; this.z += o.z; return this; } sub(o) { this.x -= o.x; this.y -= o.y; this.z -= o.z; return this; }
  normalize() { const l = Math.hypot(this.x, this.y, this.z); this.x /= l; this.y /= l; this.z /= l; return this; } }
class M { copy() { return this; } invert() { return this; } }

const ctx = { Math, PHONE, FOV };
vm.createContext(ctx);
vm.runInContext(constants + '\n' + ['_aeRad', '_aeDot', '_aeSub', '_aeLen'].map((n) => fn(EPHEM, n)).join('\n') + '\n' + ['_aeClamp', '_aeTanHalf', '_aeHdSpan', '_aeHdSelect'].map((n) => fn(EARTH, n)).join('\n') +
  '\nfunction _aeFocalPx() { return PHONE.h / 2 / _aeTanHalf(FOV); } function _aeHdCanSplit(b, z) { return z < b.max; }', ctx);

// The tiles in view from a height over the mean level (km, below it negative), looking along the ground a little down.
function tiles(rKm, latLon, km, downDeg, max) {
  const [la, lo] = latLon.map((x) => x * Math.PI / 180), up = [Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo), Math.sin(la)];
  const north = [-Math.sin(la) * Math.cos(lo), -Math.sin(la) * Math.sin(lo), Math.cos(la)], d = 1 + km / rKm, dn = downDeg * Math.PI / 180;
  const f = north.map((x, i) => x * Math.cos(dn) - up[i] * Math.sin(dn));
  const cam = { position: new V(up[0] * d, up[1] * d, up[2] * d), fov: FOV, aspect: PHONE.w / PHONE.h, getWorldDirection: () => new V(f[0], f[1], f[2]) };
  return ctx._aeHdSelect({ camera: cam, dpr: PHONE.dpr, THREE: { Matrix4: M, Vector3: V } }, { radius: 1, max: max, parent: { matrixWorld: null } });
}

const MOON = 1737.4, MARS = 3389.5, EARTH_KM = 6371, HADLEY = [26.13, 3.63], GALE = [-4.59, 137.44], DEAD_SEA = [31.5, 35.5];
[['Hadley, 1 km under the mean level', MOON, HADLEY, -1, 5], ['Hadley, on foot, 2 km under', MOON, HADLEY, -2, 5], ['Gale, on foot, 4.5 km under', MARS, GALE, -4.5, 6], ['the Dead Sea, 0.43 km under', EARTH_KM, DEAD_SEA, -0.43, 7]].forEach(([name, r, at, km, max]) => {
  const low = tiles(r, at, km, 14, max), over = tiles(r, at, 2, 14, max);
  check(over.length > 3 && low.length <= 2 * over.length, name + ': ' + low.length + ' tiles in view, against ' + over.length + ' from 2 km over the mean level');
});
// The way down has no step: the tiles a height wants change by a few from the one before, across the mean level too.
let before = tiles(MOON, HADLEY, 3, 14, 5).length, step = 0;
for (let km = 2.9; km > -2; km -= 0.1) { const n = tiles(MOON, HADLEY, km, 14, 5).length; step = Math.max(step, Math.abs(n - before)); before = n; }
check(step <= 12, 'down through the mean level the tiles in view never jump (most in 100 m: ' + step + ')');
// From higher than that least height the horizon is the eye's own, as it always was.
const low = +/AE_HD_EYE_LOW = ([\d.]+)/.exec(EARTH)[1];
[100, 10, 2].forEach((km) => check(km / MOON > low, 'from ' + km + ' km up the least height plays no part'));

if (failures) { console.error(failures + ' failed'); process.exit(1); }
console.log('all passed');
