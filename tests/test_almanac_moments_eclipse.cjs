// Moments for eclipses (almanac-moments.js _momEclipses, _momGreatestPoint), the Moments sheet's search, the lost launch and the
// train's tail. The Almanac's own Sun and Moon are run, and the greatest points are held to published values.
//
// Published values (point of greatest eclipse):
//   2017-08-21 total solar:   18:25:32 UT1 (18:26:40 TD), 37 deg 00' N 87 deg 42' W, gamma 0.4367   (NASA, Espenak: Five Millennium Canon; Wikipedia's infobox repeats it)
//   2023-10-14 annular solar: 18:00:41 TD, 11 deg 24' N 83 deg 06' W, gamma 0.3753
//   2024-04-08 total solar:   18:17:17.9 UT1, 25 deg 17.4' N 104 deg 08.3' W, gamma 0.34314 (EclipseWise)
//   2025-03-14 total lunar:   06:58:44.5 UT1, gamma 0.34846 (EclipseWise); the sub-lunar point is held to the Moon's own declination
// The catalogues round to the arcminute and give TD or UT1; the tolerances below say what each check can resolve.
//
// Run: node tests/test_almanac_moments_eclipse.cjs   (exit 0 = pass)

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

const S = { Math, Date, Intl, Object, JSON, console, String, Number, Array, isNaN, Promise, window: {}, document: { getElementById: () => null } };
vm.createContext(S);
S._almAsset = (p) => p;
vm.runInContext(require('./sk.cjs')(), S);
vm.runInContext('var ALM_CK_WIDE_PX = 700; var JD_UNIX_EPOCH = 2440587.5; var JD_J2000 = 2451545.0; var MS_PER_DAY = 86400000; var JULIAN_CENTURY = 36525; var DEG_TO_RAD = Math.PI / 180; function t(k) { return k; }', S);
const almSrc = read('almanac.js');
for (const fn of ['_dateToJD', '_jdnToGregorian', '_cnDeltaTdays', '_computeEclipses']) vm.runInContext(extractFn(almSrc, fn), S);
vm.runInContext(read('almanac-orrery.js'), S);
vm.runInContext(require('./moon_model.cjs')(), S);
vm.runInContext(read('almanac-3dmath.js'), S);
for (const f of ['almanac-3dinput.js', 'almanac-earth.js', 'almanac-moments.js']) vm.runInContext(read(f), S);
const run = (c) => vm.runInContext(c, S);
const utc = (iso) => Date.parse(iso);
const lonDiff = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
const dm = (d, m) => d + m / 60;

// ── Greatest points against the catalogue ──
function greatest(day, solar) {
  const t = run('_aeGreatestEclipse(' + utc(day + 'T12:00:00Z') + ', ' + solar + ')');
  return { t, p: run('_momGreatestPoint(' + t + ', ' + solar + ')') };
}
const cases = [
  ['2017-08-21', 'total', utc('2017-08-21T18:25:32Z'), dm(37, 0), -dm(87, 42)],
  ['2023-10-14', 'annular', utc('2023-10-14T18:00:41Z') - 69000, dm(11, 24), -dm(83, 6)],
  ['2024-04-08', 'total', utc('2024-04-08T18:17:17.900Z'), dm(25, 17.4), -dm(104, 8.3)]
];
for (const [day, kind, wantT, wantLat, wantLon] of cases) {
  const g = greatest(day, true);
  // The catalogues' TD times are given a Delta T apart (about 69 s then); the greatest instant holds within that and a few seconds.
  check(Math.abs(g.t - wantT) < 20000, day + ' ' + kind + ' greatest eclipse within 20 s (' + new Date(g.t).toISOString() + ')');
  check(Math.abs(g.p.lat - wantLat) < 0.1 && lonDiff(g.p.lon, wantLon) < 0.1,
    day + ' ' + kind + ' greatest point ' + g.p.lat.toFixed(3) + ', ' + g.p.lon.toFixed(3) + ' (' + wantLat.toFixed(3) + ', ' + wantLon.toFixed(3) + '; tolerance 0.1 deg)');
}
{
  const g = greatest('2025-03-14', false);
  check(Math.abs(g.t - utc('2025-03-14T06:58:44.500Z')) < 60000, '2025-03-14 lunar greatest eclipse within a minute');
  // The Moon is overhead at the point: its altitude there is above 89.9 degrees, and the latitude is the Moon's declination.
  const sc = run('_aeSceneAt(' + g.t + ')');
  const dec = Math.asin(sc.moon[2] / Math.hypot(sc.moon[0], sc.moon[1], sc.moon[2])) * 180 / Math.PI;
  check(Math.abs(g.p.lat - dec) < 0.25, '2025-03-14 sub-lunar latitude ' + g.p.lat.toFixed(2) + ' is the Moon\'s declination ' + dec.toFixed(2) + ' (geodetic vs geocentric: under 0.25 deg)');
}
{
  // A partial eclipse's axis misses the Earth: the point is still a place on it, near the pole the shadow passes.
  const g = greatest('2025-03-29', true);
  check(g.p && Math.abs(g.p.lat) > 60 && Math.abs(g.p.lat) <= 90, '2025-03-29 partial solar eclipse: greatest point near the shadow\'s pole (' + g.p.lat.toFixed(1) + ', ' + g.p.lon.toFixed(1) + ')');
}

// ── The list and the Moment ──
const list = run('_momEclipses(' + utc('2026-06-01T00:00:00Z') + ')');
check(list.length === run('_momR.eclipseCount') && list.every((e, i) => i === 0 || e.t >= list[i - 1].t), 'the list is the next ' + list.length + ' eclipses, in time order');
const aug = list.find((e) => e.solar && new Date(e.t).toISOString().startsWith('2026-08-12'));
check(!!aug && aug.lat > 60 && aug.lon > -40 && aug.lon < 5, '2026-08-12 total eclipse: greatest point in the north Atlantic by Greenland and Iceland (' + (aug && aug.lat.toFixed(1) + ', ' + aug.lon.toFixed(1)) + ')');
const mom = run('_momEclipseMoment(' + JSON.stringify(list[0]) + ')');
check(mom.t === list[0].t && mom.lat === list[0].lat && mom.eclipse === (list[0].solar ? 'sun' : 'moon') && mom.name === list[0].type, 'an eclipse Moment is its greatest instant and point, facing its body');

// ── Facing ──
// At the greatest point of a central eclipse the Sun is nearly overhead (any bearing); the bearing is checked at a place off the track.
{
  const t = utc('2024-04-08T18:17:18Z');
  const az = run('_momBodyLook(' + t + ', 45, -75, "sun").az');
  // Independent: the Sun's hour angle and declination from the low-precision formula the Moments' own shadow uses.
  const s = run('_aeSunUnit(' + t + ')'), th = run('_aeGmst(' + t + ')') + (-75 * Math.PI / 180), la = 45 * Math.PI / 180;
  const east = -Math.sin(th) * s[0] + Math.cos(th) * s[1];
  const north = -Math.sin(la) * Math.cos(th) * s[0] - Math.sin(la) * Math.sin(th) * s[1] + Math.cos(la) * s[2];
  const want = ((Math.atan2(east, north) * 180 / Math.PI) + 360) % 360;
  check(Math.abs(((az - want) % 360 + 540) % 360 - 180) < 1, 'the Sun\'s bearing from 45 N 75 W at 18:17 UT: ' + az.toFixed(1) + ' (independent ' + want.toFixed(1) + ')');
  run('_mom.active = null; _almLinkPlace = null;');
  check(run('_momEclipseLook({ eclipse: "sun", t: ' + t + ', lat: 45, lon: -75 }).az') === az && run('_momEclipseLook({ t: 1, lat: 0, lon: 0 })') === null, 'an eclipse Moment faces its body, other Moments none');
}

// ── Pitch: an eclipse Moment looks at its body's height ──
const near = (a, b, tol) => Math.abs(a - b) <= tol;
// An eclipse Moment looks at its body's height.
{
  // 2017-08-21: the Sun stood 64 degrees up at the greatest point (37.0 N, 87.7 W at 18:25:32 UT; NASA, Espenak: Five Millennium Canon).
  const t = utc('2017-08-21T18:25:32Z');
  run('_mom.active = { name: "e", place: "x", lat: 37.0, lon: -87.7, t: ' + t + ', launch: "", eclipse: "sun" }; _mom.face = null; _mom.pitch = null;');
  const look = run('_momEclipseLook(_mom.active)'), sun = run('_momBodyLook(' + t + ', 37.0, -87.7, "sun")');
  check(near(sun.alt, 64, 1.5), 'the Sun stood about 64 degrees up at the 2017 greatest point (' + sun.alt.toFixed(1) + ')');
  check(near(look.pitch, sun.alt, 1e-9) && near(look.az, sun.az, 1e-9), 'an eclipse below the zenith faces the Sun\'s bearing and height');
  // Independent height from the sidereal angle and declination (the low-precision formulas the shadow model uses).
  const s = run('_aeSunUnit(' + t + ')'), th = run('_aeGmst(' + t + ')') + (-87.7 * Math.PI / 180), la = 37.0 * Math.PI / 180;
  const alt = Math.asin(Math.cos(la) * Math.cos(th) * s[0] + Math.cos(la) * Math.sin(th) * s[1] + Math.sin(la) * s[2]) * 180 / Math.PI;
  check(near(sun.alt, alt, 0.5), 'and the height agrees with the Sun\'s altitude worked out independently (' + sun.alt.toFixed(2) + ' against ' + alt.toFixed(2) + ')');
  // Overhead at the equinox on the equator: no useful bearing, so it faces the shadow's way (east) at the Sun's height.
  const zt = utc('2024-03-20T12:07:00Z'), z = run('_momEclipseLook({ eclipse: "sun", t: ' + zt + ', lat: 0, lon: 0 })');
  check(z.pitch > 80 && z.az === 90, 'a Sun near the zenith is looked at high, heading the way the shadow travels (' + z.pitch.toFixed(1) + ' deg up, heading ' + z.az + ')');
      check(run('_momEclipseLook({ eclipse: "", t: 1, lat: 0, lon: 0 })') === null, 'other Moments say nothing of an eclipse');
}
run('_mom.active = null; _almLinkPlace = null;');

// ── The sheet: search, the lost launch, stand-ins ──
const table = JSON.parse(read('earth/launches-v1.json'));
S.__table = table;
run('var __launches = _momExpand(__table);');
const launches = run('__launches');
const q = (s) => run('_momSearch(__launches, ' + JSON.stringify(s) + ')');
const inMonth = (y, m) => launches.filter((L) => L.utc.startsWith(y + '-' + m));
const nov = q('November 2021');
check(nov.length > 0 && nov.length === inMonth(2021, '11').length && nov.every((L) => L.utc.startsWith('2021-11')) && !nov.near, '"November 2021" finds exactly the launches of that month (' + nov.length + ')');
// A month with no launch at all (the table now holds every orbital launch, so the early years have the gaps).
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
let gap = null;
for (let y = 1957; y < 1962 && !gap; y++) for (let m = 0; m < 12 && !gap; m++) if (!launches.some((L) => L.utc.startsWith(y + '-' + String(m + 1).padStart(2, '0')))) gap = { y, m };
const gapQuery = MONTHS[gap.m] + ' ' + gap.y, gapMs = Date.UTC(gap.y, gap.m, 15);
const june = q(gapQuery);
const dist = (L) => Math.abs(Date.parse(L.utc) - gapMs);
const nearestFive = launches.slice().sort((a, b) => dist(a) - dist(b)).slice(0, 5).map((L) => L.id).sort();
check(june.near === true && june.map((L) => L.id).sort().join() === nearestFive.join(), '"' + gapQuery + '" had no launch, so it finds the five nearest in time (' + june.map((L) => L.utc.slice(0, 10)).join(', ') + ')');
check(q('2021').length === launches.filter((L) => L.utc.startsWith('2021')).length && q('nov 2021').length === nov.length, 'a year finds its launches and a month\'s first letters will do');
check(q('Starlink 9-3').some((L) => L.id === 'sl-9-3') && q('starlink 4-1').some((L) => L.name === 'Starlink 4-1'), 'a name finds its launch');
check(q('').length === 0 && q('zzzz').length === 0, 'an empty or unmatched query finds none');
S.__lost = launches.find((L) => L.id === 'sl-9-3');
check(run('_momLost(__lost)') === true && run('_momTrainAt(__lost, ' + (Date.parse(S.__lost.utc) + 3600000) + ')') === false, 'Group 9-3 shows no train an hour after lift-off');
check(run('__launches.filter(_momLost).length') === 1, 'only the lost launch is without a train');
const stand = launches.filter((L) => L.kind === 'starlink' && L.orbit === 2);
check(stand.length === 42, 'the table has ' + stand.length + ' stand-in orbits');
S._almEsc = (x) => String(x);
S._momDateText = () => 'date';
check(run('_momLaunchRow(__launches.find(function (L) { return L.kind === "starlink" && L.orbit === 2; }))').includes('alm_mom_standin') &&
  !run('_momLaunchRow(__launches.find(function (L) { return L.kind === "starlink" && L.orbit === 0 && !_momLost(L); }))').includes('alm_mom_standin'), 'a stand-in orbit says so in its row, a measured one does not');
const lostRow = run('_momLaunchRow(__lost)');
check(lostRow.includes('alm_mom_lost') && !lostRow.includes('data-act="over"') && !lostRow.includes('data-act="release"'), 'the lost launch says so and offers no release and no "Train over me"');
const normal = run('_momLaunchRow(__launches.find(function (L) { return L.kind === "starlink" && !_momLost(L); }))');
check(/class="alm-mom-btn alm-mom-over" data-act="over"/.test(normal) && normal.includes('data-act="release"'), 'a train over me and a release take the amber button class');
const lone = run('_momLaunchRow(__launches.find(function (L) { return L.kind === "other" && L.n === 1; }))');
check(!lone.includes('data-act="over"'), 'a single satellite offers no train');
run('_mom.launches = __launches; _mom.more = 0;');
const lists = () => run('_momListsHtml()');
const firstRows = (lists().match(/data-launch=/g) || []).length;
check(firstRows === run('_momR.recentLaunches') && lists().includes('data-act="more"') && lists().includes('alm_go_launches'), 'the latest ' + firstRows + ', then "Earlier launches"');
check(!lists().includes('"alm_mom_starlink"'), 'there is no Starlink-first list');
run('_mom.more = 10;');
check((lists().match(/data-launch=/g) || []).length === run('_momR.recentLaunches') + 10, 'one tap more shows ten more');
run('_mom.more = 0;');
check(Math.min(run('_momSearch(_mom.launches, "November 2021")').length, run('_momR.searchMax')) === Math.min(nov.length, run('_momR.searchMax')), 'a query finds its matches');
check(run('_momSearch(_mom.launches, ' + JSON.stringify(gapQuery) + ').near === true'), 'and says so when it finds the nearest instead');

// ── The train's tail never joins neighbours into a streak ──
{
  const L = launches.find((x) => x.id === 'sl-l2');
  S.__L = L;
  const t0 = Date.parse(L.utc), steps = run('MOM_SKY_TAIL.steps'), stepS = run('MOM_SKY_TAIL.stepS');
  const scaleDay1 = run('_momTailScale(__L, ' + (t0 + 86400000) + ')'), scaleDay9 = run('_momTailScale(__L, ' + (t0 + 9 * 86400000) + ')');
  check(scaleDay1 < 1 && scaleDay9 > scaleDay1 && run('_momTailScale(__L, ' + (t0 + 3600000) + ')') < scaleDay1, 'the tail is shortened while the dots are close, and grows as they part (' + scaleDay1.toFixed(3) + ' on day 1)');
  const lat = run('_momR.earthRadiusKm') + run('_momAltKm(__L, 1)'), tailKm = run('_momRate(_momAltKm(__L, 1))') * lat * steps * stepS * scaleDay1;
  const gapKm = lat * run('_momSpacingDeg(1)') * Math.PI / 180;
  check(tailKm <= gapKm * run('_momR.tailShare') + 1e-9, 'a day-one tail (' + tailKm.toFixed(2) + ' km) is no longer than half the gap to the next point (' + gapKm.toFixed(2) + ' km)');
}

// ── Search by relevance, one date order ──
const exact = q('Starlink 4-1');
check(exact[0].name === 'Starlink 4-1', 'the launch named exactly what was typed comes first');
const pre = q('starlink 4');
const starts = (L) => L.name.toLowerCase().startsWith('starlink 4');
const firstNonPrefix = pre.findIndex((L) => !starts(L));
check(pre.length > 1 && (firstNonPrefix < 0 || pre.slice(firstNonPrefix).every((L) => !starts(L))), 'names that begin with the words come before names that only hold them');
const sameRank = pre.filter((L) => starts(L) && L.name !== 'Starlink 4');
check(sameRank.every((L, i) => i === 0 || sameRank[i - 1].ms >= L.ms), 'launches that answer alike are newest first');
check(june.every((L, i) => i === 0 || june[i - 1].ms >= L.ms), 'the nearest launches to a date with none are listed newest first, like every list');


// ── In the 3D view a Moment lands on its subject ──
{
  run('_ae = { w: 390, h: 844 };');
  const dot = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2], unit = (v) => { const l = Math.hypot(v[0], v[1], v[2]); return v.map((x) => x / l); };
  const under = (s, t) => run('(function () { var sc = _aeSceneAt(' + t + '); return _aeFixedToGeodeticDirection(_aeSceneToFixed(_aeCameraOffset(' + s.azel.az + ', ' + s.azel.el + ', 1), sc.gast)); })()');
  // An eclipse of the Sun: the whole Earth, the camera over the point of greatest eclipse, where the Moon's shadow is.
  const g = greatest('2024-04-08', true);
  S.__m = { lat: g.p.lat, lon: g.p.lon, t: g.t, eclipse: 'sun', body: 'sun' };
  const sun = run('_momSubject(__m, _aeSceneAt(__m.t))'), below = under(sun, g.t), shadow = run('_aeSolarShadow(_aeSceneAt(' + g.t + ')).hit');
  check(sun.body === 'earth', 'an eclipse of the Sun lands on the Earth');
  check(Math.abs(below.lat - shadow.lat) < 0.3 && lonDiff(below.lon, shadow.lon) < 0.3, 'the camera stands over the Moon\'s shadow (' + below.lat.toFixed(2) + ', ' + below.lon.toFixed(2) + ')');
  check(Math.abs(sun.dist - run('_aeBodyFitDist("earth")')) < 1e-9, 'from where the whole Earth is in the picture');
  // An eclipse of the Moon: the Moon from the Earth's side, inside the Earth's shadow at that instant.
  const l = greatest('2025-03-14', false);
  S.__m = { lat: l.p.lat, lon: l.p.lon, t: l.t, eclipse: 'moon', body: 'moon' };
  const moon = run('_momSubject(__m, _aeSceneAt(__m.t))'), toEarth = unit(run('_aeScale(_aeSceneAt(__m.t).moon, -1)')), camOff = unit(run('_aeCameraOffset(' + moon.azel.az + ', ' + moon.azel.el + ', 1)'));
  check(moon.body === 'moon' && dot(toEarth, camOff) > 0.999, 'an eclipse of the Moon lands on the Moon, seen from the Earth\'s side');
  check(run('_aeLunarShadow(_aeSceneAt(__m.t)).umbralMag') > 1, 'with the whole Moon inside the Earth\'s shadow at that instant');
  // A launch, a night, a person's own: the Earth from close over the place.
  S.__m = { lat: 28.57, lon: -80.65, t: utc('2021-11-13T12:19:00Z'), launch: 'x', body: '' };
  const pad = run('_momSubject(__m, _aeSceneAt(__m.t))'), over = under(pad, S.__m.t);
  check(pad.body === 'earth' && pad.dist === run('AE_PLACE_DIST') && Math.abs(over.lat - 28.57) < 0.3 && lonDiff(over.lon, -80.65) < 0.3, 'a launch lands on the Earth, close over its pad');
  // The way the shadow's middle crosses the ground: through the greatest point, from the west to the east, a long way.
  const track = run('_momTrack(' + g.t + ')');
  const nearest = Math.min(...track.map((q) => Math.hypot(q.lat - g.p.lat, lonDiff(q.lon, g.p.lon))));
  check(track.length > 40 && nearest < 0.05, 'the shadow\'s line (' + track.length + ' points) passes through the point of greatest eclipse');
  check(lonDiff(track[0].lon, track[track.length - 1].lon) > 60 && lonDiff(track[0].lon, -160) < 30 && lonDiff(track[track.length - 1].lon, -20) < 30, 'from the Pacific across North America to the Atlantic (' + track[0].lon.toFixed(0) + ' to ' + track[track.length - 1].lon.toFixed(0) + ')');
  // A partial eclipse's axis misses the Earth: no line.
  const part = greatest('2025-03-29', true);
  check(run('_momTrack(' + part.t + ')').length === 0, 'a partial eclipse has no line (its axis misses the Earth)');
}

process.exit(failures ? 1 : 0);
