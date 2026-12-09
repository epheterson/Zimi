// The UFO's flight maths on the real almanac-fly.js, without a browser: a context holding the Almanac's files and a
// small scene (the Earth at the origin, the Moon, the Sun's shown place, Mars and Neptune far off), which a node test
// flies a craft through. Used by tests/test_almanac_ufo_*.cjs.
//
//   const { S, fly } = require('./ufo_world.cjs');
//   fly(source, ...args)   evaluates `(source)(...args)` inside the context

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const almSrc = fs.readFileSync(path.join(STATIC, 'almanac.js'), 'utf8');

function extractFn(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function ' + name + ' not found');
  let i = src.indexOf('{', start), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error('unbalanced braces extracting ' + name);
}

const S = { Math, Date, Intl, Object, JSON, console, String, Number, Array, isNaN, window: {}, document: { getElementById: () => null } };
vm.createContext(S);
S._almAsset = (p) => p;
vm.runInContext(require('./sk.cjs')(), S);
vm.runInContext(
  'var JD_UNIX_EPOCH = 2440587.5; var JD_J2000 = 2451545.0; var MS_PER_DAY = 86400000;' +
  'var JULIAN_CENTURY = 36525; var DEG_TO_RAD = Math.PI / 180;' +
  'function t(k) { return k; }', S);
for (const fn of ['_dateToJD', '_jdnToGregorian', '_cnDeltaTdays', '_computeEclipses']) vm.runInContext(extractFn(almSrc, fn), S);
vm.runInContext(fs.readFileSync(path.join(STATIC, 'almanac-orrery.js'), 'utf8'), S);
vm.runInContext(require('./moon_model.cjs')(), S);
for (const f of ['almanac-3dmath.js', 'almanac-3dinput.js', 'almanac-earth.js', 'almanac-fly.js']) vm.runInContext(fs.readFileSync(path.join(STATIC, f), 'utf8'), S);

S._ae = {
  scene: { moon: [60, 0, 0], sun: [1, 0, 0] },
  gl: { planets: { mars: { pos: [4000, 900, 300], b: { r: 0.53 } }, neptune: { pos: [-6000, 2500, -700], b: { r: 3.88 } } } },
  ship: null,
};

function fly(source, ...args) {
  return vm.runInContext('(' + source + ')', S)(...args);
}

let failures = 0;
function check(ok, label, detail) {
  if (!ok) { console.error('FAIL: ' + label, detail === undefined ? '' : JSON.stringify(detail)); failures++; }
  else console.log('ok: ' + label);
}
function finish() { process.exit(failures ? 1 : 0); }

module.exports = { S, fly, check, finish };
