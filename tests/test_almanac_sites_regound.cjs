// A high-resolution terrain tile arriving after a site's parts were put down (almanac-sites-ground.js): the ground under them
// moved, so the parts are set down again on the ground as it is now, the footpaths are laid again and the patch is rebuilt
// round where it was. Without a new tile nothing is touched.
//
// Run: node tests/test_almanac_sites_regound.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(process.env.GROUND_SRC || path.join(__dirname, '..', 'zimi', 'static', 'almanac-sites-ground.js'), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }
function between(from, until) { const a = src.indexOf(from); const b = src.indexOf(until, a); return a < 0 ? '' : src.slice(a, b); }

const pieces = [between('function _asHdTileCount(', '// The stand\'s terrain (a function'), between('function _asPlaceSiteParts(st) {', '\n}\n') + '\n}'].join('\n');

let tiles = {}, placedParts = 0, tracksBuilt = 0, removed = 0, disposed = 0;
const sb = {
  _aeTerr: { moon: { hd: { tiles } } },
  _asGroundAt: (st, x, y) => st.height, _asPartPlace() { placedParts++; },
  _asTracksBuild(st) { tracksBuilt++; st.tracksMesh = { parent: { remove() { removed++; } }, geometry: { dispose() { disposed++; } }, material: { dispose() { disposed++; } } }; },
  _asData: { rovers: {} }, _asWheelsGround: () => ({}), _asRoverPlace() {}, _asRoverPartsAdd() {}, _asPartAdd: () => ({ hdg: 0, size: 1 }),
  _aeRad: (d) => d,
};
vm.createContext(sb);
vm.runInContext(pieces, sb);
vm.runInContext('_asGroundTilesCheck = ' + between('function _asGroundTilesCheck(', '// The stand\'s terrain').replace(/^function _asGroundTilesCheck/, 'function'), sb);

const st = { body: 'moon', height: 0, placed: false, siteParts: {}, def: { parts: [{ m: 'flag', x: 1, y: 2 }] }, cx: 5 };
vm.runInContext('_asPlaceSiteParts', sb)(st);
check(st.placed && st.tilesKey === 0 && placedParts === 1 && tracksBuilt === 1, 'the parts are put down once on the first ground');

st.cx = 5;
sb._asGroundTilesCheck(st);
check(st.placed && st.cx === 5, 'no new tile leaves the parts and the patch alone');

tiles['5/1/1'] = 1; st.height = 176;
sb._asGroundTilesCheck(st);
check(!st.placed && st.cx === 1e9, 'a late tile has the site set down again and the patch rebuilt');
check(removed === 1 && disposed === 2 && st.tracksMesh === null, 'the footpaths made on the old ground go');
vm.runInContext('_asPlaceSiteParts', sb)(st);
check(st.placed && placedParts === 2 && st.tilesKey === 2 && tracksBuilt === 2,   // (the key: twice the tiles, one more once the drawn mesh is the ground)
 'the parts are set again on the new ground and the paths laid again');
check(Object.keys(st.siteParts).length === 1, 'the same parts, not new ones');

// The drawn ground (Stand here's mesh) becoming the visit's ground moves the heights too: the parts go down again on it.
sb._aeMeshHeightAt = () => 0.3;
st.host = { live: true, st: { groundMesh: { geometry: { getAttribute: () => ({ array: [] }) } } } };
sb._asGroundTilesCheck(st);
check(!st.placed && st.cx === 1e9, 'the drawn ground taking over has the site set down again');
process.exit(failures ? 1 : 0);
