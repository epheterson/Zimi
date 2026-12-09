// Moments: launches of every kind, the release of satellites, the ascents off the Moon, and reliving a night (almanac-moments.js).
// The Almanac's own Sun, Moon and satellite model are run; examples are public (a city, a published launch or eclipse).
//
// Run: node tests/test_almanac_relive.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const read = (p) => fs.readFileSync(path.join(STATIC, p), 'utf8');
let failures = 0;
function check(ok, label) { if (!ok) { console.error('FAIL: ' + label); failures++; } else console.log('ok: ' + label); }
function extractFn(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error(name + ' not found');
  let i = src.indexOf('{', start), depth = 0;
  for (; i < src.length; i++) { if (src[i] === '{') depth++; else if (src[i] === '}' && --depth === 0) return src.slice(start, i + 1); }
  throw new Error('unbalanced ' + name);
}

const S = { Math, Date, Intl, Object, JSON, console, String, Number, Array, isNaN, isFinite, Promise, window: {}, document: { getElementById: () => null }, setTimeout };
vm.createContext(S);
S._almAsset = (p) => p;
vm.runInContext(require('./sk.cjs')(), S);
vm.runInContext('var ALM_CK_WIDE_PX = 700; var JD_UNIX_EPOCH = 2440587.5; var JD_J2000 = 2451545.0; var MS_PER_DAY = 86400000; var JULIAN_CENTURY = 36525; var DEG_TO_RAD = Math.PI / 180; function t(k) { return k; }', S);
const almSrc = read('almanac.js');
for (const fn of ['_dateToJD', '_jdnToGregorian', '_cnDeltaTdays', '_computeEclipses']) vm.runInContext(extractFn(almSrc, fn), S);
vm.runInContext(read('almanac-orrery.js'), S);
vm.runInContext(require('./moon_model.cjs')(), S);
vm.runInContext(read('almanac-3dmath.js'), S);
vm.runInContext(read('earth/satellite-7.1.0.min.js'), S);
for (const f of ['almanac-3dinput.js', 'almanac-earth.js']) vm.runInContext(read(f), S);
const sats = read('almanac-sats.js'), sky = read('almanac-sky.js');
const between = (s, from, until) => { const a = s.indexOf(from); return s.slice(a, s.indexOf(until, a)); };
vm.runInContext(between(sats, 'function _asLook(', '\n}\n') + '\n}\n', S);
vm.runInContext(extractFn(sky, '_skyLST') + extractFn(sky, '_skyHorizontal') + sky.match(/var SKY_RADIANTS = \{[\s\S]*?\};/)[0], S);
vm.runInContext(almSrc.match(/var _METEOR_SHOWERS = \[[\s\S]*?\n\];/)[0], S);
// What the page supplies: a text lookup that keeps its parameters, a clock zone per place (a fixed offset the test sets), storage.
vm.runInContext('var __off = 0; function _aeT(k, p) { return k + (p ? JSON.stringify(p) : ""); } function _tp(n) { return n; } function _showerName(s) { return s.key; } ' +
  'function _almTzForLocation() { return "off"; } function _tzUtcOffsetMin() { return __off; } function _almEsc(x) { return String(x); } ' +
  'var SK = { ALM_MOMENTS: "m" }; var __store = null; var localStorage = { getItem: function () { return __store; } }; function _prefWrite(k, v) { __store = v; } ' +
  'function _getLocation() { return { lat: 34.05, lon: -118.24, name: "Home" }; } function _almFocusInstant() { return new Date(Date.UTC(2020, 0, 8, 12)); } ' +
  'function _almValidLatLon(a, o) { return isFinite(a) && isFinite(o) && Math.abs(a) <= 90 && Math.abs(o) <= 180; } function _tzFmt() { return { format: function (d) { return d.toISOString(); } }; }', S);
vm.runInContext(read('almanac-moments.js'), S);
const run = (c) => vm.runInContext(c, S);
const utc = (iso) => Date.parse(iso);

const table = JSON.parse(read('earth/launches-v1.json'));
S.__table = table;
run('var __all = _momExpand(__table); _mom.launches = __all; _mom.lib = SatelliteJS; function _momLibs() { return Promise.resolve(SatelliteJS); }');
const all = run('__all');
const byId = (id) => all.find((L) => L.id === id);

(async () => {
  // ── Any release with several satellites makes a train ──
  const trainable = all.filter((L) => { S.__x = L; return run('_momTrainable(__x)'); });
  const nonStar = trainable.filter((L) => L.kind === 'other');
  check(nonStar.length > 200 && nonStar.every((L) => L.n >= 3 && !L.failed && L.altKm >= 160 && L.altKm <= 2000), 'releases other than Starlink\'s that made a train: ' + nonStar.length + ', each of three or more payloads into a low orbit');
  check(all.filter((L) => L.kind === 'other' && L.n === 1).every((L) => { S.__x = L; return !run('_momTrainable(__x)'); }), 'a single payload never makes a train');
  const recent = nonStar.filter((L) => L.ms > utc('2022-01-01T00:00:00Z') && L.n >= 8).slice(-12);
  const cities = [['Mexico City', 19.43, -99.13], ['New York', 40.71, -74.0], ['London', 51.51, -0.13], ['Cairo', 30.04, 31.24], ['Tokyo', 35.68, 139.69], ['Sydney', -33.87, 151.21], ['Sao Paulo', -23.55, -46.63], ['Mumbai', 19.08, 72.88]];
  let ex = null;
  for (const L of recent.reverse()) {
    S.__x = L;
    for (const [name, la, lo] of cities) {
      const hit = run('_momSight(SatelliteJS, __x, { lat: ' + la + ', lon: ' + lo + ' }, _asLook, { magLimit: 6.5 })');
      if (hit) { ex = { L, name, la, lo, hit }; break; }
    }
    if (ex) break;
  }
  check(!!ex, 'a non-Starlink release (' + (ex && ex.L.name) + ', ' + (ex && ex.L.n) + ' payloads) has a night when its train is over a city (' + (ex && ex.name) + ')');
  if (ex) {
    S.__x = ex.L;
    run('_mom.active = { name: "x", place: "x", lat: 0, lon: 0, t: 0 };');
    const objs = run('_momSkyObjects("earth", ' + ex.la + ', ' + ex.lo + ', ' + ex.hit.t + ')');
    check(objs.length >= 3 && objs.every((o) => o.name === ex.L.name + ' train_aeT'.replace('_aeT', '') || o.name.indexOf(ex.L.name) === 0) && objs.every((o) => o.kind === 'train'), 'the live sky holds that train, named for it (' + objs.length + ' satellites)');
    const t0 = ex.L.ms;
    check(run('_momAltKm(__x, 8)') === ex.L.altKm, 'it stays at the height it was released at (it does not climb as Starlink\'s do)');
    run('_mom.active = null;');
  }

  // ── Releases are Moments ──
  {
    const L = byId('sl-l2');
    S.__x = L;
    const m = run('_momReleaseMoment(__x)'), rel = run('_momRelease(__x).t') + 60000;
    check(m.t === rel && Math.abs(m.lat) <= L.incDeg + 0.5 && m.launch === 'sl-l2', 'the release of a launch is a Moment a minute after it lets go, over the ground under the train (' + m.lat.toFixed(1) + ', ' + m.lon.toFixed(1) + ')');
    const ex2 = ex && ex.L;
    if (ex2) { S.__y = ex2; const m2 = run('_momReleaseMoment(__y)'); check(Math.abs(m2.lat) <= ex2.incDeg + 0.5, 'and so is the release of any other launch\'s payloads'); }
  }

  // ── A lunar ascent is a Moment ──
  {
    const ap = all.filter((L) => L.moon);
    check(ap.length === 11 && ap.some((L) => L.name === 'Apollo 17') && ap.some((L) => /Chang/.test(L.name)) && ap.some((L) => /Luna/.test(L.name)), 'the ascents off the Moon are in the table: the Apollo Lunar Modules, Luna and Chang\'e');
    const a17 = ap.find((L) => L.name === 'Apollo 17');
    S.__x = a17;
    const m = run('_momLaunchMoment(__x)');
    check(a17.ms === utc('1972-12-14T22:54:37Z') && m.t === a17.ms && m.body === 'moon' && /Taurus|Littrow/i.test(m.place), 'Apollo 17\'s ascent is a Moment at its lift-off (1972-12-14 22:54:37 UTC), at the Taurus-Littrow site');
    const up = run('_momBodyLook(' + m.t + ', ' + m.lat + ', ' + m.lon + ', "moon")');
    check(up.alt > 85, 'at the place on Earth where the Moon stood overhead then (' + up.alt.toFixed(1) + ' deg up)');
    check(run('_momEclipseLook({ body: "moon", t: ' + m.t + ', lat: ' + m.lat + ', lon: ' + m.lon + ' })') !== null, 'and the sky looks at the Moon');
  }

  // ── The window of a night ──
  {
    run('__off = -360;');
    const w = run('_momNightWindow(19.43, -99.13, "2020-01-07", "")');
    // Mexico City, 7 January 2020: sunset about 18:00 local, sunrise about 07:06 the next morning (timeanddate.com).
    check(w.night && Math.abs(w.from - utc('2020-01-08T00:00:00Z')) < 25 * 60000 && Math.abs(w.to - utc('2020-01-08T13:06:00Z')) < 25 * 60000, 'a night runs from the Sun\'s setting to its rising (' + new Date(w.from).toISOString() + ' to ' + new Date(w.to).toISOString() + ')');
    const tm = run('_momNightWindow(19.43, -99.13, "2020-01-07", "22:00")');
    check(!tm.night && tm.at === utc('2020-01-08T04:00:00Z') && tm.to - tm.from === 240 * 60000, 'a rough time is a window either side of it');
    run('__off = 120;');
    const pol = run('_momNightWindow(78.22, 15.65, "2024-06-21", "")');
    check(pol.from === utc('2024-06-21T16:00:00Z') && pol.to === utc('2024-06-22T04:00:00Z'), 'where the Sun does not set, the night is local 18:00 to 06:00');
  }

  // ── Relive: a train seen from a city ──
  {
    run('__off = -360;');
    const res = await run('_momRelive({ lat: 19.43, lon: -99.13 }, "2020-01-07", "")');
    const top = res.items[0];
    check(top && (top.kind === 'train' || top.kind === 'release') && top.moment.launch === 'sl-l2', 'the night after Starlink L2 over Mexico City ranks its train first (' + (top && top.kind) + ', ' + (top && top.title) + ')');
    check(res.items.every((it, i) => i === 0 || it.score <= res.items[i - 1].score), 'the list is ranked by score');
    check(top && typeof top.moment.az === 'number' && typeof top.moment.pitch === 'number' && top.moment.t >= res.win.from && top.moment.t <= res.win.to, 'each item is a Moment with a time in the night and the way to look');
    check(res.items.length <= run('_momR.relive.listMax'), 'the list is no longer than ' + run('_momR.relive.listMax'));
  }

  // ── Relive: a launch seen from a city near its pad ──
  {
    const pad = (L) => L.lat !== null && !L.moon && Math.abs(L.lat - 28.56) < 0.2 && Math.abs(L.lon + 80.58) < 0.2;
    // a Cape Canaveral night launch in 2024 (public record): the Sun below -6 at the pad
    const L = all.find((x) => pad(x) && x.ms > utc('2024-03-01T00:00:00Z') && x.ms < utc('2024-12-01T00:00:00Z') && run('_aeSunAlt(' + x.ms + ', 28.56, -80.58)') < -10);
    S.__x = L;
    run('__off = -300;');
    const local = new Date(L.ms - 5 * 3600000).toISOString().slice(0, 10), night = run('_aeSunAlt(' + L.ms + ', 28.54, -81.38)') < -6;
    const date = L.ms - 5 * 3600000 < Date.parse(local + 'T12:00:00Z') ? new Date(Date.parse(local + 'T12:00:00Z') - 86400000).toISOString().slice(0, 10) : local;
    run('__off = ' + (-300) + ';');
    const res = await run('_momRelive({ lat: 28.54, lon: -81.38 }, "' + date + '", "")');
    const idx = res.items.findIndex((it) => it.kind === 'launch' && it.moment.launch === L.id);
    check(!!L && idx >= 0 && idx < 3, 'a night launch from Cape Canaveral (' + (L && L.name) + ') is among the first three for Orlando that night (rank ' + (idx + 1) + ')');
    check(res.items[0].kind === 'launch' || res.items[0].kind === 'release' || res.items[0].kind === 'train', 'and what ranks first is a launch, a release or a train');
    if (idx >= 0) {
      const it = res.items[idx], d = run('_momGc({ lat: 28.54, lon: -81.38 }, __x).d');
      check(d < 100 && it.moment.t === L.ms && typeof it.moment.az === 'number', 'seen from ' + Math.round(d) + ' km, its Moment is the lift-off, looking toward the pad');
    }
  }

  // ── Relive: farther than the horizon allows, nothing of the launch ──
  {
    run('__off = -300;');
    const L = all.find((x) => x.ms > utc('2024-03-01T00:00:00Z') && x.name.indexOf('Starlink') === 0 && Math.abs(x.lat - 28.56) < 0.2 && run('_aeSunAlt(' + x.ms + ', 28.56, -80.58)') < -10);
    const local = new Date(L.ms - 5 * 3600000).toISOString().slice(0, 10);
    const date = L.ms - 5 * 3600000 < Date.parse(local + 'T12:00:00Z') ? new Date(Date.parse(local + 'T12:00:00Z') - 86400000).toISOString().slice(0, 10) : local;
    const res = await run('_momRelive({ lat: 40.71, lon: -74.0 }, "' + date + '", "")');
    check(!res.items.some((it) => it.kind === 'launch' && it.moment.launch === L.id), 'a launch from the Cape is not offered to New York (1,500 km is past the horizon for a plume 150 km up)');
  }

  // ── Relive: an eclipse, a lunar ascent, a meteor shower ──
  {
    run('__off = -420;');
    const res = await run('_momRelive({ lat: 34.05, lon: -118.24 }, "2025-03-13", "")');
    const e = res.items.find((it) => it.kind === 'eclipse');
    check(!!e && e.moment.body === 'moon' && Math.abs(e.t - utc('2025-03-14T06:58:44Z')) < 120000 && res.items[0].kind === 'eclipse', 'the total lunar eclipse of 14 March 2025 is the first item for Los Angeles on the night of the 13th');
    const a17 = all.find((L) => L.name === 'Apollo 17');
    S.__x = a17;
    const m = run('_momLaunchMoment(__x)');
    run('__off = 0;');
    const res2 = await run('_momRelive({ lat: ' + m.lat + ', lon: ' + m.lon + ' }, "1972-12-14", "22:54")');
    check(res2.items.some((it) => it.kind === 'ascent' && it.moment.launch === a17.id && it.moment.body === 'moon'), 'a place the Moon stood over is offered the ascent off it');
    run('__off = -360;');
    const res3 = await run('_momRelive({ lat: 40.0, lon: -100.0 }, "2024-12-13", "")');
    check(res3.items.some((it) => it.kind === 'meteor' && /geminids/.test(it.title)), 'the Geminids\' peak night offers the shower with its radiant up');
    const res4 = await run('_momRelive({ lat: 40.0, lon: -100.0 }, "2024-10-01", "")');
    check(!res4.items.some((it) => it.kind === 'meteor'), 'and a night far from any peak does not');
  }

  // ── The Go sheet's Moments tab: the entry first, then the missions to ride, the launches, the eclipses ──
  {
    run('_mom.more = 0;');
    const html = run('_momTabHtml()');
    const at = (k) => html.indexOf(k);
    check(at('alm_mom_relive') >= 0 && at('alm_mom_relive') < at('alm_go_ride') && at('alm_go_ride') < at('alm_go_launches') && at('alm_go_launches') < at('alm_mom_eclipses'), 'the tab reads: relive a night, the missions to ride, the launches, the eclipses');
    check(at('alm-mom-find') < 0 && at('alm_mom_starlink') < 0, 'with no Find box of its own and no list of Starlink\'s alone');
    check((html.match(/data-pill="/g) || []).length === 4 && (html.match(/data-ae-go="pad:/g) || []).length === 2, 'four pills, and a pad on two missions');
    const kinds = new Set((html.match(/data-launch="[^"]*"/g) || []).map((s) => (s.indexOf('"sl-') > 0 ? 'starlink' : 'other')));
    check(kinds.has('other'), 'the latest launches include other operators\' launches');
    vm.runInContext(extractFn(read('almanac-3dui.js'), '_aePlaceMatch'), S);   // (the sheet's own name matching, from the file that is fetched with the sheet)
    const found = run('_momFoundKeys("Apollo 17")');
    check(found.length > 0 && found.every((f) => f.key.indexOf('mom:') === 0) && run('_momFoundRow(' + JSON.stringify(found[0].key) + ')').includes('alm_mom_ascent'), 'the sheet\'s search finds an ascent off the Moon by name');
  }

  process.exit(failures ? 1 : 0);
})();
