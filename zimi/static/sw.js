// Zimi Service Worker
// Substituted at serve time to match the running server version (see
// http.py); the literal below is only a fallback for direct file use.
const CACHE_VERSION = 'zimi-vdev';
// The ZIM reader and the phone's private storage (ZIMs kept on this phone),
// versioned by the server like CACHE_VERSION so a changed reader is a changed
// worker. Imports are stored with the worker, so they load with no network.
const KEEP_V = '0';
const KEEP_SCRIPT_PATHS = ['/static/fzstd.js', '/static/zimreader.js', '/static/keepstore.js'];
try {
  importScripts('/static/fzstd.js?v=' + KEEP_V, '/static/zimreader.js?v=' + KEEP_V, '/static/keepstore.js?v=' + KEEP_V);
} catch (e) { /* no reader: nothing kept can be read, everything else works */ }
// Adding an entry here needs no CACHE_VERSION bump: changing these bytes makes
// the browser install a new SW, and install's addAll() adds into whatever
// cache CACHE_VERSION names (the server pins it to the asset-bundle hash).
const PRECACHE_URLS = ['/', '/favicon.png', '/apple-touch-icon.png'];

// What the shell and the Field Guide need to run with no server, at the
// addresses this deploy's pages ask for (they carry a content hash, so only
// the server can list them): filled in at serve time by http.py from the
// pages themselves. Kept separately from PRECACHE_URLS: a file that fails to
// fetch is skipped rather than failing the whole install, which would leave
// the phone with no service worker at all.
const SHELL_URLS = [];
// The Almanac, its 3D Earth and the satellites' elements, filled in the same
// way (in the order they are kept: the 3D view's own files first), and kept
// only when the page asks (keep-almanac): a ZIM is kept on this device, or the
// Almanac was opened. Not at every install, which a deploy makes for every
// visitor.
const ALMANAC_URLS = [];

// The page shown when nothing can be served at all: the shell was never kept
// (the app has not been opened with a connection since it was installed).
// It says which of three things is true, from what the browser knows, and
// uses the words the app last kept for the reader's language (localStorage is
// the app's own; this page is the same origin). English is the fallback.
const OFFLINE_HTML = `<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="zimi-offline" content="1">
<title>Zimi</title>
<style>
  body { background: #0a0a0b; color: #e0e0e0; font-family: -apple-system, system-ui, sans-serif;
         display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 0 24px; box-sizing: border-box; }
  .msg { text-align: center; max-width: 22rem; }
  h1 { font-size: 1.4rem; font-weight: 500; margin-bottom: 0.5rem; }
  p { color: #999; font-size: 0.95rem; line-height: 1.45; }
  button { margin-top: 1rem; min-height: 44px; padding: 0 20px; border-radius: 22px; border: 1px solid #444;
           background: none; color: inherit; font: inherit; }
</style>
</head><body><div class="msg">
  <h1 id="h"></h1>
  <p id="p"></p>
  <button id="b" type="button"></button>
</div>
<script>
var EN = {
  nonet: ['You\\'re offline', 'This device has no connection. Open Zimi again once you\\'re back on a network.'],
  server: ['Can\\'t reach your Zimi server', 'This device is online, but your Zimi server isn\\'t answering. It may be off, or you may be away from its network.'],
  retry: 'Retry'
};
var kept = {};
try {
  var lang = localStorage.getItem('zimi_ui_lang') || (navigator.language || 'en').split('-')[0];
  kept = JSON.parse(localStorage.getItem('zimi_i18n_kept_' + lang) || '{}') || {};
} catch (e) {}
function word(key, fallback) { return kept[key] || fallback; }
function show() {
  var offline = navigator.onLine === false;
  document.getElementById('h').textContent = offline ? word('offline_title_nonet', EN.nonet[0]) : word('offline_title_server', EN.server[0]);
  document.getElementById('p').textContent = offline ? word('offline_page_nonet_hint', EN.nonet[1]) : word('offline_page_server_hint', EN.server[1]);
  document.getElementById('b').textContent = word('conn_retry', EN.retry);
}
show();
document.getElementById('b').onclick = function() { location.reload(); };
window.addEventListener('online', function() { location.reload(); });
window.addEventListener('offline', show);
setInterval(function() { fetch('/', { cache: 'no-store' }).then(function(r) { if (r.ok) location.reload(); }).catch(function() {}); }, 5000);
</script>
</body></html>`;

// The files the kept shell cannot draw without: the stylesheets and scripts it names itself. A shell kept with its
// stylesheet missing shows the header and nothing else (an installed app, offline, "only the header without
// CSS"), so these are checked, not hoped for: SHELL_URLS are kept one by one and a failure among them is skipped.
const SHELL_ASSET_TRIES = 3;
async function shellAssets(cache) {
  const shell = await cache.match('/');
  if (!shell) return [];
  const html = await shell.clone().text();
  const urls = [];
  const re = /<(?:link[^>]+rel="stylesheet"[^>]+href|script[^>]+src)="(\/static\/[^"]+)"/g;
  let m;
  while ((m = re.exec(html))) urls.push(m[1]);
  return urls;
}
// Keep whichever of them is missing; the ones still missing after the tries.
async function keepShellAssets(cache) {
  let missing = [];
  for (let attempt = 0; attempt < SHELL_ASSET_TRIES; attempt++) {
    missing = [];
    for (const u of await shellAssets(cache)) {
      if (await cache.match(u)) continue;
      try { await cache.add(u); } catch (e) { missing.push(u); }
    }
    if (!missing.length) break;
  }
  return missing;
}

// Install: a new build takes charge only once it can do offline what the one before it could. What is not the build's
// own (pages read, kept answers, map tiles, Zimi's own ZIMs) comes over from the older caches; the shell, its files and,
// on a device that kept the Almanac, the Almanac's files are kept whole first. An install that cannot finish (the
// network went, the app was closed) fails, and the older worker stays in charge with everything it had: the next
// visit installs again, and what this one kept is carried over then instead of fetched again.
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_VERSION)
      .then(cache => carryKept(cache).catch(() => {})
        // What a person kept has only the older cache until it is copied, and that cache goes when this worker takes
        // charge: a copy that fails (no room) fails the install.
        .then(() => carryOver(cache))
        .then(() => moveOwnOver())
        .then(() => cache.addAll(PRECACHE_URLS))
        .then(() => keepFew(cache, SHELL_URLS))
        // A first install keeps what it can (failing it would leave no worker at all); a new build keeps all the old one had.
        .then(left => olderCaches().then(olds => { if (left && olds.length) throw new Error('shell files not kept: ' + left); }))
        // A shell without the files it names is not a shell: the install fails, and the next visit installs again,
        // rather than a worker in charge that serves the header alone offline.
        .then(() => keepShellAssets(cache))
        .then(missing => { if (missing.length) throw new Error('shell files not kept: ' + missing.join(' ')); })
        .then(() => hadAlmanac().catch(() => false))
        .then(had => had && keepAlmanac().then(left => { if (left) throw new Error('almanac files not kept: ' + left); })))
      .then(() => self.skipWaiting())
  );
});

// What an older build's cache holds that is not the build's own, put in this one: the pages a person read, the answers
// kept for offline (the library list, who is signed in, the last searches), a map's tiles. A deploy used to drop them
// all, so the first start offline after it had no library to show. The build's own (its shell at /, its /static/ files)
// stay behind: they belong to the build that asked for them (carryKept brings over the ones vouched the same).
function _isBuildsOwn(path) {
  return path === '/' || path.startsWith('/static/') || PRECACHE_URLS.includes(path);
}
async function carryOver(cache) {
  await putJson(cache, IDENTITY_MARK, await identityMark());
  for (const old of await olderCaches()) {
    for (const req of await old.keys()) {
      const path = new URL(req.url).pathname;
      if (_isBuildsOwn(path) || _isOwnZimPath(path) || path.startsWith('/_kept/') || await cache.match(req)) continue;
      const r = await old.match(req);
      if (r) await cache.put(req, r);
    }
  }
}
// The build caches before this one, newest first (a key's order is the order the caches were made in).
async function olderCaches() {
  const out = [];
  for (const k of (await caches.keys()).reverse()) {
    if (k !== CACHE_VERSION && !OWN_CACHES.includes(k)) out.push(await caches.open(k));
  }
  return out;
}

// What a deploy did not change comes over from the build before instead of over the network again. An address with a ?v=
// is its file's content, but an older cache's copy counts only when the server vouched for it (X-Zimi-Key): a page of
// another build can have been answered at that address with other bytes, which carry no vouch. Only what this build
// lists comes over, so nothing piles up from deploy to deploy.
async function carryKept(cache) {
  const olds = [];
  for (const k of await caches.keys()) if (k !== CACHE_VERSION) olds.push(await caches.open(k));
  if (!olds.length) return;
  for (const u of SHELL_URLS.concat(ALMANAC_URLS)) {
    if (u.indexOf('?v=') < 0 || await cache.match(u)) continue;
    for (const old of olds) {
      const r = await old.match(u);
      if (r && r.headers.get('X-Zimi-Key') === 'current') { await cache.put(u, r); break; }
    }
  }
}

// Activate: the older build caches go (never Zimi's own ZIMs' caches, which no build owns; what this one needs of the
// older was carried over at install), and this worker takes charge. Nothing slow here: WebKit holds every fetch until
// the worker has activated.
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE_VERSION && !OWN_CACHES.includes(k)).map(k => caches.delete(k))))
      .then(() => dropIfIdentityChanged())
      .then(() => self.clients.claim())
      .then(() => checkVersion())
  );
});

// Version check: the server has moved on past this build already (two deploys close together). The next worker is
// asked for, and it carries everything over as this one did. Nothing is dropped here: a worker that emptied every cache
// and unregistered left a phone that went offline next with nothing at all.
async function checkVersion() {
  try {
    const resp = await fetch('/health', { cache: 'no-store' });
    if (resp.ok) {
      const data = await resp.json();
      const serverVer = data.asset_version || (data.version ? 'zimi-v' + data.version : null);
      if (serverVer && serverVer !== CACHE_VERSION) await self.registration.update();
    }
  } catch (e) {
    // Server unreachable, keep running
  }
}

// Identity + auth-scoped data endpoints. Their responses vary by the
// authenticated identity (anonymous vs named user vs admin) AND by the
// public-access mode, so the service worker MUST NEVER cache or serve them
// stale. Caching them leaks one identity's view to another:
//   - a stale /whoami re-shows the login gate to a just-signed-in user (they
//     "sign in twice"), or hides it from someone who logged out;
//   - a cached full-library /list (or /search) served on a network blip shows
//     the whole library to a now-anonymous visitor of a private instance.
// These fail CLOSED: on network failure they return the offline page rather
// than a wrong-identity cached response. Kept as a single source of truth so
// the classification is testable (see tests/test_sw_route_classification.mjs).
// The apps' feeds (/places, /tube, /exchange, /reddot) and a person's own
// preferences (/me) expose the library or an identity the same way, so they
// fail closed too: a cached feed served to the wrong visitor, or an old feed
// after a deploy, is the same bug twice.
// /collections too: a person's own collections and favorites, which name ZIMs
// as /list does; left to the default stale-while-revalidate, a collection
// created or deleted did not show until the next reload.
// /userdata: an account's own saved things. Served stale, a second device
// never saw what the first had saved, and the account's copy outlived a
// sign-out in the cache.
// The Dictionary's voices: /dictionary/voices says who may fetch a voice and
// what the server can say now (a download changes it), and /dictionary/speak
// is audio asked for by range, which the cache cannot hold.
// The Field Guide's answers (/fieldguide, /situation, /match, /print, /library)
// name the ZIMs installed, and a private server shows them to signed-in
// visitors only; they were once left to stale-while-revalidate and a
// signed-out phone could be shown them. Offline the page reads the guide's own
// copy instead (/static/fieldguide-offline.json: public text, kept like any
// static file), so nothing is lost by never keeping these.
const NETWORK_ONLY_PREFIXES = ['/login', '/logout', '/suggest', '/random', '/places', '/tube', '/exchange', '/reddot', '/me', '/collections', '/userdata', '/dictionary/voices', '/dictionary/speak', '/fieldguide', '/keep', '/games-links', '/almanac-view', '/games-search', '/games-day', '/own-offline'];
// /games-links is filtered per account and follows the library: never kept, so no copy outlives a sign-out or an account change.
// /games-day is the server's date: a kept one would be yesterday's daily.

// The answers the app cannot start without, which say who is asking and what
// the library holds: /whoami, /list, /search (the last few searches are kept
// so they read again), and the password question. The network's answer is
// always preferred and never replaced by a kept one while it answers; a kept
// copy stands in only when the network does not (no connection, or none that
// works: "lie-fi"), flagged X-Zimi-Stale so the app knows it is not live.
// A sign-in or sign-out empties them (IDENTITY_CHANGE_PATHS), so a copy never
// outlives the identity that asked for it. This replaces "never kept": a phone
// with no network used to show nothing at all for the library it carries.
const KEPT_ANSWER_PREFIXES = ['/whoami', '/list', '/search', '/manage/has-password'];
const SEARCH_KEPT_MAX = 30;
// A map's tiles (vector .pbf/.mvt out of a map ZIM) are read by the hundred on one pan: the newest are kept for
// offline, the rest go, so panning a continent cannot fill the phone's storage.
const TILE_KEPT_MAX = 600;
const TILE_PATH_RE = /\.(pbf|mvt)$/i;

// Pages a person read are kept for offline (/w/, /read), under the identity
// that read them. A sign-in or sign-out changes who is holding the phone, so
// each one empties those copies: the next person offline is never shown what
// the last could read. The cost is that signing out forgets what was kept.
const IDENTITY_CHANGE_PATHS = ['/login', '/logout'];
const KEPT_CONTENT_PREFIXES = ['/w', '/read'].concat(KEPT_ANSWER_PREFIXES);

// How long the network gets before a kept copy answers instead: to the first
// byte of the answer, not the whole of it, so a long search still streams.
// With nothing kept there is nothing to fall back on: it waits for the server,
// and gives up after the longer one only once the network is known down.
// Probes and reads that nothing else can stand in for give up sooner.
const DEADLINE_KEPT_MS = 2500;
const DEADLINE_COLD_MS = 8000;
const DEADLINE_PROBE_MS = 4000;
// Once the network has failed to answer, the next requests do not each wait out
// their own deadline: for this long a kept copy answers at once (the request
// still goes out, so the first answer to come back ends it).
const NETWORK_DOWN_MS = 15000;
let networkDownUntil = 0;
// Zimi's own ZIMs (ownzims.OWN) are code, not articles: a page of the games and the scripts and strings it loads
// are one version, and a mix of a kept old file beside a new one is broken (labels shown as raw keys). Right after
// a deploy a busy NAS is slow, and a kept copy answering for being slow produced exactly that. These wait as long
// as a request with nothing kept would, and a kept copy answers only when the network is down or has given up.
const OWN_ZIM_PREFIXES = ['/w/zimi_games/', '/w/zimi_almanac/'];
function _isOwnZimPath(path) {
  return OWN_ZIM_PREFIXES.some(p => path.startsWith(p));
}
function _isOwnZimEntry(url) {
  return _isOwnZimPath(new URL(url).pathname);
}
// Their pages live in a cache no build owns (a deploy never drops them): OWN_CACHE holds one whole version of each, and a
// new version's changed files wait in OWN_NEXT until all of them are in, then go over together (keepOwnZim). A phone
// offline in between has the whole version before.
const OWN_CACHE = 'zimi-own';
const OWN_NEXT = 'zimi-own-next';
const OWN_CACHES = [OWN_CACHE, OWN_NEXT];
// The copy kept for offline of what was asked: for one of Zimi's own ZIMs the whole version kept (never a file waiting
// in OWN_NEXT beside the version before it), then a copy the build's cache holds of it (an icon, a page not listed).
async function keptMatch(request) {
  if (!_isOwnZimEntry(request.url)) return caches.match(request);
  return (await (await caches.open(OWN_CACHE)).match(request)) || (await (await caches.open(CACHE_VERSION)).match(request));
}

// Non-identity API/data (article reads, health, manage, language lists). These
// do not expose the library index and tolerate a cached fallback when offline.
// /almanac-satellites too: the freshest orbital elements when the server
// answers, the last ones seen when it does not. /catalog (a document library's
// listing) too: a ZIM carried on this phone answers it from its own database.js.
const NETWORK_FIRST_PREFIXES = ['/read', '/health', '/manage', '/article-languages', '/languages', '/almanac-satellites', '/almanac-ages', '/catalog'];

// The reconnect probe: /health with a cache-busting ping.
function _isProbe(path, search) {
  return path === '/health' && /(^|[?&])ping=/.test(search || '');
}

function _hasPrefix(path, prefixes) {
  for (let i = 0; i < prefixes.length; i++) {
    if (path === prefixes[i] || path.startsWith(prefixes[i] + '/') ||
        path.startsWith(prefixes[i] + '?')) return true;
  }
  return false;
}

// The single source of truth for which cache strategy a request uses. Pure
// function of the pathname + request mode so it can be asserted directly.
function routeStrategy(path, requestMode, destination, search) {
  // The reconnect probe asks /health with a cache-busting query: its answer
  // is the point, so it is never kept (it filled the cache on every probe).
  if (_hasPrefix(path, ['/keep-local'])) return 'keepLocal';
  if (_isProbe(path, search)) return 'networkOnly';
  // A whole .zim for a peer or a download link: the browser's own, never
  // through the worker (a navigation here once got the shell instead).
  if (path.startsWith('/dl/')) return 'passthrough';
  // The live change stream (GET /events) is open for as long as the page:
  // the browser's own, never held or kept by the worker.
  if (path === '/events') return 'passthrough';
  if (_hasPrefix(path, KEPT_ANSWER_PREFIXES)) return 'networkFirst';
  if (_hasPrefix(path, NETWORK_ONLY_PREFIXES)) return 'networkOnly';
  if (_hasPrefix(path, NETWORK_FIRST_PREFIXES)) return 'networkFirst';
  // ZIM content: top-level navigation (reload/bookmark) needs the SPA shell so
  // the client-side router handles the deep link. Sub-resources are
  // network-first, NOT cache-first: a ZIM name outlives its file (auto-update
  // replaces archives in place; delete-then-recreate reuses names), and a
  // cache-first hit never asks again — a phone spent an afternoon rendering a
  // deleted capture's pages. The server answers /w/ with an ETag keyed to the
  // file's identity and Cache-Control: no-cache, so the network path is a
  // cheap conditional GET online, and the cache still carries reads offline.
  // The reader's frame is also a navigation, but it asks for the article
  // itself: it is kept for offline like any sub-resource, and answered by the
  // shell only when the whole window is what is navigating.
  if (path.startsWith('/w/')) {
    return requestMode === 'navigate' && destination !== 'iframe' ? 'navigateShell' : 'networkFirst';
  }
  if (path.startsWith('/static/')) return 'staleWhileRevalidate';
  // The shell: the latest after a deploy; when the server cannot be reached,
  // the shell last kept, which says what is true and what still works.
  if (path === '/') return 'shell';
  // Any other page is the server's to answer (an old Kiwix link it redirects,
  // a printed PDF): asked first, a kept copy only when it does not answer.
  if (requestMode === 'navigate') return 'networkFirst';
  return 'staleWhileRevalidate';
}
self.routeStrategy = routeStrategy;  // test hook

// A document coming in (the window, or a frame such as the reader's), not a picture, script or data it uses.
function _isPageLoad(req) {
  return req.mode === 'navigate' || req.destination === 'iframe' || req.destination === 'frame' || req.destination === 'document';
}

// Fetch strategy router
self.addEventListener('fetch', event => {
  // A ranged request (a <video>, ogv.js's reader, Say's audio) goes to the
  // network untouched. Through networkFirst every 206 was cloned for a cache
  // that refuses partial responses, and a whole-file answer was teed into
  // Cache Storage: a TED talk's 65 MB copied on an iPhone while it played.
  if (event.request.headers.has('range')) return;
  const url = new URL(event.request.url);
  // The games opened (a tile, an address, a reload): the games and the Almanac are kept whole, a moment after this page has loaded.
  // A game's page, that is (the reader frame or the window): Home's game tiles and Game of the Day draw their pictures from the
  // games ZIM too, and a picture is not the games opened. Keeping on those fetched ~40 MB under Data Saver at first paint.
  if (!_ownKeepAsked && url.pathname.startsWith('/w/zimi_games/') && _isPageLoad(event.request)) {
    _ownKeepAsked = true;
    event.waitUntil(new Promise(r => setTimeout(r, OWN_KEEP_DELAY_MS))
      .then(() => keepOwnApps())
      .then(() => ownWhole('zimi_games'))
      .then(kept => { if (!kept) _ownKeepAsked = false; })   // not kept whole (offline, or a download failed): the next open tries again
      .catch(() => { _ownKeepAsked = false; }));
  }
  // The Almanac's ZIM opened as a page of its own: from now on it is kept too (ownStarted).
  if (!_almanacZimAsked && url.pathname.startsWith('/w/zimi_almanac/') && _isPageLoad(event.request)) {
    _almanacZimAsked = true;
    event.waitUntil(new Promise(r => setTimeout(r, OWN_KEEP_DELAY_MS))
      .then(() => keepOwnZim('zimi_almanac'))
      .then(() => ownWhole('zimi_almanac'))
      .then(kept => { if (!kept) _almanacZimAsked = false; })
      .catch(() => { _almanacZimAsked = false; }));
  }
  switch (routeStrategy(url.pathname, event.request.mode, event.request.destination, url.search)) {
    case 'passthrough':
      return;
    case 'networkOnly':
      answer(event, networkOnly(event.request));
      return;
    case 'keepLocal':
      event.respondWith(keepLocal(event.request));
      return;
    case 'networkFirst':
      answer(event, networkFirst(event));
      return;
    case 'shell':
      answer(event, shellNavigation(event));
      return;
    case 'navigateShell':
      // Opening an article's address (a reload, a bookmark): the server answers
      // with the same SPA shell it gives '/', so the kept one answers at once.
      // The raw file (a PDF opened in its own tab, an EPUB) is the server's.
      answer(event,
        /(^|[?&])raw(=|&|$)/.test(url.search) || /\.epub$/i.test(url.pathname)
          ? fetchWithin(event.request, DEADLINE_COLD_MS).catch(() => offlineResponse())
          : caches.match('/').then(r => { if (!r) return fetchWithin(event.request, DEADLINE_COLD_MS); refreshShell(event, new Request('/')); return r; })
              .catch(() => offlineResponse())
      );
      return;
    case 'cacheFirst':
      answer(event, cacheFirst(event.request));
      return;
    default:
      answer(event, staleWhileRevalidate(event.request));
  }
});

// Network-only: never read or write the cache. Identity/auth-scoped endpoints
// use this so a stale response can never stand in for the live, correctly
// authorized one. Offline → the offline page, never a wrong-identity cache hit.
// Only the probe has a deadline: the rest have nothing to stand in for them,
// so a slow answer (a voice still speaking, a busy /random) is waited for.
async function networkOnly(request) {
  const url = new URL(request.url);
  try {
    const resp = _isProbe(url.pathname, url.search) ? await fetchWithin(request, DEADLINE_PROBE_MS) : await fetch(request);
    if (resp.ok && _hasPrefix(url.pathname, IDENTITY_CHANGE_PATHS)) {
      await purgeKeptContent();
    }
    return resp;
  } catch (e) {
    networkDownUntil = Date.now() + NETWORK_DOWN_MS;
    return offlineResponse();
  }
}

// Forget the pages kept for offline reading (see IDENTITY_CHANGE_PATHS).
async function purgeKeptContent() {
  try {
    // Said first: a new build being installed may be copying these pages at this moment (carryOver).
    await putJson(await caches.open(OWN_CACHE), IDENTITY_MARK, { at: Date.now() }).catch(() => {});
    for (const k of await caches.keys()) if (!OWN_CACHES.includes(k)) await dropKeptContent(await caches.open(k));
    // ZIMs kept under an account go the same way; those kept with none stay.
    if (self.KeepStore && KeepStore.supported()) await KeepStore.purgeOwned();
  } catch (e) {}
}

async function dropKeptContent(cache) {
  const keys = await cache.keys();
  await Promise.all(keys.filter(r => _hasPrefix(new URL(r.url).pathname, KEPT_CONTENT_PREFIXES)).map(r => cache.delete(r)));
}
// When someone last signed in or out here: in OWN_CACHE as it is now, and in a build's cache as it was when that build
// began to copy the kept pages of the one before.
const IDENTITY_MARK = '/_kept/identity';
async function identityMark(cache) {
  const r = await (cache || await caches.open(OWN_CACHE)).match(IDENTITY_MARK);
  try { return r ? await r.json() : {}; } catch (e) { return {}; }
}
// A build that copied kept pages while someone signed in or out has pages of the person before: they go before it answers.
async function dropIfIdentityChanged() {
  const cache = await caches.open(CACHE_VERSION);
  if ((await identityMark(cache)).at !== (await identityMark()).at) await dropKeptContent(cache);
}

// A proxy or tunnel in front of a server that is down or restarting answers
// for it: its own 502/503/504 page is not the server speaking, so it never
// stands in for the app or a kept page.
function _gatewayDown(resp) {
  return (resp.status === 502 || resp.status === 503 || resp.status === 504) &&
    !/json/.test(resp.headers.get('Content-Type') || '');
}

// fetch() that gives up when the first byte has not come by `ms`: a phone on
// "lie-fi" (a connection that accepts and never answers) otherwise waits for
// the operating system's timeout, a minute or more. Only reads are cut short;
// the body, once it starts, is not.
function fetchWithin(request, ms) {
  if (request.method && request.method !== 'GET' && request.method !== 'HEAD') return fetch(request);
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), ms);
  return fetch(request, { signal: ctl.signal }).finally(() => clearTimeout(timer));
}

// A kept answer handed back in place of the server's, marked as such.
function asStale(resp) {
  const h = new Headers(resp.headers);
  h.set('X-Zimi-Stale', '1');
  return new Response(resp.body, { status: resp.status, statusText: resp.statusText, headers: h });
}

// The kept shell, fetched again for next time, off the path of this start. Every way in does it: an address inside
// /w/ is answered by the same kept shell, and one that never asked the server again kept the old build for as long
// as the phone opened the app there.
function refreshShell(event, request) {
  event.waitUntil(fetchWithin(request, DEADLINE_COLD_MS).then(async resp => {
    if (resp.ok && resp.status !== 206 && !_gatewayDown(resp)) {
      const cache = await caches.open(CACHE_VERSION);
      // A shell of another build names files this worker's cache does not hold (a deploy the new worker has not
      // installed yet): kept over this one, the next start offline has a shell and no stylesheet. The new worker
      // keeps its own shell with its files; ask it to come (the build is in the page, build:'...').
      if (/^zimi-v(?!dev)/.test(CACHE_VERSION) && (await resp.clone().text()).indexOf("build:'" + CACHE_VERSION + "'") < 0) {
        self.registration.update().catch(() => {});
        return;
      }
      await cache.put(request, resp);
      // The server answered: a good moment to make up what an earlier install missed.
      await keepShellAssets(cache);
    }
  }).catch(() => {}));
}

// A navigation: the shell as the phone last kept it, at once. The page boots
// from the device and says what is true; waiting on a server first made every
// start as slow as the worst connection. The copy is the one this worker
// installed with (the server pins CACHE_VERSION to the asset bundle), so it and
// the scripts it names are one set; a new deploy arrives as a new worker.
// Only a device that never kept the shell asks the server, and only a device
// that cannot reach it sees OFFLINE_HTML.
async function shellNavigation(event) {
  const request = event.request;
  const kept = (await caches.match(request)) || (await caches.match('/'));
  if (kept) {
    refreshShell(event, request);
    return kept;
  }
  let resp = null;
  try { resp = await fetchWithin(request, DEADLINE_COLD_MS); } catch (e) { /* unreachable */ }
  if (resp && !_gatewayDown(resp)) {
    if (resp.ok && resp.status !== 206) {
      const cache = await caches.open(CACHE_VERSION);
      cache.put(request, resp.clone()).catch(() => {});
    }
    return resp;
  }
  return offlineResponse();
}

// Sound and pictures that move are streamed, never kept: a whole video in
// Cache Storage is the phone's space and a long copy while it plays.
function _isMedia(resp) {
  return /^(video|audio)\//.test(resp.headers.get('Content-Type') || '');
}

// Network-first, with a deadline: the server's answer when it comes, the kept
// copy when it does not come in time (or at all), the offline page when there
// is neither. A copy served for that reason is marked X-Zimi-Stale. The request
// goes on after the deadline and the kept copy is refreshed by its answer.
async function networkFirst(event) {
  const request = event.request;
  const get = request.method === 'GET';
  const keptCopy = get ? await keptMatch(request) : undefined;
  // A ZIM carried on this phone answers when the server does not, so a page of
  // it is as good as kept even if it was never read before.
  const carried = get && await carriedZim(request);
  const kept = keptCopy || carried;
  const net = fetch(request).then(async resp => {
    networkDownUntil = 0;
    if (get && resp.ok && resp.status !== 206 && !_isMedia(resp)) {
      const cache = await ownAnswerCache(request);
      if (cache) cache.put(request, resp.clone()).then(() => trimKept(request)).catch(() => {});
    }
    return resp;
  });
  net.catch(() => {});
  if (!get) return net.catch(() => offlineResponse());
  event.waitUntil(net.catch(() => {}));
  // With nothing to stand in, a slow server (a busy NAS, a big picture) is
  // waited for: the offline page in its place would be wrong. Only once the
  // network is known not to answer does such a request give up.
  const down = Date.now() < networkDownUntil;
  if (!kept && !down) return net.catch(() => offlineResponse());
  let timer;
  const wait = kept && !_isOwnZimEntry(request.url) ? (down ? 0 : DEADLINE_KEPT_MS) : down && kept ? 0 : DEADLINE_COLD_MS;
  const late = new Promise(r => { timer = setTimeout(() => r(null), wait); });
  let resp = null;
  try { resp = await Promise.race([net, late]); } catch (e) { /* no answer */ }
  clearTimeout(timer);
  if (!resp) networkDownUntil = Date.now() + NETWORK_DOWN_MS;
  if (resp && !(_gatewayDown(resp) && kept)) return resp;
  // A kept ZIM answers before a kept copy, except a document library's list:
  // the server's own (sizes and all) beats the one read off the phone's copy.
  if (carried && !(keptCopy && catalogZim(new URL(request.url)))) {
    const local = await keptZimResponse(request);
    if (local) return local;
  }
  return keptCopy ? asStale(keptCopy) : offlineResponse();
}

// Where an answer the network gave is kept: the build's cache, except for Zimi's own ZIMs. A page of one of those that is
// opened is here offline from that moment, whoever signs in or out next (their pages are the same for everyone, so a
// sign-in, which empties the build's kept pages, leaves them): before a whole version is kept, it goes into OWN_CACHE
// with the rest of what is coming (keepOwnZim checks its content later). A whole version kept there is the keeper's
// to replace, one version at a time, never this answer's (null: not kept again here).
async function ownAnswerCache(request) {
  const path = new URL(request.url).pathname;
  if (!_isOwnZimPath(path)) return caches.open(CACHE_VERSION);
  const live = await caches.open(OWN_CACHE), zim = path.split('/')[2];
  if (!(await live.match(OWN_KEEP_MARK + zim))) return live;
  return (await live.match(request)) ? null : caches.open(CACHE_VERSION);
}

// Pages and files of /w/ shown before this worker took charge, kept where an answer of the network would be (only what
// is not kept yet; a few at a time, behind the person's own requests).
const KEEP_SHOWN_MAX = 300;
async function keepShown(urls) {
  const todo = [];
  for (const u of urls.slice(0, KEEP_SHOWN_MAX)) {
    if (typeof u !== 'string' || u.indexOf('/w/') !== 0) continue;
    if (!(await keptMatch(new Request(u)))) todo.push(u);
  }
  await fetchFew(todo, { cache: 'no-cache', priority: 'low' }, async (u, r) => {
    const cache = await ownAnswerCache(new Request(u));
    if (cache && !_isMedia(r)) await cache.put(new Request(u), r);
  }).catch(() => {});
}

// ── ZIMs carried on this phone ──

// /w/<zim>/<path> as (zim, path), or null.
function zimAndPath(url) {
  if (url.pathname.indexOf('/w/') !== 0) return null;
  const rest = url.pathname.slice(3), slash = rest.indexOf('/');
  if (slash < 0) return null;
  try { return [decodeURIComponent(rest.slice(0, slash)), decodeURIComponent(rest.slice(slash + 1))]; } catch (e) { return null; }
}

// /catalog?zim=<zim>: the ZIM whose document listing is asked for, or null.
function catalogZim(url) {
  return url.pathname === '/catalog' ? url.searchParams.get('zim') : null;
}

// True when the page (or listing) asked for is in a ZIM kept on this phone.
async function carriedZim(request) {
  const url = new URL(request.url), zp = zimAndPath(url);
  const zim = zp ? (zp[1] && zp[0]) : catalogZim(url);
  try { return !!(zim && self.KeepStore && await KeepStore.has(zim)); } catch (e) { return false; }
}

function wLocation(zim, path) {
  return '/w/' + encodeURIComponent(zim) + '/' + path.split('/').map(encodeURIComponent).join('/');
}

// What a ZIM that says "mp4" or labels a picture as a page means.
const MIME_BY_EXT = { html: 'text/html', htm: 'text/html', css: 'text/css', js: 'application/javascript',
  json: 'application/json', svg: 'image/svg+xml', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg',
  gif: 'image/gif', webp: 'image/webp', ico: 'image/x-icon', woff: 'font/woff', woff2: 'font/woff2',
  ttf: 'font/ttf', pdf: 'application/pdf', mp4: 'video/mp4', webm: 'video/webm', mp3: 'audio/mpeg', ogg: 'audio/ogg', txt: 'text/plain' };
function mimeFor(mime, path) {
  const ext = (/\.([a-z0-9]+)$/i.exec(path) || [])[1];
  const byExt = ext && MIME_BY_EXT[ext.toLowerCase()];
  if (!mime || mime.indexOf('/') < 0) return byExt || 'application/octet-stream';
  if (byExt && mime === 'text/html' && !/^html?$/i.test(ext)) return byExt;   // a picture packed as a page
  return mime;
}

// The CSP the server puts on a ZIM's pages (http.py ZIM_HTML_CSP): its own
// scripts and styles run, nothing outside the page is reached, and only Zimi
// frames it.
const ZIM_HTML_CSP = "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; frame-ancestors 'self'";

// What the server answers for a page that is not in the ZIM, in words.
function notInKeptZim(zim, path) {
  return new Response('<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<body style="font-family:-apple-system,system-ui,sans-serif;padding:24px;color:#999;background:#0a0a0b">' +
    '<p id="m">This page is not in the copy of this ZIM on this device.</p>' +
    // In the reader's language, from the words the app keeps (as OFFLINE_HTML).
    '<script>try{var l=localStorage.getItem("zimi_ui_lang")||(navigator.language||"en").split("-")[0],' +
    'w=JSON.parse(localStorage.getItem("zimi_i18n_kept_"+l)||"{}").keep_not_in_copy;' +
    'if(w)document.getElementById("m").textContent=w}catch(e){}</script></body>',
    { status: 404, headers: { 'Content-Type': 'text/html; charset=utf-8', 'X-Zimi-Kept': '1', 'Cache-Control': 'no-store' } });
}

// An entry of a kept ZIM as the server would send it, from the phone's copy.
async function answerFromKeptZim(r, zim, path) {
  // The ZIM's icon (what the library's tile draws): its 48 px illustration.
  if (path === '-/icon') {
    const ill = await r._findKey(0x4D, new TextEncoder().encode('Illustration_48x48@1'));
    const target = ill && await r.resolve(ill);
    if (!target) return notInKeptZim(zim, path);
    return new Response(await r.read(target), { status: 200, headers: { 'Content-Type': 'image/png', 'Cache-Control': 'no-cache', 'X-Zimi-Kept': '1' } });
  }
  const e = await r.lookup(path);
  if (!e) return notInKeptZim(zim, path);
  if (e.redirect >= 0) {
    const target = await r.resolve(e);
    if (!target) return notInKeptZim(zim, path);
    return new Response(null, { status: 302, headers: { Location: wLocation(zim, r.pathOf(target)) } });
  }
  const bytes = await r.read(e);
  const mime = mimeFor(e.mime, path);
  const headers = { 'Content-Type': mime, 'Cache-Control': 'no-cache', 'X-Zimi-Kept': '1' };
  if (/^text\/html/.test(mime)) {
    headers['Content-Security-Policy'] = ZIM_HTML_CSP;
    const text = new TextDecoder('utf-8').decode(bytes).replace(/<base\s[^>]*>/gi, '');
    return new Response(text, { status: 200, headers: headers });
  }
  return new Response(bytes, { status: 200, headers: headers });
}

async function keptZimResponse(request) {
  const url = new URL(request.url), zp = zimAndPath(url), cat = catalogZim(url);
  if (!(zp || cat) || !self.KeepStore) return null;
  try {
    const r = await KeepStore.reader(zp ? zp[0] : cat);
    if (!r) return null;
    return zp ? await answerFromKeptZim(r, zp[0], zp[1]) : await keptCatalog(r, cat);
  } catch (e) {
    return null;   // unreadable: the kept copy or the offline page speaks instead
  }
}

// The listing /catalog answers (search.get_catalog), from a carried ZIM's
// database.js (zimi/nautilus.py). Sizes are left out: they would mean reading
// every document. null when the ZIM has no listing.
const LISTING_PATH = 'database.js';
async function keptCatalog(r, zim) {
  const e = await r.lookup(LISTING_PATH);
  const target = e && (e.redirect >= 0 ? await r.resolve(e) : e);
  if (!target) return null;
  const text = new TextDecoder('utf-8').decode(await r.read(target));
  const start = text.indexOf('['), end = text.lastIndexOf(']');
  let items = [];
  try { items = start >= 0 && end > start ? parsePyLiteral(text.slice(start, end + 1)) : []; } catch (err) { return null; }
  const docs = (Array.isArray(items) ? items : []).filter(d => d && typeof d === 'object').map(d => {
    const fp = typeof d.fp === 'string' ? [d.fp] : (Array.isArray(d.fp) ? d.fp : []);
    return { title: d.ti || '?', description: d.dsc || '', author: d.aut || '', path: fp.length ? 'files/' + fp[0] : null, size: null };
  });
  return docs.length ? jsonResponse({ zim: zim, documents: docs, count: docs.length }) : null;
}

// A Python literal as nautilus writes its listing (repr: single-quoted strings,
// True/False/None), read the way the server's ast.literal_eval reads it.
const PY_ESCAPES = { n: '\n', t: '\t', r: '\r', '\\': '\\', "'": "'", '"': '"', '0': '\0' };
function parsePyLiteral(s) {
  let i = 0;
  function ws() { while (/\s/.test(s[i] || '')) i++; if (i >= s.length) throw new Error('unterminated literal'); }
  function hex(n) { const v = parseInt(s.substr(i, n), 16); i += n; return v; }
  function str(q) {
    let out = '';
    for (i++; s[i] !== q; ) {
      if (i >= s.length) throw new Error('unterminated string');
      if (s[i] !== '\\') { out += s[i++]; continue; }
      const c = s[i + 1]; i += 2;
      if (c === 'x') out += String.fromCharCode(hex(2));
      else if (c === 'u') out += String.fromCharCode(hex(4));
      else if (c === 'U') out += String.fromCodePoint(hex(8));
      else out += c in PY_ESCAPES ? PY_ESCAPES[c] : '\\' + c;
    }
    i++;
    return out;
  }
  function seq(close, add) {
    for (i++; ; ) {
      ws();
      if (s[i] === close) { i++; return; }
      add();
      ws();
      if (s[i] === ',') i++;
    }
  }
  function val() {
    ws();
    const c = s[i];
    if (c === '[' || c === '(') { const a = []; seq(c === '[' ? ']' : ')', () => a.push(val())); return a; }
    if (c === '{') {
      const o = {};
      seq('}', () => { const k = val(); ws(); if (s[i++] !== ':') throw new Error('expected :'); o[k] = val(); });
      return o;
    }
    if (c === "'" || c === '"') return str(c);
    const m = /^(?:True|False|None|-?[0-9][0-9.eE+-]*)/.exec(s.slice(i, i + 40));
    if (!m) throw new Error('unexpected ' + c);
    i += m[0].length;
    return m[0] === 'True' ? true : m[0] === 'False' ? false : m[0] === 'None' ? null : +m[0];
  }
  return val();
}
self.parsePyLiteral = parsePyLiteral;  // test hook

function jsonResponse(obj) {
  return new Response(JSON.stringify(obj), { status: 200, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
}

// /keep-local/list: what is on this phone. /keep-local/search?q=&zim=&limit=:
// titles that begin with the words, from the phone's copies, in the time the
// phone takes (the answer says how long, and that it is titles only).
async function keepLocal(request) {
  const url = new URL(request.url);
  if (!self.KeepStore || !KeepStore.supported()) return jsonResponse({ zims: [], results: [] });
  try {
    if (url.pathname === '/keep-local/list') {
      return jsonResponse({ zims: await KeepStore.list() });
    }
    if (url.pathname === '/keep-local/search') {
      const q = url.searchParams.get('q') || '', only = url.searchParams.get('zim');
      const limit = Math.max(1, Math.min(50, +url.searchParams.get('limit') || 20));
      const t0 = Date.now();
      const zims = (await KeepStore.kept()).filter(m => !only || m.name === only);
      const per = await Promise.all(zims.map(async m => {
        const r = await KeepStore.reader(m.name);
        const hits = r ? await r.search(q, limit) : [];
        return hits.map(h => ({ zim: m.name, zim_title: m.title, title: h.title, path: h.path }));
      }));
      // One from each ZIM in turn, so a big ZIM does not bury a small one.
      const results = [];
      for (let i = 0; results.length < limit && per.some(p => i < p.length); i++) {
        per.forEach(p => { if (i < p.length && results.length < limit) results.push(p[i]); });
      }
      return jsonResponse({ query: q, mode: 'title', results: results, took_ms: Date.now() - t0 });
    }
  } catch (e) { /* fall through */ }
  return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
}

// A carried ZIM that arrives again (an import, a re-download) is a new archive
// under the same name: a /catalog?zim= listing cached from the old one would
// outrank it offline, so each cached listing is fetched again. Only a fresh
// answer replaces one: the listing a library was just kept with is what reads
// it offline, and dropping it (as first done here) left a kept library empty.
async function refreshCachedCatalogs() {
  try {
    const cache = await caches.open(CACHE_VERSION);
    for (const req of await cache.keys()) {
      if (!catalogZim(new URL(req.url))) continue;
      try {
        const fresh = await fetch(req.url, { credentials: 'same-origin', cache: 'no-store' });
        if (fresh.ok) await cache.put(req, fresh);
      } catch (e) { /* offline: the cached listing stays */ }
    }
  } catch (e) { /* nothing cached */ }
}

self.addEventListener('message', event => {
  if (event.origin && event.origin !== self.location.origin) return;   // only Zimi's own pages speak to its worker
  // The page asks which build is in charge (app.js _workerBuild): a worker that claimed it before it asked has no change to announce.
  if (event.data && event.data.type === 'build' && event.ports[0]) event.ports[0].postMessage(CACHE_VERSION);
  if (event.data && event.data.type === 'keep-changed') {
    if (self.KeepStore) KeepStore.forgetNames();
    event.waitUntil(refreshCachedCatalogs());
  }
  if (event.data && event.data.type === 'keep-almanac') event.waitUntil(keepAlmanac());
  if (event.data && event.data.type === 'keep-own-apps') event.waitUntil(keepOwnApps());
  // The page has loaded, gone idle and judged the connection fine for it (app.js _keepAheadAllowed); it is told when the
  // pass ends whether everything is here, and asks again later if not.
  if (event.data && event.data.type === 'keep-own-ahead') event.waitUntil(replyWith(event, keepOwnAhead().then(ownStatus)));
  // What is kept of the games and the Almanac, for the one line the page shows (app.js _ownOfflineLine).
  if (event.data && event.data.type === 'own-status') event.waitUntil(replyWith(event, ownStatus()));
  if (event.data && event.data.type === 'forget-own' && OWN_ZIM_PREFIXES.includes('/w/' + event.data.zim + '/')) event.waitUntil(forgetOwnZim(event.data.zim));
  // Pages the page saw load before this worker was in charge (app.js _keepFrameShown): fetched again and kept.
  if (event.data && event.data.type === 'keep-urls' && Array.isArray(event.data.urls)) event.waitUntil(keepShown(event.data.urls));
  // The page's library no longer lists one of them: the server is asked, and only its word that the ZIM is gone drops it.
  if (event.data && event.data.type === 'own-check') event.waitUntil(Promise.all(OWN_APPS.map(z => ownStarted(z).then(s => s && keepOwnZim(z, true)))).catch(() => {}));
});
function replyWith(event, promise) {
  return promise.catch(() => null).then(v => { if (event.ports && event.ports[0]) event.ports[0].postMessage(v); });
}

// A device that kept the Almanac keeps each new build's too, before that build takes charge (install).
const ALMANAC_HAD_PROBE = 5;   // how many of its files are looked for in an older cache
async function hadAlmanac() {
  for (const old of await olderCaches()) {
    for (const u of ALMANAC_URLS.slice(0, ALMANAC_HAD_PROBE)) if (await old.match(u, { ignoreSearch: true })) return true;
  }
  return false;
}

// Only what this cache does not have yet is fetched, a few at a time and in the server's order (the 3D view's own files
// first), each after the person's own requests: all at once, ~230 files queued the view's three.js and maps behind
// them for a minute on a home uplink. A network that goes away stops it; the next ask finishes it.
// One pass at a time: the page's ask and the keeping ahead of time can arrive together, and two passes that both found a
// file missing would fetch it twice, the second put landing after anything that removed the first.
// Resolves to how many are not kept for want of a network.
let _almanacKeeping = null;
function keepAlmanac() {
  if (_almanacKeeping) return _almanacKeeping;
  return (_almanacKeeping = (async () => {
    try {
      return await keepFew(await caches.open(CACHE_VERSION), ALMANAC_URLS, { priority: 'low' });
    } finally { _almanacKeeping = null; }
  })());
}

// The person's requests (anything the worker answers) come before the keeping: it waits while one is on its way, each
// wait bounded, so a long answer cannot hold it for ever.
const KEEP_YIELD_MAX_MS = 3000;
let _pageInFlight = 0, _pageQuietWaiters = [];
function answer(event, promise) {
  _pageInFlight++;
  const done = () => { if (--_pageInFlight === 0) _pageQuietWaiters.splice(0).forEach(r => r()); };
  promise.then(done, done);
  event.respondWith(promise);
}
function pageQuiet() {
  if (!_pageInFlight) return Promise.resolve();
  return new Promise(r => { _pageQuietWaiters.push(r); setTimeout(r, KEEP_YIELD_MAX_MS); });
}
// Keep what `cache` lacks of urls, in order; resolves to how many are not kept for want of a network (fetchFew).
async function keepFew(cache, urls, init) {
  const todo = [];
  for (const u of urls) if (!(await cache.match(u))) todo.push(u);
  return fetchFew(todo, init, (u, r) => cache.put(new Request(u), r).catch(e => { if (_isNoRoom(e)) _ownShortOfRoom = true; throw e; }));
}
// Fetch urls OWN_KEEP_PARALLEL at a time, in order, each after the person's own requests, and hand each answer to
// `store`. Resolves to how many are not kept for want of a network: a fetch that failed, and those left when it stopped
// after OWN_KEEP_MAX_FAILS of them. One the server refuses for now (asked too often, an error of its own) is not kept
// either; one it does not have (not in this build) is not counted: waiting for it would hold a new build back for ever.
// A write the browser refuses (no room) stops it.
async function fetchFew(urls, init, store) {
  const todo = urls.slice();
  let failed = 0;
  const worker = async () => {
    while (todo.length && failed < OWN_KEEP_MAX_FAILS) {
      await pageQuiet();
      const u = todo.shift();
      if (!u) break;
      let r;
      try { r = await fetchWithin(new Request(u, init), KEEP_FETCH_MS); } catch (e) { failed++; continue; }
      if (r.status === 429 || r.status >= 500) { failed++; continue; }
      if (!r.ok || r.status === 206) continue;
      try { await store(u, r); } catch (e) { failed = OWN_KEEP_MAX_FAILS; }
    }
  };
  await Promise.all(Array.from({ length: OWN_KEEP_PARALLEL }, worker));
  return failed + todo.length;
}

// Zimi's own ZIMs, the games and the Almanac, open with no signal on every device that keeps them ahead of time
// (keepOwnAhead) and on any that opens them, until the person removes them. The server lists each file with its content
// key, in the order that matters (/own-offline: the shelf, what every game shares, each game's page after its scripts,
// then the other strings, the puzzles and the pictures). Only a file whose key this device does not hold is fetched: a
// deploy that left the ZIMs alone costs one small question, one that changed a game costs that game. Once, the games
// are ~41 MB on the device (~22 MB on the wire) and the Almanac's ZIM ~27 MB (~16 MB). An empty list means the person
// removed the ZIM: what was kept of it goes.
const OWN_APPS = ['zimi_games', 'zimi_almanac'];
const OWN_KEEP_PARALLEL = 4;
const OWN_KEEP_MARK = '/_kept/own/';   // in OWN_CACHE: {version, build, count} of the version held whole
const OWN_PROGRESS = '/_kept/own-progress/';   // in OWN_CACHE: {have, total} of the last pass, for the page's line
const OWN_CONTENT_HEADER = 'X-Zimi-Content';   // a kept file's content key, written on it as it is kept
const OWN_KEY_BYTES = 8;   // ownzims.OFFLINE_HASH_HEX / 2
const OWN_KEEP_DELAY_MS = 4000;
const OWN_KEEP_HEADROOM_BYTES = 150 * 1024 * 1024;   // free storage the keeping needs before it starts ahead of time (the games and the Almanac are ~76 MB; the rest is the person's own ZIMs' room)
const OWN_KEEP_MAX_FAILS = 5;   // a network that went away stops the pass; the page asks again (on open, online, shown, and after a wait)
const KEEP_FETCH_MS = 20000;   // a file's first byte on a weak signal
const _ownKeeping = {};
const _ownProgress = {};   // zim -> {have, total} of the pass on its way
let _ownKeepAsked = false;   // once per worker life: a page of the games has been asked for
let _almanacZimAsked = false;   // the same for the Almanac's ZIM

// The games opened: the games first, then the Almanac (its files; its ZIM only once its own page was opened).
async function keepOwnApps() {
  await keepOwnZim('zimi_games');
  await keepAlmanac();
  if (await ownStarted('zimi_almanac')) await keepOwnZim('zimi_almanac');
}

// The Almanac's ZIM is the Almanac as a ZIM for Kiwix and other readers (~27 MB on the device): Zimi runs its Almanac
// from its own files (ALMANAC_URLS), so the ZIM is kept only once its own page has been opened here (from the library
// or a search), and then kept up to date like the games.
async function ownStarted(zim) {
  const live = await caches.open(OWN_CACHE);
  return !!((await live.match(OWN_KEEP_MARK + zim)) || (await live.match(OWN_PROGRESS + zim)));
}

// Keeping them ahead of time: after the page has loaded and gone idle, and never at the cost of the person's own kept
// ZIMs (nothing here evicts; short of room it does not start and says so, and a write the browser refuses stops it).
// What is whole is asked of the server once a build, and costs nothing after. An install with no own ZIMs
// (ZIMI_BUILTIN_ZIMS=0) lists none, so nothing is kept, the Almanac's files included.
let _ownShortOfRoom = false;   // the last pass did not start, or stopped, for want of room (ownStatus says so)
// Own ZIMs whose new version did not fit, for this worker's life; the mark says it too (written when the browser lets
// it: right after a refused write it may refuse the mark as well, so each pass tries again until it is down).
const _ownShortZims = new Set();
async function keepOwnAhead() {
  _ownShortOfRoom = false;
  try {
    if (!(await ownWhole('zimi_games')) && self.navigator && navigator.storage && navigator.storage.estimate) {
      const est = await navigator.storage.estimate();
      if (est.quota - est.usage < OWN_KEEP_HEADROOM_BYTES) { _ownShortOfRoom = true; return; }
    }
  } catch (e) { return; }
  const games = await keepOwnZim('zimi_games');
  const almanacZim = await ownStarted('zimi_almanac') && await keepOwnZim('zimi_almanac');
  // The Almanac's files, on a server with own ZIMs (asked of the Almanac's list only when the games are not there).
  if (games || almanacZim || await ownListed('zimi_almanac')) await keepAlmanac();
}

// How many files the server lists for an own ZIM, asked without keeping any (0 when none, or unreachable).
async function ownListed(zim) {
  try {
    const resp = await fetchWithin(new Request('/own-offline?zim=' + encodeURIComponent(zim), { credentials: 'same-origin', cache: 'no-store' }), DEADLINE_COLD_MS);
    return resp.ok && !_gatewayDown(resp) ? ((await resp.json()).paths || []).length : 0;
  } catch (e) { return 0; }
}

// The version of an own ZIM held whole here, or null. {} for one an older worker kept (its mark was the file's size and
// time): whole, of a content not known, so each file is checked.
async function ownMark(live, zim) {
  const r = await live.match(OWN_KEEP_MARK + zim);
  if (!r) return null;
  try { const m = JSON.parse(await r.text()); return m && typeof m === 'object' ? m : {}; } catch (e) { return {}; }
}
function putJson(cache, key, value) {
  return cache.put(key, new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } }));
}
async function ownWhole(zim) { return !!(await ownMark(await caches.open(OWN_CACHE), zim)); }

// A kept answer with its content key on it (the body as it came: a stored answer is already decoded).
async function withContentKey(resp, key) {
  const h = new Headers(resp.headers);
  h.set(OWN_CONTENT_HEADER, key);
  h.delete('Content-Encoding');
  h.delete('Content-Length');
  return new Response(await resp.blob(), { status: resp.status, statusText: resp.statusText, headers: h });
}
// A body's content key, worked out as the server does (ownzims.offline_manifest): the first bytes of its sha256.
async function contentKey(resp) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', await resp.arrayBuffer()));
  return Array.from(digest.slice(0, OWN_KEY_BYTES), b => b.toString(16).padStart(2, '0')).join('');
}
// Whether `cache` holds `path` with content `key`. A copy kept before files carried their key (moved over from an older
// build's cache) is checked by its content, once, and labelled.
async function heldAs(cache, path, key) {
  const r = await cache.match(path);
  if (!r) return false;
  const k = r.headers.get(OWN_CONTENT_HEADER);
  if (k) return k === key;
  try { if (await contentKey(r.clone()) !== key) return false; } catch (e) { return false; }
  await cache.put(path, await withContentKey(r, key));
  return true;
}
// The strings in the device's language come first: without them every label is a raw key.
function _ownFirst(path, lang) { return path.endsWith('/text/' + lang + '.json') ? 1 : 0; }

// Resolves to how many files the server lists for the ZIM (0 when removed or unreachable). A pass that stops part way
// leaves what it kept; the next goes on from there.
// `force`: ask the server even when this build already did (the page saw the library change).
async function keepOwnZim(zim, force) {
  // One pass at a time; a forced ask that finds one on its way (which may have taken the version for done) runs after it.
  if (_ownKeeping[zim]) return force ? _ownKeeping[zim].then(() => keepOwnZim(zim, true)) : _ownKeeping[zim];
  return (_ownKeeping[zim] = (async () => {
    try {
      const live = await caches.open(OWN_CACHE), next = await caches.open(OWN_NEXT);
      const mark = await ownMark(live, zim);
      // A version this build already asked about needs no second look: a new version comes with a new build.
      if (_ownShortZims.has(zim) && mark && !mark.short) await putJson(live, OWN_KEEP_MARK + zim, Object.assign({}, mark, { build: '', short: true })).catch(() => {});
      if (!force && mark && mark.version && mark.build === CACHE_VERSION) return mark.count || 1;
      const ask = '/own-offline?zim=' + encodeURIComponent(zim) + (mark && mark.version ? '&have=' + encodeURIComponent(mark.version) : '');
      const resp = await fetchWithin(new Request(ask, { credentials: 'same-origin', cache: 'no-store' }), DEADLINE_COLD_MS);
      if (!resp.ok || _gatewayDown(resp)) return 0;
      const body = await resp.json();
      if (body.same) {   // nothing newer to fit: no longer short of room for it
        _ownShortZims.delete(zim);
        await putJson(live, OWN_KEEP_MARK + zim, Object.assign({}, mark, { build: CACHE_VERSION, short: undefined }));
        await putJson(live, OWN_PROGRESS + zim, { have: mark.count || 1, total: mark.count || 1, full: false });
        return mark.count || 1;
      }
      const paths = body.paths || [], keys = body.hashes || [], version = String(body.version || '');
      // Not listed: dropped only when the server has it for no one (gone). Listed for no one in this request (signed out,
      // another account, a login page answering) is not the person removing it, and the phone keeps what it has.
      if (!paths.length) { if (body.gone) await forgetOwnZim(zim); return 0; }
      const want = {};
      paths.forEach((p, i) => { want[p] = keys[i]; });
      // Nothing whole here yet: each file goes straight in, in the list's order, so a game whose page is here has its
      // scripts too. A whole version here: the new one's changed files wait in OWN_NEXT and go over together, so a phone
      // offline part way has the whole version before, never a page of one beside a script of the other.
      const first = !mark, into = first ? live : next;
      const todo = [];
      let have = 0;
      for (const p of paths) {
        if (await heldAs(live, p, want[p]) || (!first && await heldAs(next, p, want[p]))) have++;
        else todo.push(p);
      }
      const lang = ((self.navigator && navigator.language) || 'en').split('-')[0].toLowerCase();
      todo.sort((a, b) => _ownFirst(b, lang) - _ownFirst(a, lang));
      const progress = _ownProgress[zim] = { have: have, total: paths.length, full: false };
      await putJson(live, OWN_PROGRESS + zim, progress).catch(() => {});
      // A new version is on its way: until it is whole, the next pass asks again whatever the build (a version found by
      // the page's check, or one cut short, is never taken for done by the once-a-build rule).
      if (!first && todo.length) await putJson(live, OWN_KEEP_MARK + zim, Object.assign({}, mark, { build: '' })).catch(() => {});
      try {
        await fetchFew(todo, { cache: 'no-cache', priority: 'low', headers: { 'X-Zimi-Keep': '1' } }, async (u, r) => {
          try { await into.put(u, await withContentKey(r, want[u])); } catch (e) { progress.full = _isNoRoom(e); progress.why = String((e && e.name) || '') + ': ' + String((e && e.message) || e).slice(0, 120); throw e; }
          progress.have++;
        });
        // Out of room part way through a new version: the whole version before stays and answers offline; what was
        // waiting beside it goes, so the room it took is the person's again, and the mark says so (the page's line
        // reads it, after a restart of the worker too). The next pass tries again.
        if (progress.full && !first) {
          await dropWaiting(zim);
          await putJson(live, OWN_KEEP_MARK + zim, Object.assign({}, mark, { build: '', short: true })).catch(() => {});
        }
      } finally { await putJson(live, OWN_PROGRESS + zim, progress).catch(() => {}); }
      if (progress.full) _ownShortZims.add(zim);
      if (progress.have < paths.length) return paths.length;   // not whole yet
      if (!first) {
        for (const p of paths) {
          const r = await next.match(p);
          if (!r) continue;
          // (one left from a version given up part way is not this version's: the live copy is)
          if (r.headers.get(OWN_CONTENT_HEADER) === want[p]) await live.put(p, r);
          await next.delete(p);
        }
      }
      await dropUnlisted(zim, want);
      await putJson(live, OWN_KEEP_MARK + zim, { version: version, build: CACHE_VERSION, count: paths.length });
      _ownShortZims.delete(zim);
      return paths.length;
    } catch (e) { return 0; /* offline or busy: asked again on the next open, online, or show */ }
    finally { delete _ownKeeping[zim]; delete _ownProgress[zim]; }
  })());
}

// A write the browser refused for want of room (Cache Storage over the origin's quota).
function _isNoRoom(e) {
  return !!e && (e.name === 'QuotaExceededError' || e.code === 22 || /quota/i.test(String(e.message || e)));
}
// The files of a new version still waiting in OWN_NEXT, dropped.
async function dropWaiting(zim) {
  const next = await caches.open(OWN_NEXT), prefix = '/w/' + zim + '/';
  for (const r of await next.keys()) if (new URL(r.url).pathname.startsWith(prefix)) await next.delete(r);
}

// Files of an own ZIM the new version no longer has.
async function dropUnlisted(zim, want) {
  const prefix = '/w/' + zim + '/';
  for (const name of OWN_CACHES) {
    const cache = await caches.open(name);
    for (const r of await cache.keys()) {
      const path = new URL(r.url).pathname;
      if (path.startsWith(prefix) && !(path in want)) await cache.delete(r);
    }
  }
}

// A ZIM the person removed: its kept pages go with it, from every cache.
async function forgetOwnZim(zim) {
  try {
    const prefix = '/w/' + zim + '/';
    for (const name of OWN_CACHES.concat([CACHE_VERSION])) {
      const cache = await caches.open(name);
      for (const r of await cache.keys()) {
        const path = new URL(r.url).pathname;
        if (path.startsWith(prefix) || path === OWN_KEEP_MARK + zim || path === OWN_PROGRESS + zim) await cache.delete(r);
      }
    }
  } catch (e) { /* nothing kept */ }
}

// A phone that kept the games before they had a cache of their own: what an older build's cache holds of them moves
// over, with its mark when it was whole, and the keeping checks each file's content instead of fetching it again.
// One older cache only (the newest that held it whole, else the newest that held any of it): two would be two versions.
async function moveOwnOver() {
  const live = await caches.open(OWN_CACHE), olds = await olderCaches();
  for (const zim of OWN_APPS) {
    if (await live.match(OWN_KEEP_MARK + zim)) continue;   // a whole version is here already
    const prefix = '/w/' + zim + '/';
    let from = null;
    for (const old of olds) if (await old.match(OWN_KEEP_MARK + zim)) { from = old; break; }
    if (!from) for (const old of olds) if ((await old.keys()).some(r => new URL(r.url).pathname.startsWith(prefix))) { from = old; break; }
    if (!from) continue;
    for (const req of await from.keys()) {
      if (!new URL(req.url).pathname.startsWith(prefix) || await live.match(req)) continue;
      const r = await from.match(req);
      if (r) await live.put(req, r);
    }
    const mark = await from.match(OWN_KEEP_MARK + zim);
    if (mark) await live.put(OWN_KEEP_MARK + zim, mark);
  }
}

// What is kept of the games and the Almanac: each own ZIM whole or not and how far its keeping got, and the Almanac's
// files, counted.
async function ownStatus() {
  const live = await caches.open(OWN_CACHE), cache = await caches.open(CACHE_VERSION);
  const out = {};
  for (const zim of OWN_APPS) {
    let p = _ownProgress[zim];
    if (!p) { const r = await live.match(OWN_PROGRESS + zim); try { p = r ? await r.json() : null; } catch (e) { p = null; } }
    const mark = await ownMark(live, zim);
    out[zim] = { whole: !!mark, have: p ? p.have : 0, total: p ? p.total : 0, keeping: !!_ownKeeping[zim], full: !!((p && p.full) || (mark && mark.short)) };
  }
  let have = 0;
  for (const u of ALMANAC_URLS) if (await cache.match(u)) have++;
  out.almanac = { whole: have === ALMANAC_URLS.length, have: have, total: ALMANAC_URLS.length, keeping: !!_almanacKeeping };
  // The device ran out of room (or had too little to start): what is whole stays and works; the line says so.
  out.short = _ownShortOfRoom || _ownShortZims.size > 0 || OWN_APPS.some(z => out[z].full);
  return out;
}

// Only the last few searches and tiles are kept, newest first: whichever kind this request was is trimmed.
async function trimKept(request) {
  const path = new URL(request.url).pathname;
  const tile = TILE_PATH_RE.test(path);
  if (!tile && path !== '/search') return;
  const cache = await caches.open(CACHE_VERSION);
  const keys = (await cache.keys()).filter(r => {
    const p = new URL(r.url).pathname;
    return tile ? TILE_PATH_RE.test(p) : p === '/search';
  });
  const max = tile ? TILE_KEPT_MAX : SEARCH_KEPT_MAX;
  await Promise.all(keys.slice(0, Math.max(0, keys.length - max)).map(r => cache.delete(r)));
}

// Cache-first: serve from cache, fetch if missing
async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const resp = await fetch(request);
    if (resp.ok) {
      const cache = await caches.open(CACHE_VERSION);
      cache.put(request, resp.clone());
    }
    return resp;
  } catch (e) {
    return offlineResponse();
  }
}

// Stale-while-revalidate: serve cache immediately, update in background
async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE_VERSION);
  const cached = await cache.match(request);
  const fetchPromise = fetch(request).then(resp => {
    if (_gatewayDown(resp)) return null;   // a proxy answering for a dead server is not an answer
    // (no-store: the server's bytes for an address they do not belong to, a page of another build's ask)
    if (resp.ok && !/no-store/.test(resp.headers.get('Cache-Control') || '')) cache.put(request, resp.clone());
    return resp;
  }).catch(() => null);

  if (cached) {
    // Revalidation already running in background (initiated above), return cached immediately
    fetchPromise.catch(() => {}); // suppress unhandled rejection
    return cached;
  }
  // Nothing cached, must wait for network
  const resp = await fetchPromise;
  if (resp) return resp;
  // Not reachable, and not kept at this address: the same file kept at another version is better than nothing for data
  // (a map, a model), which is how a phone lost the Almanac's three.js. Never for a script or stylesheet: it would run
  // beside the other files of the build that asked (every Almanac script is kept at its own content key, so the exact
  // one is here once the Almanac has been kept).
  const path = new URL(request.url).pathname;
  // The keep worker imports the decoder, the reader and the storage at its own file's key, not theirs; each is kept once
  // in the build's cache, so the file under another key is the same file.
  if (!/\.(?:js|css)$/.test(path) || KEEP_SCRIPT_PATHS.includes(path)) {
    const otherVersion = await cache.match(request, { ignoreSearch: true });
    if (otherVersion) return otherVersion;
  } else {
    // A script kept at its bare address in this build's own cache is this build's file (the Almanac's list keeps the 3D
    // view's libraries so, and the page asks them at the build's key: offline the 3D view found none and never opened).
    const bare = await cache.match(path);
    if (bare) return bare;
  }
  return offlineResponse();
}

// Offline fallback response.
//
// The X-Zimi-Offline header is the contract with the app shell: this body was
// synthesised here because the network never answered, NOT by the server. The
// client's serverFetch() keys off it to tell "the server said you have no
// ZIMs" apart from "we could not ask" — without it a /list that resolves to
// this 503 HTML looks, after a failed .json(), exactly like an empty library.
function offlineResponse() {
  return new Response(OFFLINE_HTML, {
    status: 503,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'X-Zimi-Offline': '1',
      'Cache-Control': 'no-store'
    }
  });
}
