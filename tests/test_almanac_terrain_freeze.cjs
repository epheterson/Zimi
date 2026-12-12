// The ground being built keeps the HD terrain tiles it started with (almanac-terrain.js _aeTerrainFreeze): a tile that arrives in
// the middle of the build changes no height in it, and the next build, started after the first one lets go, reads it.
//
// Run: node tests/test_almanac_terrain_freeze.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(process.env.TERRAIN_SRC || path.join(__dirname, '..', 'zimi', 'static', 'almanac-terrain.js'), 'utf8');
let failures = 0;
function check(ok, what) { if (!ok) { failures++; console.log('FAIL: ' + what); } else console.log('ok: ' + what); }
const a = src.indexOf('// A ground being built reads') >= 0 ? src.indexOf('// A ground being built reads') : src.indexOf('function _aeTerrainHdCell(');
const b = src.indexOf('// size: the tile\'s pixels');
const sb = { AE_TERRAIN_HD_TILE: 2, _aeTerr: {} };
vm.createContext(sb);
vm.runInContext(src.slice(a, b), sb);

const PX = 2;
const flat = (v) => new Float32Array(PX * PX).fill(v);
const t = { hd: { z: 0, px: PX, tiles: {} } };
sb._aeTerr.moon = t;
const at = () => vm.runInContext('_aeTerrainHdCell', sb)(sb._aeTerr.moon, 45, 0);   // z 0: tiles 0/0 and 1/0 cover the two halves of the map; lon 0 sits on their seam
t.hd.tiles['0/0'] = flat(100); t.hd.tiles['1/0'] = flat(100); t.hd.tiles['0/1'] = flat(100); t.hd.tiles['1/1'] = flat(100);   // (z 0 has one row: the same seam cells)
const before = at();
check(before === 100, 'the tiles that are in give the height');

const freeze = typeof sb._aeTerrainFreeze === 'function' ? sb._aeTerrainFreeze : vm.runInContext('typeof _aeTerrainFreeze === "function" ? _aeTerrainFreeze : null', sb);
const thaw = freeze ? freeze('moon') : null;
check(!!freeze, 'a ground can hold the tiles it started with');
if (freeze) {
  t.hd.tiles['0/0'] = flat(900); t.hd.tiles['1/0'] = flat(900);   // a tile arrives mid-build
  check(at() === 100, 'a tile that arrives mid-build changes nothing in the ground being built');
  const second = freeze('moon');
  thaw();
  check(at() === 100, 'one build letting go does not thaw another\'s');
  second();
  check(at() === 900, 'after every build has let go the new tile is read (the next build has it)');
}

// A ground built before its tiles were all in: the late ones are kept aside, the heights it is stood on do not move, the ground made to take its place
// reads them ahead of everyone else, and the next build takes them in.
const call = (name) => vm.runInContext('typeof ' + name + ' === "function" ? ' + name + ' : null', sb);
const seal = call('_aeTerrainHdSeal'), commit = call('_aeTerrainHdCommit'), ahead = call('_aeTerrainAhead');
check(!!(seal && commit && ahead), 'late tiles can be kept aside, read ahead and taken in');
if (freeze && seal && commit && ahead) {
  seal('moon');
  const land = (id, v) => { (t.hd.late || t.hd.tiles)[id] = flat(v); };   // as a tile's arrival writes it
  land('0/0', 500); land('1/0', 500);
  check(at() === 900, 'a tile that lands after the ground was built moves no height under it');
  const wrap = ahead('moon');
  check(wrap(at)() === 500, 'the ground made to take its place reads the late tiles');
  check(at() === 900, '... and nothing else does while it is made');
  check(commit('moon') === 2 && at() === 500, 'taken in, they are the terrain\'s');
  seal('moon'); land('0/0', 700); land('1/0', 700);
  const next = freeze('moon');
  check(at() === 700, 'the next build to start takes the waiting tiles in');
  next();
  const busy = freeze('moon');
  seal('moon'); land('0/0', 800); land('1/0', 800);
  const other = freeze('moon');
  check(at() === 700, 'a build that starts while another is running reads what that one reads');
  busy(); other();
}

// The HD list late (the wait ran out before it came): the build starts with no tiles at all. That is a snapshot too: the
// tiles that then arrive move nothing in it or under the ground once it stands, until a build takes them in.
{
  const hdLoadAt = src.indexOf('function _aeTerrainHdLoad(');
  const hdLoadEnd = src.indexOf('\n}\n', hdLoadAt) + 2;
  vm.runInContext(src.slice(hdLoadAt, hdLoadEnd), sb);
  Object.assign(sb, { AE_TERRAIN_HD_LAYER: 'terrain/', createImageBitmap: function () {}, Promise });
  vm.runInContext('function _aeTerrainHdTile() { return Promise.resolve(new Float32Array(4).fill(300)); }', sb);
  const m = { state: 'ready' };
  sb._aeTerr.mars = m;
  const cell = () => vm.runInContext('_aeTerrainHdCell', sb)(sb._aeTerr.mars, 45, 0);
  const thawCoarse = freeze('mars');
  seal('mars');   // the build stood on before any tile came (pend.hdLate)
  vm.runInContext('_aeTerrainHdLoad', sb)('mars', 45, 0, { base: '/x/' }, 0).then(function () {
    check(cell() === null, 'tiles that come after a build began with none move nothing in it');
    thawCoarse();
    check(cell() === null, 'nor under the ground it made, once it stands');
    const next = freeze('mars');
    check(cell() === 300, 'the next build takes them in');
    next();
    process.exit(failures ? 1 : 0);
  });
}
