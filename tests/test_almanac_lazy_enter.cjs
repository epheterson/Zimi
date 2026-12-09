// Two files the 3D view fetches on first use, asked for again while they load. Executed from the shipped source:
// - the HD tiles' file (almanac-hd.js): a GL scene built again while it loads (the GPU given back and taken again) gets its
//   HD once it is in, and the old scene gets nothing;
// - Side by side (almanac-spin.js): chosen from the Earth, then the Moon picked, then Side by side again while the file
//   loads, it is entered once, with the Moon as the way back.
//
// Run: node tests/test_almanac_lazy_enter.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-earth.js'), 'utf8');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
function extractFn(name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function ' + name + ' not found');
  let depth = 0;
  for (let j = src.indexOf('{', start); j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}' && --depth === 0) return src.slice(start, j + 1);
  }
  throw new Error('unbalanced braces in ' + name);
}

const ctx = { Promise, console, setTimeout };
vm.createContext(ctx);
vm.runInContext(
  // The loader as almanac-earth.js has it (one promise a file, every asker answered), over a load the test settles.
  'var settle = {}, _aeScripts = {}, _aeScriptsRan = {};' +
  'function _almScript(src) { return new Promise(function (r) { settle[src] = r; }); }' +
  'var hdLoads = [], spins = [], AE_HD_JS = "hd.js", AE_SPIN_JS = "spin.js", AE_SPIN_KEY = "spin";' +
  'function _aeHdLoad(S) { hdLoads.push(S.name); } function _aeMarkViews() {}' +
  'var _ae = { hdInstalled: true, gl: null, preset: null, spin: null };', ctx);
for (const f of ['_aeLoadJs', '_aeLoadJsOnce', '_aeHdStart', '_aeEnterSpin']) vm.runInContext(extractFn(f), ctx);
const run = (s) => vm.runInContext(s, ctx);
const tick = () => new Promise((r) => setTimeout(r, 0));

(async () => {
  run('var S1 = { name: "old" }, S2 = { name: "new" }; _ae.gl = S1; _aeHdStart(S1); _ae.gl = S2; _aeHdStart(S2);');
  run('settle["hd.js"](true)');
  await tick();
  check(JSON.stringify(run('hdLoads')) === '["new"]', 'the scene built again while the HD file loaded gets its HD, the old one none (got ' + JSON.stringify(run('hdLoads')) + ')');

  // Side by side: the file never ran before; the person picks it from the Earth, then the Moon, then it again.
  run('_ae.preset = "spin"; _aeEnterSpin("earth"); _ae.preset = "moon"; _ae.preset = "spin"; _aeEnterSpin("moon");');
  run('function _aeSpinEnter(from) { spins.push(from); _ae.spin = {}; }');
  run('settle["spin.js"](true)');
  await tick();
  check(JSON.stringify(run('spins')) === '["moon"]', 'Side by side is entered once, its way back the Moon it was last chosen from (got ' + JSON.stringify(run('spins')) + ')');
  // A craft's model file that does not come: the selection waiting on it (reduced motion) goes on, once, to the craft's dot.
  run('var AE_CRAFT_JS = "craft.js", AE_CRAFT_FILE_RETRY_MS = 5, _aeCraft = {}, went = 0;');
  vm.runInContext(extractFn('_aeCraftLoad'), ctx);
  run('_aeCraftLoad("voyager", function () { went++; }); _aeCraftLoad("voyager", function () { went++; });');
  run('settle["craft.js"](false)');
  await tick();
  check(run('_aeCraft.voyager.failed') === true && run('went') === 1, 'a failed model file releases the flight waiting on it, once (went ' + run('went') + ')');
  process.exit(failures ? 1 : 0);
})();
