// Io's plumes (almanac-plumes.js, AE_PHEN.plumes, almanac-info.js AE_PLUME_CARD), the numbers without a browser.
//
//   1. Pele and Prometheus stand at the vents the landmarks file names, 300 km and 100 km high.
//   2. The umbrella's envelope z = H - r^2 / (4 H) lands a ring 2 H away: Pele's is the 1,200 km ring Voyager 1 saw.
//   3. A vent seen from a place on Io has the right distance and bearing.
//   4. The sheets: Io's says the heights, Europa's says the plumes are tentative (every language).
//
// Run: node tests/test_almanac_plumes.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const read = (f) => fs.readFileSync(path.join(STATIC, f), 'utf8');
const ctx = {
  console, Math,
  AE_THREE_DOUBLE_SIDE: 2,
  _aeRad: (d) => d * Math.PI / 180,
  _aeNorm: (v) => { const l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; },
  _aeCross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  AE_STAND_BODIES: { io: { km: 1821.6 } },
};
vm.createContext(ctx);
vm.runInContext(read('almanac-earth.js').match(/var AE_PHEN = \{[^;]*\};/)[0], ctx);
vm.runInContext('var DEG_TO_RAD = Math.PI / 180;\n' + read('almanac-3dmath.js').match(/function _aeGreatCircle\([\s\S]*?\n\}\n/)[0], ctx);
vm.runInContext(read('almanac-plumes.js'), ctx);
const run = (c) => vm.runInContext(c, ctx);

// 1. where and how high
const lm = JSON.parse(read('earth/landmarks-v1.json')).io;
const [pele, prom] = run('AE_PHEN.plumes');
for (const [pl, name] of [[pele, 'Pele'], [prom, 'Prometheus']]) {
  const row = lm.find((r) => r[0] === name);
  assert(Math.abs(row[1] - pl.lat) < 0.01 && Math.abs(row[2] - pl.lon) < 0.01, name + ' is where the landmarks put it');
}
assert.strictEqual(pele.km, 300);
assert.strictEqual(prom.km, 100);
assert(pele.lon > 0 && prom.lon < 0 && pele.lat < 0 && prom.lat < 0);   // 255.28 W is 104.72 E; 153.94 W is -153.94

// 2. the umbrella
const env = (H, r) => H - r * r / (4 * H);
for (const pl of [pele, prom]) {
  assert(Math.abs(env(pl.km, 0) - pl.km) < 1e-9, 'tops out at H');
  assert(Math.abs(env(pl.km, 2 * pl.km)) < 1e-9, 'lands at 2 H');
}
assert.strictEqual(2 * 2 * pele.km, 1200);   // the ring is 2 * 2H wide: Voyager 1's 1,200 km

// 3. a vent from a place
const f = run('_apVentFrom(0, 104.72, -18.71, 104.72)');
assert(Math.abs(f.km - 18.71 / 180 * Math.PI * 1821.6) < 1e-6, 'due south by its latitude: ' + f.km);
assert(Math.abs(Math.abs(f.brg) - Math.PI) < 1e-9, 'bearing south');
const east = run('_apVentFrom(0, 0, 0, 90)');
assert(Math.abs(east.km - Math.PI / 2 * 1821.6) < 1e-6 && Math.abs(east.u[0] - 1) < 1e-9, 'a quarter of the world east');

// 4. the sheets
const info = read('almanac-info.js');
assert(/AE_PLUME_CARD = \{ io: 'alm_bi_plumes_io', europa: 'alm_bi_plumes_europa' \}/.test(info));
const langs = ['ar', 'de', 'en', 'es', 'fr', 'he', 'hi', 'pt', 'ru', 'zh'];
for (const lg of langs) {
  const t = JSON.parse(read('i18n/almanac/' + lg + '.json'));
  assert(t.alm_bi_plumes && t.alm_bi_plumes_io && t.alm_bi_plumes_europa, lg + ' has the plume words');
  assert(!/—/.test(t.alm_bi_plumes_io + t.alm_bi_plumes_europa), 'no em dash');
}
const en = JSON.parse(read('i18n/almanac/en.json'));
assert(/Tentative/.test(en.alm_bi_plumes_europa) && /not confirmed/.test(en.alm_bi_plumes_europa), 'Europa: tentative');
assert(/300 km/.test(en.alm_bi_plumes_io) && /100 km/.test(en.alm_bi_plumes_io));
// 5. the dust is pale and sulphur-bright (warm white-yellow: red over green over blue, bright), never a dark or blue-grey wash
const tint = run('AP_TINT'), lum = 0.2126 * tint[0] + 0.7152 * tint[1] + 0.0722 * tint[2];
assert(tint[0] >= tint[1] && tint[1] > tint[2] && tint[0] - tint[2] > 0.15 && tint[0] - tint[2] < 0.5, 'warm, not neutral or blue: ' + tint);
assert(lum > 0.8 && tint[0] > 0.9, 'bright: ' + lum);
assert(run('AP_ALPHA') >= 0.3 && run('AP_ORBIT_LIT') > 0.9, 'dense enough to read against black space');
console.log('ok: Io plumes');
