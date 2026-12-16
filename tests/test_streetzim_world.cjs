// "Download the world" in Maps: the button, its confirm and the queue it feeds.
//
// 1. The StreetZim listing carries one button for it, and an empty listing none.
// 2. Pressing it asks the server what to fetch, then confirms with the count and the total size; cancelling queues
//    nothing.
// 3. Confirming queues each map through the import call (the route a single map's button takes), with its size, and
//    says how many were queued.
// 4. Nothing left to fetch says so and asks nothing.
// 5. Every string is in every language.
//
// The queue is stubbed: no request leaves this process.
//
// Run: node tests/test_streetzim_world.cjs   (exit 0 = pass)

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

const en = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'i18n', 'en.json'), 'utf8'));
const fill = (s, p) => String(s).replace(/\{(\w+)\}/g, (_, k) => (p && k in p ? p[k] : '{' + k + '}'));

function world(selection, answer) {
  const calls = { fetched: [], posted: [], confirms: [], toasts: [], refreshed: 0 };
  const sandbox = {
    t: (k, p) => fill(en[k] || k, p),
    tH: (k, p) => fill(en[k] || k, p),
    esc: (x) => String(x),
    fmtBytes: (b) => (b / 1e9).toFixed(1) + ' GB',
    _showToast: (m) => calls.toasts.push(m),
    _appConfirm: (m, label, alt, focusCancel, detail) => { calls.confirms.push([m, label, focusCancel, detail]); return Promise.resolve(answer); },
    refreshDownloads: () => { calls.refreshed++; },
    _dlPrevAllDone: true,
    manageFetch: (url, opts) => {
      if (url === '/manage/catalog-streetzim-world') {
        calls.fetched.push(url);
        return Promise.resolve({ json: () => Promise.resolve(selection) });
      }
      calls.posted.push([url, JSON.parse(opts.body)]);
      return Promise.resolve({ json: () => Promise.resolve({ id: 'dl' + calls.posted.length }) });
    },
  };
  vm.createContext(sandbox);
  vm.runInContext(extract(/function _downloadRoute\(url\) \{[\s\S]*?\n\}\n/, '_downloadRoute'), sandbox);
  vm.runInContext(extract(/function _streetzimWorldListHtml\(sel\) \{[\s\S]*?\n\}\n/, '_streetzimWorldListHtml'), sandbox);
  vm.runInContext(extract(/async function _streetzimWorldFill\(btn\) \{[\s\S]*?\n\}\n/, '_streetzimWorldFill'), sandbox);
  vm.runInContext(extract(/async function streetzimDownloadWorld\(btn\) \{[\s\S]*?\n\}\n/, 'streetzimDownloadWorld'), sandbox);
  return { sandbox, calls };
}

const sel = {
  count: 2,
  bytes: 24e9,
  free_bytes: 120e9,
  floor_bytes: 2e9,
  items: [
    { name: 'osm-europe', download_url: 'https://archive.org/download/streetzim-europe/osm-europe-2026-11-07.zim', size_bytes: 20e9 },
    { name: 'osm-africa', download_url: 'https://archive.org/download/streetzim-africa/osm-africa-2026-11-11.zim', size_bytes: 4e9 },
  ],
};

(async () => {
  // ── the button ──
  ok('the listing carries the button', /class="ci-add-btn streetzim-world-btn" onclick="streetzimDownloadWorld\(this\)"/.test(src));
  ok('and only when there are maps listed', /if \(grouped\.length\) \{\n\s*h \+= '<button type="button" class="ci-add-btn streetzim-world-btn"/.test(src));

  // ── confirm, then queue ──
  let w = world(sel, true);
  await w.sandbox.streetzimDownloadWorld(null);
  ok('asks the server for the selection once', w.calls.fetched.length === 1);
  ok('confirms with the count and the total', w.calls.confirms.length === 1 && /2 maps, 24\.0 GB in all/.test(w.calls.confirms[0][0]), w.calls.confirms[0] && w.calls.confirms[0][0]);
  ok('the confirm button says Download', w.calls.confirms[0][1] === 'Download');
  ok('the confirm names the free space beside the total', /24\.0 GB in all.*120\.0 GB free/.test(w.calls.confirms[0][0]), w.calls.confirms[0][0]);
  ok('Cancel has the focus, not Download', w.calls.confirms[0][2] === true);
  // The Archive's maps go through the import route, as a single map's button does: /manage/download takes Kiwix's hosts only.
  ok('queues every map through the import call, with its size', w.calls.posted.length === 2
    && w.calls.posted.every(([u]) => u === '/manage/import')
    && w.calls.posted[0][1].url === sel.items[0].download_url && w.calls.posted[1][1].size_bytes === 4e9);
  ok('wakes the downloads list and says how many', w.calls.refreshed === 1 && w.calls.toasts.join() === '2 maps queued', w.calls.toasts.join());

  // ── what is coming, before and at the tap ──
  const detailSel = Object.assign({}, sel, { installed_titles: ['Asia'] });
  detailSel.items = [Object.assign({}, sel.items[0], { title: 'Europe', overlaps: ['France'] }), Object.assign({}, sel.items[1], { title: 'Africa', overlaps: [] })];
  w = world(detailSel, false);
  await w.sandbox.streetzimDownloadWorld(null);
  const d = w.calls.confirms[0][3] || '';
  ok('the confirm lists each map with its size', /Europe/.test(d) && /20\.0 GB/.test(d) && /Africa/.test(d) && /4\.0 GB/.test(d), d);
  ok('a regional map inside a continent is named', /Overlaps France/.test(d), d);
  ok('installed continents are named as skipped', /Already installed, skipped: Asia/.test(d), d);
  const btn = { querySelector: () => btn.sub, sub: { textContent: '' } };
  await w.sandbox._streetzimWorldFill(btn);
  ok('the button says what it gets before any tap', btn.sub.textContent === '2 continent maps, 24.0 GB', btn.sub.textContent);

  // ── cancel ──
  w = world(sel, false);
  await w.sandbox.streetzimDownloadWorld(null);
  ok('cancelling queues nothing', w.calls.posted.length === 0 && w.calls.refreshed === 0 && w.calls.toasts.length === 0);

  // ── does not fit ──
  w = world(Object.assign({}, sel, { free_bytes: 25e9 }), true);
  await w.sandbox.streetzimDownloadWorld(null);
  ok('a total that does not fit is said, and nothing is queued', w.calls.posted.length === 0 && w.calls.confirms.length === 1
    && /need 24\.0 GB.*only 25\.0 GB is free/.test(w.calls.confirms[0][0]) && w.calls.refreshed === 0, w.calls.confirms[0] && w.calls.confirms[0][0]);

  // ── nothing left ──
  w = world({ count: 0, bytes: 0, items: [], skipped_installed: 13 }, true);
  await w.sandbox.streetzimDownloadWorld(null);
  ok('nothing to fetch: says so, asks nothing', w.calls.confirms.length === 0 && w.calls.posted.length === 0 && w.calls.toasts[0] === en.streetzim_world_none, w.calls.toasts.join());

  // ── every language ──
  const keys = ['streetzim_world', 'streetzim_world_confirm', 'streetzim_world_nofit', 'streetzim_world_none', 'streetzim_world_queued', 'streetzim_world_sub', 'streetzim_world_have', 'streetzim_world_overlap'];
  const dir = path.join(__dirname, '..', 'zimi', 'static', 'i18n');
  for (const f of fs.readdirSync(dir).filter((n) => n.endsWith('.json'))) {
    const data = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
    const missing = keys.filter((k) => !data[k]);
    const holes = ['streetzim_world_confirm', 'streetzim_world_queued'].filter((k) => data[k] && !data[k].includes('{n}'));
    ok(f + ' has the world strings', missing.length === 0 && holes.length === 0, missing.concat(holes).join(','));
    ok(f + ' confirm carries the size and the free space', !data.streetzim_world_confirm || (data.streetzim_world_confirm.includes('{size}') && data.streetzim_world_confirm.includes('{free}')));
    ok(f + ' no-fit carries both figures', !data.streetzim_world_nofit || (data.streetzim_world_nofit.includes('{size}') && data.streetzim_world_nofit.includes('{free}')));
  }
  process.exit(failures ? 1 : 0);
})();
