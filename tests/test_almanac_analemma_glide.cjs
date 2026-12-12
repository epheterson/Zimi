// The analemma's Sun sits at the moment's own fraction of the day, so a time travel moves it a little every frame and
// it does not step from one day's point to the next.
//
// Run: node tests/test_almanac_analemma_glide.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac.js'), 'utf8');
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

let arcs = [];
const ctx = new Proxy({}, { get: (t, k) => k === 'arc' ? (x, y, r) => arcs.push([x, y, r]) : (k === 'createRadialGradient' ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
const canvas = { parentElement: { clientWidth: 400 }, style: {}, getContext: () => ctx };
const sandbox = {
  document: { getElementById: (id) => id === 'almanac-analemma' ? canvas : null, documentElement: {} },
  window: { devicePixelRatio: 1 }, getComputedStyle: () => ({ getPropertyValue: () => '' }),
  _currentLang: 'en', t: (k) => k, _lterm: (k, s) => s, _orrNum: (n) => String(n), Math, Date, String
};
vm.createContext(sandbox);
vm.runInContext('var MS_PER_DAY = 86400000;\n' + ['_dayOfYear', '_dayOfYearFraction', '_solarB', '_solarDeclination', '_eqOfTime', '_renderAnalemma'].map(extractFn).join('\n'), sandbox);

function sunAt(d) {
  arcs = [];
  sandbox._renderAnalemma(d);
  const sun = arcs[arcs.length - 1];   // the white dot is drawn last
  return [sun[0], sun[1]];
}
const a = sunAt(new Date(2026, 2, 10, 6, 0, 0)), b = sunAt(new Date(2026, 2, 10, 18, 0, 0));
if (a[0] === b[0] && a[1] === b[1]) { console.error('FAIL: the Sun did not move between 06:00 and 18:00 of one day'); process.exit(1); }
console.log('ok: the Sun moves within a day');
