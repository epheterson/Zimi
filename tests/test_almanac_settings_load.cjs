// Settings in the 3D view waits for the sheets' file (almanac-3dui.js) the first time. When that file fails to load, the
// tap opens nothing and asks nothing more (the next tap asks again): before, each failure called Settings again, which
// loaded again, for ever, even after the view was left. A tap overtaken by a close is dropped. Executed from the shipped source.
//
// Run: node tests/test_almanac_settings_load.cjs   (exit 0 = pass)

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

const ctx = { Promise, console };
vm.createContext(ctx);
vm.runInContext(
  'var loads = 0, answer = false, ready = false, opened = 0, _aeIsOpen = true, _ae = { setOpen: false }, AE_UI_JS = "ui.js";' +
  'function _aeUiReady() { return ready; } function _aeLoadJs() { loads++; return Promise.resolve(answer); }' +
  'function _aeGoUp() { return true; } var performance = { now: function () { return 0; } }; function _aeById() { return null; } function _aeRenderSettings() {} function _aeDrawerSync() {}', ctx);
vm.runInContext(extractFn('_aeShowSettings'), ctx);
// Past the wait the real function builds the panel; here only that it got there counts.
vm.runInContext('var _real = _aeShowSettings; _aeShowSettings = function (on) { if (on && ready) { opened++; return; } return _real.apply(null, arguments); };', ctx);
const run = (s) => vm.runInContext(s, ctx);
const ticks = async (n) => { for (let i = 0; i < n; i++) await new Promise((r) => setTimeout(r, 0)); };

(async () => {
  run('_aeShowSettings(true)');
  await ticks(20);
  check(run('loads') === 1, 'a failed load is asked for once, not again and again (got ' + run('loads') + ')');
  check(run('opened') === 0, 'and opens nothing');
  run('answer = true; _aeShowSettings(true); ready = true;');
  await ticks(5);
  check(run('loads') === 2 && run('opened') === 1, 'the next tap asks again, and Settings opens once it is in');
  run('ready = false; answer = true; _aeShowSettings(true); _aeShowSettings(false); ready = true;');
  await ticks(5);
  check(run('opened') === 1, 'a tap closed before the file came opens nothing');
  process.exit(failures ? 1 : 0);
})();
