// The sky Stand here draws takes its objects from sources that answer for a place (almanac-stand.js _aeStandSkyAsk): an answer
// is kept only for the place it was asked for. A place that has moved on drops the old answer and asks at once, and an answer
// that returns for a place already left is not kept.
//
// Run: node tests/test_almanac_stand_sky_place.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(process.env.STAND_SRC || path.join(__dirname, '..', 'zimi', 'static', 'almanac-stand.js'), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }
const a = src.indexOf('function _aeStandSkyAsk(');
const b = src.indexOf('function _aeStandSkyUpdate(');
const sb = { _ae: null, AE_STAND_SKY_EVERY_MS: 1000, _aeStandSkySources: [] };
vm.createContext(sb);
vm.runInContext(src.slice(a, b), sb);

const replies = [];
const entry = { ask: (lat, lon) => new Promise((r) => replies.push({ lat, lon, r })), answer: null, pending: false, askedAt: 0 };
sb._aeStandSkySources.push(entry);
const tick = () => new Promise((r) => setImmediate(r));

(async () => {
  const st = { lat: 10, lon: 20, dirty: false };
  sb._aeStandSkyAsk(st, 0, 5000);
  replies[0].r({ for: 'A' });
  await tick();
  check(entry.answer && entry.answer.for === 'A', 'an answer for the place is kept');

  sb._aeStandSkyAsk(st, 0, 5100);
  check(replies.length === 1, 'within the second, the same place is not asked again');

  st.lat = 50;
  sb._aeStandSkyAsk(st, 0, 5200);
  check(entry.answer === null, 'a place that moved on drops the old place\'s answer');
  check(replies.length === 2 && replies[1].lat === 50, 'and asks for the new place at once');

  st.lat = 60;   // moved again while the last ask was still out
  replies[1].r({ for: 'B' });
  await tick();
  sb._aeStandSkyAsk(st, 0, 5300);
  check(entry.answer === null, 'an answer that returns for a place already left is not kept');
  check(replies.length === 3 && replies[2].lat === 60, 'the place now stood on is asked for next');
  process.exit(failures ? 1 : 0);
})();
