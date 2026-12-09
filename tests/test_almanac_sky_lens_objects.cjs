// A Moment that looks up (a Starlink train's, a launch's climb) shows the live sky through a lens. The registry's objects
// (the train, the satellites, the plume: almanac-onesky.js _osPaintObjects) were drawn only in the panorama, so the
// train the Moment was about vanished and could not be tapped. Executed from the shipped source (almanac-sky.js _skyPaint).
//
// Run: node tests/test_almanac_sky_lens_objects.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-sky.js'), 'utf8');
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

const ctx = { console };
vm.createContext(ctx);
vm.runInContext(
  'var painted = 0, actors = 0, _skyTimers = {}, performance = { now: function () { return 0; } };' +
  'var c2d = { clearRect: function () {}, drawImage: function () {}, save: function () {}, restore: function () {}, beginPath: function () {}, rect: function () {}, clip: function () {} };' +
  'function _osFrame() {} function _skyAwaitingGPU() { return false; } function _skyPaintBase() {} function _skyGroundOn() { return false; } function _skyRedOn() { return false; } function _skyMaybeSettle() {}' +
  'function _skyYh() { return 1; } function _skyPaintActors(ctx, s) { actors++; _osPaintObjects(ctx, s); } function _skyCardMark() {} function _osCardScene() { return ""; }' +
  'function _osPaintObjects() { painted++; }' +
  'function sky(lens, hosted) { return { lens: lens, hosted: hosted, eph: {}, W: 10, H: 10, base: {}, baseBodies: [], actors: [], canvas: { isConnected: true, getContext: function () { return c2d; } } }; }', ctx);
vm.runInContext(extractFn('_skyPaint'), ctx);
const run = (s) => vm.runInContext(s, ctx);

run('_skyState = sky({ fov: 60 }, false); _skyPaint(0);');
check(run('painted') === 1, 'through a Moment\'s lens the registry\'s objects are drawn (and so tappable)');
check(run('actors') === 0, 'and the panorama\'s decor is not');
run('painted = 0; _skyState = sky(null, false); _skyPaint(0);');
check(run('painted') === 1, 'the panorama draws them once, as before');
process.exit(failures ? 1 : 0);
