// An open window updates itself to a new build (Eric, 2026-10-23: "Maybe
// you can even handle like site deployments" and "the pwa relaunch dance
// gets annoying"): when it reloads, when it waits, and that it never loops.
//
// Run: node tests/test_live_build.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
function fn(name) {
  const m = src.match(new RegExp('function ' + name + '\\([^)]*\\) \\{[\\s\\S]*?\\n\\}'));
  if (!m) throw new Error('could not extract ' + name);
  return m[0];
}
let failures = 0;
const check = (ok, label) => {
  if (ok) console.log('ok: ' + label);
  else { console.error('FAIL: ' + label); failures++; }
};
const tick = () => new Promise(r => setImmediate(r));

function page(opts) {
  const session = {}, listeners = {}, reloads = [], polls = [];
  const sb = {
    Promise, JSON, Array, _buildShownAt: Date.now() - 60000, // a page open a while: not in its first moments
     _buildFreshHeard: false, _buildBroken: false, _BUILD_FRESH_MS: 10000, Date, _buildTouched: !!opts.touched, setTimeout: () => 0, _BUILD_QUIET_POLL_MS: 3000,
    setInterval: f => { polls.push(f); return polls.length; }, clearInterval: n => { polls[n - 1] = null; },
    _BUILD: 'zimi-v1-old', _buildWaiting: '', _UPDATE_TRIED_KEY: 'zimi_update_tried', _UPDATE_RESUME_KEY: 'zimi_update_resume',
    _BUILD_SW_WAIT_MS: 15000,
    sessionStorage: { getItem: k => (k in session ? session[k] : null), setItem: (k, v) => { session[k] = String(v); }, removeItem: k => { delete session[k]; } },
    navigator: {}, // no worker: the reload need not wait for one
    location: { href: 'http://zimi/', reload: () => reloads.push(1) },
    document: {
      hidden: !!opts.hidden, activeElement: null,
      querySelectorAll: () => [],
      addEventListener: (type, f) => { (listeners[type] = listeners[type] || []).push(f); },
      removeEventListener: (type, f) => { listeners[type] = (listeners[type] || []).filter(g => g !== f); },
      getElementById: id => (id === 'almanac-content' ? { scrollTop: opts.scrolled || 0 } : id === 'reader-frame' ? { contentDocument: opts.frameDoc || null } : null),
    },
    mode: opts.mode || 'home', readerOpen: !!opts.readerOpen, _almanacOpen: !!opts.almanac, _createOpen: false, _ttsSpeaking: !!opts.speaking,
  };
  vm.createContext(sb);
  vm.runInContext(['_buildHeard', '_buildWorker', '_buildReload', '_buildSafe', '_buildQuiet', '_almanacScrolled', '_buildInHand', '_buildFresh', '_updateResumeKeep'].map(fn).join('\n'), sb);
  return { sb, session, listeners, reloads, poll() { polls.forEach(f => f && f()); }, hide() { sb.document.hidden = true; (listeners.visibilitychange || []).forEach(f => f()); } };
}

(async () => {
  let p = page({ touched: true, almanac: true, scrolled: 400 });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, 'the Almanac in use: a new build waits');
  p.sb._buildBroken = true;   // a file its view asked for was refused: it cannot go on as it is
  p.poll();
  check(p.reloads.length === 1, '...but a view broken without the new build reloads at the next look');

  p = page({});
  p.sb._buildHeard('zimi-v1-old');
  await tick();
  check(p.reloads.length === 0, 'the build it was opened with: nothing to do');

  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 1, 'a new build, on the home page with nothing in hand: it reloads');
  check(p.session.zimi_update_tried === 'zimi-v1-new', '...and remembers the build it reloaded for');

  p = page({});
  p.session.zimi_update_tried = 'zimi-v1-new';
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, 'reloaded once and still on the old page: never again for that build, no loop');
  p.sb._buildHeard('zimi-v1-newer');
  await tick(); await tick();
  check(p.reloads.length === 1, '...a later build is tried again');

  p = page({ readerOpen: true, mode: 'reader' });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, 'an article open on screen: it waits');
  p.sb._buildBroken = true;   // a file the page asked for was refused
  p.poll();
  check(p.reloads.length === 0, '...even when a file the page asked for was refused: the article is not lost');
  p.sb._buildBroken = false;
  p.hide();
  check(p.reloads.length === 0, '...and hiding the window with it open does not reload it (a game or article is never lost to an update)');
  p.sb.readerOpen = false; p.sb.document.hidden = false;
  p.hide();
  check(p.reloads.length === 1, '...it reloads on the first hide after the reader is closed');

  // Leaving the game for Home and staying there: quiet again, no hide to hear.
  p = page({ readerOpen: true, mode: 'reader' });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  p.poll();
  check(p.reloads.length === 0, 'a poll while the article is still open does not reload');
  p.sb.readerOpen = false; p.sb.mode = 'home';
  p.poll();
  check(p.reloads.length === 1, '...closing it and staying on Home reloads at the next poll, no force quit');
  p.poll();
  check(p.reloads.length === 1, '...and only once');

  // The Almanac comes back from its address: hidden, it does not hold the update.
  p = page({ almanac: true, hidden: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 1, 'a hidden window with the Almanac open reloads (it reopens from #almanac)');
  p = page({ almanac: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 1, '...shown with the Almanac open and not yet touched since it was shown (a PWA just resumed), it reloads at once');
  p = page({ almanac: true, touched: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...once it was touched, scrolled or typed in, it waits');
  p = page({ almanac: true, scrolled: 640 });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...or scrolled away from its top (the reload would put it back at the top)');
  p = page({ almanac: true, speaking: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...and never under a reading aloud');
  p = page({ almanac: true });
  p.sb.document.activeElement = { tagName: 'INPUT', value: 'Tokyo' };
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...or a field with text in it');

  p = page({ speaking: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, 'reading aloud on the home page: it waits too');

  p = page({ hidden: true, readerOpen: true, mode: 'reader' });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, 'a hidden window with an article or game open waits, it does not reload under the player');
  p = page({ hidden: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 1, 'a hidden window with nothing open reloads at once');

  p = page({});
  p.sb.document.activeElement = { tagName: 'INPUT', value: 'water purif' };
  check(p.sb._buildQuiet() === false, 'a search being typed is something in hand');
  p.sb.document.activeElement = { tagName: 'INPUT', value: '' };
  check(p.sb._buildQuiet() === true, '...an empty, focused box is not');

  check(/function _buildCheck\(share\)[\s\S]{0,400}asset_version\) _buildHeard/.test(src) && /_liveOpen\(\);\n    _buildCheck\(\);/.test(src) && /_liveOpen\(\);\n  _buildCheck\(true\);/.test(src), 'the build is asked for on load and on coming back, not only heard in the stream');
  // Heard in the first moments of a load or a return: whatever view is up, unless something is in hand.
  const frameDoc = (active, playing) => ({ activeElement: active || null, querySelectorAll: () => (playing ? [{ paused: false }] : []) });
  p = page({ readerOpen: true, mode: 'reader' });
  p.sb._buildShownAt = Date.now();
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 1, 'an article open, heard within moments of the load or resume: it reloads at once');
  p = page({ readerOpen: true, mode: 'reader' });
  p.sb._buildShownAt = Date.now() - 60000;
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...heard a minute in, it waits as before');
  p = page({ readerOpen: true, mode: 'reader', touched: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...or once touched');
  p = page({ readerOpen: true, mode: 'reader', speaking: true });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...never under a reading aloud');
  p = page({ readerOpen: true, mode: 'reader', frameDoc: frameDoc(null, true) });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...nor media playing in the reader\'s frame');
  p = page({ readerOpen: true, mode: 'reader', frameDoc: frameDoc({ tagName: 'INPUT', value: 'abc' }) });
  p.sb._buildHeard('zimi-v1-new');
  await tick(); await tick();
  check(p.reloads.length === 0, '...nor a field with text in the reader\'s frame');
  check(/addEventListener\('pageshow'[\s\S]{0,120}_buildCheck\(\)/.test(src), 'a page restored from the back-forward cache asks too');
  check(/addEventListener\('tick'[\s\S]{0,300}_buildHeard\(d\.build\)/.test(src), 'every tick of /events is read for the build');
  check(/addEventListener\('visibilitychange', function \(\) \{ if \(!document\.hidden\) _buildShown\(\)/.test(src), 'shown again, a window counts as untouched');
  check(/__ZIMI_CONFIG\.build/.test(src), 'the page knows the build it is');

  if (failures) { console.error('\n' + failures + ' failed'); process.exit(1); }
  console.log('\nall live build checks passed');
})();
