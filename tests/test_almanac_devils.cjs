// Mars dust devils (zimi/static/almanac-devils.js), the numbers without a browser. The rendered picture is the phone pass of the lane's screenshots.
//
//   1. Mars's solar longitude: Perseverance landed in northern early spring (Ls about 5 degrees); the year turns at 0.
//   2. Season and day: Jezero (north) and Gale (south) have devils in their own spring and summer, many at midday, none in the dark.
//   3. Every devil a slot raises is inside the published ranges (width, drift, life), starts outside the walker's own few metres, and is the same for the same seed.
//   4. The sunset's colours: the Mars atmosphere's extinction lets blue through longest, so the Sun is blue-white low down (almanac-standgl.js AE_ST_ATMO.mars).
//
// Run: node tests/test_almanac_dust.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', f), 'utf8');
const earth = read('almanac-earth.js');
const grab = (src, re) => { const m = src.match(re); if (!m) throw new Error(String(re) + ' not found'); return m[0]; };

const ctx = {
  console, Math,
  _aeRad: (d) => d * Math.PI / 180,
  _smoothstep: (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); },
  AE_THREE_DOUBLE_SIDE: 2,
};
vm.createContext(ctx);
vm.runInContext(grab(earth, /var AE_PHEN = \{[^;]*\};/) + '\n' + grab(earth, /var AE_STAND_MARS_TAU = [\d.]+;/), ctx);
vm.runInContext('var MS_PER_DAY = 86400000, JD_UNIX_EPOCH = 2440587.5, JD_J2000 = 2451545.0;\n' + grab(read('almanac-3dmath.js'), /function _aeDaysJ2000\(ms\) \{[^\n]*\}/) + '\n' + grab(read('almanac-onesky.js'), /function _osMulberry\(a\) \{[\s\S]*?\n\}\n/), ctx);   // (the shared day count and generator the devils use)
vm.runInContext(read('almanac-devils.js'), ctx, { filename: 'almanac-devils.js' });
const run = (c) => vm.runInContext(c, ctx);
const P = run('AE_PHEN');

// 1. Ls
{
  const ls = (iso) => run(`_asMarsLs(${Date.parse(iso)})`);
  const landing = ls('2021-02-18T20:55:00Z');
  assert.ok(landing > 3.5 && landing < 7, 'Perseverance landed at Ls about 5: ' + landing);
  const year = ls('2021-02-08T00:00:00Z');
  assert.ok(year < 2 || year > 358, 'Mars year 36 began about 2021-02-08: ' + year);
  const later = ls('2021-02-08T00:00:00Z'), later2 = ls('2021-08-08T00:00:00Z');
  assert.ok(later2 > later + 60 && later2 < 160, 'six Earth months is about 90 degrees: ' + later2);
}

// 2. Season and day
{
  const count = (lat, ls, z) => run(`_asDevilCount(${lat}, ${ls}, ${z})`);
  const jezero = 18.4, gale = -5.4;
  assert.ok(count(jezero, 90, 0.8) >= 4, 'Jezero in its summer at midday has devils: ' + count(jezero, 90, 0.8));
  assert.ok(count(gale, 270, 0.8) >= 4, 'Gale in its summer at midday has devils');
  assert.ok(count(jezero, 270, 0.8) <= 1, 'Jezero in its winter has few');
  assert.ok(count(gale, 90, 0.8) <= 1, 'Gale in its winter has few');
  assert.strictEqual(count(jezero, 90, -0.2), 0, 'none in the dark');
  assert.ok(count(jezero, 90, 0.2) < count(jezero, 90, 0.8), 'fewer with the Sun low');
  assert.ok(count(jezero, 90, 0.8) <= P.dustMax, 'never more than the slots');
}

// 3. The devils a slot raises
{
  const [d0, d1] = P.dustD, [v0, v1] = P.dustV, [l0, l1] = P.dustLifeS;
  let minD = 1e9, maxD = 0, widths = [];
  for (let seed = 1; seed < 60; seed++) for (let slot = 0; slot < P.dustMax; slot++) for (let gen = 0; gen < 8; gen++) {
    const b = run(`_asDevilBorn(${seed}, ${slot}, ${gen})`);
    assert.ok(b.d >= d0 - 1e-9 && b.d <= d1 + 1e-9, 'width in range: ' + b.d);
    assert.ok(Math.abs(b.h - b.d * P.dustH) < 1e-9, 'height follows width');
    const v = Math.hypot(b.vx, b.vy);
    assert.ok(v >= v0 - 1e-9 && v <= v1 + 1e-9, 'drift in range: ' + v);
    assert.ok(b.life >= l0 && b.life <= l1, 'life in range: ' + b.life);
    const r = Math.hypot(b.x, b.y);
    assert.ok(r >= 80 - 1e-9 && r <= 1400 + 1e-9, 'starts at a distance: ' + r);
    minD = Math.min(minD, b.d); maxD = Math.max(maxD, b.d); widths.push(b.d);
  }
  assert.ok(minD < 10 && maxD > 80, 'the whole range is used: ' + minD + ' to ' + maxD);
  widths.sort((a, b) => a - b);
  const median = widths[widths.length >> 1];
  assert.ok(median > 15 && median < 40, 'most are small (log-uniform): median ' + median);
  assert.deepStrictEqual(JSON.stringify(run('_asDevilBorn(7, 2, 3)')), JSON.stringify(run('_asDevilBorn(7, 2, 3)')), 'the same seed, the same devil');
  assert.notStrictEqual(JSON.stringify(run('_asDevilBorn(7, 2, 3)')), JSON.stringify(run('_asDevilBorn(7, 2, 4)')), 'the next generation is another');
}

// 4. The blue sunset: along a horizon path the blue light is the least dimmed, so the Sun's disc goes blue-white low down.
{
  const atmo = grab(read('almanac-standgl.js'), /mars: \{ ray: \[[^\]]*\], hR: [\d.]+, mie: \{ ext: \[[^\]]*\], alb: \[[^\]]*\], g: \[[^\]]*\]/);
  const m = vm.runInContext('({' + atmo + ' } } }).mars', ctx);
  const ext = m.ray.map((r, i) => r + m.mie.ext[i]);   // per km, red green blue
  const R = 3389.5, path = Math.sqrt(2 * Math.PI * R * m.hR);   // the column along the horizon, in scale heights
  const T = ext.map((k) => Math.exp(-k * m.hR * (path / m.hR)));
  assert.ok(T[2] > T[1] && T[1] > T[0], 'blue passes most: ' + T.join(' '));
  assert.ok(T[2] / T[0] > 2, 'much more blue than red at the horizon: ' + T[2] / T[0]);
  assert.ok(m.mie.g[2] > m.mie.g[0], 'and blue scatters further forward: a blue glow round the low Sun');
}
console.log('almanac dust: ok');
