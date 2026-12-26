// The keep worker imports the decoder, the reader and the storage at its own file's key (?v=<keepworker's hash>), a key
// the worker's cache never holds. With no network the kept file under its own key must answer; any other script
// (a stylesheet, the Almanac's) stays exact, so it never runs beside files of another build.
//
// Run: node tests/test_sw_keep_scripts_offline.cjs   (exit 0 = pass)
const fs = require('fs');
const path = require('path');

let failures = 0;
const ok = (label, cond) => { console.log((cond ? '  ok: ' : '  FAIL: ') + label); if (!cond) failures++; };

const kept = new Map([
  ['/static/fzstd.js?v=aaaa', 'fzstd'],
  ['/static/zimreader.js?v=bbbb', 'reader'],
  ['/static/almanac.js?v=cccc', 'almanac'],
]);
const split = (u) => { const x = new URL(u, 'http://x'); return [x.pathname, x.pathname + x.search]; };
global.self = { addEventListener: () => {} };
global.importScripts = () => {};
global.caches = { keys: async () => [], open: async () => ({
  match: async (r, o) => {
    const [p, k] = split(typeof r === 'string' ? r : r.url);
    if (kept.has(k)) return { body: kept.get(k) };
    if (o && o.ignoreSearch) for (const [kk, v] of kept) if (kk.split('?')[0] === p) return { body: v };
    return undefined;
  },
  put: async () => {},
}) };
global.URL = URL;
global.fetch = async () => { throw new TypeError('offline'); };
const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'sw.js'), 'utf8');
(0, eval)(src.replace(/^const /gm, 'var '));

(async () => {
  const ask = (u) => staleWhileRevalidate({ url: 'http://x' + u });
  const a = await ask('/static/fzstd.js?v=7fd1ebcb');
  ok('the decoder asked at the keep worker\'s key is the one kept', a && a.body === 'fzstd');
  const b = await ask('/static/zimreader.js?v=7fd1ebcb');
  ok('so is the reader', b && b.body === 'reader');
  const c = await ask('/static/almanac.js?v=zzzz');
  ok('another script at a key that is not kept is not answered by a different one', c && c.status === 503);
  process.exit(failures ? 1 : 0);
})();
