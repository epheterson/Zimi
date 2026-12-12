// Moments: how high a Moment looks (a launch's climb, an eclipse's body), and Starlink Group 4-7's train thinning as the storm's losses came down.
// The model is run from its source in a vm, as tests/test_almanac_moments.cjs does.
//
// Group 4-7 (3 February 2022): a geomagnetic storm raised the drag on the 210 by 340 km release orbit and 38 of the 49 satellites were lost
// (SpaceX, "Starlink Update", 8 February 2022). 11 kept their orbit.
//
// Run: node tests/test_almanac_moments_pitch.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..', 'zimi', 'static');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }
const between = (s, from, until) => { const a = s.indexOf(from); return s.slice(a, s.indexOf(until, a)); };

const earth = read('almanac-earth.js'), sats = read('almanac-sats.js'), onesky = read('almanac-onesky.js');
const refText = earth.slice(earth.indexOf('var AE_MOMENT_REF = ') + 'var AE_MOMENT_REF = '.length, earth.indexOf('};', earth.indexOf('var AE_MOMENT_REF = ')) + 1);
const sb = { console, Date, Math, JSON, Object, Array, Promise };
vm.createContext(sb);
vm.runInContext(read('earth/satellite-7.1.0.min.js'), sb);
vm.runInContext(['AE_EARTH_RADIUS_KM', 'AE_GM_EARTH'].map((n) => read('almanac-3dmath.js').match(new RegExp('var ' + n + ' = [^;]*;'))[0]).join('\n'), sb);   // the ref's Earth figures
vm.runInContext('var AE_MOMENT_REF = ' + refText + '; function _almAsset(p) { return p; } var MS_PER_DAY = 86400000, JD_UNIX_EPOCH = 2440587.5, JD_J2000 = 2451545.0, DEG_TO_RAD = Math.PI / 180; function _aeT(k) { return k; }', sb);
vm.runInContext(between(read('almanac-3dmath.js'), 'var AE_EARTH_RADIUS_KM =', 'var AE_EARTH_E2') + between(read('almanac-3dmath.js'), 'var AE_EARTH_E2', '\n') + '\n', sb);   // (the WGS84 figure _asLook stands the place on)
vm.runInContext(read('almanac-3dmath.js').match(/function _aeDot\(a, b\) \{[^\n]*\}/)[0], sb);   // (the shadow test reads it)
vm.runInContext(between(sats, 'function _asLook(', '\n}\n') + '\n}\n', sb);
vm.runInContext(between(read('almanac-3dmath.js'), '// ── The small ephemeris', '// Unit vector (or scaled'), sb);   // the Almanac's own sky math, which Moments calls
vm.runInContext(read('almanac-moments.js'), sb);
vm.runInContext(between(onesky, 'function _osDefaultHeading(', '\n}\n') + '\n}\n' + between(onesky, 'function _osDefaultPitch(', '\n}\n') + '\n}\n', sb);
const run = (code) => vm.runInContext(code, sb);
const utc = (s) => Date.parse(s);
const near = (a, b, tol) => Math.abs(a - b) <= tol;

sb.__table = JSON.parse(read('earth/launches-v1.json'));
run('var __launches = _momExpand(__table);');

// ── Pitch ──
check(run('_osDefaultPitch(20)') === 20 && run('_momPitch()') === null, 'with no Moment a view keeps its own pitch');
// A launch Moment looks a little above the horizon along the ascent.
run('var __L2 = __launches.find(function (L) { return L.id === "sl-l2"; });');
const L2 = run('__L2');
run('_mom.active = { name: "l", place: "pad", lat: __L2.lat, lon: __L2.lon, t: ' + utc(L2.utc) + ', launch: "sl-l2", eclipse: "" }; _mom.lib = SatelliteJS; _mom.launches = __launches; _mom.face = null; _mom.pitch = null; _mom.faceFor = null; _momFaceSync();');
{
  const p = run('_momPitch()'), az = run('_momFacing()');
  check(p > 5 && p < 30 && near(p, 15, 3), 'a launch Moment looks a little above the horizon (' + p + ' deg)');
  check(near(az, run('_momLaunchAz(__L2)'), 1e-6), 'and along the ascent (' + az.toFixed(1) + ' deg)');
  check(run('_osDefaultPitch(20)') === p && near(run('_osDefaultHeading(34)'), az, 1e-9), 'the sky, Look and the hosted view take that pitch and heading as their default');
}
run('_mom.active = null;');
check(run('_osDefaultPitch(20)') === 20, 'and the old pitch again when the Moment ends');

// ── Group 4-7 ──
run('var __G = __launches.find(function (L) { return L.id === "sl-4-7"; });');
const g = run('__G');
check(!!g && g.n === 49 && !run('_momLost(__G)'), 'Starlink 4-7 is in the table with 49 satellites and still has a train');
const t0 = utc(g.utc), DAY = 86400000;
const up = (d) => run('(function () { var n = 0; for (var k = 0; k < __G.n; k++) if (_momAlive(__G, k, ' + (t0 + d * DAY) + ')) n++; return n; })()');
check(up(0.5) === 49 && up(1.9) === 49, 'all 49 are up in the first two days');
check(up(11) === 11 && up(40) === 11, 'only 11 are left once the storm\'s losses are down (38 of 49 lost)');
let mono = true, prev = 49;
for (let d = 0; d <= 12; d += 0.25) { const n = up(d); if (n > prev) mono = false; prev = n; }
check(mono && up(6) < 49 && up(6) > 11, 'the train thins over the days and never gains one back (' + up(2) + ', ' + up(4) + ', ' + up(6) + ', ' + up(8) + ', ' + up(10) + ' up at days 2, 4, 6, 8, 10)');
// The catalogue's decay dates (GCAT: 6 February 15:48, 16:19 and 21:38, 7 February 17:31, 9 February 00:06, 12 February 17:08 UTC) take
// their satellites down on those days: two are down by 2.95 days, three by 3.2 (44 up with the uncatalogued ones started), six by 9.
const dated = run('AE_MOMENT_REF.partialLosses["sl-4-7"].decayDays');
check(dated.length === 6 && near(dated[0], (Date.UTC(2022, 1, 6, 15, 48) - utc(g.utc)) / DAY, 0.01) && near(dated[5], (Date.UTC(2022, 1, 12, 17, 8) - utc(g.utc)) / DAY, 0.01), 'the table holds the six catalogued decay days, measured from lift-off');
check(up(2.85) === 49 && up(2.95) === 47 && up(3.2) === 44 &&up(9.01) === 11, 'the catalogued satellites come down on their own days, the uncatalogued ones across the same span (' + up(2.95) + ', ' + up(3.2) + ' up)');
// What a place sees is thinner too: summed over a day of minutes, at a place the train crosses.
run('_mom.active = { name: "x", place: "x", lat: 0, lon: 0, t: 0, launch: "" }; _mom.lib = SatelliteJS; _mom.launches = __launches;');
const seen = (ms) => run('_momSeen(SatelliteJS, __G, ' + ms + ', { lat: 25, lon: -80 }, _asLook).length');
let early = 0, late = 0;
for (let m = 0; m < 1440; m += 2) { early += seen(t0 + 1.0 * DAY + m * 60000); late += seen(t0 + 9.5 * DAY + m * 60000); }
check(early > 0, 'the full train is seen from a place in its first days (' + early + ' sightings)');
check(late < early, 'and a place sees fewer of its satellites by day nine (' + late + ' against ' + early + ')');
// A launch with no recorded loss keeps all of its train.
check(run('_momCount(__L2, ' + (utc(L2.utc) + 9 * DAY) + ')') === L2.n, 'a launch with no recorded loss keeps every satellite');

process.exit(failures ? 1 : 0);
