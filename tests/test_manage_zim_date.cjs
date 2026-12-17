// A ZIM's name without its date, one helper for every place Manage matches a file to a stem,
// reissue letter included (2026-07b).
//
// Run: node tests/test_manage_zim_date.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'manage.js'), 'utf8');
const m = src.match(/function _stripZimDate\(name\) \{[\s\S]*?\n\}/);
if (!m) throw new Error('could not extract _stripZimDate');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(m[0] + '\nthis.f = _stripZimDate;', ctx);

let failures = 0;
const eq = (got, want) => {
  const ok = got === want;
  console.log((ok ? 'PASS  ' : 'FAIL  ') + JSON.stringify(got) + (ok ? '' : ' wanted ' + JSON.stringify(want)));
  if (!ok) failures++;
};
eq(ctx.f('wikipedia_en_all_maxi_2026-07'), 'wikipedia_en_all_maxi');
eq(ctx.f('wikipedia_en_all_maxi_2026-07b'), 'wikipedia_en_all_maxi');
eq(ctx.f('osm-hawaii'), 'osm-hawaii');
eq(ctx.f('a_2026-07-08'), 'a_2026-07-08');

const leftovers = (src.match(/\/_\\d\{4\}-\\d\{2\}\$\//g) || []).length;
eq(leftovers, 0);
process.exit(failures ? 1 : 0);
