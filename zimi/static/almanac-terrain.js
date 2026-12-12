// ── Almanac: terrain ──
// The ground "Stand here" (almanac-stand.js) walks on. A body's large shape is real: a global height map shipped with
// Zimi (scripts/build_terrain.py: LOLA for the Moon, MOLA for Mars, Magellan for Venus, MESSENGER for Mercury, ETOPO
// 2022 for the Earth, Dawn for Ceres and Vesta, New Horizons for Pluto and Charon, HRSC for Phobos, Cassini for
// Enceladus; metres above the body's mean radius), sharpened near the viewer by the Almanac HD
// release's terrain tiles when they are installed. Below what those hold, the height is generated: craters on the
// bodies that have them, fractal hills everywhere, seeded by the place so the same spot is always the same ground.
// The bodies with no usable height map in the public domain (Titan, Io, Europa, Ganymede, Callisto) stand on their
// sphere with generated detail alone.
//
// This file is pure maths and data (tests/test_almanac_terrain.cjs runs it on its own): no DOM, no WebGL.

function _aeTerrainUrl(key) { return _almAsset('/static/earth/terrain-' + encodeURIComponent(key) + '-v2.bin'); }
var AE_TERRAIN_MAGIC = 'ZTRN', AE_TERRAIN_VERSION = 2, AE_TERRAIN_HEADER = 10;
var AE_TERRAIN_HD_TILE = 256, AE_TERRAIN_HD_OFFSET = 32768;   // build_terrain.py: red is the high byte of metres + 32768, green the low
var AE_TERRAIN_HD_LAYER = 'terrain/';
var AE_TERRAIN_OCTAVE = 2.1;                            // wavelengths of the generated detail fall by this much a step

// Every body one can stand on. km: the mean radius the height maps are measured from (and the stand scene's sphere);
// flat: the oblateness the orbit view draws (the Earth's position uses the geodetic frame); sea: heights below zero are
// water; terrain: a shipped height map exists; fbm: amplitude (m) at the longest wavelength lam[0] (km), shorter
// wavelengths shrink as (lam / lam[0])^H, ridge 0..1 folds the noise into ridges; relief: the amplitude follows how
// rough the real map is round the place; craters: the share of grid cells holding one, the biggest radius (km), and
// depth over radius.
var AE_STAND_BODIES = {
  earth: { km: 6371.0, flat: 0.00335281, terrain: true, sea: true, relief: true, fbm: { amp: 260, lam: [24, 0.002], H: 0.85, ridge: 0.65 } },
  moon: { km: 1737.4, terrain: true, fbm: { amp: 70, lam: [24, 0.002], H: 0.9, ridge: 0 }, craters: { density: 0.6, rMax: 5, depth: 0.12 } },
  mercury: { km: 2439.7, terrain: true, fbm: { amp: 110, lam: [24, 0.002], H: 0.9, ridge: 0 }, craters: { density: 0.6, rMax: 6, depth: 0.12 } },
  venus: { km: 6051.8, terrain: true, relief: true, fbm: { amp: 70, lam: [24, 0.002], H: 0.8, ridge: 0.6 } },
  mars: { km: 3396.2, flat: 0.00589, terrain: true, relief: true, fbm: { amp: 110, lam: [24, 0.002], H: 0.85, ridge: 0.2 }, craters: { density: 0.4, rMax: 6, depth: 0.1 } },
  io: { km: 1821.6, fbm: { amp: 260, lam: [24, 0.002], H: 0.9, ridge: 0.3 } },
  europa: { km: 1560.8, fbm: { amp: 25, lam: [24, 0.002], H: 0.7, ridge: 0.85 }, craters: { density: 0.06, rMax: 5, depth: 0.06 } },
  ganymede: { km: 2634.1, fbm: { amp: 120, lam: [24, 0.002], H: 0.85, ridge: 0.5 }, craters: { density: 0.4, rMax: 12, depth: 0.1 } },
  callisto: { km: 2410.3, fbm: { amp: 90, lam: [24, 0.002], H: 0.85, ridge: 0 }, craters: { density: 0.7, rMax: 12, depth: 0.12 } },
  titan: { km: 2574.7, fbm: { amp: 35, lam: [24, 0.002], H: 0.8, ridge: 0.2 } },
  pluto: { km: 1188.3, terrain: true, fbm: { amp: 170, lam: [24, 0.002], H: 0.85, ridge: 0.3 }, craters: { density: 0.25, rMax: 12, depth: 0.1 } },
  // The small worlds with a public elevation model (scripts/build_terrain.py): Dawn's Ceres and Vesta, New Horizons'
  // Charon, Mars Express's Phobos, Cassini's Enceladus.
  ceres: { km: 469.7, terrain: true, fbm: { amp: 80, lam: [12, 0.002], H: 0.9, ridge: 0 }, craters: { density: 0.6, rMax: 5, depth: 0.12 } },
  vesta: { km: 262.7, terrain: true, fbm: { amp: 90, lam: [12, 0.002], H: 0.9, ridge: 0.1 }, craters: { density: 0.6, rMax: 4, depth: 0.14 } },
  charon: { km: 606, terrain: true, fbm: { amp: 90, lam: [12, 0.002], H: 0.85, ridge: 0.3 }, craters: { density: 0.35, rMax: 6, depth: 0.1 } },
  phobos: { km: 11.1, terrain: true, fbm: { amp: 12, lam: [1.5, 0.002], H: 0.9, ridge: 0 }, craters: { density: 0.6, rMax: 0.4, depth: 0.15 } },
  enceladus: { km: 252.1, terrain: true, fbm: { amp: 30, lam: [12, 0.002], H: 0.75, ridge: 0.8 }, craters: { density: 0.3, rMax: 3, depth: 0.1 } },
  // The other solid moons: relief from the same fractal as the rest (no elevation model of their own), cratered as their faces are (Mimas's Herschel, Iapetus's old dark side,
  // Rhea and Dione's heavy craters, Tethys's Odysseus, Triton's young plains).
  mimas: { km: 198.2, fbm: { amp: 70, lam: [10, 0.002], H: 0.9, ridge: 0 }, craters: { density: 0.8, rMax: 4, depth: 0.14 } },
  tethys: { km: 531.1, fbm: { amp: 80, lam: [12, 0.002], H: 0.85, ridge: 0.2 }, craters: { density: 0.6, rMax: 8, depth: 0.12 } },
  dione: { km: 561.4, fbm: { amp: 80, lam: [12, 0.002], H: 0.85, ridge: 0.5 }, craters: { density: 0.55, rMax: 8, depth: 0.11 } },
  rhea: { km: 763.8, fbm: { amp: 90, lam: [12, 0.002], H: 0.85, ridge: 0.1 }, craters: { density: 0.7, rMax: 9, depth: 0.12 } },
  iapetus: { km: 734.5, fbm: { amp: 130, lam: [12, 0.002], H: 0.9, ridge: 0.3 }, craters: { density: 0.65, rMax: 9, depth: 0.12 } },
  triton: { km: 1353.4, fbm: { amp: 40, lam: [24, 0.002], H: 0.75, ridge: 0.4 }, craters: { density: 0.06, rMax: 6, depth: 0.06 } }
};

// ── The shipped map ──
var _aeTerr = Object.create(null);   // body -> { state: 'loading' | 'ready' | 'none', w, h, data (Int16Array, rows from the north), hd, promise }
function _aeTerrainParse(buf) {
  if (!buf || buf.byteLength < AE_TERRAIN_HEADER) return null;
  var b = new Uint8Array(buf, 0, 4), v = new DataView(buf);
  if (String.fromCharCode(b[0], b[1], b[2], b[3]) !== AE_TERRAIN_MAGIC || v.getUint8(4) !== AE_TERRAIN_VERSION) return null;
  var w = v.getUint16(6, true), h = v.getUint16(8, true);
  if (buf.byteLength !== AE_TERRAIN_HEADER + 2 * w * h) return null;
  // Two planes (scripts/build_terrain.py): the low bytes, then the high bytes, of each height's zigzag step from the one
  // before it in its row (a row's first from the first of the row above).
  var n = w * h, lo = new Uint8Array(buf, AE_TERRAIN_HEADER, n), hi = new Uint8Array(buf, AE_TERRAIN_HEADER + n, n);
  var data = new Int16Array(n);
  for (var i = 0, prev = 0; i < n; i++) {
    var z = lo[i] | (hi[i] << 8), step = (z >>> 1) ^ -(z & 1);
    prev = i % w === 0 ? (i ? data[i - w] : 0) + step : prev + step;
    data[i] = prev;
  }
  return { w: w, h: h, data: data };
}
function _aeTerrainSet(key, parsed) {
  var t = _aeTerr[key] || (_aeTerr[key] = {});
  if (parsed) { t.state = 'ready'; t.w = parsed.w; t.h = parsed.h; t.data = parsed.data; }
  else t.state = 'none';
  return t;
}
// The body's map, once: a promise of its record (state 'none' where the body has no map or it did not arrive).
function _aeTerrainLoad(key) {
  var t = _aeTerr[key];
  if (t && t.promise) return t.promise;
  t = _aeTerr[key] = t || {};
  if (!AE_STAND_BODIES[key] || !AE_STAND_BODIES[key].terrain || typeof fetch !== 'function') { _aeTerrainSet(key, null); return (t.promise = Promise.resolve(t)); }
  t.state = 'loading';
  t.promise = fetch(_aeTerrainUrl(key)).then(function (r) { if (!r.ok) throw new Error('terrain'); return r.arrayBuffer(); })
    .then(function (buf) { _aeTerrainSet(key, _aeTerrainParse(buf)); return key === 'earth' ? _aeTerrainLoadLand(t) : t; })
    .catch(function () { t.promise = null; _aeTerrainSet(key, null); return t; });   // asked for again next time
  return t.promise;
}

// ── Land and sea on the Earth ──
// The shipped map is 156 km a pixel: a coastal cell averages land with the sea and reads below zero. Where the water is
// comes from Natural Earth's 1:10 million land polygons (scripts/build_landmask.py), 8192 x 4096, stored as runs: a coast
// stands where the coast is, to a few kilometres. Lakes read as land.
var AE_TERRAIN_LAND_URL = _almAsset('/static/earth/land-v1.bin'), AE_TERRAIN_LAND_MAGIC = 'ZLND', AE_TERRAIN_COAST_M = 3, AE_TERRAIN_COAST_RISE = 0.8;   // land at least this high, reached as the land share runs from a half to this
// The runs as a bit mask (one bit a pixel, rows from the north), or null if the bytes are not this format. Read in slices (step(ms) -> done; .mask
// when done, null if the bytes were wrong): in one go it is 26 ms, and it is read as a craft is coming down to its first ground.
var AE_TERRAIN_SLICE_MS = 6;   // a slice of reading or building between two frames
function _aeTerrainLandReader(buf) {
  var bad = { mask: null, step: function () { return true; } };
  if (!buf || buf.byteLength < 10) return bad;
  var v = new DataView(buf), m = String.fromCharCode(v.getUint8(0), v.getUint8(1), v.getUint8(2), v.getUint8(3));
  if (m !== AE_TERRAIN_LAND_MAGIC || v.getUint8(4) !== 1) return bad;
  var w = v.getUint16(6, true), h = v.getUint16(8, true), bits = new Uint8Array((w * h + 7) >> 3), pos = 10, y = 0;
  var reader = { mask: null, step: function (ms) {
    var t0 = ms ? performance.now() : 0;
    for (; y < h; y++) {
      if (ms && (y & 63) === 0 && performance.now() - t0 > ms) return false;
      if (pos + 2 > buf.byteLength) return true;
      var n = v.getUint16(pos, true), x = 0;
      pos += 2;
      if (pos + n * 2 > buf.byteLength) return true;   // a run count past the end of the bytes: a truncated file, no mask
      for (var i = 0; i < n; i++, pos += 2) {
        var run = v.getUint16(pos, true);
        if (i % 2 === 1) for (var k = y * w + x, e = k + run; k < e; k++) bits[k >> 3] |= 1 << (k & 7);
        x += run;
      }
      if (x !== w) return true;
    }
    if (pos === buf.byteLength) reader.mask = { w: w, h: h, bits: bits };
    return true;
  } };
  return reader;
}
function _aeTerrainLandParse(buf) { var r = _aeTerrainLandReader(buf); r.step(0); return r.mask; }
// A slice of work's turn: just after the next frame, or after AE_SLICE_WAIT_MS if frames are coming slower than that (a slow renderer's frames are the
// wait already: one slice to each of them made a ground ten seconds in the building).
var AE_SLICE_WAIT_MS = 50;
function _aeAfterFrame(fn) {
  var done = false, go = function () { if (!done) { done = true; fn(); } };
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(function () { setTimeout(go, 0); });
  setTimeout(go, AE_SLICE_WAIT_MS);
}
// A job in slices run to its end, a slice after each frame (so a frame is never late by more than a slice).
function _aeTerrainSliced(job) {
  return new Promise(function (res, rej) {   // (a slice that throws, in a later timer, rejects: the caller carries on without the result)
    (function slice() {
      var done;
      try { done = job.step(AE_TERRAIN_SLICE_MS); } catch (e) { rej(e); return; }
      if (done) res(job); else _aeAfterFrame(slice);
    })();
  });
}
// How much of a place is land, 0 (sea) to 1 (land): bilinear between the pixels' centres.
function _aeTerrainLandAt(m, lat, lon) {
  var x = (lon + 180) / 360 * m.w - 0.5, y = (90 - lat) / 180 * m.h - 0.5, x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0;
  var ya = Math.min(m.h - 1, Math.max(0, y0)), yb = Math.min(m.h - 1, Math.max(0, y0 + 1)), xa = ((x0 % m.w) + m.w) % m.w, xb = (xa + 1) % m.w, b = m.bits;
  function at(yy, xx) { var k = yy * m.w + xx; return (b[k >> 3] >> (k & 7)) & 1; }
  return (at(ya, xa) * (1 - fx) + at(ya, xb) * fx) * (1 - fy) + (at(yb, xa) * (1 - fx) + at(yb, xb) * fx) * fy;
}
function _aeTerrainLoadLand(t) {
  return fetch(AE_TERRAIN_LAND_URL).then(function (r) { if (!r.ok) throw new Error('land'); return r.arrayBuffer(); })
    .then(function (buf) { return _aeTerrainSliced(_aeTerrainLandReader(buf)); }).then(function (r) { t.land = r.mask; return t; })
    .catch(function () { return t; });   // without it the shipped map's sign decides
}

// Metres at a place from the shipped map: bilinear, longitude wrapping, the rows clamped at the poles.
function _aeTerrainCoarse(t, lat, lon) {
  var x = (lon + 180) / 360 * t.w - 0.5, y = (90 - lat) / 180 * t.h - 0.5;
  var x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0;
  var ya = Math.min(t.h - 1, Math.max(0, y0)), yb = Math.min(t.h - 1, Math.max(0, y0 + 1));
  var xa = ((x0 % t.w) + t.w) % t.w, xb = (xa + 1) % t.w, d = t.data;
  var top = d[ya * t.w + xa] * (1 - fx) + d[ya * t.w + xb] * fx, bot = d[yb * t.w + xa] * (1 - fx) + d[yb * t.w + xb] * fx;
  return top * (1 - fy) + bot * fy;
}

// ── The Almanac HD tiles ──
// terrain/<body>/<z>/<x>/<y>.webp at the layer's deepest level, the nine round a place, fetched when someone stands
// there. Heights are read from them where they are all in; elsewhere the shipped map holds.
// A ground being built reads the tiles it started with (_aeTerrainFreeze): one that arrives in the middle of the build
// moves nothing in it, and is there for the next build.
// A ground built before its tiles were all in (a slow link) is stood on as it was built: the tiles that land after it are
// kept aside (_aeTerrainHdSeal), so the heights asked of the terrain stay the ones its mesh was made of, until a build takes
// them in: the next one to start, or the one made to take that ground's place (_aeTerrainAhead, then _aeTerrainHdCommit).
// No tiles yet (the HD list still on its way when the build began) is a snapshot too: the shipped map's heights alone
// (hd null), so tiles that land in the middle of that build move nothing in it.
function _aeTerrainFreeze(key) {
  var t = _aeTerr[key], hd = (t && t.hd) || null;
  if (!t) return function () {};
  if (hd && (!t.hdFrozen || t.hdFrozen.hd !== hd)) _aeTerrainHdCommit(key);
  var f = t.hdFrozen && t.hdFrozen.hd === hd ? t.hdFrozen : (t.hdFrozen = { hd: hd, tiles: hd ? Object.assign({}, hd.tiles) : {}, refs: 0 });
  f.refs++;
  var done = false;
  return function () {
    if (done) return;
    done = true;
    if (--f.refs <= 0 && t.hdFrozen === f) t.hdFrozen = null;
  };
}
function _aeTerrainHdSeal(key) {
  var t = _aeTerr[key], hd = t && t.hd;
  if (hd && !hd.late) hd.late = {};
  else if (t && !hd) t.hdSealed = true;   // built before any tiles: the ones that come are kept aside the same way (_aeTerrainHdLoad)
}
// The tiles kept aside become the terrain's. Returns how many there were.
function _aeTerrainHdCommit(key) {
  var hd = _aeTerr[key] && _aeTerr[key].hd, late = hd && hd.late;
  if (!late) return 0;
  hd.late = null;
  Object.assign(hd.tiles, late);
  return Object.keys(late).length;
}
// For a ground built to take a standing one's place: wraps a function so that it reads the heights as they will be once the
// tiles kept aside are in, while everything else goes on reading the heights the standing ground was made of.
function _aeTerrainAhead(key) {
  var t = _aeTerr[key], hd = t && t.hd;
  if (!hd || !hd.late) return function (fn) { return fn; };
  var view = { hd: hd, tiles: Object.assign({}, hd.tiles, hd.late), refs: 1 };
  return function (fn) {
    return function () {
      var was = t.hdFrozen;
      t.hdFrozen = view;
      try { return fn.apply(this, arguments); } finally { t.hdFrozen = was; }
    };
  };
}
function _aeTerrainHdCell(t, lat, lon) {
  var hd = t.hd;
  if (!hd || !hd.z && hd.z !== 0) return null;
  if (t.hdFrozen && t.hdFrozen.hd === null) return null;   // a build begun before any tiles reads the shipped map only
  var tiles = t.hdFrozen && t.hdFrozen.hd === hd ? t.hdFrozen.tiles : hd.tiles;
  var n = Math.pow(2, hd.z), px = hd.px || AE_TERRAIN_HD_TILE;
  var gx = (lon + 180) / 360 * 2 * n * px - 0.5, gy = (90 - lat) / 180 * n * px - 0.5;
  var x0 = Math.floor(gx), y0 = Math.floor(gy), fx = gx - x0, fy = gy - y0, cols = 2 * n * px, rows = n * px;
  function texel(ix, iy) {
    ix = ((ix % cols) + cols) % cols; iy = Math.min(rows - 1, Math.max(0, iy));
    var tile = tiles[Math.floor(ix / px) + '/' + Math.floor(iy / px)];
    return tile ? tile[(iy % px) * px + (ix % px)] : null;
  }
  var a = texel(x0, y0), b = texel(x0 + 1, y0), c = texel(x0, y0 + 1), d = texel(x0 + 1, y0 + 1);
  if (a === null || b === null || c === null || d === null) return null;
  return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy;
}
// size: the tile's pixels a side (the deepest level may be stored at its source's own size, the manifest's ``px``).
function _aeTerrainHdTile(url, size) {
  return fetch(url).then(function (r) { if (!r.ok) throw new Error('tile'); return r.blob(); })
    .then(function (blob) { return createImageBitmap(blob, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' }); })
    .then(function (bmp) {
      if (bmp.width !== size || bmp.height !== size) { if (bmp.close) bmp.close(); throw new Error('tile size'); }
      var cv = document.createElement('canvas');
      cv.width = cv.height = size;
      var g = cv.getContext('2d', { willReadFrequently: true });
      g.drawImage(bmp, 0, 0);
      if (bmp.close) bmp.close();
      var px = g.getImageData(0, 0, size, size).data, out = new Float32Array(size * size);
      for (var i = 0; i < out.length; i++) out[i] = px[4 * i] * 256 + px[4 * i + 1] - AE_TERRAIN_HD_OFFSET;
      return out;
    });
}
// base: the HD ZIM's folder; z: the layer's deepest level. Resolves when the tiles that exist are in.
// m: the layer as the HD manifest merged it ({ max, base, deep: { from, base } }), or a plain folder; the tile urls are _aeHdTileUrl's.
function _aeTerrainHdLoad(key, lat, lon, m, z) {
  var meta = Object.assign({}, typeof m === 'string' ? { base: m } : m, { layer: AE_TERRAIN_HD_LAYER + key });
  var t = _aeTerr[key];
  if (!t || t.state !== 'ready' || typeof createImageBitmap !== 'function') return Promise.resolve(false);
  var n = Math.pow(2, z), tx = Math.floor((lon + 180) / 360 * 2 * n), ty = Math.floor((90 - lat) / 180 * n), jobs = [];
  var size = meta.px || AE_TERRAIN_HD_TILE;   // the deepest level's pixels a side (hd.json ``px``, else the usual 256)
  var hd = t.hd = t.hd && t.hd.z === z && t.hd.px === size ? t.hd : { z: z, px: size, tiles: {}, late: t.hdSealed ? {} : null };
  t.hdSealed = false;
  for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) {
    var x = ((tx + dx) % (2 * n) + 2 * n) % (2 * n), y = ty + dy, id = x + '/' + y;
    if (y < 0 || y >= n || hd.tiles[id] || (hd.late && hd.late[id])) continue;
    jobs.push(_aeTerrainHdTile(typeof _aeHdTileUrl === 'function' ? _aeHdTileUrl(meta, { z: z, x: x, y: y }) : (meta.base || '') + meta.layer + '/' + z + '/' + x + '/' + y + '.webp', size).then(function (arr) { (hd.late || hd.tiles)[this] = arr; }.bind(id)).catch(function () {}));
  }
  return Promise.all(jobs).then(function () { return Object.keys(hd.tiles).length + Object.keys(hd.late || {}).length > 0; });
}

// ── Generated detail ──
// Integer hash to 0..1, and smooth value noise on the integer lattice (-1..1): the same numbers on every machine.
function _aeHash3(x, y, z, s) {
  var h = (Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) + Math.imul(z | 0, 1103515245) + Math.imul(s | 0, 1274126177)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h = Math.imul(h ^ (h >>> 16), 2246822519);
  return ((h ^ (h >>> 13)) >>> 0) / 4294967296;
}
function _aeFade(t) { return t * t * (3 - 2 * t); }
function _aeNoise3(x, y, z, s) {
  var xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), fx = _aeFade(x - xi), fy = _aeFade(y - yi), fz = _aeFade(z - zi);
  function h(a, b, c) { return _aeHash3(xi + a, yi + b, zi + c, s) * 2 - 1; }
  var x00 = h(0, 0, 0) + (h(1, 0, 0) - h(0, 0, 0)) * fx, x10 = h(0, 1, 0) + (h(1, 1, 0) - h(0, 1, 0)) * fx;
  var x01 = h(0, 0, 1) + (h(1, 0, 1) - h(0, 0, 1)) * fx, x11 = h(0, 1, 1) + (h(1, 1, 1) - h(0, 1, 1)) * fx;
  var y0 = x00 + (x10 - x00) * fy, y1 = x01 + (x11 - x01) * fy;
  return y0 + (y1 - y0) * fz;
}
// Fractal hills at a point (u: unit vector, km: the radius): amplitude falls with wavelength, the wavelengths finer
// than lodKm are left out (a mesh that cannot show them).
function _aeFbmHeight(u, km, f, lodKm, amp) {
  var px = u[0] * km, py = u[1] * km, pz = u[2] * km, lam = f.lam[0], sum = 0, k = 0;
  while (lam >= f.lam[1] && lam >= lodKm) {
    var n = _aeNoise3(px / lam, py / lam, pz / lam, 11 + k);
    if (f.ridge) n = n * (1 - f.ridge) + f.ridge * (1 - 2 * Math.abs(n));
    sum += amp * Math.pow(lam / f.lam[0], f.H) * n;
    lam /= AE_TERRAIN_OCTAVE; k++;
  }
  return sum;
}
// The same hills for the ground's shader, which draws per pixel the slope of the octaves a mesh is too coarse to hold: every octave of the fractal `f` round
// a place, as _aeFbmHeight walks them (the octave k has the seed 11 + k). A lattice point there is millions of cells from the origin, more than a shader's
// float holds, so each octave gives the place's own point as a whole cell and the part of a cell past it; the shader adds its offset from the place.
// n: octaves; cell: 3 whole numbers each; oct: x, y, z of the part and the wavelength (km); amp: metres at relief 1; rot: the body's radius times the place's
// east, north and up, as the columns of a matrix (a local offset on the unit sphere to kilometres in the lattice's axes).
var AE_GEN_OCTAVES_MAX = AE_GROUND_REF.genOctaves;   // 24 km down to 2 m in steps of AE_TERRAIN_OCTAVE
function _aeGenOctaves(b, f, lat, lon) {
  var u = _aeUnitVec(lat, lon), la = lat * Math.PI / 180, lo = lon * Math.PI / 180, km = b.km, n = 0;
  var cell = new Int32Array(3 * AE_GEN_OCTAVES_MAX), oct = new Float32Array(4 * AE_GEN_OCTAVES_MAX), amp = new Float32Array(AE_GEN_OCTAVES_MAX);
  for (var lam = f.lam[0]; lam >= f.lam[1] && n < AE_GEN_OCTAVES_MAX; lam /= AE_TERRAIN_OCTAVE, n++) {
    for (var a = 0; a < 3; a++) { var x = u[a] * km / lam, whole = Math.floor(x); cell[3 * n + a] = whole; oct[4 * n + a] = x - whole; }
    oct[4 * n + 3] = lam;
    amp[n] = b.fbm.amp * Math.pow(lam / f.lam[0], f.H);
  }
  var east = [-Math.sin(lo), Math.cos(lo), 0], north = [-Math.sin(la) * Math.cos(lo), -Math.sin(la) * Math.sin(lo), Math.cos(la)];
  return { n: n, cell: cell, oct: oct, amp: amp, ridge: f.ridge || 0, rot: east.concat(north, u).map(function (v) { return v * km; }) };
}
// Craters, one octave of sizes at a time: the octave's radius r gets a grid of cells 7 r on a side, each holding a crater
// with the body's probability, its centre in the cell's middle part, so only the point's own cell can reach it: the
// biggest crater (1.2 radii, its apron out to AE_CRATER_REACH of that: 1.8 radii) ends inside the cell's margin (0.3 of 7 radii: 2.1),
// so no crater is cut flat where its cell ends. A bowl, a raised rim, a soft apron.
var AE_CRATER_CELL = 7, AE_CRATER_REACH = 1.5, AE_CRATER_RIM = 0.3, AE_CRATER_RIM_W = 0.3, AE_CRATER_MIN_KM = 0.004;
var AE_CRATER_MARGIN = 0.3, AE_CRATER_JITTER = 0.4;   // the centre stands this far into its cell, and varies over this much of it
function _aeCraterHeight(u, km, c, lodKm) {
  var px = u[0] * km, py = u[1] * km, pz = u[2] * km, sum = 0;
  for (var k = 0, r = c.rMax; r >= AE_CRATER_MIN_KM && r * 2 >= lodKm; k++, r *= 0.5) {
    var cell = AE_CRATER_CELL * r, ix = Math.floor(px / cell), iy = Math.floor(py / cell), iz = Math.floor(pz / cell), s = 101 + k;
    if (_aeHash3(ix, iy, iz, s) > c.density) continue;
    var cx = (ix + AE_CRATER_MARGIN + AE_CRATER_JITTER * _aeHash3(ix, iy, iz, s + 50)) * cell, cy = (iy + AE_CRATER_MARGIN + AE_CRATER_JITTER * _aeHash3(ix, iy, iz, s + 51)) * cell, cz = (iz + AE_CRATER_MARGIN + AE_CRATER_JITTER * _aeHash3(ix, iy, iz, s + 52)) * cell;
    var rr = r * (0.8 + 0.4 * _aeHash3(ix, iy, iz, s + 53)), x = Math.hypot(px - cx, py - cy, pz - cz) / rr;
    if (x > AE_CRATER_REACH) continue;
    var depth = rr * c.depth * (0.6 + 0.8 * _aeHash3(ix, iy, iz, s + 54)) * 1000;   // metres
    sum += (x < 1 ? -depth * (1 - x * x) : 0) + depth * AE_CRATER_RIM * Math.exp(-Math.pow((x - 1) / AE_CRATER_RIM_W, 2));
  }
  return sum;
}
// How rough the real map is round a place: the root mean square of the height's change to the eight places one of the map's own cells away
// (metres) over AE_TERRAIN_RELIEF_SCALE. A measured map's steepness at its finest scale is what its ground does below that scale: an even
// mountainside is as broken as a jagged one, and a plateau or a plain is neither (a difference from the neighbours' mean called both smooth).
// `at(lat, lon)` reads a height (null: not known there, and so the answer); a sea's floor counts as its surface.
var AE_TERRAIN_RELIEF_SCALE = 400, AE_TERRAIN_RELIEF_MIN = 0.012, AE_TERRAIN_RELIEF_MAX = 3, AE_TERRAIN_RELIEF_MIN_COS = 0.2;
var AE_TERRAIN_RELIEF_RING = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
function _aeTerrainRough(at, sea, lat, lon, stepDeg) {
  var c = at(lat, lon), sum = 0, sx = stepDeg / Math.max(AE_TERRAIN_RELIEF_MIN_COS, Math.cos(lat * Math.PI / 180));
  if (c === null) return null;
  if (sea && c < 0) c = 0;
  for (var i = 0; i < AE_TERRAIN_RELIEF_RING.length; i++) {
    var v = at(Math.max(-90, Math.min(90, lat + AE_TERRAIN_RELIEF_RING[i][1] * stepDeg)), lon + AE_TERRAIN_RELIEF_RING[i][0] * sx);
    if (v === null) return null;
    if (sea && v < 0) v = 0;
    sum += (v - c) * (v - c);
  }
  return Math.min(AE_TERRAIN_RELIEF_MAX, Math.max(AE_TERRAIN_RELIEF_MIN, Math.sqrt(sum / AE_TERRAIN_RELIEF_RING.length) / AE_TERRAIN_RELIEF_SCALE));
}
function _aeTerrainRelief(t, lat, lon) {
  return _aeTerrainRough(function (la, lo) { return _aeTerrainCoarse(t, la, lo); }, t.sea, lat, lon, 180 / t.h);
}
// The same where Almanac HD's heights are in (null where they are not): the tiles hold every wavelength down to two of their cells, so the generated hills
// begin there (`fbm`: the body's own fractal from that wavelength down) and take their size from the tiles' own steepness. Adding the body's longest
// generated wavelengths on top of measured ground drew every range twice.
function _aeTerrainHdRelief(b, t, lat, lon) {
  var hd = t.hd, cellDeg = 180 / (Math.pow(2, hd.z) * (hd.px || AE_TERRAIN_HD_TILE));
  var rel = _aeTerrainRough(function (la, lo) { return _aeTerrainHdCell(t, la, lo); }, t.sea, lat, lon, cellDeg);
  if (rel === null) return null;
  if (!hd.fbm || hd.fbm.of !== b.fbm) hd.fbm = { of: b.fbm, lam: [Math.min(b.fbm.lam[0], 2 * cellDeg * Math.PI / 180 * b.km), b.fbm.lam[1]], H: b.fbm.H, ridge: b.fbm.ridge };
  return { rel: rel, fbm: hd.fbm };
}
// ── Titan's seas ──
// Titan's two biggest seas, from Cassini's radar: each a level liquid (methane and ethane) lying below its banks. A sea's shape is not shipped (no public
// height model of Titan exists): it is a disc of the area the surveys give, its shoreline drawn irregular as the radar shows them (rias and headlands), the
// same every time. Where it is, the ground is the liquid's flat surface (the `sea` the Earth's oceans use); the land beside it stands a metre or so over the
// liquid and joins the generated hills within a few kilometres.
// The seas themselves (name, centre in degrees north and east as landmarks-v1.json has them, area in km2, the phases of the shoreline's lobes) and the bank's
// height are the Almanac reference's constants: AE_PHEN.titanSeas and AE_PHEN.titanBankM (almanac-earth.js).
function _aeTitanSeas() { return AE_PHEN.titanSeas; }
var AE_TITAN_SHORE_WOBBLE = [[3, 0.12], [5, 0.08], [9, 0.05], [23, 0.012], [41, 0.01], [67, 0.006], [113, 0.003]];   // the shoreline's lobes: [per turn, share of the sea's radius]; the last three are the fine rias and headlands a radar image shows along a coast
var AE_TITAN_BANK_KM = 3, AE_TITAN_SHORE_STEP_KM = 0.2, AE_TITAN_SHORE_OFFSET_KM = 0.004, AE_TITAN_SHORE_REACH = 1.4;   // the bank joins the hills this far from the shore; the shore's search step; how far outside the liquid a visit stands; how far (radii) a sea is looked for
function _aeLakeRadiusKm(sea, bearing) {
  var r = Math.sqrt(sea.areaKm2 / Math.PI), w = 1;
  for (var i = 0; i < AE_TITAN_SHORE_WOBBLE.length; i++) w += AE_TITAN_SHORE_WOBBLE[i][1] * Math.sin(AE_TITAN_SHORE_WOBBLE[i][0] * bearing + sea.phase[i % sea.phase.length] * (1 + Math.floor(i / sea.phase.length) * 0.7) + i);   // (a sea's own four phases, turned again for the finer lobes)
  return r * w;
}
// A place seen from a sea's centre: its distance d (km) and bearing (radians from north).
function _aeLakeFrom(sea, lat, lon) { return _aeGreatCircle(sea.lat, sea.lon, lat, lon, AE_STAND_BODIES.titan.km); }
// How far a place is outside the nearest sea's shore, km (negative inside it); Infinity far from both.
function _aeLakeDistKm(key, lat, lon) {
  if (key !== 'titan') return Infinity;
  var best = Infinity;
  for (var i = 0; i < _aeTitanSeas().length; i++) {
    var s = _aeTitanSeas()[i], f = _aeLakeFrom(s, lat, lon);
    if (f.d > Math.sqrt(s.areaKm2 / Math.PI) * 2 * AE_TITAN_SHORE_REACH) continue;
    best = Math.min(best, f.d - _aeLakeRadiusKm(s, f.bearing));
  }
  return best;
}
// The ground a sea leaves a place with, given the generated height h and the distance dk from the shore.
function _aeLakeBank(h, dk) {
  if (dk >= AE_TITAN_BANK_KM) return h;
  var u = dk / AE_TITAN_BANK_KM; u = u * u * (3 - 2 * u);
  return AE_PHEN.titanBankM + (h - AE_PHEN.titanBankM) * u;
}
// Where a visit that starts at (lat, lon) in a sea stands instead: on its north shore, looking south across it (the way Stand faces by default at
// these latitudes); null when the place is not in a sea.
function _aeLakeShore(key, lat, lon) {
  if (!(_aeLakeDistKm(key, lat, lon) < 0)) return null;
  var host = null, hostKm = Infinity;
  _aeTitanSeas().forEach(function (s) { var f = _aeLakeFrom(s, lat, lon); if (f.d < _aeLakeRadiusKm(s, f.bearing) && f.d < hostKm) { host = s; hostKm = f.d; } });
  if (!host) return null;
  var step = AE_TITAN_SHORE_STEP_KM / AE_STAND_BODIES.titan.km * 180 / Math.PI, lo = host.lat, hi = host.lat;
  for (var n = 0; n < 5000 && _aeLakeDistKm(key, hi, host.lon) < AE_TITAN_SHORE_OFFSET_KM; n++) { lo = hi; hi += step; }
  for (var i = 0; i < 24; i++) { var mid = (lo + hi) / 2; if (_aeLakeDistKm(key, mid, host.lon) < AE_TITAN_SHORE_OFFSET_KM) lo = mid; else hi = mid; }   // (the search steps are hundreds of metres, a visit stands a few from the liquid)
  return { lat: hi, lon: host.lon };
}
// Metres above the body's mean radius at a place. lodKm: the finest wavelength the caller can show (0: all of it).
// Returns { h, sea, rel, f }: sea is true where the real map is below the water line (the height is then 0); rel and f are the generated hills' size there
// (a share of the body's amplitude) and their fractal.
function _aeTerrainHeight(key, lat, lon, lodKm) {
  var b = AE_STAND_BODIES[key], t = _aeTerr[key];
  if (!b) return { h: 0, sea: false, rel: 0 };
  var base = 0, ready = !!t && t.state === 'ready', dk = _aeLakeDistKm(key, lat, lon);
  if (dk < 0) return { h: 0, sea: true, rel: 0 };   // a sea's own level
  if (ready) {
    var hd = t.hd ? _aeTerrainHdCell(t, lat, lon) : null;
    base = hd === null ? _aeTerrainCoarse(t, lat, lon) : hd;
  }
  if (b.sea && ready) {
    var lf = t.land ? _aeTerrainLandAt(t.land, lat, lon) : (base < 0 ? 0 : 1);
    if (lf < 0.5) return { h: 0, sea: true, rel: 0 };
    if (t.land) { var ru = Math.max(0, Math.min(1, (lf - 0.5) / (AE_TERRAIN_COAST_RISE - 0.5))); base = Math.max(base, AE_TERRAIN_COAST_M) * ru * ru * (3 - 2 * ru); }   // the land rises from the water line, not in a step
  }
  var u = _aeUnitVec(lat, lon), f = b.fbm, rel = 1;
  if (b.relief && ready) {
    var fine = hd === null ? null : _aeTerrainHdRelief(b, t, lat, lon);
    if (fine) { rel = fine.rel; f = fine.fbm; } else rel = _aeTerrainRelief(t, lat, lon);
  }
  var h = base + _aeFbmHeight(u, b.km, f, lodKm || 0, b.fbm.amp * rel) +(b.craters ? _aeCraterHeight(u, b.km, b.craters, lodKm || 0) : 0);
  if (b.sea && h < 0) h = 0;
  if (dk < AE_TITAN_BANK_KM) h = _aeLakeBank(h, dk);
  return { h: h, sea: false, rel: rel, f: f };
}
// What the models code (and anything that stands something on the ground) asks: metres above the body's reference
// radius, 0 until the body's map is in (asking starts it loading).
function _aeStandHeight(key, lat, lon) {
  if (!AE_STAND_BODIES[key]) return 0;
  var t = _aeTerr[key];
  if (!t || t.state === 'loading' || !t.state) { _aeTerrainLoad(key); if (!t || t.state !== 'ready') return 0; }
  return _aeTerrainHeight(key, lat, lon, 0).h;
}

// Latitude and longitude (degrees) of the place `sRad` radians from (lat0, lon0) on the bearing theta (from north, clockwise).
function _aeDestination(lat0, lon0, sRad, theta) {
  var la0 = lat0 * Math.PI / 180, sl = Math.sin(la0), cl = Math.cos(la0), sinLat = sl * Math.cos(sRad) + cl * Math.sin(sRad) * Math.cos(theta);
  var lat = Math.asin(Math.max(-1, Math.min(1, sinLat)));
  var lon = lon0 * Math.PI / 180 + Math.atan2(Math.sin(theta) * Math.sin(sRad) * cl, Math.cos(sRad) - sl * sinLat);
  return { lat: lat * 180 / Math.PI, lon: ((lon * 180 / Math.PI + 540) % 360) - 180 };
}
// The ground at a local east/north place (metres) of a viewer standing at (lat0, lon0) on ground h0 metres up: its height
// over the viewer's foot, the body's curve included (the same z the mesh's vertices have).
function _aeTerrainLocal(key, lat0, lon0, h0, x, y, lodKm, flat) {
  var R = AE_STAND_BODIES[key].km * 1000, s = Math.hypot(x, y), sg = s / R, d = _aeDestination(lat0, lon0, sg, Math.atan2(x, y));
  return (R + _aeTerrainHeightFlat(key, d.lat, d.lon, lodKm, h0, s, flat).h + _aeTerrainExtra(flat, x, y)) * Math.cos(sg) - (R + h0);
}
// What a site adds to the ground: the third entry of `flat`, when it is a function, gives metres of height at a local place
// (east x, north y of the viewer): a site's named craters (almanac-sites-ground.js _asRelief).
function _aeTerrainExtra(flat, x, y) { return flat && flat[2] ? flat[2](x, y) : 0; }
// The height with the ground made level round a site: `flat` ([from, to] metres) gives the viewer's own height up to `from`
// from the foot (s metres off) and the real one from `to`, a smooth blend between (a lander is set down on level ground).
function _aeTerrainHeightFlat(key, lat, lon, lodKm, h0, s, flat) {
  var th = _aeTerrainHeight(key, lat, lon, lodKm);
  if (flat && !th.sea && s < flat[1]) {
    var u = Math.max(0, Math.min(1, (s - flat[0]) / (flat[1] - flat[0])));
    var w = u * u * (3 - 2 * u);
    th = { h: h0 + (th.h - h0) * w, sea: th.sea, rel: th.rel * w, f: th.f };
  }
  return th;
}

// ── The mesh ──
// A polar grid round the viewer: rings that grow geometrically from a few decimetres out to the horizon of the
// highest point the camera starts from, so the same mesh serves the view from orbit and from the ground (every ring
// is as fine as its distance asks). Built in slices (step(ms) -> done) so the flight to the place is never held up.
var AE_MESH_RINGS = 220, AE_MESH_AZ = 180, AE_MESH_S0_M = 0.45, AE_MESH_CAP_MARGIN = 1.06;
// The shortest wavelength (km) the ground holds at a place s metres from the viewer: a ring's spacing there is about 7% of s, and everything set on the
// ground (the mesh, the grass, the trees and their shade, a site's ground) asks its height with the same one, so each stands on the mesh as drawn.
var AE_TERRAIN_LOD_KM_PER_M = 0.0005;
function _aeTerrainLodKm(s) { return s * AE_TERRAIN_LOD_KM_PER_M; }
function _aeMeshCap(km, altKm) {
  var cap = Math.acos(km / (km + altKm)) * AE_MESH_CAP_MARGIN;
  return Math.min(cap, Math.PI * 0.95);
}
// A mesh vertex's share of liquid for a world whose sea has a mapped shore: 0.5 at the shore itself and a straight run to 0 and 1 over a cell either side, so the
// 0.5 line the shader cuts at follows the shoreline through a cell, not the cell's corners (a ring's spacing is about 7% of its distance s, in metres).
var AE_MESH_CELL_FRAC = 0.07;
function _aeLakeSeaShare(lat, lon, s) {
  var dk = _aeLakeDistKm('titan', lat, lon);
  return Math.max(0, Math.min(1, 0.5 - dk * 1000 / (2 * Math.max(1, s * AE_MESH_CELL_FRAC))));
}
function _aeMeshBuilder(key, lat0, lon0, capRad, flat) {
  var b = AE_STAND_BODIES[key], R = b.km * 1000, nr = AE_MESH_RINGS, na = AE_MESH_AZ, count = 1 + nr * na;
  var pos = new Float32Array(count * 3), dir = new Float32Array(count * 3), hgt = new Float32Array(count), sea = new Float32Array(count), rel = new Float32Array(count);
  var sMax = capRad * R, g = Math.pow(sMax / AE_MESH_S0_M, 1 / (nr - 1));
  var th0 = _aeTerrainHeight(key, lat0, lon0, 0), h0 = th0.h;
  var made = 0;
  function vertex(i, ring, j) {
    var theta = ring ? j / na * 2 * Math.PI : 0, s = ring ? AE_MESH_S0_M * Math.pow(g, ring - 1) : 0, sg = s / R;
    var d = ring ? _aeDestination(lat0, lon0, sg, theta) : { lat: lat0, lon: lon0 }, lat = d.lat, lon = d.lon;
    var th = _aeTerrainHeightFlat(key, lat, lon, _aeTerrainLodKm(s), h0, s, flat);
    if (flat && flat[2]) th = { h: th.h + _aeTerrainExtra(flat, s * Math.sin(theta), s * Math.cos(theta)), sea: th.sea, rel: th.rel };
    var rr = R + th.h, sin = Math.sin(sg);
    pos[3 * i] = rr * sin * Math.sin(theta);
    pos[3 * i + 1] = rr * sin * Math.cos(theta);
    pos[3 * i + 2] = rr * Math.cos(sg) - (R + h0);
    var u = _aeUnitVec(lat, ((lon + 540) % 360) - 180);
    dir[3 * i] = u[0]; dir[3 * i + 1] = u[1]; dir[3 * i + 2] = u[2];
    hgt[i] = th.h; rel[i] = th.rel; sea[i] = key === 'titan' ? _aeLakeSeaShare(lat, lon, s) : th.sea ? 1 : 0;
  }
  return {
    count: count, pos: pos, dir: dir, hgt: hgt, sea: sea, rel: rel, gen: _aeGenOctaves(b, th0.f || b.fbm, lat0, lon0), h0: h0, nr: nr, na: na, sMax: sMax,
    step: function (ms) {
      var t0 = typeof performance !== 'undefined' ? performance.now() : 0;
      if (!made) { vertex(0, 0, 0); made = 1; }
      while (made < count) {
        var ring = Math.floor((made - 1) / na) + 1, j = (made - 1) % na;
        vertex(made, ring, j); made++;
        if (j === na - 1 && ms && typeof performance !== 'undefined' && performance.now() - t0 > ms) break;
      }
      return made >= count;
    },
    finish: function () { return _aeMeshFinish(this); }
  };
}
// Triangles and smooth normals from the filled vertices, a ring at a time (step(ms) -> done; .result when done): in one go it is 30 ms.
function _aeMeshFinisher(m) {
  var nr = m.nr, na = m.na, p = m.pos, nrm = new Float32Array(m.count * 3), idx = new Uint32Array(na * 3 + (nr - 1) * na * 6), k = 0, r = 0, rg = 1;
  function at(ring, j) { return ring ? 1 + (ring - 1) * na + ((j % na) + na) % na : 0; }
  var fin = { result: null, step: function (ms) {
    var t0 = ms ? performance.now() : 0, late = function () { return ms && performance.now() - t0 > ms; };
    if (r === 0) { for (var j = 0; j < na; j++) idx[k++] = 0, idx[k++] = at(1, j + 1), idx[k++] = at(1, j); r = 1; }
    for (; r < nr; r++) {
      if (late()) return false;
      for (var q = 0; q < na; q++) {
        var a = at(r, q), b = at(r, q + 1), c = at(r + 1, q), d = at(r + 1, q + 1);
        idx[k++] = a; idx[k++] = b; idx[k++] = c; idx[k++] = b; idx[k++] = d; idx[k++] = c;
      }
    }
    for (; rg <= nr; rg++) {
      if (late()) return false;
      for (var jj = 0; jj < na; jj++) {
        var i = at(rg, jj), e = at(rg, jj + 1), w = at(rg, jj - 1), inn = rg > 1 ? at(rg - 1, jj) : 0, out = rg < nr ? at(rg + 1, jj) : i;
        var ta0 = p[3 * e] - p[3 * w], ta1 = p[3 * e + 1] - p[3 * w + 1], ta2 = p[3 * e + 2] - p[3 * w + 2];
        var tb0 = p[3 * out] - p[3 * inn], tb1 = p[3 * out + 1] - p[3 * inn + 1], tb2 = p[3 * out + 2] - p[3 * inn + 2];
        var n0 = ta1 * tb2 - ta2 * tb1, n1 = ta2 * tb0 - ta0 * tb2, n2 = ta0 * tb1 - ta1 * tb0, l = Math.hypot(n0, n1, n2) || 1;
        nrm[3 * i] = n0 / l; nrm[3 * i + 1] = n1 / l; nrm[3 * i + 2] = n2 / l;
      }
    }
    var cx = 0, cy = 0, cz = 0;
    for (var s = 1; s <= na; s++) { cx += nrm[3 * s]; cy += nrm[3 * s + 1]; cz += nrm[3 * s + 2]; }
    var cl = Math.hypot(cx, cy, cz) || 1;
    nrm[0] = cx / cl; nrm[1] = cy / cl; nrm[2] = cz / cl;
    fin.result = { nrm: nrm, idx: idx };
    return true;
  } };
  return fin;
}
function _aeMeshFinish(m) { var fin = _aeMeshFinisher(m); fin.step(0); return fin.result; }
// The height of a built mesh (its position array, local metres) at the place (x, y): the triangle of the polar grid the place falls in, as the GPU draws it.
// Far from the middle a triangle is hundreds of metres across and the terrain's own height inside it differs from the flat face by tens of metres, so what
// stands on the ground (a rover, the camera chasing it) asks this to stand on the ground that is seen. null past the last ring.
function _aeMeshHeightAt(p, x, y) {
  var nr = AE_MESH_RINGS, na = AE_MESH_AZ, s = Math.hypot(x, y);
  if (p.length !== (1 + nr * na) * 3) return null;
  var at = function (ring, j) { return ring ? 1 + (ring - 1) * na + ((j % na) + na) % na : 0; };
  var radius = function (ring) { var i = 3 * at(ring, 0); return Math.hypot(p[i], p[i + 1]); };
  if (s > radius(nr)) return null;
  var lo = 1, hi = nr;   // the first ring at or past s
  while (lo < hi) { var mid = (lo + hi) >> 1; if (radius(mid) < s) lo = mid + 1; else hi = mid; }
  var th = Math.atan2(x, y), j = Math.floor((th < 0 ? th + 2 * Math.PI : th) / (2 * Math.PI) * na);
  var tris = lo === 1 ? [[0, at(1, j + 1), at(1, j)]] : [[at(lo - 1, j), at(lo - 1, j + 1), at(lo, j)], [at(lo - 1, j + 1), at(lo, j + 1), at(lo, j)]];
  var best = null, bestMin = -Infinity;
  tris.forEach(function (t) {
    var a = 3 * t[0], b = 3 * t[1], c = 3 * t[2], den = (p[b + 1] - p[c + 1]) * (p[a] - p[c]) + (p[c] - p[b]) * (p[a + 1] - p[c + 1]);
    if (!den) return;
    var l1 = ((p[b + 1] - p[c + 1]) * (x - p[c]) + (p[c] - p[b]) * (y - p[c + 1])) / den, l2 = ((p[c + 1] - p[a + 1]) * (x - p[c]) + (p[a] - p[c]) * (y - p[c + 1])) / den, l3 = 1 - l1 - l2;
    var m = Math.min(l1, l2, l3);   // inside when every weight is >= 0; else the nearer face (a place just off a ring's true circle)
    if (m > bestMin) { bestMin = m; best = l1 * p[a + 2] + l2 * p[b + 2] + l3 * p[c + 2]; }
  });
  return best;
}
