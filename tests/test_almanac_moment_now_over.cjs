// Two ways a Moment's choice went wrong, executed from the shipped source (almanac-moments.js, almanac.js):
// - a Moment within the current minute (saved now, picked at once at 1x) went through Back to Today, which dropped it, and
//   the 3D view was then landed on nothing (a TypeError): the Moment's jump now stays where it lands;
// - "Over me" answered after the sheet was put away still moved the Almanac's time and place: only the row still on
//   screen, with nothing newer asked, acts on its answer.
//
// Run: node tests/test_almanac_moment_now_over.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const mom = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-moments.js'), 'utf8');
const alm = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac.js'), 'utf8');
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

const ctx = { Promise, console, Date, isFinite };
vm.createContext(ctx);
vm.runInContext(
  'var _mom = { active: null }, landed = [], backToToday = 0, _almRate = 1, _almFocus = null, _almLinkPlace = null, _almSelectedTz = null;' +
  'function _almValidLatLon() { return true; } function _getLocation() { return null; } function _almTzForLocation() { return "UTC"; }' +
  'function _momEclipseLook() { return null; } function _momFaceApply() {} function _momSkySync() {} function _momFaceSync() {} function _momPaintAll() {} function _momChanged() {}' +
  'function _momLoadLaunches() { return Promise.resolve(); } var MOM_LAUNCH_PITCH_DEG = 10;' +
  'function _almTravelUnfreeze() {} var _almTravelThrottleAt = {}, _almCanvasPace = {};' +
  'function _almIsLiveNow() { return true; } function _almClampInstant(t) { return t; } function _almClockSync() {} function _almSyncSelectedToFocus() {} function _almRepaintFocus() {}' +
  'function _almBackToToday() { backToToday++; _mom.active = null; }' +   // as the real one does, through _momReset
  'function _momLand(m) { landed.push(m.t); }', ctx);
for (const f of ['_almClockGoTo', '_almScrubSettle']) vm.runInContext(extractFn(alm, f), ctx);
vm.runInContext(extractFn(mom, '_momSet'), ctx);
const run = (s) => vm.runInContext(s, ctx);
const tick = () => new Promise((r) => setTimeout(r, 0));

(async () => {
  let threw = null;
  try { run('_momSet({ name: "now", lat: 10, lon: 20, t: Date.now() })'); } catch (e) { threw = e; }
  check(!threw, 'picking a Moment of this very minute does not throw' + (threw ? ' (' + threw.message + ')' : ''));
  check(run('backToToday') === 0 && !!run('_mom.active') && run('landed.length') === 1, 'it stays a Moment, and the view lands on it');
  check(run('_almClockGoTo.length') === 2 && run('(_almScrubSettle(Date.now()), backToToday)') === 1, 'an ordinary jump to now still snaps to live time');

  // Over me: the search answers after the sheet was put away.
  vm.runInContext(extractFn(mom, '_momClick'), ctx);
  run('var msgs = [], sets = [], libs = null, LL = { id: "L1", name: "Train" };' +
    'function _momLaunchOf() { return LL; } function _momHere() { return { lat: 1, lon: 2 }; } function _momMsg(s) { msgs.push(s); } function _aeT(k) { return k; }' +
    'function _momLibs() { return new Promise(function (r) { libs = r; }); } function _momSight() { return { t: 5 }; } var _asLook = null;' +
    'function _momClose() {} function _momPlaceName() { return "here"; } var _momSheet = { sheet: null };' +
    'var shown = true, row = { isConnected: true, getClientRects: function () { return shown ? [1] : []; }, getAttribute: function () { return "L1"; } };' +
    'var btn = { getAttribute: function () { return "over"; }, closest: function (s) { return s === ".alm-mom-row" ? row : btn; } };' +
    '_momSet = function (m) { sets.push(m.t); _mom.overAsk = null; };');
  run('_momClick({ target: btn }, function () {})');
  run('shown = false');   // the Go sheet put away while the satellite libraries load
  run('libs()');
  await tick();
  check(run('sets.length') === 0, 'an Over me answered after the sheet was put away changes nothing');
  run('shown = true; _momClick({ target: btn }, function () {}); libs();');
  await tick();
  check(run('sets.length') === 1, 'an Over me answered while its row is on screen goes there');
  process.exit(failures ? 1 : 0);
})();
