// A StreetZim map's badges and its group, as the Maps category shows them.
//
// 1. A map's card carries one chip per badge the listing sends, named by
//    streetzim_badge_<id>; a Kiwix map, or a map with no badges, carries none.
// 2. The listing is headed by StreetZim's five groups in its order, a map the
//    page does not list goes last under "other", and a listing with no groups
//    at all is one grid with no heading.
// 3. Every id the server can send has a name in every language.
//
// Same vm-extraction approach as test_flavor_selection_total.cjs.
//
// Run: node tests/test_streetzim_badges.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'manage.js'), 'utf8');
function extract(re, label) {
  const m = src.match(re);
  if (!m) throw new Error('could not extract ' + label + ' from manage.js');
  return m[0];
}

let failures = 0;
function ok(label, cond, detail) {
  console.log((cond ? 'PASS  ' : 'FAIL  ') + label + (detail ? '  ' + detail : ''));
  if (!cond) failures++;
}

const sandbox = {
  tH: (key, p) => '[' + key + (p && p.badge ? ':' + p.badge : '') + ']',
  t: (key) => '<' + key + '>',
  fmtDate: (d, o) => 'D' + d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(),
  _renderCatalogGrid: (items) => '<grid>' + items.map((i) => i.name).join(',') + '</grid>',
};
vm.createContext(sandbox);
vm.runInContext(
  [
    extract(/var _streetzimCommon = \[\];/, '_streetzimCommon'),
    extract(/function _streetzimCommonBadges\(items\)\s*\{[\s\S]*?\n\}/, '_streetzimCommonBadges'),
    extract(/function _streetzimDate\(d\)\s*\{[\s\S]*?\n\}/, '_streetzimDate'),
    extract(/function _streetzimBadgesHtml\(item\)\s*\{[\s\S]*?\n\}/, '_streetzimBadgesHtml'),
    extract(/var _STREETZIM_GROUP_OTHER = 5;/, '_STREETZIM_GROUP_OTHER'),
    extract(/function _streetzimGroupOf\(g\)\s*\{[\s\S]*?\n\}/, '_streetzimGroupOf'),
    extract(/function _renderStreetZimGroups\(grouped\)\s*\{[\s\S]*?\n\}/, '_renderStreetZimGroups'),
  ].join('\n'),
  sandbox,
);

// ── badges ──
const html = sandbox._streetzimBadgesHtml({ source: 'streetzim', badges: ['routing', 'photo_search'] });
ok('one chip per badge', (html.match(/class="ci-badge"/g) || []).length === 2);
ok('named by its key', html.includes('[streetzim_badge_routing]') && html.includes('[streetzim_badge_photo_search]'));
ok('no badges, no row', sandbox._streetzimBadgesHtml({ source: 'streetzim', badges: [] }) === '');
ok('a snapshot entry from before badges has no row', sandbox._streetzimBadgesHtml({ source: 'streetzim' }) === '');
ok('a Kiwix map has no row', sandbox._streetzimBadgesHtml({ source: 'kiwix', badges: ['routing'] }) === '');

// ── only where a map differs ──
const listing = [
  { source: 'streetzim', badges: ['routing', 'satellite', 'terrain'] },
  { source: 'streetzim', badges: ['routing', 'satellite', 'terrain'] },
  { source: 'streetzim', badges: ['routing', 'terrain'] },
  { source: 'streetzim', badges: ['routing', 'satellite', 'terrain', 'photo_search'] },
];
vm.runInContext('_streetzimCommon = _streetzimCommonBadges(globalThis.__l)', Object.assign(sandbox, { __l: listing }));
ok('the common set is what most maps carry', JSON.stringify(sandbox._streetzimCommon.sort()) === JSON.stringify(['routing', 'satellite', 'terrain']), sandbox._streetzimCommon.join());
ok('a map like the rest shows no badges', sandbox._streetzimBadgesHtml(listing[0]) === '');
ok('a map without a common badge says so', sandbox._streetzimBadgesHtml(listing[2]).includes('[streetzim_badge_no:<streetzim_badge_satellite>]'), sandbox._streetzimBadgesHtml(listing[2]));
ok('a map with a rare badge shows it', sandbox._streetzimBadgesHtml(listing[3]).includes('[streetzim_badge_photo_search]') && !sandbox._streetzimBadgesHtml(listing[3]).includes('routing'));
sandbox._streetzimCommon = [];

ok('the shared description and the size are left off a StreetZim card (the note and the button say them)', /item\.summary && item\.source !== 'streetzim'/.test(src) && /if \(item\.source === 'streetzim'\) \{\n\s*\/\/ The size is on the download button/.test(src));

// ── dates ──
ok('a build letter is not part of the date', sandbox._streetzimDate('2026-10-28b') === 'D2026-10-28' && sandbox._streetzimDate('2026-10-29') === 'D2026-10-29');
ok('no date, no text', sandbox._streetzimDate('') === '');

// ── groups ──
const maps = [
  { name: 'osm-a', group: 0 },
  { name: 'osm-b', group: 2 },
  { name: 'osm-c', group: 2 },
  { name: 'osm-test' },
  { name: 'osm-d', group: 4 },
];
const out = sandbox._renderStreetZimGroups(maps);
const heads = [...out.matchAll(/\[(streetzim_group_[a-z0-9]+)\]/g)].map((m) => m[1]);
ok('groups in the page order, other last', JSON.stringify(heads) === JSON.stringify(['streetzim_group_0', 'streetzim_group_2', 'streetzim_group_4', 'streetzim_group_other']), heads.join(','));
ok('a group keeps its maps in the order given', out.includes('<grid>osm-b,osm-c</grid>'));
ok('a group says how many', out.includes('[streetzim_group_2] <span>2</span>'));
const flat = sandbox._renderStreetZimGroups([{ name: 'osm-x' }, { name: 'osm-y' }]);
ok('no groups at all: one grid, no heading', flat === '<grid>osm-x,osm-y</grid>', flat);

// ── names in every language ──
const ids = ['routing', 'overture', 'terrain', 'satellite', 'wikidata', 'photo_search'];
const keys = ids.map((i) => 'streetzim_badge_' + i).concat(['streetzim_badge_no']).concat([0, 1, 2, 3, 4].map((i) => 'streetzim_group_' + i), ['streetzim_group_other']);
const dir = path.join(__dirname, '..', 'zimi', 'static', 'i18n');
for (const f of fs.readdirSync(dir).filter((n) => n.endsWith('.json'))) {
  const data = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const missing = keys.filter((k) => !data[k]);
  ok(f + ' names every badge and group', missing.length === 0, missing.join(','));
}

process.exit(failures ? 1 : 0);
