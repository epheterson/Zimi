// The stand-in for a browser that the service worker tests run sw.js in: an in-memory Cache Storage (with a quota that
// can run out, and that a delete gives back), a scripted server (own ZIMs with their content keys, a network that can be
// cut after so many files), and the worker's events (install, activate, fetch, message) driven as a browser drives them.
// The worker's own functions are globals once worker() has run.
//
// ZIMI_SW_SRC=<file> runs another sw.js (an older one, to show a test fails there).
const fs = require('fs');
const path = require('path');
const nodeCrypto = require('crypto');

const ORIGIN = 'https://zimi.test';
let failures = 0;
const ok = (label, cond, extra) => { console.log((cond ? '  ok: ' : '  FAIL: ') + label + (cond || extra === undefined ? '' : '  ' + JSON.stringify(extra))); if (!cond) failures++; };

// ── Cache Storage, in memory, in the order caches were made ──
const keyOf = (r) => { const x = new URL(typeof r === 'string' ? r : r.url, ORIGIN); return x.pathname + x.search; };
const quota = { left: null };   // puts the device still has room for (null: room enough)
class FakeCache {
  constructor() { this.m = new Map(); }
  async match(r, opts) {
    const k = keyOf(r);
    let v = this.m.get(k);
    if (!v && opts && opts.ignoreSearch) { const p = k.split('?')[0]; for (const [kk, vv] of this.m) if (kk.split('?')[0] === p) { v = vv; break; } }
    return v ? new Response(v.body.slice(0), { status: v.status, headers: v.headers }) : undefined;
  }
  async put(r, resp) {
    const body = await resp.arrayBuffer();
    if (quota.left !== null && quota.left-- <= 0) { const e = new Error('The quota has been exceeded.'); e.name = 'QuotaExceededError'; throw e; }
    this.m.set(keyOf(r), { body: body, status: resp.status, headers: [...resp.headers.entries()] });
  }
  async add(r) {
    const resp = await fetch(typeof r === 'string' ? new Request(r) : r);
    if (!resp.ok) throw new TypeError('bad status');
    await this.put(r, resp);
  }
  async addAll(list) { for (const r of list) await this.add(r); }
  async keys() { return [...this.m.keys()].map((k) => new Request(k)); }
  async delete(r) { const had = this.m.delete(keyOf(r)); if (had && quota.left !== null) quota.left++; return had; }   // room given back
}
const store = new Map();
global.caches = {
  async open(n) { if (!store.has(n)) store.set(n, new FakeCache()); return store.get(n); },
  async keys() { return [...store.keys()]; },
  async delete(n) { return store.delete(n); },
  async has(n) { return store.has(n); },
  async match(r, opts) { for (const c of store.values()) { const v = await c.match(r, opts); if (v) return v; } return undefined; },
};
const NodeRequest = global.Request;
global.Request = class extends NodeRequest {
  constructor(u, o) { super(typeof u === 'string' ? new URL(u, ORIGIN).href : u, o && Object.assign({}, o, { priority: undefined })); }
};

// ── The server ──
const sha16 = (s) => nodeCrypto.createHash('sha256').update(s).digest('hex').slice(0, 16);
// removed: the server has the ZIM for no one; hidden: not in this request's library (signed out, another account).
const server = { up: true, cutAfter: Infinity, build: 'zimi-v1', zims: {}, asked: [], removed: new Set(), hidden: new Set(), refuse: {} };   // refuse: {address: status} answered instead of the file
function setZim(zim, files) { server.zims[zim] = files; }   // files: [[path, content]] in keeping order
function manifest(zim) {
  if (server.removed.has(zim) || server.hidden.has(zim) || !server.zims[zim]) return { version: '', paths: [], hashes: [], gone: !server.hidden.has(zim) };
  const files = server.zims[zim];
  const sorted = files.slice().sort((a, b) => (a[0] < b[0] ? -1 : 1));
  return {
    version: sha16(sorted.map(([p, c]) => p + '\0' + sha16(c) + '\n').join('')),
    paths: files.map(([p]) => '/w/' + zim + '/' + p),
    hashes: files.map(([, c]) => sha16(c)),
  };
}
function file(pathname) {
  const m = /^\/w\/([^/]+)\/(.+)$/.exec(pathname);
  if (!m || !server.zims[m[1]]) return null;
  const f = server.zims[m[1]].find(([p]) => p === m[2]);
  return f ? f[1] : null;
}
global.fetch = async (req) => {
  const u = new URL(typeof req === 'string' ? req : req.url, ORIGIN);
  if (server.cutAfter <= 0) server.up = false;
  if (!server.up) throw new TypeError('offline');
  server.asked.push(u.pathname + u.search);
  if (u.pathname.startsWith('/w/')) server.cutAfter--;
  const refused = server.refuse[u.pathname + u.search];
  if (refused) return new Response('{}', { status: refused, headers: { 'Content-Type': 'application/json' } });
  const json = (o) => new Response(JSON.stringify(o), { status: 200, headers: { 'Content-Type': 'application/json' } });
  if (u.pathname === '/own-offline') {
    const m = manifest(u.searchParams.get('zim'));
    if (u.searchParams.get('have') && u.searchParams.get('have') === m.version) return json({ version: m.version, same: true });
    return json(m);
  }
  if (u.pathname === '/health') return json({ status: 'ok', asset_version: server.build });
  if (u.pathname === '/list') return json([]);
  if (u.pathname === '/login') return json({ ok: true });
  const body = file(u.pathname);
  if (body !== null) return new Response(body, { status: 200, headers: { 'Content-Type': 'text/plain' } });
  if (u.pathname.startsWith('/static/') || u.pathname === '/' || u.pathname.endsWith('.png')) return new Response('static ' + u.pathname + u.search, { status: 200, headers: { 'Content-Type': 'text/plain' } });
  return new Response('{}', { status: 404 });
};

// ── A worker: sw.js as the server serves it for a build ──
const SRC = fs.readFileSync(process.env.ZIMI_SW_SRC || path.join(__dirname, '..', 'zimi', 'static', 'sw.js'), 'utf8');
let listeners = {};
let updates = 0;
function worker(build, { shell = ['/static/app.js?v=1'], almanac = ['/static/almanac.js?v=1', '/static/almanac.css?v=1'] } = {}) {
  listeners = {};
  global.self = {
    addEventListener: (t, f) => { listeners[t] = f; },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
    registration: { update: async () => { updates++; }, unregister: async () => {} },
    location: { origin: ORIGIN },
  };
  global.importScripts = () => {};
  const src = SRC.replace("const CACHE_VERSION = 'zimi-vdev'", "const CACHE_VERSION = '" + build + "'")
    .replace('const SHELL_URLS = [];', 'const SHELL_URLS = ' + JSON.stringify(shell) + ';')
    .replace('const ALMANAC_URLS = [];', 'const ALMANAC_URLS = ' + JSON.stringify(almanac) + ';')
    .replace(/^const /gm, 'var ').replace(/^let /gm, 'var ');
  (0, eval)(src);
}
// A request the page makes, through the worker's fetch handler, as the browser hands it over (a frame's page is a
// navigation, which Node's Request cannot make: a plain object of the same shape). Resolves to the answer.
const KEPT_BEHIND_MS = 30;   // the copy the worker keeps is written behind the answer
async function open(u, mode, destination, method) {
  const request = { url: ORIGIN + u, method: method || 'GET', mode: mode, destination: destination, headers: new Headers() };
  let answered = null;
  listeners.fetch({ request: request, respondWith: (p) => { answered = p; }, waitUntil: () => {} });
  const r = await answered;
  await new Promise((done) => setTimeout(done, KEPT_BEHIND_MS));
  return r;
}
// A message from the page; resolves once the worker's work for it is done, to what it answered on the port.
async function message(data) {
  let waited = null, said;
  listeners.message({ origin: ORIGIN, data: data, ports: [{ postMessage: (v) => { said = v; } }], waitUntil: (p) => { waited = p; } });
  await waited;
  return said;
}
const run = async (type) => { let p = null; listeners[type]({ waitUntil: (x) => { p = x; } }); return p; };

module.exports = {
  ORIGIN, ok, store, quota, server, setZim, sha16, worker, open, message,
  install: () => run('install'),
  activate: () => run('activate'),
  listeners: () => listeners,
  updates: () => updates,
  cached: async (name, key) => (store.has(name) ? !!(await store.get(name).match(key)) : false),
  body: async (name, key) => { const r = store.has(name) && await store.get(name).match(key); return r ? r.text() : null; },
  pathsIn: (name, prefix) => (store.has(name) ? [...store.get(name).m.keys()].filter((k) => k.startsWith(prefix)) : []),
  fetchedFiles: () => server.asked.filter((u) => u.startsWith('/w/')),
  finish: () => process.exit(failures ? 1 : 0),
};
