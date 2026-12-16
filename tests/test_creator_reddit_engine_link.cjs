// Settings > Creator, the subreddit engine row: "Installed" is itself the link
// to the engine's page, with no version beside it.
//
// Run: node tests/test_creator_reddit_engine_link.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const file = process.env.MANAGE_JS || path.join(__dirname, '..', 'zimi', 'static', 'manage.js');
const src = fs.readFileSync(file, 'utf8');
function extract(re, label) {
  const m = src.match(re);
  if (!m) throw new Error('could not extract ' + label);
  return m[0];
}
let failures = 0;
const ok = (label, cond) => { console.log((cond ? 'PASS  ' : 'FAIL  ') + label); if (!cond) failures++; };

const ctx = {
  tH: (k) => k,
  esc: (s) => String(s),
  escAttr: (s) => String(s).replace(/"/g, '&quot;'),
};
vm.createContext(ctx);
vm.runInContext(extract(/var _ENGINE_LINKS = \{[\s\S]*?\n\};/, 'links'), ctx);
vm.runInContext(extract(/function _engineLink\(key, version, path\) \{[\s\S]*?\n\}/, 'engineLink'), ctx);
vm.runInContext(extract(/function _creatorStateHtml\([^)]*\) \{[\s\S]*?\n\}/, 'state'), ctx);
vm.runInContext(extract(/function _creatorVersionedHtml\(versionHtml, ready\) \{[\s\S]*?\n\}/, 'versioned'), ctx);
vm.runInContext(extract(/function _creatorRedditCell\(d\) \{[\s\S]*?\n\}/, 'cell'), ctx);

const on = ctx._creatorRedditCell({ reddit_ready: true, reddit_version: 'abc1234' });
ok('Installed is the link', /<a [^>]*href="https:\/\/github\.com\/IMayBeABitShy\/ArcticZim"[^>]*><span[^>]*>creator_installed<\/span><\/a>/.test(on));
ok('no version on the row', !on.includes('abc1234'));
const off = ctx._creatorRedditCell({ reddit_ready: false });
ok('not installed is plain text', !off.includes('<a ') && off.includes('creator_not_installed'));
process.exit(failures ? 1 : 0);
