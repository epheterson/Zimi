// The real sw.js, run in Node in the stand-in browser (sw_harness.cjs), through deploys, a network that goes away and a
// device that runs out of room: what works offline is never thrown away before its replacement is whole.
//
//  - Zimi's own ZIMs live in a cache no build owns (zimi-own): a deploy drops the build's cache, never that one.
//  - A new version of an own ZIM costs only its changed files; they wait in zimi-own-next and go over together, so a
//    network cut part way leaves the whole old version, and the next pass goes on from where it stopped.
//  - A deploy that did not change the ZIMs fetches no file of them; the list is asked once a build, answered "same".
//  - A phone that kept the games in an older build's cache (before zimi-own) keeps them: moved over, each file checked by
//    its content, only what differs fetched.
//  - A worker whose build the server has already moved past asks for the next one; it never empties every cache.
//  - Pages read, the kept library list and the like come over to the new build's cache.
//  - The install fails, leaving the older worker in charge, when it cannot keep what the older one could.
//  - Out of room part way: the whole version before stays, and the status says so, after a restart of the worker too.
//  - The Almanac's ZIM is kept only once its own page was opened.
//
// Run: node tests/test_sw_own_keep.cjs   (exit 0 = pass)
const h = require('./sw_harness.cjs');
const { ok, store, quota, server, setZim, sha16, worker, message, install, activate, cached, body, pathsIn, fetchedFiles } = h;

const GAMES = [['index.html', 'shelf'], ['shelf.js', 'shelf code'], ['shell.js', 'shell v1'], ['golf.js', 'golf v1'], ['text/en.json', 'words v1'],
  ['golf.html', 'golf page'], ['chess.js', 'chess v1'], ['chess.html', 'chess page'], ['puzzles/net.wasm', 'net'], ['thumbs/golf.svg', 'pic']];
const changed = (edits) => server.zims.zimi_games.map(([p, c]) => [p, p in edits ? edits[p] : c]);

(async () => {
  setZim('zimi_games', GAMES);
  setZim('zimi_almanac', [['index.html', 'almanac page'], ['app.js', 'almanac code']]);

  // 1. The first build: installed, then everything kept, in the list's order, each file with its content key.
  worker('zimi-v1');
  await install(); await activate();
  await keepOwnAhead();
  ok('the games are kept whole in a cache of their own', (await ownWhole('zimi_games')) && pathsIn('zimi-own', '/w/zimi_games/').length === GAMES.length);
  ok('in the order the server lists (a page after its scripts)', fetchedFiles().indexOf('/w/zimi_games/golf.js') < fetchedFiles().indexOf('/w/zimi_games/golf.html'), fetchedFiles());
  ok('each kept file carries its content key', (await store.get('zimi-own').match('/w/zimi_games/golf.js')).headers.get('X-Zimi-Content') === sha16('golf v1'));
  ok('the Almanac files are kept too', await cached('zimi-v1', '/static/almanac.js?v=1'));
  ok('the Almanac ZIM is not kept ahead (Zimi runs the Almanac from its own files)', !(await ownStarted('zimi_almanac')) && pathsIn('zimi-own', '/w/zimi_almanac/').length === 0);
  server.asked = [];
  await keepOwnAhead();
  ok('a second pass of the same build asks the server nothing', !server.asked.length, server.asked);
  // Its own page opened (the fetch handler's trigger): from then on it is kept, and kept up to date.
  await keepOwnZim('zimi_almanac');
  await keepOwnApps();
  ok('opened once, the Almanac ZIM is kept', (await ownWhole('zimi_almanac')) && await ownStarted('zimi_almanac'));
  let st = await ownStatus();
  ok('the status says whole', st.zimi_games.whole && st.almanac.whole && st.almanac.have === 2 && !st.short);

  // A page read and the library list, kept in the build's cache.
  await (await caches.open('zimi-v1')).put('/w/wikipedia_en/Water', new Response('water'));
  await (await caches.open('zimi-v1')).put('/list?layout=1', new Response('[1]'));

  // 2. A deploy that did not change the ZIMs: nothing of them is fetched, nothing is lost.
  server.build = 'zimi-v2'; server.asked = [];
  worker('zimi-v2');
  await install(); await activate();
  ok('the older build cache is gone', !store.has('zimi-v1'));
  ok('the own cache survived the deploy', (await ownWhole('zimi_games')) && pathsIn('zimi-own', '/w/zimi_games/').length === GAMES.length);
  ok('a page read and the library list came over', (await body('zimi-v2', '/w/wikipedia_en/Water')) === 'water' && (await body('zimi-v2', '/list?layout=1')) === '[1]');
  ok('the Almanac files were kept before the new build took charge', await cached('zimi-v2', '/static/almanac.js?v=1'));
  await keepOwnAhead();
  ok('no file of the games or the Almanac ZIM was fetched again', fetchedFiles().length === 0, fetchedFiles());
  ok('the list was asked with the version held and answered "same"', server.asked.some((u) => u.startsWith('/own-offline?zim=zimi_games&have=')));
  server.asked = [];
  await keepOwnAhead();
  ok('asked once a build: a second pass asks nothing', !server.asked.some((u) => u.startsWith('/own-offline')), server.asked);

  // 3. A deploy that changed two games' scripts; the network goes after the first file.
  setZim('zimi_games', changed({ 'golf.js': 'golf v2', 'chess.js': 'chess v2' }));
  server.build = 'zimi-v3'; server.asked = [];
  worker('zimi-v3');
  await install(); await activate();
  server.cutAfter = 1;
  await keepOwnAhead();
  ok('only a changed file was fetched before the cut', fetchedFiles().length === 1 && /golf\.js|chess\.js/.test(fetchedFiles()[0]), fetchedFiles());
  ok('offline part way: the whole old version still answers', (await body('zimi-own', '/w/zimi_games/golf.js')) === 'golf v1' && (await body('zimi-own', '/w/zimi_games/chess.js')) === 'chess v1');
  ok('the new file waits beside it, not in its place', pathsIn('zimi-own-next', '/w/zimi_games/').length === 1);
  ok('what answers offline is never the waiting file', (await (await keptMatch(new Request('/w/zimi_games/golf.js'))).text()) === 'golf v1');
  st = await ownStatus();
  ok('the status still says whole (the old version works offline)', st.zimi_games.whole);
  // Back online: the pass goes on from where it stopped.
  server.up = true; server.cutAfter = Infinity; server.asked = [];
  await keepOwnAhead();
  ok('resumed: only the file still missing was fetched', fetchedFiles().length === 1, fetchedFiles());
  ok('then both went over together', (await body('zimi-own', '/w/zimi_games/golf.js')) === 'golf v2' && (await body('zimi-own', '/w/zimi_games/chess.js')) === 'chess v2' && pathsIn('zimi-own-next', '/w/').length === 0);

  // 4. Two deploys in a row: the first new worker is still keeping when the next arrives. Nothing is lost either way.
  setZim('zimi_games', changed({ 'shell.js': 'shell v4' }));
  server.build = 'zimi-v5'; server.asked = [];
  worker('zimi-v4');
  await install(); await activate();
  ok('a worker the server has already moved past asks for the next one', h.updates() > 0);
  ok('and empties nothing', (await ownWhole('zimi_games')) && store.has('zimi-v4') && await cached('zimi-v4', '/w/wikipedia_en/Water'));
  server.cutAfter = 0;
  await keepOwnAhead();
  server.up = true; server.cutAfter = Infinity;
  worker('zimi-v5');
  await install(); await activate();
  ok('after two deploys the games are all still here', pathsIn('zimi-own', '/w/zimi_games/').length === GAMES.length && await ownWhole('zimi_games'));
  ok('and a page read still came over', (await body('zimi-v5', '/w/wikipedia_en/Water')) === 'water');
  server.asked = [];
  await keepOwnAhead();
  ok('the one changed file was fetched, and nothing else', fetchedFiles().length === 1 && fetchedFiles()[0] === '/w/zimi_games/shell.js', fetchedFiles());

  // 5. The install cannot keep the Almanac files (network gone): it fails, and the older worker stays in charge.
  server.build = 'zimi-v6';
  worker('zimi-v6', { almanac: ['/static/almanac.js?v=6', '/static/almanac.css?v=6'] });
  server.up = false;
  let failed = false;
  try { await install(); } catch (e) { failed = true; }
  ok('an install that cannot keep the Almanac fails', failed);
  ok('and the older build cache is untouched', store.has('zimi-v5') && await cached('zimi-v5', '/static/almanac.js?v=1'));
  server.up = true;

  // 6. A phone from before zimi-own: the games in an older build's cache, a mark of the file's size and time.
  store.clear(); server.asked = [];
  const legacy = await caches.open('zimi-v0');
  for (const [p, c] of server.zims.zimi_games) await legacy.put('/w/zimi_games/' + p, new Response(c));
  await legacy.put('/w/zimi_games/golf.js', new Response('golf from long ago'));
  await legacy.put('/_kept/own/zimi_games', new Response('18387893-1766000000000000000'));
  server.build = 'zimi-v7';
  worker('zimi-v7', { almanac: [] });
  await install(); await activate();
  ok('the games moved over from the older cache', pathsIn('zimi-own', '/w/zimi_games/').length === GAMES.length && (await ownWhole('zimi_games')));
  await keepOwnZim('zimi_games');
  ok('each checked by its content: only the one that differs was fetched', fetchedFiles().length === 1 && fetchedFiles()[0] === '/w/zimi_games/golf.js', fetchedFiles());
  ok('and the moved files now carry their keys', (await store.get('zimi-own').match('/w/zimi_games/shelf.js')).headers.get('X-Zimi-Content') === sha16('shelf code'));

  // 6b. Storage runs out half way through a new version: the whole version before stays, the waiting files go, and the
  // status says so. With room again, the next pass finishes.
  setZim('zimi_games', changed({ 'golf.js': 'golf v9', 'chess.js': 'chess v9', 'shelf.js': 'shelf v9' }));
  server.build = 'zimi-v7b'; server.asked = [];
  worker('zimi-v7b', { almanac: [] });
  await install(); await activate();
  const golfBefore = await body('zimi-own', '/w/zimi_games/golf.js');
  quota.left = 4;   // the pass's own notes, then two of the three changed files fit, the third does not
  await keepOwnAhead();
  quota.left = null;
  ok('out of room: the whole version before still answers', (await body('zimi-own', '/w/zimi_games/golf.js')) === golfBefore && golfBefore !== 'golf v9' && (await ownWhole('zimi_games')));
  ok('out of room: nothing is left waiting to take up room', pathsIn('zimi-own-next', '/w/zimi_games/').length === 0);
  st = await ownStatus();
  ok('out of room: the status says so, and still whole', st.short && st.zimi_games.whole, st);
  // The browser stops the worker (the app sent to the background) and starts it again: the status still says so, and the
  // next pass of the same build tries the new version again instead of taking the old one for done.
  worker('zimi-v7b', { almanac: [] });
  st = await ownStatus();
  ok('out of room, after the worker restarts: the status still says so', st.short && st.zimi_games.whole, st);
  server.asked = [];
  await keepOwnAhead();
  st = await ownStatus();
  ok('with room again the new version goes in whole', (await body('zimi-own', '/w/zimi_games/golf.js')) === 'golf v9' && !st.short && fetchedFiles().length === 3, fetchedFiles());

  // 6c. The page's library lacks the games because the request may not see them (signed out): the copy stays.
  server.hidden.add('zimi_games');
  await message({ type: 'own-check' });
  ok('a list that only this request cannot see keeps the copy', (await ownWhole('zimi_games')) && pathsIn('zimi-own', '/w/zimi_games/').length === GAMES.length);
  server.hidden.delete('zimi_games');

  // 7. The person removes the games: the page says so (app.js _afterZimDeleted), and what was kept of them goes.
  await message({ type: 'forget-own', zim: 'zimi_games' });
  ok('a removed ZIM takes its kept pages with it', pathsIn('zimi-own', '/w/zimi_games/').length === 0 && !(await ownWhole('zimi_games')));
  // A server that has it for no one (removed while no page was open) does the same at the next build.
  await keepOwnZim('zimi_almanac');
  server.removed.add('zimi_almanac'); server.build = 'zimi-v8';
  worker('zimi-v8', { almanac: [] });
  await install(); await activate();
  await keepOwnZim('zimi_almanac');
  ok('an own ZIM the server no longer has is forgotten', pathsIn('zimi-own', '/w/zimi_almanac/').length === 0 && !(await ownWhole('zimi_almanac')));

  // 8. The page's line: asked by message, answered on the port.
  const said = await message({ type: 'own-status' });
  ok('own-status answers on the port', said && 'zimi_games' in said && 'almanac' in said, said);

  h.finish();
})().catch((e) => { console.error(e); process.exit(1); });
