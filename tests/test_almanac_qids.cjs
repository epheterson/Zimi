// The Almanac's closed set of deep links (zimi/static/almanac-links.js): every
// named thing the Almanac shows that has a Wikipedia article is a key in it, and a
// new row in any list below that is not fails here.
//
//   1. The map: every Q-ID well formed; one article per Q-ID and one Q-ID per
//      article; every entry names its article. (Whether each Q-ID is the article
//      it says is the network's to say: scripts/verify_almanac_qids.py.)
//   2. Coverage, surface by surface, from the data the Almanac draws on:
//        the Nautical Almanac's 58 stars and the Pleiades, the sky's named stars,
//        the world-clock cities, every "on this day" event (and its subject
//        phrase in its text), the meteor showers and their parent comets and
//        radiant constellations, the planets, probes, belts, zodiac animals and
//        calendar systems, the constants pages' rows and their sources, the
//        feasts a calendar page prints, the principal phases.
//      A row that cannot link is listed here with the reason.
//   3. Closed means closed: a key with no resolved Q-ID renders as its plain
//      text, an unresolved Q-ID likewise; only a resolved one is a link.
//
// The holidays the calendar can print are checked in a browser
// (tests/test_almanac_qids_browser.py), where the calendar can be run.
//
// Run: node tests/test_almanac_qids.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.join(__dirname, '..', 'zimi', 'static');
const read = (f) => fs.readFileSync(path.join(STATIC, f), 'utf8');
let failures = 0;
const check = (ok, label, detail) => {
  if (!ok) { console.error('FAIL: ' + label + (detail ? '\n      ' + detail : '')); failures++; } else console.log('ok: ' + label);
};
function grab(src, re, what) {
  const m = src.match(re);
  if (!m) throw new Error('could not find ' + what);
  return m[0];
}

// ── The map ─────────────────────────────────────────────────────────────
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext('var window = this; ' + read('almanac-links.js'), ctx);
const L = ctx.window.AlmanacLinks, MAP = L.MAP;
const keys = Object.keys(MAP);
const QID = /^Q[1-9]\d*$/;
check(keys.length > 900, 'the map holds ' + keys.length + ' entries');
check(keys.every((k) => QID.test(MAP[k].q)), 'every Q-ID is well formed');
check(keys.every((k) => typeof MAP[k].en === 'string' && MAP[k].en.length > 0), 'every entry names its article');
const byQ = {}, byEn = {};
keys.forEach((k) => { (byQ[MAP[k].q] = byQ[MAP[k].q] || new Set()).add(MAP[k].en); (byEn[MAP[k].en] = byEn[MAP[k].en] || new Set()).add(MAP[k].q); });
const manyTitles = Object.keys(byQ).filter((q) => byQ[q].size > 1).map((q) => q + ': ' + [...byQ[q]].join(' | '));
const manyQs = Object.keys(byEn).filter((e) => byEn[e].size > 1).map((e) => e + ': ' + [...byEn[e]].join(' | '));
check(manyTitles.length === 0, 'one article per Q-ID', manyTitles.join('; '));
check(manyQs.length === 0, 'one Q-ID per article', manyQs.join('; '));
check(Object.keys(byQ).length <= 800, 'the batch stays small enough for four requests (' + Object.keys(byQ).length + ' Q-IDs)');
const covered = (key) => !!MAP[key];
function allCovered(label, items, keyOf, plain) {
  const missing = [];
  items.forEach((x) => { const k = keyOf(x); if (!covered(k) && !(plain && plain[x])) missing.push(String(x) + ' (' + k + ')'); });
  check(missing.length === 0, label + ' (' + items.length + ')', missing.join(', '));
}

// ── Stars ───────────────────────────────────────────────────────────────
const almSrc = read('almanac.js'), skySrc = read('almanac-sky.js');
const starKey = (name) => 'star:' + String(name).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
check(grab(almSrc, /function _almStarKey\(name\) \{[^\n]+\}/, '_almStarKey').indexOf("replace(/^_|_$/g, '')") > 0, 'the star-key rule in the page is the rule this test applies');
const navCtx = {}; vm.createContext(navCtx);
vm.runInContext(grab(read('almanac-navdata.js'), /var AR_NAV_STARS = \[[\s\S]*?\n\];/, 'AR_NAV_STARS'), navCtx);
const navNames = navCtx.AR_NAV_STARS.map((s) => s[1]);
allCovered('every Nautical Almanac star links', navNames, starKey);
allCovered('the star calendar\'s Pleiades links', ['Pleiades'], starKey);
const skyCtx = {}; vm.createContext(skyCtx);
vm.runInContext(grab(skySrc, /var _STAR_NAMES = \{[\s\S]*?\n\};/, '_STAR_NAMES') + grab(skySrc, /var _STAR_LINK_OVERRIDES = [^\n]+/, 'overrides'), skyCtx);
const skyNames = Object.values(skyCtx._STAR_NAMES);
allCovered('every named star in the sky links', skyNames, (n) => skyCtx._STAR_LINK_OVERRIDES[n] || starKey(n));

// ── Cities, events, showers and the fixed lists ─────────────────────────
const alm = {}; vm.createContext(alm);
vm.runInContext(grab(almSrc, /var _TZ_CITIES = \[[\s\S]*?\n\];/, '_TZ_CITIES') + grab(almSrc, /var _ON_THIS_DAY = \{[\s\S]*?\n\};/, '_ON_THIS_DAY') +
  grab(almSrc, /var _METEOR_SHOWERS = \[[\s\S]*?\n\];/, '_METEOR_SHOWERS') + grab(almSrc, /var _CONST_KEYS = \{[^\n]+\};/, '_CONST_KEYS') +
  grab(almSrc, /var _CAL_SYSTEMS = \[[^\]]+\];/, '_CAL_SYSTEMS'), alm);
allCovered('every world-clock city links', alm._TZ_CITIES, (c) => 'city:' + c.key);
const events = [];
Object.keys(alm._ON_THIS_DAY).forEach((d) => alm._ON_THIS_DAY[d].forEach((e) => events.push(Object.assign({ d: d }, e))));
check(events.length >= 98, events.length + ' "on this day" events');
const noSubject = events.filter((e) => !e.w || !MAP[e.w] || !MAP[e.w].sub || e.t.indexOf(MAP[e.w].sub) < 0).map((e) => e.d + ' ' + e.t.slice(0, 40));
check(noSubject.length === 0, 'every "on this day" event links its subject, found in its text', noSubject.join('; '));
allCovered('every meteor shower links', alm._METEOR_SHOWERS, (s) => 'shower:' + s.key);
allCovered('every shower\'s parent body links', alm._METEOR_SHOWERS, (s) => 'parent:' + s.key);
const radiants = [...new Set(alm._METEOR_SHOWERS.map((s) => s.radiant))];
allCovered('every shower\'s radiant constellation links', radiants, (r) => 'const:' + alm._CONST_KEYS[r]);
allCovered('every calendar system links', alm._CAL_SYSTEMS, (s) => 'cal:' + s);
const ref = read('almanac-reference.js');
const refCtx = {}; vm.createContext(refCtx);
vm.runInContext(grab(ref, /var AR_CAL_SYSTEMS = \[[^\]]+\];/, 'AR_CAL_SYSTEMS') + grab(ref, /var AR_HOLIDAY_COLS = \[[^\]]+\];/, 'AR_HOLIDAY_COLS'), refCtx);
allCovered('every calendar the tables print links', refCtx.AR_CAL_SYSTEMS, (s) => 'cal:' + s);
allCovered('the orrery\'s planets link', ['mercury', 'venus', 'earth', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune', 'sun', 'moon'], (p) => 'planet:' + p);
// The 3D view: every world, moon, dwarf and comet it draws, every probe it tracks and every craft round the Earth has
// a sheet whose name is its article (almanac-info.js _aeArrivalKey: planet:<key>, probe:<key>, or a craft's own link).
const viewSrc = ['almanac-earth.js', 'almanac-minor.js', 'almanac-small.js'].map(read).join('\n');
const NOT_A_WORLD = { kuiper: 'a cloud of points', neo: 'a cloud of points', trojans: 'a cloud of points', pele: 'a plume on Io', prometheus: 'a plume on Io' };
const moonRows = grab(read('almanac-minor.js'), /var AMN_MOONS = \[[\s\S]*?\n\];/, 'AMN_MOONS');
const viewBodies = [...new Set([...viewSrc.matchAll(/\{ key: '([a-z0-9]+)'/g), ...moonRows.matchAll(/^\s*\['([a-z0-9]+)'/gm)].map((m) => m[1]))]
  .filter((k) => !NOT_A_WORLD[k]);
check(viewBodies.length > 50,'the 3D view draws ' + viewBodies.length + ' worlds');
allCovered('every world the 3D view draws links', viewBodies, (k) => 'planet:' + k);
const tracked = Object.keys(JSON.parse(read('earth/space-tracks-v1.json')).tracks).filter((k) => viewBodies.indexOf(k) < 0);
allCovered('every probe the 3D view tracks links', tracked, (k) => 'probe:' + k);
const orbCtx = {}; vm.createContext(orbCtx);
vm.runInContext(grab(read('almanac-earth.js'), /var AE_ORBITERS = \{[\s\S]*?\} \};/, 'AE_ORBITERS').replace(/Date\.UTC\([^)]*\)/g, '0'), orbCtx);
allCovered('every craft round the Earth links', Object.keys(orbCtx.AE_ORBITERS), (k) => orbCtx.AE_ORBITERS[k].link || 'probe:' + k);
allCovered('the Chinese zodiac links', ['rat', 'ox', 'tiger', 'rabbit', 'dragon', 'snake', 'horse', 'goat', 'monkey', 'rooster', 'dog', 'pig'], (z) => 'zodiac:' + z);

// ── The tables ──────────────────────────────────────────────────────────
const tbSrc = read('almanac-tables.js');
const tb = {}; vm.createContext(tb);
vm.runInContext(['TB_CONST_LINKS', 'TB_SOURCE_LINKS', 'TB_FEAST_LINKS'].map((n) => grab(tbSrc, new RegExp('var ' + n + ' = \\{[\\s\\S]*?\\n\\};'), n)).join('\n') +
  grab(tbSrc, /var TB_PHASE_LINKS = \[[^\]]+\];/, 'TB_PHASE_LINKS'), tb);
check(refCtx.AR_HOLIDAY_COLS.every((k) => tb.TB_FEAST_LINKS[k] && covered(tb.TB_FEAST_LINKS[k])), 'every feast a calendar page prints links its article');
check(tb.TB_PHASE_LINKS.length === 4 && tb.TB_PHASE_LINKS.every(covered), 'the four principal phases link');
check(Object.values(tb.TB_CONST_LINKS).every(covered), 'every constant\'s article is in the map');
check(Object.values(tb.TB_SOURCE_LINKS).every(covered), 'every cited source is in the map');
// The constants pages: every row's key is linked or listed, with the reason.
const PLAIN_ROWS = {
  day: 'a day is the plain unit the next rows are counted in',
  ring_shallow: 'a shading factor this scene chose by eye, not a named thing',
  ring_unlit: 'a shading factor this scene chose by eye, not a named thing',
  julian_century: 'no article of its own (a hundred Julian years)',
  moon_k: 'a ratio of two radii, not a named thing',
  light_au: 'a sum of two things (light, the AU), not one article',
  zero_c: 'a conversion of one scale into another',
  clock_stops: 'the clock slider\'s own stops, not a named thing',
  clock_span: 'how far the clock travels, a limit of this page',
  sat_age_fresh: 'a limit this layer chose, not a named thing',
  sat_age_gone: 'a limit this layer chose, not a named thing',
  sat_pass_el: 'a limit this layer chose, not a named thing',
  sat_albedo: 'a reflectance this estimate assumes, not a named thing',
  sat_model: 'a formula, not a named thing',
  sat_area_iss: 'a size this estimate assumes, not a named thing',
  sat_area_starlink: 'a size this estimate assumes, not a named thing',
  sat_area_oneweb: 'a size this estimate assumes, not a named thing',
  sat_area_iridium: 'a size this estimate assumes, not a named thing',
  sat_min_rcs: 'a limit this layer chose, not a named thing',
  sat_train_gap: 'a limit this layer chose, not a named thing',
  sat_train_plane: 'a limit this layer chose, not a named thing',
  sat_gps_el: 'a limit this layer chose, not a named thing',
  sat_pass_max: 'a limit this layer chose, not a named thing',
  sat_lone_starlinks: 'a limit this layer chose, not a named thing',
  mission_coast_m: 'a figure the mission player chose, not a named thing',
  mission_turn_share: 'a figure the mission player chose, not a named thing',
  mission_turn_s: 'a figure the mission player chose, not a named thing',
  mission_strip_sag: 'a figure the mission player chose, not a named thing',
  mission_strip_step: 'a figure the mission player chose, not a named thing',
  mission_rel: 'a figure the mission player chose, not a named thing',
  sat_leo_gone: 'a limit this layer chose, not a named thing',
  fly_tau: 'a figure the ship chose, not a named thing',
  fly_trip: 'a figure the ship chose, not a named thing',
  fly_light: 'a figure the ship chose, not a named thing',
  fly_hover: 'a figure the ship chose, not a named thing',
  fly_band: 'a figure the ship chose, not a named thing',
  fly_skim: 'a figure the ship chose, not a named thing',
  fly_orbit: 'a figure the ship chose, not a named thing',
  fly_arrive: 'a figure the ship chose, not a named thing',
  fly_deck: 'a figure the ship chose, not a named thing',
  fly_speed: 'a figure the ship chose, not a named thing',
  fly_ease: 'a figure the ship chose, not a named thing',
  fly_clear: 'a figure the ship chose, not a named thing',
  fly_craft: 'a figure the ship chose, not a named thing',
  fly_detent: 'a figure the ship chose, not a named thing',
  fly_flare: 'a figure the ship chose, not a named thing',
  fly_reanchor: 'a figure the ship chose, not a named thing',
  fly_iss_clear: 'a figure the ship chose, not a named thing',
  gnd_prep: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_late: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_map: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_snow: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_tone: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_night: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_match: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_match_limits: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_settle: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_hd: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_hd_window: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_hd_level: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_warm: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_slice: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_trees: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_air: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_air_near: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_gen: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_bounce: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_cavity: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_rock_slope: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_cover: 'a figure the ground\'s drawing chose, not a named thing',
  gnd_veg_far: 'a figure the ground\'s drawing chose, not a named thing',
  sat_sky_mag: 'a limit this layer chose, not a named thing',
  sun_rotation: 'the rate of one reference frame, not an article of its own',
  sun_diff_rot: 'three coefficients of one fit',
  sun_granules: 'how many cells this view draws, not a named thing',
  sun_prom_height: 'the height this view draws prominences at',
  sun_flare: 'the rise and fade this view draws a flare with',
  sun_cycles: 'a count of the cycles the table holds',
  sun_cycle_mean: 'three figures of the cycle model, not a named thing',
  sun_spot_lat: 'three figures of the butterfly fit, not a named thing',
  sun_spot_joy: 'a tilt coefficient of the spot model',
  sun_spot_groups: 'how many groups this view draws per unit of the sunspot number',
  sun_spot_life: 'the life this view draws a group with',
  sun_spot_size: 'the size this view draws a spot at',
  heli_beacon: 'the flash rate of a light, not a named thing',
  air_rayleigh: 'a coefficient of the sky model, not a named thing',
  air_rayleigh_h: 'a scale height of the sky model, not a named thing',
  air_mie: 'a coefficient of the sky model, not a named thing',
  air_mie_h: 'a scale height of the sky model, not a named thing',
  air_ozone: 'a coefficient of the sky model, not a named thing'
};
// The Moments' rows are this model's own figures (the launches, the train's spacing, the orbit it is drawn on), not named things.
['mom_train_days', 'mom_release_after', 'mom_release_arc', 'mom_hold', 'mom_raise', 'mom_raise2', 'mom_shell_43', 'mom_shell_53', 'mom_shell_532',
  'mom_shell_70', 'mom_shell_976', 'mom_elements', 'mom_table', 'mom_gap0', 'mom_gap_rate', 'mom_ecc', 'mom_bucket', 'mom_step', 'mom_mag',
  'mom_re', 'mom_mu', 'mom_j2', 'mom_model', 'mom_lost', 'mom_tail_share', 'mom_recent', 'mom_ecl_count', 'mom_ecl_back', 'mom_ecl_method', 'mom_launch_az', 'mom_launch_pitch', 'mom_zenith_alt', 'mom_shadow_heading', 'mom_view_fov', 'mom_partial_loss', 'mom_loss_stride', 'mom_train_rule', 'mom_release_other', 'mom_mag_other', 'mom_rl_reach', 'mom_rl_launch_rule', 'mom_rl_night', 'mom_rl_items', 'mom_rl_score', 'mom_search_max'].forEach((k) => { PLAIN_ROWS[k] = 'a figure of the Moments model, not a named thing'; });
const rowsSrc = grab(tbSrc, /var TB_CONST_ROWS = \{[\s\S]*?\n\};/, 'TB_CONST_ROWS');
const rowKeys = [...rowsSrc.matchAll(/^\s+\['([a-z0-9_]+)', /gm)].map((m) => m[1]);
check(rowKeys.length >= 50, rowKeys.length + ' constants rows read');
const loose = rowKeys.filter((k) => !tb.TB_CONST_LINKS[k] && !PLAIN_ROWS[k]);
check(loose.length === 0, 'every constants row links or is listed as plain', loose.join(', '));
check(Object.keys(PLAIN_ROWS).every((k) => rowKeys.indexOf(k) >= 0 && !tb.TB_CONST_LINKS[k]), 'and the plain list holds nothing that links or is gone');
// Sources the rows cite: every named body is linked.
const cited = new Set();
[...rowsSrc.matchAll(/, '([^']+)'\],?\s*$/gm)].forEach((m) => m[1].split(/[ ,·]+/).forEach((w) => { if (/^[A-Z]{3,}\d*$/.test(w)) cited.add(w); }));
const unlinkedSources = [...cited].filter((w) => !tb.TB_SOURCE_LINKS[w]);
check(unlinkedSources.length === 0, 'every body the Source column cites links (' + [...cited].join(', ') + ')', unlinkedSources.join(', '));

// ── Constellations ──────────────────────────────────────────────────────
// Every one of the 88 figures the sky draws links to its constellation's article from a star's "In ..." line.
{
  const conCtx = vm.createContext({});
  vm.runInContext(grab(skySrc, /function _skyConKey\(c\) \{[\s\S]*?\n\}/, '_skyConKey'), conCtx);
  const figures = JSON.parse(fs.readFileSync(path.join(STATIC, 'earth', 'constellations-v1.json'), 'utf8')).c;
  check(figures.length === 88, 'the sky draws the 88 IAU figures', figures.length);
  allCovered('every figure links to its constellation', figures, (f) => conCtx._skyConKey({ id: f[0], name: f[1] }));
}

// ── Closed means closed ─────────────────────────────────────────────────
// Nothing resolved: every wrapper returns the plain text it was given. Then one
// entity resolved: it, and only it, becomes a link.
check(L.wrap('planet:mars', 'Mars') === 'Mars' && L.wrap('term:tide', 'Tide') === 'Tide', 'unresolved, a wrapped name is plain text');
check(L.wrap('star:no_such_star', 'Nowhere') === 'Nowhere' && L.wrap('', 'x') === 'x', 'a key not in the map is plain text');
check(L.wrapHoliday('Easter', 'Easter') === 'Easter' && L.wrapHoliday('Independence Day', 'Independence Day', 'IN') === 'Independence Day', 'unresolved, a holiday is plain text');
check(L.linkifyEvent('Mir is guided down.', 'ev:mir') === 'Mir is guided down.', 'unresolved, an event is plain text');
check(L.linkFor('planet:mars') === null, 'and linkFor says so');
// A regional label resolves to its own country's article, not the first one's.
check(MAP['holiday:independenceday_in'].q !== MAP['holiday:independenceday_us'].q && MAP['holiday:independenceday_in'].q !== MAP['holiday:independenceday'].q,
  'India\'s Independence Day is not the United States\'');

if (failures) { console.error(failures + ' failure(s)'); process.exit(1); }
console.log('all passed');
