// The download window's zone is sent only when the window itself is set (turned on, or its times): changing the upload
// cap, the upload restriction or turning the window off from a browser in another zone keeps the zone it was set in.
//
// Run: node tests/test_download_window_zone.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'manage.js'), 'utf8');
let failures = 0;
function ok(label, cond, detail) {
  console.log((cond ? 'PASS  ' : 'FAIL  ') + label + (detail ? '  ' + detail : ''));
  if (!cond) failures++;
}

const start = src.indexOf('async function _postDownloadSchedule(body)');
const zone = src.lastIndexOf('// The window is read in the zone', start);
const end = src.indexOf('\n\n', src.indexOf('function _setUploadTrickle(input)'));
if (start < 0 || zone < 0 || end < 0) throw new Error('could not find the download-schedule setters in manage.js');
const posted = [];
const inputs = { 'ms-dl-start': { value: '01:00' }, 'ms-dl-end': { value: '06:00' } };
const sandbox = {
  Intl: { DateTimeFormat: () => ({ resolvedOptions: () => ({ timeZone: 'America/Los_Angeles' }) }) },
  document: { getElementById: (id) => inputs[id] || null },
  manageFetch: (url, opts) => { posted.push(JSON.parse(opts.body)); return Promise.resolve({}); },
  _renderDownloadSchedule: () => {},
};
vm.createContext(sandbox);
vm.runInContext(src.slice(zone, end), sandbox);

(async () => {
  await sandbox._setUploadTrickle({ value: '80' });
  ok('the upload cap alone sends no zone', posted[0].upload_trickle_kb === 80 && !('tz' in posted[0]), JSON.stringify(posted[0]));
  await sandbox._setUploadRestrict(true);
  ok('the upload restriction sends no zone', !('tz' in posted[1]), JSON.stringify(posted[1]));
  await sandbox._setDownloadScheduleEnabled(false);
  ok('turning the window off sends no zone', !('tz' in posted[2]), JSON.stringify(posted[2]));
  await sandbox._setDownloadScheduleEnabled(true);
  ok('turning it on sends the setter\'s zone', posted[3].tz === 'America/Los_Angeles', JSON.stringify(posted[3]));
  await sandbox._setDownloadWindow();
  ok('setting its times sends the setter\'s zone', posted[4].tz === 'America/Los_Angeles' && posted[4].start === '01:00', JSON.stringify(posted[4]));
  process.exit(failures ? 1 : 0);
})();
