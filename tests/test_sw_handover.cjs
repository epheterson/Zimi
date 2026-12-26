// The real sw.js in the stand-in browser (sw_harness.cjs), where one build takes over from another and where one version
// of an own ZIM gives way to the next.
//
//  - No room to copy what was kept: the install fails, and the older cache keeps it.
//  - Someone signs out while a new build is being installed: the pages it had copied are not theirs to show, and go.
//  - A file the server refuses for now (asked too often) is not "kept": the older build stays until it is.
//  - A file left waiting from a version given up part way never goes over the right one.
//  - The line saying there was no room goes once the server is back to the version held.
//
// Run: node tests/test_sw_handover.cjs   (exit 0 = pass)
const h = require('./sw_harness.cjs');
const { ok, store, server, setZim, worker, install, activate, body, cached, open, pathsIn } = h;
const READ = '/w/wikipedia_en/Private';
const fails = async (f) => { try { await f(); return false; } catch (e) { return true; } };
async function build(name) {
  server.build = name;
  worker(name);
}
async function fresh(name) {
  store.clear(); server.refuse = {};
  await build(name);
  await install(); await activate();
}

(async () => {
  setZim('zimi_games', [['index.html', 'shelf'], ['game.js', 'game A'], ['other.js', 'other A']]);

  // 1. No room for what was kept.
  await fresh('zimi-v1');
  for (let i = 0; i < 5; i++) await (await caches.open('zimi-v1')).put(READ + i, new Response('page ' + i));
  await build('zimi-v2');
  // The pages are too big for the room left; the new build's own small files are not.
  const next = await caches.open('zimi-v2'), put = next.put.bind(next);
  next.put = async (r, resp) => { if (String(r.url || r).includes(READ)) throw Object.assign(new Error('quota'), { name: 'QuotaExceededError' }); return put(r, resp); };
  ok('no room to copy what was kept: the install fails', await fails(install));
  next.put = put;
  ok('and all of it is still in the older cache', pathsIn('zimi-v1', READ).length === 5);
  await install(); await activate();
  ok('with room again it comes over', pathsIn('zimi-v2', READ).length === 5 && !store.has('zimi-v1'));

  // 2. Signed out by the worker in charge, after the next build copied the kept pages and before it takes over.
  await fresh('zimi-v1');
  await (await caches.open('zimi-v1')).put(READ, new Response('mine'));
  await build('zimi-v2');
  await install();
  ok('the new build copied the kept page', (await body('zimi-v2', READ)) === 'mine');
  await build('zimi-v1');
  await open('/login', 'cors', '', 'POST');
  ok('signing in or out clears it from every build', !(await cached('zimi-v1', READ)) && !(await cached('zimi-v2', READ)));
  // A copy written just after the clearing (the install was still at it).
  await (await caches.open('zimi-v2')).put(READ, new Response('mine'));
  await build('zimi-v2');
  await activate();
  ok('one copied while it was cleared goes before the new build answers', !(await cached('zimi-v2', READ)));
  // Nobody signed in or out: nothing goes.
  await (await caches.open('zimi-v2')).put(READ, new Response('mine'));
  await build('zimi-v3');
  await install(); await activate();
  ok('with no sign-in in between, a kept page stays', (await body('zimi-v3', READ)) === 'mine');

  // 3. A file refused for now.
  await fresh('zimi-v1');
  await keepAlmanac();
  await build('zimi-v2');
  worker('zimi-v2', { almanac: ['/static/almanac.js?v=2', '/static/almanac.css?v=2'] });
  server.refuse['/static/almanac.css?v=2'] = 429;
  ok('a file the server refuses for now holds the new build back', await fails(install));
  ok('and the older one keeps the Almanac', await cached('zimi-v1', '/static/almanac.css?v=1'));
  server.refuse['/static/almanac.css?v=2'] = 404;
  ok('one that build does not have does not', !(await fails(install)));

  // 4. A to B, cut part way; then C, which has A's game again.
  await fresh('zimi-v1');
  await keepOwnAhead();
  setZim('zimi_games', [['index.html', 'shelf'], ['game.js', 'game B'], ['other.js', 'other B']]);
  server.refuse['/w/zimi_games/other.js'] = 429;
  await keepOwnZim('zimi_games', true);
  ok('B waits part way', (await body('zimi-own-next', '/w/zimi_games/game.js')) === 'game B');
  server.refuse = {};
  setZim('zimi_games', [['index.html', 'shelf'], ['game.js', 'game A'], ['other.js', 'other C']]);
  await keepOwnZim('zimi_games', true);
  ok('C goes over with its own files, never one left from B', (await body('zimi-own', '/w/zimi_games/game.js')) === 'game A' && (await body('zimi-own', '/w/zimi_games/other.js')) === 'other C');
  ok('and nothing is left waiting', pathsIn('zimi-own-next', '/w/').length === 0);

  // 5. No room for D; then the server is back to C.
  const held = server.zims.zimi_games;
  setZim('zimi_games', [['index.html', 'shelf D'], ['game.js', 'game D'], ['other.js', 'other D']]);
  const waiting = await caches.open('zimi-own-next'), write = waiting.put.bind(waiting);
  waiting.put = async () => { throw Object.assign(new Error('quota'), { name: 'QuotaExceededError' }); };
  await keepOwnZim('zimi_games', true);
  waiting.put = write;
  ok('no room for a new version is said', (await ownStatus()).short);
  setZim('zimi_games', held);
  await keepOwnZim('zimi_games', true);
  ok('and no longer once the version held is the newest', !(await ownStatus()).short, await ownStatus());
  h.finish();
})().catch((e) => { console.error(e); process.exit(1); });
