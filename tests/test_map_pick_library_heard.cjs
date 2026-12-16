// A map downloaded while the 3D view was never opened: the library change is
// heard, and the picker's per-spot answer and mapflow's own cache must both be
// dropped, or the map just downloaded is still offered as a download.
//
// Run: node tests/test_map_pick_library_heard.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
const m = src.match(/function _libraryHeard\(\) \{\n[\s\S]*?\n\}\n/);
if (!m) throw new Error('could not extract _libraryHeard from app.js');

let forgot = 0;
const ctx = {
  zimsCache: [], _fetchList: () => Promise.resolve([]), _changedZims: () => [], _reloadOpenZim() {},
  _rebuildZimsMap() {}, _libraryKnown: false, _catalogCache: {}, _gamesLinks: {}, _almanacViews: {x: 1},
  _gamesIndex: {}, readerOpen: false, mode: 'reader', currentSource: null, readerSource: null,
  _mapPick: {k: 'here', answer: {offer: 1}},
  ZimiMapHere: { forget() { forgot++; } },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(m[0] + '\n_libraryHeard();', ctx);

setImmediate(() => setImmediate(() => {
  let failures = 0;
  const ok = (label, cond) => { console.log((cond ? 'PASS  ' : 'FAIL  ') + label); if (!cond) failures++; };
  ok('picker answer dropped', ctx._mapPick.k === '' && ctx._mapPick.answer === null);
  ok('mapflow cache forgotten without the 3D view', forgot === 1);
  process.exit(failures ? 1 : 0);
}));
