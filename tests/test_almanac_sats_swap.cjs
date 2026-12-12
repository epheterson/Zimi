// The satellite layer swaps in a fresher catalogue by starting a new worker for it. Executed from the shipped source
// with a stand-in Worker: when the new worker fails to start, the catalogue already drawn gets a working worker back,
// instead of the layer freezing on one that never took its elements.
//
// Run: node tests/test_almanac_sats_swap.cjs   (exit 0 = pass)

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

let failNext = false;
const workers = [];
class FakeWorker {
  constructor() { this.dead = false; this.inited = null; workers.push(this); }
  postMessage(msg) {
    const fail = failNext; failNext = false;
    setTimeout(() => {
      if (msg.cmd === 'init' && !fail) this.inited = msg.n;
      this.onmessage({ data: fail ? { id: msg.id, error: 'init failed' } : { id: msg.id } });
    }, 0);
  }
  terminate() { this.dead = true; }
}
const ctx = { Promise, Object, Error, setTimeout, console, Worker: FakeWorker, Blob: class {}, URL: Object.assign(function (u) { this.href = u; }, { createObjectURL() { return 'blob:x'; }, revokeObjectURL() {} }),
  document: { baseURI: 'http://x/' }, AE_SATS_REF: {}, AE_SGP4_URL: '/s.js', AS_EARTH_RE_KM: 6378, AS_EPOCH_ORIGIN_MS: 0 };
vm.createContext(ctx);
vm.runInContext('var _as = { worker: null, data: null, sel: -1 }; var _asCalls = {}; var _asGen = 1; function _asWorkerMain() {}' +
  'function _asDecode(p) { return p; } function _asCapData(d) { return d; }', ctx);
for (const f of ['_asAsk', '_asStartWorker', '_asSwapCatalogue']) vm.runInContext(extractFn(f), ctx);
vm.runInContext('_asAsk.n = 0;', ctx);

(async () => {
  await vm.runInContext('_as.data = { n: 5, norad: [1, 2, 3, 4, 5] }; _asStartWorker(_as.data)', ctx);
  failNext = true;
  let threw = false;
  try { await vm.runInContext('_asSwapCatalogue({ n: 9, norad: [] }, 1)', ctx); } catch (e) { threw = true; }
  const w = vm.runInContext('_as.worker', ctx);
  check(threw, 'a failed swap still reports its failure');
  check(w && !w.dead && w.inited === 5, 'the catalogue already drawn has a live worker holding its 5 elements, got ' + (w ? w.inited : 'none'));
  check(vm.runInContext('_as.data.n', ctx) === 5, 'the drawn catalogue stays');
  process.exit(failures ? 1 : 0);
})();
