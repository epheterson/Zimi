// Moments' sky math is the Almanac's (almanac-3dmath.js _aeGmst, _aeSunUnit, _aeSunAlt, _aeGreatCircle), not a copy of its own.
// The numbers below were recorded from Moments' own versions of those functions before they were removed; the shared ones must
// give the same (to 1e-9 relative: the haversine is written without Math.pow now).
//
// Run: node tests/test_almanac_moments_skymath.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..', 'zimi', 'static');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }

const math = read('almanac-3dmath.js');
const sb = { Math, Date };
vm.createContext(sb);
vm.runInContext('var MS_PER_DAY = 86400000, JD_UNIX_EPOCH = 2440587.5, JD_J2000 = 2451545.0, DEG_TO_RAD = Math.PI / 180;', sb);
vm.runInContext(math.slice(math.indexOf('// ── The small ephemeris'), math.indexOf('// Unit vector (or scaled')), sb);
const run = (code) => vm.runInContext(code, sb);

const T = [946728000000,1558665000000,1631591750000,1709543520000,1795716000000,946684799000,1908246600000,476064000000,1345042800000,1703116800000,1814526671000,1539166210000];
const P = [[28.54,-81.38],[34.05,-118.24],[51.5,-0.12],[-33.87,151.21],[65,25],[0,0],[-77.8,166.7],[19.4,-155.3],[45,-75],[-22.9,-43.2],[89,10],[-45,-170]];
const WANT = {"gmst":[4.894961212735793,4.867911109804679,0.9130554405535414,5.246917411048898,5.858687222555228,1.744694242480319,5.880400717653265,2.28893980743914,3.3059709542324804,1.5587620463721459,1.5370274304095788,2.9934333516916003],"sunUnit":[[0.18010164163354572,-0.9024813884014726,-0.3912681206920037],[0.45914132812066566,0.8150766014673883,0.3533261588843424],[-0.9891913150830197,0.13453449816630844,0.05831818727863239],[0.9626431421310304,-0.24843683266815625,-0.1076908588595673],[-0.43071773616380504,-0.8280418008410533,-0.35892758017994725],[0.17134535264739026,-0.9039154355206956,-0.391889851302088],[0.0021488355663444427,0.9175128661174932,0.3977002929525849],[0.6701084956305876,-0.6810034089697901,-0.29527776932108457],[-0.8004640252204609,0.5499300175323101,0.23839949694739423],[-0.020307879834228007,-0.9173191781031923,-0.3976343992925187],[-0.18003243524804696,0.9025204457868017,0.39120987614763836],[-0.9560001294508643,-0.2691644442347321,-0.11668013734024517]],"sunAlt":[-4.43286960403846,3.5768472158339457,-15.40607446266714,-9.890528398322896,-30.760897584288458,-66.91571494487707,-15.907470880226073,47.85758149224618,49.1686078228932,-27.854525250442503,24.02821565417799,-36.74629801525934],"km":[9176.514773829633,13374.042229215498,11782.251615505638,15937.113307327254,11355.74384418475,9909.126041648642,3792.355141666426,7475.906283723045,3856.29142981426,9288.022380173928,13875.652986547115,17628.39480763691],"bearing":[94.14251926498122,193.65673948980327,335.69667828404545,58.36939951586663,240.9798755057817,0.17366528007067927,29.95391472722224,66.34079435205149,266.8857049749142,25.34038937877989,39.218678523969004,342.7470627218325]};

const rel = (a, e) => Math.abs(a - e) / Math.max(1e-12, Math.abs(e));
let worst = 0;
const note = (a, e) => { worst = Math.max(worst, rel(a, e)); return rel(a, e) < 1e-9; };

T.forEach((t, i) => {
  const [la, lo] = P[i], q = P[(i + 5) % 12];
  const when = new Date(t).toISOString() + ' at ' + la + ',' + lo;
  check(note(run('_aeGmst(' + t + ')'), WANT.gmst[i]), 'sidereal angle ' + when);
  const s = run('_aeSunUnit(' + t + ')');
  check(s.every((v, k) => note(v, WANT.sunUnit[i][k])), 'Sun direction ' + when);
  check(note(run('_aeSunAlt(' + t + ', ' + la + ', ' + lo + ')'), WANT.sunAlt[i]), 'Sun altitude ' + when);
  const gc = run('_aeGreatCircle(' + la + ', ' + lo + ', ' + q[0] + ', ' + q[1] + ', 6378.137)');
  check(note(gc.d, WANT.km[i]), 'distance ' + when + ' to ' + q);
  const bearing = ((gc.bearing / (Math.PI / 180)) % 360 + 360) % 360;
  check(Math.abs(bearing - WANT.bearing[i]) < 1e-7 || Math.abs(Math.abs(bearing - WANT.bearing[i]) - 360) < 1e-7, 'bearing ' + when + ' to ' + q);
});
console.log('largest relative difference from the recorded numbers: ' + worst.toExponential(2));
process.exit(failures ? 1 : 0);
