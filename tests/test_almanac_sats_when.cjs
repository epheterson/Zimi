// The all-satellites layer draws only what flew at the instant shown. Executed from the shipped source:
// - a satellite launched after the instant shown is not drawn, at a Moment or not;
// - after a jump in time (a launch pad decades ago) the swarm sampled for the old instant is hidden until the new
//   instant's own sample is in, instead of drawing today's satellites over the old Earth for a beat.
//
// Run: node tests/test_almanac_sats_when.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-sats.js'), 'utf8');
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
function constLine(name) {
  const m = src.match(new RegExp('var ' + name + ' = [^;]+;'));
  if (!m) throw new Error(name + ' not found');
  return m[0];
}

const DAY = 86400000, NOW = Date.UTC(2026, 10, 9), ORIGIN = Date.UTC(2000, 0, 1), LAUNCH0 = Date.UTC(1957, 0, 1);
const ctx = { Math, Date, Object, console, MS_PER_DAY: DAY };
vm.createContext(ctx);
vm.runInContext('var AS_EPOCH_ORIGIN_MS = ' + ORIGIN + ', AS_LAUNCH_ORIGIN_MS = ' + LAUNCH0 + ';' +
  'var AS_AGE_FRESH_DAYS = 3, AS_AGE_GONE_DAYS = 45, AS_LEO_GONE_DAYS = 14, AS_EXTRAP_MAX_S = 30, AS_RESAMPLE_MS = 1000, AS_FAST_RATE = 600;' +
  constLine('AS_JUMP_MS') + 'var _momOn = false; function _momActive() { return _momOn; }', ctx);
for (const f of ['_asEpochMs', '_asLaunched', '_asAtMoment', '_asMomentOn', '_asGoneDays', '_asAges', '_asFlying', '_asSatFrame']) vm.runInContext(extractFn(f), ctx);

// Two satellites with elements made a day before now: one launched years ago, one launched next week.
const epochDays = (NOW - DAY - ORIGIN) / DAY;
vm.runInContext('var _as = { data: { n: 2, epoch: [' + epochDays + ', ' + epochDays + '], launch: [' + Math.round((Date.UTC(2015, 0, 1) - LAUNCH0) / DAY) + ', ' +
  Math.round((NOW + 7 * DAY - LAUNCH0) / DAY) + '], orbit: [1, 1], fetched: new Date(' + NOW + ').toISOString() } };', ctx);
const flying = (i, ms) => vm.runInContext('_asFlying(' + i + ', ' + ms + ', _asAges(' + ms + ')(' + i + '), _asMomentOn())', ctx);
const realNow = Date.now;
ctx.Date.now = () => NOW;
check(flying(0, NOW) === true, 'a satellite launched years ago flies today');
check(flying(1, NOW) === false, 'a satellite launched next week is not drawn today, though its elements are fresh');
check(flying(1, NOW + 8 * DAY) === true, 'and is drawn once launched');
vm.runInContext('_momOn = true', ctx);
check(flying(1, NOW) === false, 'nor at a Moment');
vm.runInContext('_momOn = false', ctx);
check(flying(0, Date.UTC(1969, 6, 16)) === false, 'nothing of today is drawn over 1969');
ctx.Date.now = realNow;

// The frame after a jump: the old sample is not drawn, the new instant's sample is asked for.
vm.runInContext(
  'var asked = []; var _almRate = 1; var _ae = { target: "earth", gl: { scene: 1 } };' +
  'function _asStandSkyOff() {} _asStandSkyOff.registered = 1; _as.data = 1;' +
  'function _asMakeCloud() {} function _asSyncBar() {} function _asSelect() {} function _asSample(ms) { asked.push(ms); }' +
  'function _aeEqEq() { return 0; } function _aeClamp(v, a, b) { return Math.max(a, Math.min(b, v)); } function _aeLen() { return 1; } function _asNearK() { return 1; } function _asAlphas() {}' +
  'var cloud = { visible: true, rotation: {}, material: { uniforms: { dt: {}, sunDir: { value: { set: function () {} } } } } };' +
  'Object.assign(_as, { on: true, state: "ready", cloud: cloud, scene: 1, sel: -1, posting: false, sampleMs: ' + NOW + ' });', ctx);
const PAD = Date.UTC(1969, 6, 16, 13, 31);
vm.runInContext('_asSatFrame(' + PAD + ', { sun: [1, 0, 0] })', ctx);
check(vm.runInContext('cloud.visible', ctx) === false, 'after a jump to 1969 the swarm sampled for today is hidden');
check(vm.runInContext('asked.length === 1 && asked[0] === ' + PAD, ctx), 'and the shown instant\'s own sample is asked for');
vm.runInContext('_as.sampleMs = ' + PAD + '; asked = [];', ctx);
vm.runInContext('_asSatFrame(' + (PAD + 500) + ', { sun: [1, 0, 0] })', ctx);
check(vm.runInContext('cloud.visible', ctx) === true, 'once that sample is in, the layer draws again');
vm.runInContext('_as.sampleMs = ' + PAD + '; cloud.visible = true;', ctx);
vm.runInContext('_asSatFrame(' + (PAD + 20000) + ', { sun: [1, 0, 0] })', ctx);
check(vm.runInContext('cloud.visible', ctx) === true, 'an ordinary step of the clock keeps drawing between samples');

process.exit(failures ? 1 : 0);
