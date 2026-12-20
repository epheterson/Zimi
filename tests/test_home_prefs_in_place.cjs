// Home's layout and order, arriving from the account after the first paint, change the cards where they stand: no
// second draw of Home. What changes which cards exist still draws it again.
//
// Runs app.js's own _homePrefsApplied in a sandbox.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
function grab(re, label) {
  const m = src.match(re);
  if (!m) throw new Error('could not extract ' + label + ' from app.js');
  return m[0];
}
const code = grab(/\nvar HOME_REDRAW_PREFS = [^\n]*\n/, 'HOME_REDRAW_PREFS') + grab(/\nfunction _homePrefsApplied\([^]*?\n\}\n/, '_homePrefsApplied');

let failures = 0;
function ok(label, cond, extra) {
  if (cond) console.log('PASS  ' + label);
  else { failures++; console.log('FAIL  ' + label + (extra !== undefined ? '  ' + JSON.stringify(extra) : '')); }
}

function run(changed, inPlaceWorks) {
  const calls = [];
  const SK = {};
  ['PREF_LANGUAGES', 'HIDE_LANG_CHOOSER', 'HIDE_DISCOVER', 'HOME_RAIL', 'HOME_RAIL_PICKS', 'HOME_RAIL_HIDDEN',
    'HOME_ROW_ANCHORS', 'OPEN_IN_APPS', 'WELCOME_DISMISSED', 'LIBRARY_VIEW', 'LIBRARY_SORT'].forEach((k) => { SK[k] = 'k_' + k; });
  const ctx = {
    SK,
    _getLibraryView: () => 'list',
    _applyLibraryViewInPlace: (m) => { calls.push('view:' + m); return inPlaceWorks; },
    _reorderLibraryInPlace: () => { calls.push('sort'); return inPlaceWorks; },
    renderHome: () => { calls.push('render'); },
  };
  vm.createContext(ctx);
  vm.runInContext(code + '\nthis._f = _homePrefsApplied;', ctx);
  const keys = changed.map((k) => SK[k]);
  ctx._f((k) => keys.indexOf(k) >= 0);
  return calls;
}

const a = run(['LIBRARY_VIEW'], true);
ok('a layout change from the account moves the cards in place', a.join() === 'view:list', a);
const b = run(['LIBRARY_SORT'], true);
ok('an order change from the account reorders in place', b.join() === 'sort', b);
const c = run(['LIBRARY_VIEW', 'LIBRARY_SORT'], true);
ok('both together draw nothing again', c.join() === 'view:list,sort', c);
const d = run(['LIBRARY_VIEW'], false);
ok('no grid to switch: it is drawn again', d.join() === 'view:list,render', d);
const e = run(['HOME_RAIL'], true);
ok('a setting that changes which cards exist draws Home again', e.join() === 'render', e);
const f = run(['LIBRARY_VIEW', 'PREF_LANGUAGES'], true);
ok('a mixed change draws again', f.includes('render'), f);

if (failures) { console.log(failures + ' FAILED'); process.exit(1); }
console.log('home prefs in place: all passed');
