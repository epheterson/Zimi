// Weight and height on foot (zimi/static/almanac-weight.js), without a browser.
//
//   1. The readout's numbers per world: gravity, its ratio to the Earth's, and what a person of a given mass weighs there (a scale set on the Earth).
//   2. A person's own weight and height are kept (and clamped), and the walker's figure scales to the height: the limbs of the figure grow with it.
//   3. The jump is the same legs on every world: it rises v^2/2g and hangs 2v/g, so a walk's own step (almanac-stand.js _aeWalkPlan) lands when that says.
//
// Run: node tests/test_almanac_weight.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', f), 'utf8');
const earth = read('almanac-earth.js');
const grab = (src, re, what) => { const m = src.match(re); if (!m) throw new Error(what + ' not found'); return m[0]; };

const store = {};
const writes = [];
const ctx = {
  console, Math, JSON,
  SK: { ALM_BODY: 'zimi_almanac_body' },
  _rawGet: (k) => (k in store ? store[k] : null),
  _prefWrite: (k, v) => { writes.push([k, v]); if (v == null) delete store[k]; else store[k] = String(v); },
  _aeClamp: (x, lo, hi) => Math.max(lo, Math.min(hi, x)),
  _aeById: () => null,
};
vm.createContext(ctx);
vm.runInContext(grab(earth, /var AE_PHEN = \{[^;]*\};/) + '\n' + grab(earth, /var AE_BODY_FACTS = \{[\s\S]*?\n\};/) + '\n' + 'var ' + grab(earth, /AE_G0 = [\d.]+/) + ';\n' + 'var ' + grab(earth, /AE_KG_PER_LB = [\d.]+/) + ';\n' + grab(earth, /var AE_WALK_JUMP_MS = [\d.]+/) + ';', ctx);
vm.runInContext(read('almanac-weight.js'), ctx, { filename: 'almanac-weight.js' });
const run = (code) => vm.runInContext(code, ctx);

// 1. The numbers per world (a person of 70 kg).
{
  const W = (k) => run(`_aeWeightOn(${JSON.stringify(k)}, { kg: 70, cm: 175 })`);
  const earthW = W('earth'), moon = W('moon'), mars = W('mars'), jup = W('jupiter'), sun = W('sun');
  assert.ok(Math.abs(earthW.kg - 70) < 0.1, 'on the Earth one weighs one\'s mass: ' + earthW.kg);
  assert.ok(Math.abs(moon.ratio - 0.165) < 0.005, 'the Moon pulls about a sixth: ' + moon.ratio);
  assert.ok(Math.abs(moon.kg - 70 * 1.62 / 9.80665) < 1e-9);
  assert.ok(Math.abs(mars.ratio - 0.377) < 0.005, 'Mars about 0.38: ' + mars.ratio);
  assert.ok(Math.abs(mars.kg - 26.4) < 0.2);
  assert.ok(jup.kg > 160 && jup.kg < 170, 'Jupiter: ' + jup.kg);   // 23.1 / 9.80665 * 70
  assert.ok(Math.abs(moon.lb - moon.kg / 0.45359237) < 1e-9, 'pounds come from the same weight');
  assert.ok(sun.g === 274, 'the Sun is a world with a gravity of its own');
  assert.strictEqual(run('_aeWeightOn("nowhere")'), null, 'a body with no gravity on file has no readout');
}

// 2. The person's own: kept, clamped, and the figure follows the height.
{
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodyProfile()'))), { kg: 70, cm: 175 }, 'nothing kept: the default');
  const r = JSON.parse(JSON.stringify(run('_aeBodySave(82, 190)')));
  assert.deepStrictEqual(r, { kg: 82, cm: 190 });
  assert.deepStrictEqual(writes[writes.length - 1], ['zimi_almanac_body', '{"kg":82,"cm":190}'], 'written through the synced preference write');
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodyProfile()'))), { kg: 82, cm: 190 }, 'read back');
  assert.ok(Math.abs(run('_aeWalkerScale()') - 1.9 / 1.78) < 1e-9, 'the figure is drawn to the height');
  assert.ok(Math.abs(run('_aeEyeScale()') - 190 / 175) < 1e-9, 'the eye follows the height');
  // her weight on the Moon is her mass's
  assert.ok(Math.abs(run('_aeWeightOn("moon").kg') - 82 * 1.62 / 9.80665) < 1e-9);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodySave(5000, 20)'))), { kg: 300, cm: 90 }, 'clamped to a person\'s range');
  run('_aeBodyProfile()');
  store['zimi_almanac_body'] = '{"kg":60,"cm":160}';   // changed elsewhere (another device): kept in memory until the change is applied
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodyProfile()'))), { kg: 300, cm: 90 }, 'read once, not per frame');
  run('_aeWeightApplied()');
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodyProfile()'))), { kg: 60, cm: 160 }, 'read again once the change is applied');
  store['zimi_almanac_body'] = 'not json';
  run('_aeWeightApplied()');
  assert.deepStrictEqual(JSON.parse(JSON.stringify(run('_aeBodyProfile()'))), { kg: 70, cm: 175 }, 'a broken value is the default');
  run('_aeBodySave(70, 175)');
  assert.strictEqual(writes[writes.length - 1][1], null, 'the default is not stored');
  assert.ok(Math.abs(run('_aeWalkerScale()') - 1.75 / 1.78) < 1e-9);
  assert.strictEqual(run('_aeEyeScale()'), 1, 'the default person\'s eye is the one Stand here has');
}

// 2b. The figure itself: a limb's reach grows with the scale (almanac-standhost.js _aeWalkerLimb).
{
  const host = read('almanac-standhost.js');
  const limbSrc = grab(host, /function _aeWalkerLimb\(L, yaw, pivot, a, offF\) \{[\s\S]*?\n\}\n/);
  const c2 = { Math, _aeWalkerK: 1 };
  vm.createContext(c2);
  vm.runInContext('var _aeWalkerK = 1;\n' + limbSrc, c2);
  const reach = (k) => {
    const L = { model: { set() {} }, box: [0.17, 0.18, 0.44, [0, 0, 0], 0.05] };
    c2.L = L;
    return vm.runInContext('_aeWalkerK = ' + k + '; _aeWalkerLimb(L, 0, [0, 0, 0], 0, 0)', c2);
  };
  const r1 = reach(1), r2 = reach(2);
  assert.ok(Math.abs(r1[2] + 0.44) < 1e-9, 'the limb hangs its own length: ' + r1[2]);
  assert.ok(Math.abs(r2[2] / r1[2] - 2) < 1e-9, 'twice the figure, twice the reach');
}

// 3. The jump: same take-off speed everywhere, so height and airtime follow gravity.
{
  const J = (g) => run(`_aeJumpOn(${g})`);
  const e = J(9.80665), m = J(1.62), ma = J(3.7);
  assert.ok(Math.abs(e.rise - 0.345) < 0.01, 'about a third of a metre on the Earth: ' + e.rise);
  assert.ok(Math.abs(m.rise / e.rise - 9.80665 / 1.62) < 1e-9, 'six times higher on the Moon');
  assert.ok(Math.abs(m.air / e.air - 9.80665 / 1.62) < 1e-9, 'and six times as long in the air');
  assert.ok(ma.rise > 0.9 && ma.rise < 0.93, 'Mars: ' + ma.rise);
  // and the walk's own step lands when it says
  const stand = read('almanac-stand.js');
  const plan = grab(stand, /function _aeWalkPlan\(w, stick, run, yaw, dt, body\) \{[\s\S]*?\n\}\n/);
  const c3 = { Math, AE_WALK_MS: 1.4, AE_WALK_FAST_RATE: 10, AE_WALK_JUMP_MS: ctx.AE_WALK_JUMP_MS, AE_BODY_FACTS: ctx.AE_BODY_FACTS, _aeClamp: ctx._aeClamp };
  vm.createContext(c3);
  vm.runInContext(plan, c3);
  for (const body of ['earth', 'moon', 'mars', 'jupiter']) {
    const g = ctx.AE_BODY_FACTS[body].gravity, w = { keys: {}, jump: 0, vz: 0, hop: true }, dt = 0.001;
    let t = 0, top = 0;
    c3.w = w;
    do { vm.runInContext('_aeWalkPlan(w, {x:0,y:0}, false, 0, ' + dt + ', ' + JSON.stringify(body) + ')', c3); t += dt; top = Math.max(top, w.jump); } while ((w.jump > 0 || w.vz > 0) && t < 60);
    const want = J(g);
    assert.ok(Math.abs(top - want.rise) / want.rise < 0.02, body + ' rises ' + top + ' not ' + want.rise);
    assert.ok(Math.abs(t - want.air) / want.air < 0.02, body + ' hangs ' + t + ' not ' + want.air);
  }
}
console.log('almanac weight: ok');
