// Every three.js name the Almanac's files use is one the shipped build has.
//
// zimi/static/earth/three-r186.min.js is tree-shaken: it exports the classes and constants the view uses and no others. A name it
// lacks reads as undefined, with no error: `side: THREE.DoubleSide` made a one-sided material and a console warning on every use.
// A constant the build does not export is written as the Almanac's own named number (AE_THREE_DOUBLE_SIDE).
//
// Run: node tests/test_almanac_three_names.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const build = fs.readFileSync(path.join(STATIC, 'earth', 'three-r186.min.js'), 'utf8');
const has = new Set();
for (const m of build.matchAll(/export\s*\{([^}]*)\}/g)) {
  for (const part of m[1].split(',')) { const names = part.trim().split(/\s+as\s+/); has.add(names[names.length - 1]); }
}
const missing = [];
let uses = 0;
for (const f of fs.readdirSync(STATIC).filter((n) => /^almanac.*\.js$/.test(n))) {
  fs.readFileSync(path.join(STATIC, f), 'utf8').split('\n').forEach((line, i) => {
    for (const m of line.replace(/\/\/.*$/, '').matchAll(/\b(?:THREE|T)\.([A-Z][A-Za-z0-9_]+)\b/g)) {
      uses++;
      if (!has.has(m[1])) missing.push(f + ':' + (i + 1) + ' ' + m[1]);
    }
  });
}
let failures = 0;
function check(ok, label) { if (!ok) { console.error('FAIL: ' + label); failures++; } else console.log('ok: ' + label); }
check(has.size > 20 && has.has('ShaderMaterial') && uses > 200, 'the build\'s names and the Almanac\'s uses of them were read: ' + has.size + ' names, ' + uses + ' uses');
check(missing.length === 0, 'every three.js name used is in the build' + (missing.length ? ': ' + missing.join(', ') : ''));
process.exit(failures ? 1 : 0);
