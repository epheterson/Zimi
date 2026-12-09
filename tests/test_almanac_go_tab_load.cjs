// A Go sheet tab whose file fails to load (Missions' almanac-sent.js, Moments' almanac-moments.js) says so with a Retry,
// instead of showing Loading for good; a render does not ask again on its own (no load loop), the Retry or the sheet
// opened again does. Executed from the shipped source with a stand-in loader.
//
// Run: node tests/test_almanac_go_tab_load.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const earth = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-earth.js'), 'utf8');
const ui = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-3dui.js'), 'utf8');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
function extractFn(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function ' + name + ' not found');
  let depth = 0;
  for (let j = src.indexOf('{', start); j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}' && --depth === 0) return src.slice(start, j + 1);
  }
  throw new Error('unbalanced braces in ' + name);
}
function line(src, re) { const m = src.match(re); if (!m) throw new Error(re + ' not found'); return m[0]; }

const ctx = { Promise, console };
vm.createContext(ctx);
vm.runInContext(
  'var loads = [], answers = [], renders = 0;' +
  'function _aeLoadJs(src) { loads.push(src); return Promise.resolve(answers.shift()); }' +
  'function _aeGoRender() { renders++; } function _almEsc(s) { return s; } function _aeT(k) { return k; }' +
  'var AE_SENT_JS = "sent.js", AE_MOMENTS_JS = "moments.js"; var _momTabHtml; var _ae = {};' +
  line(earth, /var AE_GO_LOADING = [^;]+;/) + line(earth, /var AE_GO_TAB_LOADS = \[\];/) +
  'var _aeSentScript = { asked: false }; var _aeMomWanted = { asked: false };', ctx);
for (const f of ['_aeGoTabLoad', '_aeGoTabRetry', '_aeGoTabWait', '_aeSentStart']) vm.runInContext(extractFn(earth, f), ctx);
vm.runInContext(extractFn(ui, '_aeMomentsStart'), ctx);
// The row for a group's place: the real one draws a status line; only its two special keys matter here.
vm.runInContext('function _aeGoRow(k) { return k === AE_GO_FAILED ? "FAILED" : k === AE_GO_LOADING ? "LOADING" : k; }', ctx);
const run = (s) => vm.runInContext(s, ctx);
const tick = () => new Promise((r) => setTimeout(r, 0));

(async () => {
  run('answers.push(false)');
  run('_aeSentStart()');
  check(run('_aeGoTabWait(_aeSentScript)').indexOf('LOADING') >= 0, 'while the Missions file loads, its tab says Loading');
  await tick();
  check(run('_aeSentScript.asked') === 'failed', 'a failed load is remembered as failed');
  check(run('_aeGoTabWait(_aeSentScript)').indexOf('FAILED') >= 0, 'and the tab says it did not load, not Loading');
  const n = run('loads.length');
  run('_aeSentStart(); _aeSentStart();');
  check(run('loads.length') === n, 'a render asking again does not load again (no loop)');
  run('answers.push(true); _aeGoTabRetry(); _aeSentStart();');
  await tick();
  check(run('loads.length') === n + 1 && run('_aeSentScript.asked') === 'ok', 'Retry (or the sheet opened again) asks once more, and it loads');

  run('answers.push(false); _aeMomentsStart();');
  await tick();
  check(run('_aeMomWanted.asked') === 'failed' && run('_aeGoTabWait(_aeMomWanted)').indexOf('FAILED') >= 0, 'Moments: a failed load says so too');
  run('answers.push(true); _aeGoTabRetry(); _aeMomentsStart();');
  await tick();
  check(run('_aeMomWanted.asked') === 'ok', 'and loads on the next explicit ask');
  process.exit(failures ? 1 : 0);
})();
