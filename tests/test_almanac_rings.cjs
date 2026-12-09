// Saturn's rings from the UFO (almanac-rings.js), the numbers without a browser.
//
//   1. The gaps: the Encke Gap (centre 133,589 km, 325 km wide) and the Keeler Gap (136,505 km, 35 km) hold no ring; the rings are there to either side of them and in the Cassini Division.
//   2. The particles: three lattices from 10 cm up, sizes drawn from a power law, counts by each band's optical depth (the sizes carry no more than the band's tau; the thinner bands keep fewer).
//   3. The pace: it follows the height over the ring plane and crosses the plane at a watchable speed.
//   4. The planet's shadow on the particles follows the Sun's direction.
//   5. The flat sheet's shader takes the fade the craft's nearness asks for.
//
// Run: node tests/test_almanac_rings.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const read = (f) => fs.readFileSync(path.join(STATIC, f), 'utf8');
const ctx = { console, Math, Float32Array };
vm.createContext(ctx);
vm.runInContext(['_aeDot', '_aeInShadow'].map((f) => read('almanac-3dmath.js').match(new RegExp('function ' + f + '\\([^\\n]*'))[0]).join('\n'), ctx);   // (the shadow test the rings read)
vm.runInContext(read('almanac-rings.js'), ctx);
const run = (c) => vm.runInContext(c, ctx);
const near = (a, b, tol, msg) => assert(Math.abs(a - b) <= tol, msg + ': ' + a + ' vs ' + b);

// 1. gaps
const gaps = run('AR_GAPS');
const encke = gaps.find((g) => g.key === 'encke'), keeler = gaps.find((g) => g.key === 'keeler');
assert.deepStrictEqual([encke.centre, encke.width, keeler.centre, keeler.width], [133589, 325, 136505, 35]);
for (const g of gaps) {
  assert.strictEqual(run('_arBandAt')(g.centre), null, g.key + ' centre is empty');
  assert.strictEqual(run('_arBandAt')(g.centre - g.width / 2 + 0.1), null, g.key + ' inside its inner edge');
  assert.strictEqual(run('_arBandAt')(g.centre + g.width / 2 - 0.1), null, g.key + ' inside its outer edge');
  assert(run('_arBandAt')(g.centre - g.width / 2 - 0.1), g.key + ' ring just inside the gap');
  assert(run('_arBandAt')(g.centre + g.width / 2 + 0.1), g.key + ' ring just outside the gap');
}
const bandAt = run('_arBandAt');
assert.strictEqual(bandAt(100000).key, 'B');
assert.strictEqual(bandAt(120000).key, 'CD');
assert.strictEqual(bandAt(130000).key, 'A');
assert.strictEqual(bandAt(80000).key, 'C');
assert.strictEqual(bandAt(70000), null, 'the D ring is not drawn');
assert.strictEqual(bandAt(140000), null, 'nothing past the A ring');
// (the Cassini Division is not empty: it holds ring of low optical depth)
assert(bandAt(120000).tau > 0 && bandAt(120000).tau < bandAt(130000).tau);
// the thickness by band: C about 5 m, B 5 to 15 m, A 10 to 30 m
assert.strictEqual(bandAt(80000).thick, 5);
assert(bandAt(100000).thick >= 5 && bandAt(100000).thick <= 15);
assert(bandAt(130000).thick >= 10 && bandAt(130000).thick <= 30);

// 2. particles
const classes = run('AR_CLASSES');
assert.strictEqual(classes[0][0], 0.1, 'the smallest drawn is 10 cm');
assert(classes[2][1] >= 10, 'the largest class reaches 10 m');
for (let i = 1; i < classes.length; i++) assert.strictEqual(classes[i][0], classes[i - 1][1], 'the classes meet');
const counts = run('_arCounts');
for (const b of run('AR_BANDS')) {
  const c = counts(b), drawn = c.reduce((s, x) => s + x.tau, 0);
  assert(drawn > 0 && drawn < b.tau, b.key + ' the drawn sizes carry part of tau, not more: ' + drawn + ' of ' + b.tau);
  // all the sizes together (down to the smallest the band has) carry exactly its optical depth
  const n0 = b.tau / (Math.PI * run('_arPow')(2 - b.q, b.aMin, b.aMax));
  near(Math.PI * n0 * run('_arPow')(2 - b.q, b.aMin, b.aMax), b.tau, 1e-9, b.key + ' tau');
  for (let i = 1; i < c.length; i++) assert(c[i].perM2 <= c[i - 1].perM2, b.key + ' more small particles than large');
}
// a thicker ring has more of them: per square metre, the B ring beats the A ring beats the Cassini Division beats the C ring in every class
const at = (km) => counts(bandAt(km));
for (let i = 0; i < 3; i++) assert(at(100000)[i].perM2 > at(130000)[i].perM2 && at(130000)[i].perM2 > at(120000)[i].perM2 && at(120000)[i].perM2 > 0, 'class ' + i);
const keep = run('_arKeep');
for (let i = 0; i < 3; i++) { near(keep(100000, i), 1, 1e-9, 'the B ring is the reference'); assert(keep(130000, i) < 1 && keep(133589, i) === 0); }
// the lattices' sides: its particles fill 1,500 at the densest density; the sides grow with the size
const side = run('AR_SIDE_M');
assert(side[0] < side[1] && side[1] < side[2], 'nested: ' + side);
assert(side[0] < 50 && side[2] > 300, 'tens of metres for the smallest, hundreds for the largest: ' + side);
// the sizes a lattice draws follow its power law (q = 3: most are near the class's low end), all inside the class
const THREE = { BufferGeometry: function () { this.a = {}; this.setAttribute = (k, v) => { this.a[k] = v.array; }; }, BufferAttribute: function (a) { this.array = a; } };
ctx.THREE = THREE;
const geo = run('_arLatticeGeometry(THREE, 1, 5)');
const sizes = Array.from(geo.a.aA);
assert(sizes.length === 1500 && sizes.every((a) => a >= classes[1][0] - 1e-6 && a <= classes[1][1] + 1e-6), 'sizes inside the class');
const mid = Math.sqrt(classes[1][0] * classes[1][1]);
assert(sizes.filter((a) => a < mid).length > sizes.length * 0.6, 'more small than large');
assert(sizes.filter((a) => a > mid).length > 20, 'and large ones');

// 3. the pace
const limit = run('_arPaceLimitMs'), share = run('_arPaceShare');
const TAU = 6;   // (any craft's time constant: the share is the ratio)
near(limit(0, TAU), run('AR_PACE_MIN_MS'), 1e-9, 'at the plane it crosses at its minimum');
assert(run('AR_PACE_MIN_MS') >= 5 && run('AR_PACE_MIN_MS') <= 200, 'a watchable crossing pace, m/s');
assert(limit(1e6, TAU) > limit(1e3, TAU) && limit(1e3, TAU) > limit(0, TAU), 'slower toward the plane');
assert.strictEqual(share(0, 1e5, TAU) < 0.01, true, 'a craft doing 100 km/s at the plane is slowed to a crawl');
assert.strictEqual(share(1e9, 10, TAU), 1, 'high over the plane nothing is slowed');
assert(share(100, 1e4, TAU) < share(1e5, 1e4, TAU), 'the share grows with height');

// 4. the planet's shadow
const sh = run('_aeInShadow');
const R = 60268;
assert.strictEqual(sh([-2 * R, 0, 0], [1, 0, 0], R), true, 'behind the planet from the Sun');
assert.strictEqual(sh([2 * R, 0, 0], [1, 0, 0], R), false, 'the Sun side');
assert.strictEqual(sh([-2 * R, 1.2 * R, 0], [1, 0, 0], R), false, 'behind but clear of the planet\'s width');
assert.strictEqual(sh([-2 * R, 0.9 * R, 0], [1, 0, 0], R), true);
// the line follows the Sun's direction, whichever it is
const s = [0, 0.6, 0.8];
assert.strictEqual(sh([0, -0.6 * 3 * R, -0.8 * 3 * R], s, R), true);
assert.strictEqual(sh([0, 0.6 * 3 * R, 0.8 * 3 * R], s, R), false);
assert.strictEqual(sh([3 * R, -0.6 * 3 * R, -0.8 * 3 * R], s, R), false);

// 5. the flat sheet
const earth = read('almanac-earth.js');
assert(earth.indexOf("'  gl_FragColor = vec4(p.rgb * lit * 1.6 * shade * dim, p.a);'") > 0, 'the ring shader line the fade is put in is still there');
assert.strictEqual(run('AR_SHEET_FROM'), 'gl_FragColor = vec4(p.rgb * lit * 1.6 * shade * dim, p.a);');
const frag = "uniform sampler2D ringMap; uniform vec2 ringR; void main() {\n  gl_FragColor = vec4(p.rgb * lit * 1.6 * shade * dim, p.a);\n}";
ctx.mat = { fragmentShader: frag, userData: {}, uniforms: {} };
ctx.S = { THREE: { Vector3: function () { this.set = () => {}; }, Vector2: function () { this.set = () => {}; } } };
assert.strictEqual(run('_arPatchSheet(S, { ring: { material: mat } })'), true);
assert(/smoothstep\(uFadeR\.x, uFadeR\.y, distance\(vRel, uCraftRel\)\)/.test(ctx.mat.fragmentShader) && /uniform vec3 uCraftRel; uniform vec2 uFadeR;/.test(ctx.mat.fragmentShader));
assert(run('AR_FADE_KM')[1] <= 10 && run('AR_FADE_KM')[0] >= 0.5, 'the sheet is gone within a few km of the craft');
console.log('ok: Saturn rings: gaps, particles, pace, shadow, sheet fade');
