// Titan's seas and sky (almanac-terrain.js AE_TITAN_SEAS, almanac-standgl.js AE_ST_ATMO.titan / AE_ST_WATER), the numbers without a browser.
//
//   1. Kraken Mare and Ligeia Mare lie at their published centres and have the surveyed area; the sea is the liquid's own level, its banks stand a little over it.
//   2. Asking to stand in a sea puts the visit on its north shore, just outside the liquid, with the sea to the south.
//   3. The sky is orange (red over green over blue in the published band), and the ground is lit by about a thousandth of the Sun at the Earth.
//   4. The seas are as smooth as Cassini's radar found them, far smoother than the Earth's.
//
// Run: node tests/test_almanac_titan.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const read = (f) => fs.readFileSync(path.join(STATIC, f), 'utf8');
const ctx = { console, Math, Float32Array, Int16Array, Uint32Array, Uint8Array, DataView, ArrayBuffer, performance: { now: () => Date.now() } };
vm.createContext(ctx);
ctx._almAsset = (p) => p;
vm.runInContext(read('almanac-earth.js').match(/var AE_PHEN = \{[^;]*\};/)[0], ctx);
vm.runInContext(read('almanac.js').match(/var DEG_TO_RAD = [^;]*;/)[0], ctx);
for (const f of ['_aeUnitVec', '_aeGreatCircle']) vm.runInContext(read('almanac-3dmath.js').match(new RegExp('function ' + f + '\\([\\s\\S]*?\\n\\}'))[0], ctx);   // always loaded, so the terrain file leans on them
vm.runInContext(read('almanac-earth.js').match(/var AE_GROUND_REF = [^;]*;/)[0], ctx);   // the ground's reference numbers, which the terrain reads
vm.runInContext(read('almanac-terrain.js'), ctx);
const T = (code) => vm.runInContext(code, ctx);

// 1. where, how big
const seas = T('AE_PHEN.titanSeas');
const kraken = seas.find((s) => s.name === 'Kraken Mare'), ligeia = seas.find((s) => s.name === 'Ligeia Mare');
assert.deepStrictEqual([kraken.lat, kraken.lon], [68, 50]);
assert.deepStrictEqual([ligeia.lat, ligeia.lon], [79.7, 112.1]);
assert.strictEqual(ligeia.areaKm2, 126000);   // Ligeia Mare survey
assert.strictEqual(kraken.areaKm2, 500000);   // Hayes 2016
// the shoreline's mean radius gives the area back (the lobes only reshape it)
for (const s of [kraken, ligeia]) {
  let a = 0, n = 720;
  for (let i = 0; i < n; i++) { const r = ctx._aeLakeRadiusKm(s, i / n * 2 * Math.PI); a += 0.5 * r * r * (2 * Math.PI / n); }
  assert(Math.abs(a / s.areaKm2 - 1) < 0.03, s.name + ' area ' + a);
}
const h = (lat, lon) => ctx._aeTerrainHeight('titan', lat, lon, 0);
assert.strictEqual(h(68, 50).sea, true);
assert.strictEqual(h(79.7, 112.1).h, 0);
assert.strictEqual(h(0, 0).sea, false);
assert.strictEqual(ctx._aeLakeDistKm('earth', 68, 50), Infinity);

// 2. the shore
for (const s of [kraken, ligeia]) {
  const p = ctx._aeLakeShore('titan', s.lat, s.lon);
  assert(p && p.lat > s.lat && p.lon === s.lon, 'north of ' + s.name);
  const d = ctx._aeLakeDistKm('titan', p.lat, p.lon);
  assert(d >= 0 && d < 0.01, s.name + ' shore ' + d + ' km');
  assert.strictEqual(h(p.lat, p.lon).sea, false);
  assert(h(p.lat, p.lon).h > 0 && h(p.lat, p.lon).h < 5, 'bank stands over the liquid: ' + h(p.lat, p.lon).h);
  const south = h(p.lat - 0.05, p.lon);   // a couple of km south, over the sea
  assert.strictEqual(south.sea, true);
}
assert.strictEqual(ctx._aeLakeShore('titan', 0, 0), null);

// 3. the sky and the light
const gl = read('almanac-standgl.js'), earthSrc = read('almanac-earth.js');
const atmo = vm.runInNewContext(
  'var AE_STAND_HAZE_VIS_KM = { venus: 28, titan: 18 };\n' + (gl.match(/var AE_ST_ATMO = \{[\s\S]*?\n\};/) || [''])[0].replace(/AE_STAND_MARS_TAU/g, '1') + '\nAE_ST_ATMO', {});
const sky = atmo.titan.diffuse.sky;
assert(sky[0] > sky[1] && sky[1] > sky[2], 'orange: red over green over blue');
assert(sky[1] / sky[0] > 0.45 && sky[1] / sky[0] < 0.65 && sky[2] / sky[0] < 0.25, 'the orange band ' + sky);
const SATURN_AU = 9.54;   // mean distance from the Sun (NASA Saturn fact sheet)
const sky_light = atmo.titan.diffuse.frac / (SATURN_AU * SATURN_AU);
assert(sky_light > 0.0005 && sky_light < 0.002, 'about a thousandth of the Sun at the Earth: ' + sky_light);

// 4. smooth
const water = vm.runInNewContext((gl.match(/var AE_ST_WATER = \{[^;]*\};/) || [''])[0] + '\nAE_ST_WATER', {});
assert(water.titan.wave < water.earth.wave / 10, 'Titan seas far smoother than the Earth ocean');
assert(Math.max.apply(null, water.titan.deep) < 0.01, 'dark liquid');

// 5. the horizon fade and the shore's irregularity
const graze = vm.runInNewContext((gl.match(/var AE_ST_SEA_GRAZE = \[[^\]]*\];/) || [''])[0] + '\nAE_ST_SEA_GRAZE', {});
assert(graze[0] > 0 && graze[0] < graze[1] && graze[1] < 0.2, 'the sea gives the sky its colour at a grazing angle, a few degrees at most: ' + graze);
// (seen from 2 m up, a sea 1 km off is at a sine of 0.002: all sky; 20 m off, 0.1: itself)
assert(2 / 1000 <= graze[0] + 1e-9 && 2 / 20 >= graze[1], 'a sea a kilometre out is all horizon, one 20 m out is all liquid');
assert(/toSky = uDiffuse > 0\.5 \? 1\.0 - smoothstep\(/.test(gl), 'the liquid mixes toward the sky colour at the horizon, on hazy worlds only');
// the shore is rough at fine scales: its fine lobes (more than 20 a turn) carry a real share of the wander, not the near-circle the first lobes make
for (const s of [kraken, ligeia]) {
  const n = 360, r = []; for (let i = 0; i < n; i++) r.push(ctx._aeLakeRadiusKm(s, i / n * 2 * Math.PI));
  let rough = 0; for (let i = 0; i < n; i++) { const d2 = r[(i + 1) % n] - 2 * r[i] + r[(i + n - 1) % n]; rough += d2 * d2; }
  const mean = Math.sqrt(s.areaKm2 / Math.PI);
  assert(Math.sqrt(rough / n) / mean > 0.0025, s.name + ' shore is irregular at fine scales: ' + Math.sqrt(rough / n) / mean);
  assert(Math.max.apply(null, r) / Math.min.apply(null, r) < 1.7, s.name + ' still one sea');
}
console.log('ok: Titan seas, shore, sky, light, smoothness, horizon fade, rough shore');
