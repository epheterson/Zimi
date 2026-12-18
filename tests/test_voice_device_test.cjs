// Test voice speed times this device's own voice: the two words are spoken inside the tap (a browser refuses speech
// asked later), and the Device column is filled once the reading's joins are known, whichever comes last.
// Run: node tests/test_voice_device_test.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
function fn(name) {
  const m = src.match(new RegExp('function ' + name + '\\([^)]*\\) \\{[\\s\\S]*?\\n\\}\\n'));
  if (!m) throw new Error('could not extract ' + name);
  return m[0];
}
let failures = 0;
function ok(label, cond, detail) {
  console.log((cond ? 'PASS  ' : 'FAIL  ') + label + (detail ? '  ' + detail : ''));
  if (!cond) failures++;
}

function make(loadResult, userAgent) {
  const store = {};
  const spoken = [];
  let now = 0;
  const log = { sync: null, painted: 0, sent: 0, toasts: [] };
  let inTap = false;
  const ctx = {
    SK: { TTS_DEVICE_TIMES: 'dev' },
    _TTS_AVAILABLE: true,
    _TTS_GAP_RATES: [1, 2],
    _VOICE_DEVICE_TEST_MS: 10000,
    _voiceDeviceTesting: false,
    _currentLang: 'en',
    _langPrimary: (l) => l,
    _setStorageJSON: (k, v) => { store[k] = v; },
    _paintVoices: () => { log.painted++; },
    _showToast: (m) => log.toasts.push(m),
    t: (k) => k,
    _ttsLoad: () => Promise.resolve(loadResult),
    _ttsChunkText: () => ['a', 'b', 'c'],
    _TTS_CHUNK_MAX: 1, _TTS_FIRST_CHUNK_MAX: 1,
    _voicesSend: () => { log.sent++; },
    performance: { now: () => now },
    Date,
    Math,
    setTimeout, clearTimeout,
    SpeechSynthesisUtterance: function() {},
    navigator: { userAgent: userAgent || 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15' },
  };
  ctx.window = { speechSynthesis: { cancel() {}, speak(u) { spoken.push(u); if (inTap) log.sync = (log.sync || 0) + 1; } } };
  vm.createContext(ctx);
  vm.runInContext(fn('_voiceVolumeIgnored') + fn('_voiceTestDevice') + fn('_voiceTestAll'), ctx);
  return { ctx, store, spoken, log, tick: (ms) => { now += ms; }, tap: () => { inTap = true; ctx._voiceTestAll(); inTap = false; } };
}

(async () => {
  let m = make(true);
  m.tap();
  ok('both words are spoken inside the tap, before the reading loads', m.log.sync === 2, String(m.log.sync));
  m.tick(300); m.spoken[0].onstart();
  m.tick(200); m.spoken[0].onend();
  m.tick(400); m.spoken[1].onstart();
  await new Promise((r) => setTimeout(r, 0));
  const got = m.store.dev;
  ok('the device result is stored with the measured wait', got && Math.abs(got.first_s - 0.4) < 1e-9 && Math.abs(got.cold_s - 0.3) < 1e-9, JSON.stringify(got));
  ok('the pause per join uses the reading\'s joins (3 chunks = 2)', got && got.gaps['1'] === 0.8, JSON.stringify(got && got.gaps));
  ok('the server test still starts and the column repaints', m.log.sent === 1 && m.log.painted >= 1 && m.ctx._voiceDeviceTesting === false);

  // the words may finish before the reading is cut
  m = make(true);
  m.tap();
  m.tick(100); m.spoken[0].onstart(); m.spoken[0].onend(); m.tick(100); m.spoken[1].onstart();
  ok('nothing is stored before the joins are known', m.store.dev === undefined && m.ctx._voiceDeviceTesting === true);
  await new Promise((r) => setTimeout(r, 0));
  ok('and it is stored once they are', m.store.dev && m.store.dev.first_s === 0.1, JSON.stringify(m.store.dev));

  // a browser that ignores volume (desktop Linux) must never speak the two words
  m = make(true, 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36');
  m.tap();
  await new Promise((r) => setTimeout(r, 0));
  ok('Linux: nothing is spoken, nothing stored, the column is not left spinning',
    m.spoken.length === 0 && m.store.dev === undefined && m.ctx._voiceDeviceTesting === false);
  ok('Linux: the server test still runs', m.log.sent === 1);
  m = make(true, 'Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/130 Mobile Safari/537.36');
  m.tap();
  ok('Android honours volume: still timed', m.spoken.length === 2);

  // no reading code, no test
  m = make(false);
  m.tap();
  await new Promise((r) => setTimeout(r, 0));
  ok('offline: the device test stops and nothing is stored', m.ctx._voiceDeviceTesting === false && m.store.dev === undefined && m.log.toasts.length === 1);
  process.exit(failures ? 1 : 0);
})();
