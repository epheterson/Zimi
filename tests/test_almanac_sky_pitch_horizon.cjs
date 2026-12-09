// The panorama's horizon at a Moment's pitch: the pre-paint gradient stands where the canvas draws it, and Look's stopgap sky follows it.
// Run: node tests/test_almanac_sky_pitch_horizon.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..', 'zimi', 'static');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }
const between = (s, from, until) => { const a = s.indexOf(from); return s.slice(a, s.indexOf(until, a)); };
const line = (s, from) => { const a = s.indexOf(from); return s.slice(a, s.indexOf('\n', a)); };

const sky = read('almanac-sky.js'), look = read('almanac-look.js');
const sb = { console, Math };
vm.createContext(sb);
vm.runInContext([line(sky, 'var SKY_HORIZON_Y ='), line(sky, 'var SKY_ZENITH_Y ='), line(sky, 'var SKY_PANO_HORIZON_MAX_Y ='),
  between(sky, 'function _skyYh(', '\n}\n') + '\n}\n', between(sky, 'function _skyPreBackground(', '\n}\n') + '\n}\n',
  between(sky, 'function _skyPanoPitch(', '\n}\n') + '\n}\n'].join('\n'), sb);
vm.runInContext('function _skyTone() { return { zen: [0, 0, 0], hor: [10, 20, 30] }; } function _skyMix(a) { return a; } function _skyRgb(c) { return "c" + c[0]; }' +
  'var _skyViewReq = null, __pitch = null, __gl = false; function _osDefaultPitch(f) { return __pitch !== null ? __pitch : f; } function _sgReady() { return __gl; }', sb);
const run = (c) => vm.runInContext(c, sb);
const stop = (css) => Number(/c10 (\d+)%/.exec(css)[1]);

// The pre-paint horizon is the drawn horizon, at every pitch.
for (const p of [0, 15, 45, 75]) {
  const drawn = Math.round(run('_skyYh({ H: 1000, pitch: ' + p + ', lens: null })') / 10);
  check(stop(run('_skyPreBackground(10, ' + p + ')')) === drawn, 'pre-paint horizon equals the drawn one at pitch ' + p + ' (' + drawn + '%)');
}
check(stop(run('_skyPreBackground(10)')) === 80, 'with no pitch the pre-paint horizon is the plain one');
// The pitch it is given is the Moment's, only where the panorama (no lens, no explicit view) draws it.
run('__pitch = 30;');
check(run('_skyPanoPitch()') === 30, 'a Moment lifts the panorama');
run('__gl = true;');
check(run('_skyPanoPitch()') === 0, 'a lens takes the pitch itself, so the pre-paint stays at the plain horizon');
run('__gl = false; _skyViewReq = {};');
check(run('_skyPanoPitch()') === 0, 'an asked-for view is not lifted');

// Look: its sky window places the horizon through the same function, and opens at the Moment's pitch.
check(/yh = _skyYh\(\{ H: cssH, pitch: s\.pitch, lens: s\.lens \}\)/.test(between(look, 'setView: function (host, az, alt)', '_skyKick')), 'Look moves the canvas by the drawn horizon');
const sb2 = { console, Math };
vm.createContext(sb2);
vm.runInContext(line(look, 'var LOOK_START_ALT_DEG') + '\nvar __pitch = 40; function _osDefaultPitch(f) { return __pitch !== null ? __pitch : f; }\nvar startAlt = _osDefaultPitch(LOOK_START_ALT_DEG);', sb2);
check(sb2.startAlt === 40, 'Look opens at the Moment\'s pitch');
check(/startAlt = _osDefaultPitch\(LOOK_START_ALT_DEG\)/.test(look), 'and that is the line it uses');

process.exit(failures ? 1 : 0);
