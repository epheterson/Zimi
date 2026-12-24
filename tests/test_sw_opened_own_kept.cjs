// What of Zimi's own ZIMs a person opens is here offline from that moment, whichever cache holds it.
//
// A device that has kept nothing ahead of time (Data Saver, or the keeping not started yet) opens the games' shelf
// online; then a sign-in empties the pages the build's cache kept for whoever was signed in (sw.js purgeKeptContent).
// The games are the same for everyone, so offline afterwards the shelf and the scripts it ran must still answer. Only
// the worker's events are used, so the same test runs on an older sw.js (ZIMI_SW_SRC=<file>) and fails there.
//
// Run: node tests/test_sw_opened_own_kept.cjs   (exit 0 = pass)
const h = require('./sw_harness.cjs');
const { ok, server, setZim, worker, open, install, activate } = h;

const OPENED = [['/w/zimi_games/index.html', 'navigate', 'iframe'], ['/w/zimi_games/shelf.js', 'no-cors', 'script'], ['/w/zimi_games/shell.js', 'no-cors', 'script']];

(async () => {
  setZim('zimi_games', [['index.html', 'shelf'], ['shelf.js', 'shelf code'], ['shell.js', 'shell v1'], ['golf.html', 'golf page']]);
  worker('zimi-v1', { almanac: [] });
  await install(); await activate();
  for (const [u, mode, dest] of OPENED) await open(u, mode, dest);
  await open('/login', 'cors', '', 'POST');   // a sign-in: the build's kept pages go
  server.up = false;
  const offline = [];
  for (const [u, mode, dest] of OPENED) offline.push(await open(u, mode, dest));
  ok('the shelf opened online opens offline, after a sign-in', offline[0].status === 200 && (await offline[0].text()) === 'shelf', offline[0].status);
  ok('and so do the scripts it ran', offline[1].status === 200 && offline[2].status === 200, [offline[1].status, offline[2].status]);
  h.finish();
})().catch((e) => { console.error(e); process.exit(1); });
