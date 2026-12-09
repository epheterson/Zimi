// Moments (almanac-moments.js): the Starlink launch table, and the train modelled from a launch, run through SGP4 as the page runs it.
// Nothing here touches the page: the file is loaded in a vm with the few globals it reads at load, and its model is asked directly.
//
// Run: node tests/test_almanac_moments.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..', 'zimi', 'static');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }

const earth = read('almanac-earth.js'), math = read('almanac-3dmath.js'), sats = read('almanac-sats.js');
const refText = earth.slice(earth.indexOf('var AE_MOMENT_REF = ') + 'var AE_MOMENT_REF = '.length, earth.indexOf('};', earth.indexOf('var AE_MOMENT_REF = ')) + 1);
const between = (s, from, until) => { const a = s.indexOf(from); return s.slice(a, s.indexOf(until, a)); };

const sb = { console, Date, Math, JSON, Object, Array, Promise };
vm.createContext(sb);
vm.runInContext(read('earth/satellite-7.1.0.min.js'), sb);
const lib = sb.SatelliteJS || vm.runInContext('typeof SatelliteJS === "undefined" ? undefined : SatelliteJS', sb);
vm.runInContext(['AE_EARTH_RADIUS_KM', 'AE_GM_EARTH'].map((n) => math.match(new RegExp('var ' + n + ' = [^;]*;'))[0]).join('\n'), sb);   // the ref's Earth figures
vm.runInContext('var AE_MOMENT_REF = ' + refText + '; function _almAsset(p) { return p; } var MS_PER_DAY = 86400000, JD_UNIX_EPOCH = 2440587.5, JD_J2000 = 2451545.0, DEG_TO_RAD = Math.PI / 180; function _aeT(k) { return k === "alm_mom_train" ? "train" : k; }', sb);
vm.runInContext(between(math, 'var AE_EARTH_RADIUS_KM =', 'var AE_EARTH_E2') + between(math, 'var AE_EARTH_E2', '\n') + '\n', sb);   // (the WGS84 figure _asLook stands the place on)
vm.runInContext(read('almanac-3dmath.js').match(/function _aeDot\(a, b\) \{[^\n]*\}/)[0], sb);   // (the shadow test reads it)
vm.runInContext(between(sats, 'function _asLook(', '\n}\n') + '\n}\n', sb);
vm.runInContext(between(read('almanac-3dmath.js'), '// ── The small ephemeris', '// Unit vector (or scaled'), sb);   // the Almanac's own sky math, which Moments calls
vm.runInContext(read('almanac-moments.js'), sb);
const run = (code) => vm.runInContext(code, sb);

// The table.
const table = JSON.parse(read('earth/launches-v1.json'));
sb.__table = table;
run('var __all = _momExpand(__table); var __launches = __all.filter(function (L) { return L.kind === "starlink"; });');
const launches = run('__launches');
// Every Starlink launch in McDowell's catalogue of 2026-11-25 (planet4589.org/space/gcat, launch.tsv missions named Starlink; the Starship test flights release no train).
const CATALOGUE_LAUNCHES = 426;
// Every orbital launch in the catalogue of 2026-11-26 (launch.tsv rows whose LaunchCode starts with O: 7,227, failures included) and the ascents off the Moon (code XS from a lunar site: 11).
const CATALOGUE_ORBITAL = 7227, CATALOGUE_LUNAR = 11;
const all = run('__all');
check(all.length === CATALOGUE_ORBITAL + CATALOGUE_LUNAR && all.filter((L) => L.moon).length === CATALOGUE_LUNAR, 'the table has every orbital launch the catalogue lists and the ascents off the Moon (' + all.length + ' of ' + (CATALOGUE_ORBITAL + CATALOGUE_LUNAR) + ')');
check(new Set(all.map((L) => L.id)).size === all.length && all.every((L) => Number.isFinite(L.ms) && typeof L.name === 'string' && L.name.length > 0 && typeof L.padName === 'string'), 'every launch has a unique id, a time, a name and a site');
check(all.filter((L) => L.lat === null).length <= 2, 'all but a few launches have a place (' + all.filter((L) => L.lat === null).length + ' without)');
check(!!table.source && /McDowell/.test(table.source) && /planet4589\.org/.test(table.source), 'the table credits its source');
check(JSON.stringify(table).length < 600000, 'and stays compact (' + JSON.stringify(table).length + ' bytes)');
check(launches.length === CATALOGUE_LAUNCHES, 'Starlink is one kind among them, with every Starlink launch the catalogue lists (' + launches.length + ' of ' + CATALOGUE_LAUNCHES + ')');
check(new Set(launches.map((L) => L.id)).size === launches.length, 'launch ids are unique');
check(launches.every((L) => L.n >= 3 && Number.isFinite(Date.parse(L.utc)) && L.incDeg > 40 && L.incDeg < 100 && L.altKm > 130 && L.altKm < 600 && L.perKm <= L.apoKm), 'each launch has a pad, a time, a count, an inclination and a release orbit');
// Spot checks against the source: lift-off to the second (UTC), inclination and satellite count.
const byName = (n) => launches.find((L) => L.name === n);
const known = [['Starlink V0.9', '2019-05-24T02:30:00.000Z', 53.0, 60], ['Starlink L2', '2020-01-07T02:19:21.000Z', 53.0, 60], ['Starlink 2-1', '2021-09-14T03:55:50.000Z', 70.0, 51], ['Starlink 4-1', '2021-11-13T12:18:56.000Z', 53.22, 53]];
known.forEach(([n, utc, inc, cnt]) => { const L = byName(n); check(!!L && L.utc === utc && Math.abs(L.incDeg - inc) < 0.05 && L.n === cnt, n + ' matches the catalogue (' + (L && L.utc) + ', ' + (L && L.incDeg) + ' deg, ' + (L && L.n) + ')'); });
check(new Set(launches.map((L) => Math.round(L.incDeg))).size >= 5, 'the shells differ: 43, 53, 70 and polar launches are in the table');
const sample = launches.find((L) => L.id === 'sl-l2');
sb.__launches = launches;
const T0 = Date.parse(sample.utc), DAY = 86400000;

// When a train exists.
run('var __L = __launches.find(function (L) { return L.id === "sl-l2"; });');
check(run('_momTrainAt(__L, ' + (T0 - 3600000) + ')') === false, 'no train an hour before the launch');
check(run('_momTrainAt(__L, ' + (T0 + 60000) + ')') === false, 'no train a minute after lift-off, before the release');
check(run('_momTrainAt(__L, ' + (T0 + 3600000) + ')') === true, 'a train an hour after the launch');
check(run('_momTrainAt(__L, ' + (T0 + DAY) + ')') === true, 'a train a day after the launch');
check(run('_momTrainAt(__L, ' + (T0 + 11 * DAY) + ')') === false, 'no train eleven days after the launch');
check(run('_momRecs(SatelliteJS, __L, ' + (T0 - DAY) + ')') === null, 'no records before the launch');
const set = run('_momRecs(SatelliteJS, __L, ' + (T0 + DAY) + ')');
check(set && set.recs.length === sample.n, 'a day after, ' + sample.n + ' satellites on synthetic elements (' + (set && set.recs.length) + ')');

// The orbit: the height held, then climbing, never past the working shell; neighbours spread wider each day.
const alt = (d) => run('_momAltKm(__L, ' + d + ')');
check(alt(0) === sample.altKm && alt(1.5) === sample.altKm, 'held at the release height for the first days');
check(alt(6) > alt(3) && alt(6) < 550, 'then climbing, and below the working shell');
check(alt(400) === 550, 'and never above the working shell of its inclination');
// The inclination, shell and climb come from the row, not a constant.
const polar = launches.find((L) => L.incDeg > 97 && Date.parse(L.utc) > Date.UTC(2023, 0, 1)), low = launches.find((L) => Math.abs(L.incDeg - 43) < 0.1), mid70 = launches.find((L) => Math.abs(L.incDeg - 70) < 0.1);
sb.__polar = polar; sb.__low = low; sb.__mid70 = mid70;
check(run('_momOmms(__polar, ' + Date.parse(polar.utc) + ' + 3600000)[0].INCLINATION') === polar.incDeg && run('_momOmms(__low, ' + Date.parse(low.utc) + ' + 3600000)[0].INCLINATION') === low.incDeg, 'the elements carry each launch\'s own inclination (' + polar.incDeg + ', ' + low.incDeg + ')');
check(run('_momShellKm(__low)') === 530 && run('_momShellKm(__mid70)') === 570 && run('_momShellKm(__polar)') === 560 && run('_momShellKm(__L)') === 550, 'each inclination climbs to its own working shell');
check(run('_momAltKm(__polar, 400)') === 560 && run('_momAltKm(__low, 400)') === 530, 'and stops there');
check(run('_momEra(__L).raiseKmDay') === 3 && run('_momEra(__polar).raiseKmDay') === 5, 'the climb a day follows the era of the launch');
const later = launches.filter((L) => Date.parse(L.utc) > Date.UTC(2023, 0, 1));
check(later.filter((L) => L.altKm < 350).length / later.length > 0.97, 'later launches are released lower than the first batches, not at a constant (' + Math.round(polar.altKm) + ' km for a polar one)');
check(run('_momSpacingDeg(5)') > run('_momSpacingDeg(1)') && run('_momSpacingDeg(0)') < 0.01, 'neighbours spread apart as the days go');

// The propagated satellites sit near the height they were given and in the orbit's plane.
const posAt = (k, ms) => { const pv = sb.SatelliteJS.sgp4(set.recs[k], (ms - set.epochMs) / 60000); return pv.position; };
const rKm = (p) => Math.hypot(p.x, p.y, p.z);
const mid = Math.floor(sample.n / 2), pm = posAt(mid, T0 + DAY);
check(Math.abs(rKm(pm) - 6378.137 - alt(1)) < 25, 'the middle satellite is at its modelled height a day after (' + (rKm(pm) - 6378.137).toFixed(1) + ' km)');
const lat = (p) => Math.asin(p.z / rKm(p)) * 180 / Math.PI;
let maxLat = 0;
for (let m = 0; m < 100; m++) maxLat = Math.max(maxLat, Math.abs(lat(posAt(mid, T0 + DAY + m * 60000))));
check(Math.abs(maxLat - sample.incDeg) < 2, 'the track reaches the launch inclination (' + maxLat.toFixed(1) + ' of ' + sample.incDeg + ' degrees)');
const a = posAt(0, T0 + DAY), b = posAt(sample.n - 1, T0 + DAY);
const span = Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
check(span > 60 && span < 1200, 'the train is a string of satellites a few hundred km long on day one (' + span.toFixed(0) + ' km)');

// The live sky: a day after the launch, from a city under the track at night, objects named for the train are above the horizon at some minute.
const cities = [['New York', 40.71, -74.0], ['Los Angeles', 34.05, -118.24], ['Sao Paulo', -23.55, -46.63], ['London', 51.51, -0.13], ['Cairo', 30.04, 31.24],
  ['Johannesburg', -26.2, 28.05], ['Mumbai', 19.08, 72.88], ['Tokyo', 35.68, 139.69], ['Sydney', -33.87, 151.21], ['Mexico City', 19.43, -99.13], ['Lagos', 6.52, 3.38], ['Jakarta', -6.2, 106.85]];
run('_mom.active = { name: "Starlink L2", place: "x", lat: 0, lon: 0, t: 0 }; _mom.lib = SatelliteJS; _mom.launches = __launches;');
let found = null;
for (const [name, la, lo] of cities) {
  for (let t = T0 + DAY; t <= T0 + 2 * DAY; t += 60000) {
    if (run('_aeSunAlt(' + t + ', ' + la + ', ' + lo + ')') > -6) continue;
    const list = run('_momSkyObjects("earth", ' + la + ', ' + lo + ', ' + t + ')');
    const high = list.filter((o) => o.el >= 15).length;   // the night's best minute over the place
    if (list.length >= 3 && (!found || high > found.high)) found = { name, la, lo, t, list, high };
  }
}
check(!!found, 'a city under the track at night sees the train in the live sky' + (found ? ' (' + found.name + ', ' + found.list.length + ' satellites at ' + new Date(found.t).toISOString() + ')' : ''));
if (found) {
  check(found.list.every((o) => o.name === 'Starlink L2 train' && o.kind === 'train' && o.el >= 0 && Number.isFinite(o.az) && Number.isFinite(o.mag)), 'each is named for the train, above the horizon, with a place and a brightness');
  check(found.list.some((o) => o.mag < 5 && o.el > 30), 'and the higher ones bright enough to see in a dark sky');
}
// Close range: the points are separate. No point's tail reaches toward its nearest neighbour (half its gap at most), so the train reads as dots, not a streak.
if (found) {
  const ang = (x, y) => { const d = (v) => v * Math.PI / 180; const c = Math.sin(d(x.el)) * Math.sin(d(y.el)) + Math.cos(d(x.el)) * Math.cos(d(y.el)) * Math.cos(d(x.az - y.az)); return Math.acos(Math.min(1, c)) * 180 / Math.PI; };
  let worst = 0, checked = 0;
  found.list.forEach((o) => {
    if (!o.trail.length) return;
    const gap = Math.min(...found.list.filter((p) => p !== o).map((p) => ang(o, p)));
    const tail = ang(o, o.trail[o.trail.length - 1]);
    worst = Math.max(worst, tail / gap); checked++;
  });
  check(checked > 0 && worst <= 0.6, 'at close range each point\'s tail stays within about half its gap to the next: the points are separate (worst tail/gap ' + worst.toFixed(2) + ' over ' + checked + ')');
}
// Before the launch the same sky has none.
check(run('_momSkyObjects("earth", 28.5, -80.6, ' + (T0 - 3600000) + ')').length === 0, 'the sky before the launch has no train');

// The first night over a place is found, and the place is under the train then.
const sight = run('_momSight(SatelliteJS, __L, { lat: 34.05, lon: -118.24 }, _asLook)');
check(!sight || (sight.t > T0 && sight.n >= 3 && run('_aeSunAlt(' + (sight && sight.t) + ', 34.05, -118.24)') < -6), 'the first night a train is over a place is found, in the dark with several satellites up' + (sight ? ' (' + new Date(sight.t).toISOString() + ', ' + sight.n + ')' : ' (no pass in ten days)'));

// Facing: at the night's best minute over the city the live sky turns to the train's brightest satellite, which is then inside the view.
if (found) {
  const best = run('_momSkyObjects("earth", ' + found.la + ', ' + found.lo + ', ' + found.t + ')').reduce((b, o) => (!b || o.mag < b.mag ? o : b), null);
  run('_mom.active = { name: "t", place: "x", lat: ' + found.la + ', lon: ' + found.lo + ', t: ' + found.t + ', launch: "" }; _mom.face = null; _mom.faceFor = null;');
  run('_momFaceSync()');
  const face = run('_momFacing()');
  const diff = Math.abs(((best.az - face) % 360 + 540) % 360 - 180);
  check(typeof face === 'number' && diff < 1, 'a Moment with a train faces its brightest satellite (' + face + ' deg, the satellite at ' + best.az.toFixed(1) + ')');
  const span = Number(read('almanac-sky.js').match(/var SKY_SPAN_DEG = (\d+)/)[1]);
  const inView = run('_momSkyObjects("earth", ' + found.la + ', ' + found.lo + ', ' + found.t + ')').filter((o) => Math.abs(((o.az - face) % 360 + 540) % 360 - 180) <= span / 2);
  check(inView.includes(inView.find((o) => o.az === best.az)) && inView.length >= 3, 'the train\'s best point and its neighbours are inside the view that faces it (' + inView.length + ' of ' + found.list.length + ' within ' + span / 2 + ' deg)');
  run(between(read('almanac-onesky.js'), 'function _osDefaultHeading(', '\n}\n') + '\n}\n');
  check(Math.abs(run('_osDefaultHeading(34)') - face) < 1e-9, 'the sky, Look and Stand take that facing as their default heading');
  run('_mom.active = null;');
  check(run('_osDefaultHeading(34)') === 180 && run('_osDefaultHeading(-34)') === 0, 'and the old heading again when the Moment ends');
}
// A launch Moment at lift-off has no train yet: it faces where the train will be released.
run('_mom.active = { name: "l", place: "pad", lat: __L.lat, lon: __L.lon, t: ' + T0 + ', launch: "sl-l2" }; _mom.face = null; _mom.faceFor = null; _momFaceSync();');
check(typeof run('_momFacing()') === 'number', 'at a launch the sky faces the way the rocket climbs (' + Number(run('_momFacing()')).toFixed(0) + ' deg)');
// The launch azimuth (from the pad's latitude and the inclination) agrees with the bearing from the pad to where the modelled train is released.
{
  const pads = {}; launches.forEach((L) => { if (Date.parse(L.utc) > Date.UTC(2021, 0, 1) && !pads[L.padName + Math.round(L.incDeg)]) pads[L.padName + Math.round(L.incDeg)] = L; });
  let worst = 0, n = 0;
  Object.values(pads).forEach((L) => {
    sb.__P = L;
    const rel = run('_momRelease(__P).t'), place = { lat: L.lat, lon: L.lon };
    const az = run('(function () { var set = _momRecs(SatelliteJS, __P, ' + rel + '), p = _momPos(SatelliteJS, set, Math.floor(set.recs.length / 2), ' + rel + '); return _asLook(p, ' + rel + ', { lat: __P.lat, lon: __P.lon }).az; })()');
    const d = Math.abs(((run('_momLaunchAz(__P)') - az) % 360 + 540) % 360 - 180);
    worst = Math.max(worst, d); n++;
  });
  check(n >= 4 && worst < 3, 'the launch azimuth is within 3 degrees of the bearing to the release point at every pad and shell (' + n + ' pad and shell pairs, worst ' + worst.toFixed(2) + ' deg)');
  check(run('_momFacing()') !== null && Math.abs(((run('_momFacing()') - run('_momLaunchAz(__L)')) % 360 + 540) % 360 - 180) < 1e-6, 'a launch Moment at its pad faces the launch azimuth');
}
run('_mom.active = null;');
check(run('_momFacing()') === null, 'with no Moment the sky keeps its own default heading');
check(run('_momSight(SatelliteJS, __L, { lat: 34.05, lon: -118.24 }, _asLook)') === null || Number.isFinite(run('_momSight(SatelliteJS, __L, { lat: 34.05, lon: -118.24 }, _asLook).az')), '"Train over me" finds the satellites\' azimuth too');

// At a past Moment the GPS satellites and the station are drawn only with elements made near it; today's are not shown at a past date.
const standingSrc = between(math, 'function _aeSatStanding(', '\n}\n') + '\n}\n' + math.match(/var AE_SAT_WINDOW_DAYS = \d+;/)[0] + math.match(/var AE_SAT_APPROX_DAYS = \d+[^\n]*/)[0].split(',')[0] + ';' + math.match(/var AE_ISS_EXACT_DAYS = \d+;/)[0] + math.match(/var AE_ISS_DOT_DAYS = \d+;/)[0];
run(standingSrc);
run('_mom.active = null;');
check(run('_aeSatStanding(300, false)') === 'approximate' && run('_aeSatStanding(10, true)') === 'approximate', 'with no Moment the old standing holds (a GPS dot at 300 days is approximate)');
run('_mom.active = { name: "m", place: "x", lat: 0, lon: 0, t: 0, launch: "" };');
check(run('_aeSatStanding(300, false)') === 'none' && run('_aeSatStanding(30, false)') === 'none' && run('_aeSatStanding(10, true)') === 'none', 'at a Moment, GPS and the station with elements weeks away are hidden');
check(run('_aeSatStanding(1, false)') === 'exact' && run('_aeSatStanding(2, true)') === 'exact', 'and drawn when their elements are within a few days');
run('_mom.active = null;');

// A person's wall-clock date at a place is turned into the instant (a zone offset the page supplies: here a fixed one).
run('function _almTzForLocation() { return "Etc/GMT+8"; } function _tzUtcOffsetMin() { return -480; }');
check(run('_momWallToMs("2020-01-07T18:30", 34, -118)') === Date.UTC(2020, 0, 8, 2, 30), 'a typed date and time at the place is that place\'s own clock');

process.exit(failures ? 1 : 0);
