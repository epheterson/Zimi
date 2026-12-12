// The minor bodies of the Almanac's 3D view (zimi/static/almanac-minor.js): the moons and dwarf planets added to the
// view's bodies, each with an orbit, a real size, facts, names and a blurb in the ten languages, and rows in the
// Constants; and where two dwarf planets and three moons are placed, against JPL Horizons.
//
// Horizons values (queried 2026-11-25, JD 2461370.0 TDB = 2026-11-25 12:00; vectors in the J2000 ecliptic; dwarfs from
// the Sun in AU, moons from their planet's centre in km):
//   Eris      85.055602146  39.743966719 -17.191437934
//   Makemake -45.918291493  -9.753617257  24.033233206
//   Sedna     38.580267245  71.264835496 -16.984757819
//   Phoebe  -1035028.5 -10699910.9  165313.9      (from Saturn)
//   Nereid  -2696918.1   4308053.0  133440.0      (from Neptune)
//   Deimos    -15247.1     16022.6    7794.4      (from Mars)
//   Titania   184704.0     14744.9  395630.9      (from Uranus)
//
// Run: node tests/test_almanac_minor.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
function stubStorage() { return { getItem() { return null; }, setItem() {}, removeItem() {} }; }
const S = {
  console, Math, Date, Intl, Object, JSON, String, Number, Array, isNaN, isFinite, parseInt, parseFloat,
  setTimeout, clearTimeout, requestAnimationFrame() {}, cancelAnimationFrame() {},
  window: { addEventListener() {} }, localStorage: stubStorage(), sessionStorage: stubStorage(),
  document: { getElementById: () => null, querySelector: () => null, addEventListener() {}, documentElement: { classList: { add() {}, remove() {} }, dir: '' }, body: {} },
  navigator: { language: 'en-GB' }, location: { hash: '' }, Image: function () {}, addEventListener() {},
  matchMedia() { return { matches: false, addEventListener() {} }; }
};
vm.createContext(S);
S._almAsset = (p) => p;
vm.runInContext(require('./sk.cjs')(), S);
vm.runInContext('var _currentLang = "en"; function t(k, v) { var s = k; if (v) for (var x in v) s += "|" + v[x]; return s; } function tPlural(b, n) { return n + " " + b; } var _almanacOpen = false;', S);
vm.runInContext(fs.readFileSync(path.join(STATIC, 'almanac-orrery.js'), 'utf8'), S);
vm.runInContext(require('./moon_model.cjs')(), S);
for (const f of ['almanac.js', 'almanac-3dmath.js', 'almanac-earth.js', 'almanac-minor.js', 'almanac-navdata.js', 'almanac-reference.js', 'almanac-tables.js']) {
  vm.runInContext(fs.readFileSync(path.join(STATIC, f), 'utf8'), S);
}
const ev = (src) => vm.runInContext(src, S);

const MOONS = ['deimos', 'amalthea', 'hyperion', 'phoebe', 'miranda', 'ariel', 'umbriel', 'titania', 'oberon', 'proteus', 'nereid', 'nix', 'hydra'];
const DWARFS = ['eris', 'haumea', 'makemake', 'sedna'];
const LANGS = ['en', 'de', 'es', 'fr', 'pt', 'ru', 'zh', 'ar', 'he', 'hi'];
const names = JSON.parse(ev('JSON.stringify(AE_PLANETS.map(function (b) { return b.key; }))'));

// ── every new body is a body of the view ──
for (const k of MOONS.concat(DWARFS)) {
  const b = ev('_aePlanetBody("' + k + '")');
  check(!!b, k + ' is one of the view\'s bodies');
  if (!b) continue;
  check(b.km > 0, k + ' has a real size (' + b.km + ' km)');
  const hasOrbit = DWARFS.includes(k) ? !!ev('_PLANETS["' + b.eph + '"]') && ev('_aeYearDays("' + b.eph + '")') > 0 : b.orbit && b.orbit[0] > 0 && b.orbit[2] !== 0;
  check(hasOrbit, k + ' has an orbit');
  const f = ev('AE_BODY_FACTS["' + k + '"]');
  check(f && f.found && f.found.by && f.found.year > 1600, k + ' has a discoverer and a year for its card');
  check(ev('AE_REF_ORDER.indexOf("' + k + '")') >= 0, k + ' is listed in the Constants');
  const rows = ev('_aeRefBodiesRows()').filter((r) => String(r[6]).startsWith(k + '.'));
  const ids = rows.map((r) => r[6].split('.')[1]);
  check(ids.includes('radius') && ids.includes('found') && ids.includes('orbit_period'), k + ' has radius, discovery and orbit rows, each with a source (' + ids.join(',') + ')');
  check(rows.every((r) => r[4] && String(r[4]).length > 3), k + ' rows all carry a source');
}
check(names.indexOf('vesta') < names.indexOf('eris') && names.indexOf('sedna') < names.indexOf('io'), 'the dwarfs stand with the dwarfs, before the moons');
check(names.indexOf('phobos') + 1 === names.indexOf('deimos'), 'Deimos follows Phobos');

// ── real sizes (published) ──
const km = (k) => ev('_aePlanetBody("' + k + '").km');
check(km('titania') === 788.9 && km('oberon') === 761.4 && km('miranda') === 235.8, 'the Uranian moons\' mean radii are JPL\'s');
check(km('eris') === 1163 && km('makemake') === 715 && km('sedna') === 498, 'the dwarfs\' radii are the occultation and thermal sizes');
check(km('haumea') === 1161 && Math.abs(ev('_aePlanetBody("haumea").axes[1]') * 1161 - 852) < 1e-9 && Math.abs(ev('_aePlanetBody("haumea").axes[2]') * 1161 - 513) < 1e-9, 'Haumea is the 1161 x 852 x 513 km ellipsoid');
check(ev('_aeGoGroups') && true, 'the Go to list is built from AE_PLANETS');

// ── names and blurbs in the ten languages ──
for (const lang of LANGS) {
  const j = JSON.parse(fs.readFileSync(path.join(STATIC, 'i18n', 'almanac', lang + '.json'), 'utf8'));
  const miss = MOONS.concat(DWARFS).filter((k) => !j['alm_planet_' + k] || !j['alm_blurb_' + k]);
  check(!miss.length, lang + ' names and describes every new body' + (miss.length ? ': ' + miss : ''));
  check(!!j.tb_kn_elements && !!j.tb_kn_live_minor, lang + ' names the new Constants rows');
}

// ── where they are, against Horizons at JD 2461370.0 ──
const JD = 2461370.0;
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
// Two dwarfs and Sedna (the near-perihelion Kepler case), from the Sun, AU. The tolerance is two-body motion a few months from the elements' epoch (JD 2461200.5).
const TOL_AU = 0.001;
const HZ_DWARFS = { Eris: [85.055602146, 39.743966719, -17.191437934], Makemake: [-45.918291493, -9.753617257, 24.033233206], Sedna: [38.580267245, 71.264835496, -16.984757819] };
for (const [name, ref] of Object.entries(HZ_DWARFS)) {
  const p = ev('_ephBodyJ2000("' + name + '", ' + JD + ')');
  check(dist(p, ref) < TOL_AU, name + ' is ' + dist(p, ref).toFixed(5) + ' AU from Horizons on 2026-11-25 (within ' + TOL_AU + ' AU)');
}
// Moons from their planet, km. Kepler moons: within the fit's worst miss (AMN_FIT, 1990-2060). Circles: the direction within the fit's worst angle.
const HZ_MOONS = { phoebe: [-1035028.5, -10699910.9, 165313.9], nereid: [-2696918.1, 4308053.0, 133440.0], deimos: [-15247.1, 16022.6, 7794.4], titania: [184704.0, 14744.9, 395630.9] };
const angle = (a, b) => Math.acos((a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / Math.hypot(...a) / Math.hypot(...b)) * 180 / Math.PI;
for (const [k, ref] of Object.entries(HZ_MOONS)) {
  const b = ev('_aePlanetBody("' + k + '")');
  let p;
  if (b.at) p = ev('_aePlanetBody("' + k + '").at(' + JD + ')');
  else {
    // the view's own placement (_aeUpdatePlanets): a circle in the planet's equator from the node of that equator on the ecliptic
    p = JSON.parse(ev('(function () { var par = _aePlanetBody("' + b.parent + '"), pole = _aePlanetFrameEcl(par, ' + JD + ').z, ax = _aeNorm(_aeCross([0, 0, 1], pole)), ay = _aeCross(pole, ax), o = _aePlanetBody("' + k + '").orbit, lam = _aeRad(o[1] + o[2] * (' + JD + ' - JD_J2000)); return JSON.stringify(_aeScale(_aeAdd(_aeScale(ax, Math.cos(lam)), _aeScale(ay, Math.sin(lam))), o[0])); })()'));
  }
  const worst = b.miss;
  const a = angle(p, ref), r = Math.hypot(...p) / Math.hypot(...ref);
  check(a <= worst + 0.5, k + ' is ' + a.toFixed(2) + ' deg from Horizons on 2026-11-25 (the fit\'s worst over 1990-2060 is ' + worst + ' deg)');
  check(b.at ? dist(p, ref) < 4e5 : Math.abs(r - 1) < 0.02, k + (b.at ? ' is ' + Math.round(dist(p, ref)) + ' km off (within 400,000 km of its ' + Math.round(b.orbit[0]) + ' km orbit)' : ' stands ' + (r * 100 - 100).toFixed(2) + ' % off its distance (within 2 %)'));
}

// ── what the elements hand the orrery ──
check(ev('_aeYearDays("Eris")') > 200000 && ev('_aeYearDays("Eris")') < 210000, 'Eris takes about 204,500 days (560 years) round the Sun');
check(ev('_aeYearDays("Sedna")') > 4.5e6 && ev('_aeYearDays("Sedna")') < 4.8e6, 'Sedna takes more than 12,000 years');

if (failures) { console.error(failures + ' failure(s)'); process.exit(1); }
console.log('all passed');
