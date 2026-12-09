// The installed map on the 3D Earth: its roads and place names, drawn onto the globe as the camera comes down.
//
// Fetched by almanac-earth.js (_aeMapsFrame) the first time the camera is below AE_MAPS.loadDist over the Earth, in the
// Almanac's own scope (it calls the view's helpers: _ae, _aeFocalPx, _aeLatLonVec).
//
// What it does, per frame, and what it costs:
//   - below the Earth's own sharp stop (fadeKm) it finds the point under the camera and asks which installed map holds it
//     (ZimiMapHere.lookup, the same answer every view uses; remembered, so a pan inside a map asks nothing);
//   - it wants the slippy tiles round that point at the zoom where a tile is about AE_MAPS.tilePx CSS pixels wide, reads
//     them from the map ZIM (tiles/z/x/y.pbf, Mapbox Vector Tile) in a worker, draws each as roads and names on a
//     canvas, and lays the canvas on the Earth as a patch of sphere a hair above the surface;
//   - the patches fade in over the decade above that stop, lit by the Sun and feathered at the map's edge; one tile is
//     drawn per frame, never more; over a map the camera's floor is where its deepest tile is drawn at its own size (floor).
// Where no installed map holds what is looked at and the camera rests at its floor, a quiet chip offers the map
// worth downloading; over a map there is only the credit. The map data is OpenStreetMap contributors', as the maps carry it.

var AlmanacMaps = (function () {
  var TILE_CANVAS_PX = 640;           // a tile's canvas: sharp for a tile drawn 320 CSS pixels across on a 2x screen
  var TILE_UNITS = 512;               // the drawing's own units (widths and type sizes below), scaled to the canvas
  var MAX_LOADS = 4;                  // tiles fetched at once
  var MAX_TILES = 28;                 // tiles kept on the GPU: the ring in view and the one just left
  var RING = 1;                       // tiles round the middle one (3 x 3), 2 on a wide screen
  // The capability level (capability.js ZimiCap, when it is there): which names are drawn, and how much of the GPU the tiles may hold.
  var LABEL_CLASSES = { none: [], major: ['country', 'state', 'city', 'island'] };   // 'all': every class
  function labelLevel() { return typeof ZimiCap !== 'undefined' ? ZimiCap.get('mapLabels') : 'all'; }
  function tileBudget() {   // tiles kept, canvas side, fetches at once, ring
    if (typeof ZimiCap === 'undefined') return { tiles: MAX_TILES, px: TILE_CANVAS_PX, loads: MAX_LOADS, ring: RING };
    var low = ZimiCap.get('gpuMB') <= 96, high = ZimiCap.get('gpuMB') >= 768;
    return { tiles: low ? 10 : high ? 40 : MAX_TILES, px: low ? 384 : high ? 768 : TILE_CANVAS_PX, loads: low ? 2 : MAX_LOADS, ring: RING };
  }
  var WIDE_SCREEN_PX = 1000;
  var Z_MIN = 2, Z_MAX_DEFAULT = 12;
  var MAX_COS_LAT = 0.2;
  var SURFACE_LIFT = 0.0001;          // the patches stand this far above the Earth's surface (of its radius)
  var MAX_SEG_DEG = 3;                // a patch's mesh no coarser than this
  var MAX_SEG = 14;
  var CENTRE_EVERY_MS = 120;          // the point under the camera, worked out this often at most
  var WORLD_DEG = 360;
  var LOOKUP_QUIET_MS = 350;          // a look-up waits for the camera to settle this long
  var HINT_QUIET_MS = 1200;           // the chip appears after the camera has rested this long
  var MERC_MAX_LAT = 85.0511;
  var CLASS_MIN_Z = [0, 0, 0, 0, 0, 13];   // the zoom each road class starts to be drawn (class index below)
  var ROAD_STYLE = [                  // [fill, width, casing width] in canvas px, by class index
    ['#ffb347', 6, 9], ['#ffd27f', 5, 8], ['#fff1c9', 4, 6.5], ['#ffffff', 3.2, 5], ['rgba(255,255,255,.82)', 2.2, 3.6], ['rgba(255,255,255,.6)', 1.4, 2.6]
  ];
  var CASING = 'rgba(10,14,24,.72)';
  // Place classes drawn, the zoom range each shows in and its type size in canvas px.
  var PLACE_STYLE = {
    country: { z0: 0, z1: 5, px: 24, w: 700 }, state: { z0: 4, z1: 8, px: 19, w: 500 }, city: { z0: 3, z1: 99, px: 23, w: 700 },
    town: { z0: 7, z1: 99, px: 19, w: 600 }, village: { z0: 9, z1: 99, px: 16, w: 500 }, suburb: { z0: 11, z1: 99, px: 15, w: 500 },
    hamlet: { z0: 11, z1: 99, px: 14, w: 500 }, neighbourhood: { z0: 12, z1: 99, px: 14, w: 500 }, island: { z0: 6, z1: 12, px: 17, w: 500 }
  };

  var MAX_ANISOTROPY = 4;
  // The canvas as it is, straight onto the globe: the page's colours are the screen's, so no colour-space step.
  // Lit by the Sun at the vertex's place (the night side shows no web of white roads) and feathered to nothing at the map's own edge.
  var NIGHT_SHARE = 0.16;             // how much of its colour a road keeps with the Sun far below the horizon
  var TERMINATOR_DOT = [-0.1, 0.16];  // the Sun's height (dot with the surface normal) over which a road goes from night to day
  var FEATHER_SHARE = 0.1;            // the feather at a map's edge: this share of its smaller side, at most one tile
  var PATCH_VERT = 'attribute float edge; varying vec2 vUv; varying vec3 vN; varying float vEdge; void main() { vUv = uv; vEdge = edge; vN = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
  var PATCH_FRAG = 'uniform sampler2D map; uniform float opacity; uniform vec3 sun; varying vec2 vUv; varying vec3 vN; varying float vEdge; void main() { vec4 c = texture2D(map, vUv);' +
    ' float lit = mix(' + NIGHT_SHARE + ', 1.0, smoothstep(' + TERMINATOR_DOT[0].toFixed(2) + ', ' + TERMINATOR_DOT[1].toFixed(2) + ', dot(normalize(vN), sun)));' +
    ' gl_FragColor = vec4(c.rgb * lit, c.a * opacity * vEdge); }';

  // Built when the 3D view puts it in: it reads almanac-earth.js's sizes, which this file may be loaded without.
  function css() { return (
    '.ae-maps-chip{display:flex;justify-content:center;align-items:center;gap:6px;pointer-events:none;flex:none}' +
    '.ae-maps-chip[hidden]{display:none}' +
    '@media (orientation:landscape) and (max-height:460px){.ae-bottom>.ae-maps-chip{margin-bottom:70px}}' +   // (over the foot's row, and the info corner's own line beside search when it has one: the gravity on foot)
    // With the minimap and the info corner in the band over the foot's row, the chip stands where the hint does (over the band, between the side
    // columns: almanac-earth.js .ah-band .ae-hint), and the hint gives way to it: one quiet line there at a time.
    '@media not all and (orientation:landscape) and (max-height:460px){' +
      '.ae-view.ah-band:not(.ae-go-up) .ae-bottom>.ae-maps-chip{position:absolute;left:0;right:0;margin:0 auto;bottom:calc(100% + ' + (AE_MINI_PX - 2) + 'px);max-width:calc(100% - ' + 2 * (AH_EDGE_PX + AE_HIT_PX + AH_GAP_PX) + 'px)}' +
      '.ae-view.ah-band:not(.ae-go-up) .ae-maps-chip:not([hidden])~.ae-hint{display:none}}' +
    '.ae-maps-act{min-width:0;max-width:100%}.ae-maps-act>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
    '.ae-maps-chip>*{pointer-events:auto}' +
    '.ae-maps-act{display:inline-flex;align-items:center;gap:8px;min-height:36px;padding:0 12px;border-radius:18px;border:1px solid var(--border);background:rgba(10,14,24,.78);color:var(--text2);font:inherit;font-size:12.5px;cursor:pointer}' +
    '.ae-maps-act:focus-visible{outline:2px solid var(--amber);outline-offset:2px}' +
    '@media (hover:hover){.ae-maps-act:hover{color:var(--amber)}}' +
    '.ae-maps-x{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border:0;border-radius:14px;background:rgba(10,14,24,.78);color:var(--text3);cursor:pointer;font-size:16px;line-height:1}' +
    '.ae-maps-credit{font-size:11px;color:var(--text2);padding:2px 8px;border-radius:10px;background:rgba(10,14,24,.68);text-shadow:0 0 3px rgba(0,0,0,.9)}'); }

  var S = null, THREE = null, group = null, TexClass = null;
  var tiles = {};                     // key -> { key, z, x, y, mesh, mat, tex, state: 'new'|'loading'|'ready'|'empty', used }
  var loads = 0, queue = [], drawQueue = [];
  var worker = null, workerSeq = 0, workerWait = {};
  var map = null;                     // the installed map in use: { name, main_path, bounds, world, maxz }
  var known = [];                     // installed maps seen so far (to answer a pan inside one without asking)
  var none = {};                      // cells (1 degree) known to hold no installed map -> the answer ({ offers, world })
  var asking = 0, askAt = null;
  var centre = null, centreAt = 0, lastCentreKey = '', visibleZ = -1, opacity = -1, restSince = 0;
  var chip = null, chipKey = '', dismissed = {};
  var cfgFetched = {};
  var sunUni = { value: null };       // the Sun's direction in the Earth's own frame, shared by every patch (set in frame)

  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function smooth(x) { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); }
  function cfg() { return AE_MAPS; }

  // ── where the camera is looking ──
  // The point of the Earth under the middle of the screen, in the Earth's own frame (latitude, longitude, degrees),
  // and the camera's distance to it in Earth radii. The ray along the view meets the sphere; looking past the limb it
  // is the point below the camera.
  function centreOf() {
    var cam = S.camera, inv = new THREE.Matrix4().copy(S.earth.matrixWorld).invert();
    var p = cam.position.clone().applyMatrix4(inv);
    var d = cam.getWorldDirection(new THREE.Vector3()).transformDirection(inv);
    var b = p.dot(d), c = p.lengthSq() - 1, disc = b * b - c, hit;
    if (disc >= 0 && -b - Math.sqrt(disc) > 0) hit = p.clone().addScaledVector(d, -b - Math.sqrt(disc));
    else hit = p.clone().normalize();
    var at = _aeSphereLatLon(hit.x, hit.y, hit.z, AE_EARTH_FLATTENING);
    return { lat: at.lat, lon: at.lon, h: Math.max(1e-6, p.distanceTo(hit)) };
  }

  // ── slippy tiles ──
  function tileX(lon, z) { return Math.floor((lon + 180) / WORLD_DEG * Math.pow(2, z)); }
  function mercY(lat) { var r = clamp(lat, -MERC_MAX_LAT, MERC_MAX_LAT) * Math.PI / 180; return (1 - Math.asinh(Math.tan(r)) / Math.PI) / 2; }
  function tileY(lat, z) { return Math.floor(mercY(lat) * Math.pow(2, z)); }
  function latOfY(y) { return Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI; }
  // The zoom at which a tile is about cfg().tilePx CSS pixels across, under the camera.
  function zoomFor(c) {
    var f = _aeFocalPx(), cosLat = Math.max(MAX_COS_LAT, Math.cos(c.lat * Math.PI / 180));
    return Math.round(Math.log(2 * Math.PI * cosLat * f / (cfg().tilePx * c.h)) / Math.LN2);
  }
  function ring() { return Math.max(_ae.w || 0, _ae.h || 0) > WIDE_SCREEN_PX ? RING + 1 : RING; }
  function wanted(z, c) {
    var n = Math.pow(2, z), cx = tileX(c.lon, z), cy = tileY(c.lat, z), r = ring(), out = [];
    for (var dy = -r; dy <= r; dy++) {
      var y = cy + dy;
      if (y < 0 || y >= n) continue;
      for (var dx = -r; dx <= r; dx++) out.push({ z: z, x: ((cx + dx) % n + n) % n, y: y, d: Math.abs(dx) + Math.abs(dy) });
    }
    return out.sort(function (a, b) { return a.d - b.d; });
  }
  function keyOf(z, x, y) { return map.name + '/' + z + '/' + x + '/' + y; }

  // The map's edge: a country map ends in a straight cut, so its roads fade over the last tile (or a tenth of the map's smaller side).
  function featherDeg(tileSpan) {
    var b = map && map.bounds;
    return b && b.length === 4 ? Math.min(tileSpan, FEATHER_SHARE * Math.min(Math.abs(b[2] - b[0]), Math.abs(b[3] - b[1]))) : 0;
  }
  function edgeShare(lat, lon, feather) {
    var b = map && map.bounds;
    if (!b || b.length !== 4 || !(feather > 0) || map.world) return 1;
    var dLon = Math.min(lon - b[0], b[2] - lon), dLat = Math.min(lat - b[1], b[3] - lat);
    return smooth(Math.min(dLon, dLat) / feather);
  }

  // A tile's patch of sphere: columns even in longitude, rows even in the web map's y (so the picture is not bent).
  function geometry(z, x, y) {
    var n = Math.pow(2, z), span = WORLD_DEG / n, seg = clamp(Math.ceil(span / MAX_SEG_DEG), 2, MAX_SEG), lon0 = -180 + x * span;
    var pos = [], uv = [], edge = [], idx = [], r = 1 + SURFACE_LIFT, feather = featherDeg(span);
    for (var i = 0; i <= seg; i++) {
      var lat = latOfY((y + i / seg) / n);
      for (var j = 0; j <= seg; j++) {
        var lon = lon0 + span * j / seg, v = _aeLatLonVec(lat, lon, AE_EARTH_FLATTENING);
        pos.push(v[0] * r, v[1] * r, v[2] * r);
        uv.push(j / seg, 1 - i / seg);
        edge.push(edgeShare(lat, lon, feather));
      }
    }
    for (i = 0; i < seg; i++) {
      for (j = 0; j < seg; j++) {
        var a = i * (seg + 1) + j, b = a + seg + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    var g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
    g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(uv), 2));
    g.setAttribute('edge', new THREE.BufferAttribute(new Float32Array(edge), 1));
    g.setIndex(idx);
    return g;
  }

  // ── the worker: bytes of a tile in, roads and names out ──
  function workerMain() {
    var ROAD_CLASS = { motorway: 0, trunk: 0, motorway_link: 1, trunk_link: 1, primary: 1, primary_link: 1, secondary: 2, secondary_link: 2, tertiary: 3, tertiary_link: 3, minor: 4, street: 4, residential: 4, unclassified: 4, living_street: 4, road: 4, service: 5, track: 5, path: 5, pedestrian: 5 };
    function reader(u8) {
      var p = 0, end = u8.length;
      var r = {
        more: function () { return p < end; },
        varint: function () { var out = 0, shift = 0, b; do { b = u8[p++]; out += (b & 0x7f) * Math.pow(2, shift); shift += 7; } while (b >= 0x80); return out; },
        skip: function (wire) { if (wire === 0) r.varint(); else if (wire === 2) p += r.varint(); else if (wire === 1) p += 8; else if (wire === 5) p += 4; else throw new Error('wire'); },
        bytes: function () { var n = r.varint(), s = p; p += n; return u8.subarray(s, s + n); },
        str: function () { return new TextDecoder().decode(r.bytes()); }
      };
      return r;
    }
    function packed(u8) { var r = reader(u8), out = []; while (r.more()) out.push(r.varint()); return out; }
    function zig(n) { return (n % 2 ? -(n + 1) : n) / 2; }
    function value(u8) {
      var r = reader(u8), out = null;
      while (r.more()) {
        var key = r.varint(), f = key >> 3, w = key & 7;
        if (f === 1) out = r.str(); else if (f === 4 || f === 5) out = r.varint(); else if (f === 6) out = zig(r.varint()); else r.skip(w);
      }
      return out;
    }
    function layerOf(u8) {
      var r = reader(u8), L = { name: '', keys: [], values: [], features: [], extent: 4096 };
      while (r.more()) {
        var key = r.varint(), f = key >> 3, w = key & 7;
        if (f === 1) L.name = r.str(); else if (f === 2) L.features.push(r.bytes()); else if (f === 3) L.keys.push(r.str());
        else if (f === 4) L.values.push(value(r.bytes())); else if (f === 5) L.extent = r.varint(); else r.skip(w);
      }
      return L;
    }
    function featureOf(u8, L) {
      var r = reader(u8), F = { tags: {}, type: 0, geom: [] };
      while (r.more()) {
        var key = r.varint(), f = key >> 3, w = key & 7;
        if (f === 2) { var t = packed(r.bytes()); for (var i = 0; i + 1 < t.length; i += 2) F.tags[L.keys[t[i]]] = L.values[t[i + 1]]; }
        else if (f === 3) F.type = r.varint(); else if (f === 4) F.geom = packed(r.bytes()); else r.skip(w);
      }
      return F;
    }
    // A feature's lines or point as arrays of [x, y, x, y ...] in 0..1 of the tile.
    function paths(geom, extent) {
      var out = [], cur = null, x = 0, y = 0, i = 0;
      while (i < geom.length) {
        var cmd = geom[i] & 7, count = geom[i] >> 3;
        i++;
        if (cmd === 7) continue;
        for (var k = 0; k < count; k++) {
          x += zig(geom[i++]); y += zig(geom[i++]);
          if (cmd === 1) { cur = []; out.push(cur); }
          if (cur) cur.push(x / extent, y / extent);
        }
      }
      return out;
    }
    function decode(u8, lang) {
      var roads = [], places = [], r = reader(u8);
      while (r.more()) {
        var key = r.varint(), f = key >> 3, w = key & 7;
        if (f !== 3) { r.skip(w); continue; }
        var L = layerOf(r.bytes());
        if (L.name !== 'transportation' && L.name !== 'place') continue;
        L.features.forEach(function (fb) {
          var F = featureOf(fb, L);
          if (L.name === 'transportation') {
            var c = ROAD_CLASS[F.tags['class']];
            if (c === undefined || F.type !== 2 || F.tags.brunnel === 'tunnel') return;
            paths(F.geom, L.extent).forEach(function (p) { if (p.length >= 4) roads.push([c, p]); });
          } else if (F.type === 1) {
            var name = F.tags['name:' + lang] || F.tags.name_en || F.tags['name:en'] || F.tags.name || F.tags['name:latin'] || F.tags.name_int, pt = paths(F.geom, L.extent)[0];
            if (name && pt) places.push([name, F.tags['class'] || '', typeof F.tags.rank === 'number' ? F.tags.rank : 99, pt[0], pt[1]]);
          }
        });
      }
      return { roads: roads, places: places };
    }
    function gunzip(buf) {
      var u8 = new Uint8Array(buf);
      if (u8[0] !== 0x1f || u8[1] !== 0x8b) return Promise.resolve(u8);
      if (typeof DecompressionStream !== 'function') return Promise.reject(new Error('gzip'));
      var ds = new DecompressionStream('gzip');
      return new Response(new Blob([u8]).stream().pipeThrough(ds)).arrayBuffer().then(function (b) { return new Uint8Array(b); });
    }
    self.onmessage = function (e) {
      var m = e.data;
      gunzip(m.buf).then(function (u8) { self.postMessage({ id: m.id, tile: decode(u8, m.lang) }); }, function () { self.postMessage({ id: m.id, error: true }); });
    };
  }
  function getWorker() {
    if (worker) return worker;
    try {
      var url = URL.createObjectURL(new Blob(['(' + workerMain.toString() + ')()'], { type: 'text/javascript' }));
      worker = new Worker(url);
      worker.onmessage = function (e) {
        var w = workerWait[e.data.id];
        delete workerWait[e.data.id];
        if (w) w(e.data.error ? null : e.data.tile);
      };
      // A dead worker answers nothing: every tile waiting on it is told "no data" so its load slot is given back.
      worker.onerror = function () {
        worker = null;
        URL.revokeObjectURL(url);
        var waiting = workerWait;
        workerWait = {};
        Object.keys(waiting).forEach(function (id) { waiting[id](null); });
      };
    } catch (err) { worker = null; }
    return worker;
  }
  function decodeInWorker(buf) {
    var w = getWorker();
    if (!w) return Promise.resolve(null);
    return new Promise(function (resolve) {
      var id = ++workerSeq;
      workerWait[id] = resolve;
      w.postMessage({ id: id, buf: buf, lang: (document.documentElement.lang || 'en').slice(0, 2) }, [buf]);
    });
  }

  // ── a tile on the globe ──
  function tileUrl(m, z, x, y) { return '/w/' + encodeURIComponent(m.name) + '/tiles/' + z + '/' + x + '/' + y + '.pbf'; }
  function want(t) {
    if (t.state !== 'new') return;
    t.state = 'queued';
    queue.push(t);
  }
  function pump() {
    while (loads < tileBudget().loads && queue.length) {
      var t = queue.shift(), m = t.map;
      if (m !== map || !t.live) { t.state = 'new'; continue; }
      t.state = 'loading';
      loads++;
      load(t, m);
    }
  }
  function load(t, m) {
    fetch(tileUrl(m, t.z, t.x, t.y)).then(function (r) { return r.ok ? r.arrayBuffer() : null; }).then(function (buf) {
      return buf ? decodeInWorker(buf) : null;
    }).then(function (data) {
      loads--;
      if (m !== map) { t.state = 'new'; return; }
      t.data = data;
      t.places = data ? data.places : null;
      t.state = data && (data.roads.length || data.places.length) ? 'drawn' : 'empty';
      if (t.state === 'drawn') drawQueue.push(t);
      _aeRedraw();
    }).catch(function () { loads--; t.state = 'empty'; });
  }
  // The roads and names of one tile, on a canvas.
  function paint(t) {
    var px = tileBudget().px;
    if (typeof ZimiCap !== 'undefined' && !ZimiCap.gpuTrack('maps:' + t.key, px * px * 4 * 1.34)) { t.state = 'empty'; t.data = null; return; }   // over the memory budget: no patch
    var cv = document.createElement('canvas');
    cv.width = cv.height = px;
    var ctx = cv.getContext('2d'), S2 = TILE_UNITS, d = t.data;
    ctx.scale(px / TILE_UNITS, px / TILE_UNITS);
    ctx.lineCap = ctx.lineJoin = 'round';
    var byClass = [[], [], [], [], [], []];
    d.roads.forEach(function (r) { if (t.z >= CLASS_MIN_Z[r[0]]) byClass[r[0]].push(r[1]); });
    var trace = function (list) {
      ctx.beginPath();
      list.forEach(function (p) {
        ctx.moveTo(p[0] * S2, p[1] * S2);
        for (var i = 2; i < p.length; i += 2) ctx.lineTo(p[i] * S2, p[i + 1] * S2);
      });
    };
    for (var pass = 0; pass < 2; pass++) {
      for (var c = byClass.length - 1; c >= 0; c--) {
        if (!byClass[c].length) continue;
        trace(byClass[c]);
        ctx.strokeStyle = pass ? ROAD_STYLE[c][0] : CASING;
        ctx.lineWidth = ROAD_STYLE[c][pass ? 1 : 2];
        ctx.stroke();
      }
    }
    if (!TexClass) TexClass = _aeTextureClass(THREE);
    var tex = new TexClass(cv);   // the build exports no CanvasTexture, Texture or MeshBasicMaterial
    tex.needsUpdate = true;
    tex.anisotropy = MAX_ANISOTROPY;
    t.tex = tex;
    t.mat = new THREE.ShaderMaterial({ uniforms: { map: { value: tex }, opacity: { value: Math.max(0, opacity) }, sun: sunUni }, vertexShader: PATCH_VERT, fragmentShader: PATCH_FRAG,
      transparent: true, depthWrite: false, side: AE_THREE_DOUBLE_SIDE, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    t.mesh = new THREE.Mesh(geometry(t.z, t.x, t.y), t.mat);
    t.mesh.renderOrder = 5;
    t.mesh.visible = false;
    group.add(t.mesh);
    t.state = 'ready';
    t.data = null;
  }
  function free(t) {
    t.places = null;
    if (typeof ZimiCap !== 'undefined') ZimiCap.gpuFree('maps:' + t.key);
    if (t.mesh) { group.remove(t.mesh); t.mesh.geometry.dispose(); t.mat.dispose(); t.tex.dispose(); }
    t.mesh = t.mat = t.tex = null;
    t.live = false;
    delete tiles[t.key];
  }
  function trim() {
    var ready = Object.keys(tiles).map(function (k) { return tiles[k]; }).filter(function (t) { return t.mesh; });
    var keep = tileBudget().tiles;
    if (ready.length <= keep) return;
    ready.sort(function (a, b) { return a.used - b.used; });
    for (var i = 0; i < ready.length - keep; i++) if (ready[i].used !== _ae.drawFrame) free(ready[i]);
  }
  function getTile(z, x, y) {
    var k = keyOf(z, x, y), t = tiles[k];
    if (!t) t = tiles[k] = { key: k, z: z, x: x, y: y, map: map, state: 'new', live: true, used: 0 };
    return t;
  }

  // ── which map ──
  function inBox(b, lat, lon) {
    if (!b || b.length !== 4) return false;
    return lat >= b[1] && lat <= b[3] && (b[0] <= b[2] ? lon >= b[0] && lon <= b[2] : lon >= b[0] || lon <= b[2]);
  }
  function cellOf(lat, lon) { return Math.floor(lat) + ',' + Math.floor(lon); }
  // The installed map under (lat, lon) if known, null if known to be none, undefined while it has to be asked.
  function mapAt(lat, lon) {
    for (var i = 0; i < known.length; i++) if (inBox(known[i].bounds, lat, lon)) return known[i];
    return none[cellOf(lat, lon)] ? null : undefined;
  }
  function ask(lat, lon) {
    var k = cellOf(lat, lon);
    if (asking || !window.ZimiMapHere) return;
    asking = 1;
    askAt = k;
    ZimiMapHere.lookup(lat, lon).then(function (a) {
      asking = 0;
      if (!a) return;
      var best = (a.installed || []).filter(function (m) { return !m.world; })[0] || (a.installed || [])[0];
      if (best) { if (!known.some(function (m) { return m.name === best.name; })) known.push(best); }
      else none[k] = { offers: a.offers || [], world: a.world || [], answer: a };
      _aeRedraw();
    });
  }
  // The installed map under the camera this moment (null: known to be none, undefined: not answered yet).
  function here() { var c = centreOf(); return mapAt(c.lat, c.lon); }
  // Whether the Earth's one map should give way here: over an installed map, and while that is still being asked (a
  // camera coming down is not thrown back out for the moment the answer takes).
  function under() { return !!S && here() !== null; }
  function maxZoomOf(m) {
    if (m.maxz) return m.maxz;
    m.maxz = Z_MAX_DEFAULT;
    if (!cfgFetched[m.name]) {
      cfgFetched[m.name] = 1;
      fetch('/w/' + encodeURIComponent(m.name) + '/content/config.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        var z = j && (j.maxzoom || j.maxZoom || j.max_zoom || (j.tiles && j.tiles.maxzoom));
        if (z > 0 && z < 24) m.maxz = Math.floor(z);
      }).catch(function () {});
    }
    return m.maxz;
  }

  // ── the names: upright text over the globe, one spot each, however the globe is tilted ──
  var NAME_PX = { country: 15, state: 13, city: 15, town: 13, island: 12, village: 12, suburb: 11.5, hamlet: 11, neighbourhood: 11 };
  var NAME_PRIORITY = ['city', 'town', 'island', 'village', 'suburb', 'hamlet', 'neighbourhood', 'state', 'country'];   // who keeps a spot
  var NAME_MAX = 44, NAME_MARGIN = 5, NAME_DOT_PX = 8, NAME_CHAR_PX = 0.56;
  var layer = null, spans = {}, nameMeasure = null, groundList = [];   // groundList: the tiles of the ground's last picture
  function nameLayer() {
    if (layer) return layer;
    var anchor = document.getElementById('ae-lbl-place');
    if (!anchor || !anchor.parentNode) return null;
    _aeCss('ae-maps-names-style', '.ae-maps-names{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none;z-index:1}' +
      '.ae-maps-name{position:absolute;left:0;top:0;white-space:nowrap;font:600 12px -apple-system,system-ui,"Segoe UI",Roboto,sans-serif;color:#fff;' +
      'text-shadow:0 0 3px rgba(8,12,20,.95),0 0 3px rgba(8,12,20,.95),0 1px 5px rgba(8,12,20,.9);will-change:transform}' +
      '.ae-maps-name.dot::before{content:"";display:inline-block;width:5px;height:5px;border-radius:50%;background:#fff;margin-inline-end:4px;vertical-align:middle;box-shadow:0 0 0 1.5px rgba(8,12,20,.85)}');
    layer = document.createElement('div');
    layer.className = 'ae-maps-names';
    layer.setAttribute('aria-hidden', 'true');
    var labels = anchor.closest ? anchor.closest('.ae-labels') : null;   // (beside the labels, not in them: a ground hides that box, and its names are drawn there)
    (labels && labels.parentNode || anchor.parentNode).appendChild(layer);
    return layer;
  }
  function nameWidth(text, px) {
    if (!nameMeasure) nameMeasure = document.createElement('canvas').getContext('2d');
    nameMeasure.font = '600 ' + px + 'px -apple-system,system-ui,sans-serif';
    return nameMeasure.measureText(text).width + NAME_DOT_PX;
  }
  // The names of the tiles in view, nearest to the screen's middle first among equals of one kind; those that would
  // run into one already placed, or off the screen, are left out.
  // Over the globe (no `ground`): the tiles shown, a place's spot read off the sphere. On a ground (Stand here's, a site's): `ground` is
  // { tiles, locate(lat, lon) } and a place's spot is where the ground's own camera sees it standing on the terrain.
  function globeSpot(lat, lon) {
    var v = _aeLatLonVec(lat, lon, AE_EARTH_FLATTENING);
    var a = _aeXyz(new THREE.Vector3(v[0], v[1], v[2]).applyMatrix4(S.earth.matrixWorld));
    return _aeFacing(a) ? _aeProject(a) : null;
  }
  function shownTiles() {
    return Object.keys(tiles).map(function (k) { return tiles[k]; }).filter(function (t) { return t.mesh && t.mesh.visible; });
  }
  // Where a name may not go, in the view's own pixels: below the top of the bottom bar, and over the picked place's ring and label (its mark stands a label's gap to the side).
  var SPOT_GAP_PX = 22;
  function clearBands() {
    var view = _ae.el && _ae.el.getBoundingClientRect(), lbl = document.getElementById('ae-lbl-place');
    var out = { bottom: _ae.h, spot: null };
    if (!view) return out;
    Array.prototype.forEach.call(document.querySelectorAll('.ae-bottom .ae-row'), function (row) {   // (the bar is its rows: the element itself may reach the top of a wide view)
      if (row.offsetHeight) out.bottom = Math.min(out.bottom, row.getBoundingClientRect().top - view.top);
    });
    if (lbl && !lbl.hidden) {
      var r = lbl.getBoundingClientRect();
      out.spot = [r.left - view.left - SPOT_GAP_PX, r.top - view.top - NAME_MARGIN, r.right - view.left + SPOT_GAP_PX, r.bottom - view.top + NAME_MARGIN];
    }
    return out;
  }
  function placeNames(on, ground) {
    var el = nameLayer(), op = ground ? 1 : Math.max(0, opacity);
    if (!el) return;
    el.style.opacity = on ? String(op) : '0';
    if (!on || op <= 0) { for (var k0 in spans) spans[k0].hidden = true; return; }
    var lv = labelLevel();
    if (lv === 'none') { for (var k1 in spans) spans[k1].hidden = true; return; }   // roads only
    var cand = [], n, W = _ae.w, H = _ae.h, cx = W / 2, cy = H / 2, spot = ground ? ground.locate : globeSpot;
    (ground ? ground.tiles : shownTiles()).forEach(function (t) {
      if (!t.places) return;
      n = Math.pow(2, t.z);
      t.places.forEach(function (p) {
        var st = PLACE_STYLE[p[1]];
        if (!st || (LABEL_CLASSES[lv] && LABEL_CLASSES[lv].indexOf(p[1]) < 0) || t.z < st.z0 || t.z > st.z1 || p[3] < 0 || p[3] >= 1 || p[4] < 0 || p[4] >= 1) return;
        var sc = spot(latOfY((t.y + p[4]) / n), -WORLD_DEG / 2 + (t.x + p[3]) / n * WORLD_DEG);
        if (!sc || sc.x < 0 || sc.y < 0 || sc.x > W || sc.y > H) return;
        cand.push({ id: t.key + '|' + p[0] + '|' + p[3].toFixed(3), name: p[0], cls: p[1], rank: p[2], x: sc.x, y: sc.y, d: Math.abs(sc.x - cx) + Math.abs(sc.y - cy) });
      });
    });
    cand.sort(function (a, b) { return NAME_PRIORITY.indexOf(a.cls) - NAME_PRIORITY.indexOf(b.cls) || a.rank - b.rank || a.d - b.d; });
    var boxes = [], used = {}, shown = 0, free = clearBands();
    if (free.spot) boxes.push(free.spot);   // the picked place's own ring and name: nothing is written over them
    for (var i = 0; i < cand.length && shown < NAME_MAX; i++) {
      var c = cand[i], px = NAME_PX[c.cls] || 12, dot = c.cls !== 'country' && c.cls !== 'state' && c.cls !== 'island';
      var w2 = nameWidth(c.name, px), h2 = px * 1.25, left = c.x - (dot ? NAME_DOT_PX / 2 : w2 / 2);
      if (left < 2 || left + w2 > W - 2 || c.y + h2 / 2 > free.bottom) continue;
      var box = [left - NAME_MARGIN, c.y - h2 / 2 - NAME_MARGIN, left + w2 + NAME_MARGIN, c.y + h2 / 2 + NAME_MARGIN];
      if (boxes.some(function (b) { return box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1]; })) continue;
      boxes.push(box);
      shown++;
      var sp = spans[c.id];
      if (!sp) {
        sp = spans[c.id] = document.createElement('span');
        sp.className = 'ae-maps-name' + (dot ? ' dot' : '');
        sp.style.fontSize = px + 'px';
        sp.textContent = c.name;
        el.appendChild(sp);
      }
      sp.hidden = false;
      sp.style.transform = 'translate(' + Math.round(left) + 'px,' + Math.round(c.y - h2 / 2) + 'px)';
      used[c.id] = true;
    }
    for (var id in spans) {
      if (used[id]) continue;
      // Gone for good when its tile is, hidden while it merely has no room.
      var gone = !tiles[id.split('|')[0]];
      if (gone) { spans[id].remove(); delete spans[id]; } else spans[id].hidden = true;
    }
  }

  // ── the ground's map strips ──
  // The tiles the ground (Stand here, a craft's, a site's) draws into its local picture: every tile of one level that touches a window of latitude
  // and longitude, asked for, loaded and painted here as for the globe, and handed back with the rows the picture needs (a tile's south and north
  // latitude; its canvas is Mercator between them). The window is { lat0, lat1, lon0, lon1 } in degrees (a longitude may run past the map's edge);
  // `px` is how many picture pixels its height fills. The same canvases the globe's patches show: no second copy.
  function groundZoom(win, px, m) {
    var budget = tileBudget(), latC = (win.lat0 + win.lat1) / 2;
    // a tile's canvas is no sharper than its own pixels: the level where a tile's latitude span fills no more picture pixels than the canvas has
    var fit = Math.log(WORLD_DEG * Math.max(MAX_COS_LAT, Math.cos(latC * Math.PI / 180)) * px / (Math.max(1e-6, win.lat1 - win.lat0) * budget.px)) / Math.LN2;
    var z = clamp(Math.ceil(fit), Z_MIN, maxZoomOf(m));
    while (z > Z_MIN && groundCount(win, z) > budget.tiles) z--;   // never more tiles than are kept
    return z;
  }
  function groundCount(win, z) {
    var n = Math.pow(2, z);
    return (Math.floor((win.lon1 + 180) / WORLD_DEG * n) - Math.floor((win.lon0 + 180) / WORLD_DEG * n) + 1) * (tileY(win.lat0, z) - tileY(win.lat1, z) + 1);
  }
  function groundTiles(Sx, win, px) {
    S = Sx; THREE = S.THREE;
    var out = { tiles: [], map: null, busy: false }, lat = (win.lat0 + win.lat1) / 2, lon = (win.lon0 + win.lon1) / 2;
    groundList = [];
    var held = mapAt(lat, lon);
    if (held === undefined) { ask(lat, lon); out.busy = true; return out; }
    if (held === null) return out;
    if (held !== map) { map = held; for (var k in tiles) free(tiles[k]); visibleZ = -1; queue = []; drawQueue = []; }
    if (!group) { group = new THREE.Group(); group.renderOrder = 5; group.visible = false; S.earth.add(group); }
    _ae.drawFrame = (_ae.drawFrame || 0) + 1;
    var z = groundZoom(win, px, map), n = Math.pow(2, z);
    var x0 = Math.floor((win.lon0 + 180) / WORLD_DEG * n), x1 = Math.min(Math.floor((win.lon1 + 180) / WORLD_DEG * n), x0 + n - 1), y0 = tileY(win.lat1, z), y1 = tileY(win.lat0, z);
    for (var y = y0; y <= y1; y++) {
      for (var x = x0; x <= x1; x++) {
        var wx = ((x % n) + n) % n, t = getTile(z, wx, y);
        want(t);
        t.used = _ae.drawFrame;
        if (t.state === 'ready') { groundList.push(t); out.tiles.push({ z: z, x: wx, y: y, tex: t.tex, latN: latOfY(y / n), latS: latOfY((y + 1) / n) }); }
        else if (t.state !== 'empty') out.busy = true;
      }
    }
    if (drawQueue.length) { var next = drawQueue.shift(); if (tiles[next.key] === next) { paint(next); trim(); } out.busy = true; }
    pump();
    out.map = map;
    if (queue.length || loads) out.busy = true;
    return out;
  }

  // The names of the tiles the ground drew last, each at the spot `locate(lat, lon)` gives (the ground's camera's, on the terrain); null puts them away.
  function groundNames(locate) {
    if (!layer && !locate) return;
    placeNames(!!locate && groundList.length > 0, { tiles: groundList, locate: locate });
  }

  // ── the chip ──
  function chipEl() {
    if (chip) return chip;
    var bottom = document.querySelector('.ae-bottom');
    if (!bottom) return null;
    _aeCss('ae-maps-style', css());
    chip = document.createElement('div');
    chip.className = 'ae-maps-chip';
    chip.id = 'ae-maps-chip';
    chip.hidden = true;
    bottom.insertBefore(chip, bottom.firstChild);
    chip.onclick = function (e) {
      var x = e.target.closest && e.target.closest('.ae-maps-x');
      if (x) { dismissed[chipKey] = true; chip.hidden = true; return; }
      var act = e.target.closest && e.target.closest('.ae-maps-act');
      if (act && centre) ZimiMapHere.go(centre.lat, centre.lon, '');
    };
    return chip;
  }
  // One quiet chip with one meaning: what would let the camera go lower. Where no installed map holds the view and the
  // camera rests at its floor, the map to get (name, size, the download mark). Over an installed map there is no chip,
  // only the map data's credit while its roads show.
  function setChip(kind, a) {
    var el = chipEl();
    if (!el) return;
    var key = kind + '/' + (kind === 'offer' ? cellOf(centre.lat, centre.lon) : map && map.name);
    if (kind === 'none' || dismissed[key]) { el.hidden = true; chipKey = key; return; }
    if (key !== chipKey || el.hidden) {
      chipKey = key;
      var Z = ZimiMapHere, h;
      if (kind === 'offer') {
        var o = (a.offers || [])[0] || (a.world || [])[0];
        h = '<button type="button" class="ae-maps-act" aria-label="' + _almEsc(_aeT('map_here')) + '">' + Z.MAP_SVG + '<span>' + _almEsc(o.title) + (o.size_bytes && typeof fmtBytes === 'function' ? ' &middot; ' + _almEsc(fmtBytes(o.size_bytes)) : '') + '</span>' + Z.DOWN_SVG + '</button>' +
          '<button type="button" class="ae-maps-x" aria-label="' + _almEsc(_aeT('alm_tm_close')) + '">&times;</button>';
      } else h = '<span class="ae-maps-credit">&copy; OpenStreetMap</span>';
      el.innerHTML = h;
    }
    el.hidden = false;
  }

  // ── the heights: none of them picked, all of them where a layer stops being sharp ──
  // The roads arrive over one decade of height above where the Earth's one picture blurs (its sharp stop, _aeSharpMin).
  function fadeKm() {
    var start = Math.max(0, (_aeSharpMin('earth', S) - 1) * AE_EARTH_RADIUS_KM);
    return { start: start, full: start / cfg().fadeRatio };
  }
  // The nearest the camera may come over the installed map: where its deepest tile is still drawn at its own size
  // (zoomFor's rule run the other way). Infinity where no map holds the view.
  function floorAt(lat, m) {
    var cosLat = Math.max(MAX_COS_LAT, Math.cos(lat * Math.PI / 180));
    return 1 + 2 * Math.PI * cosLat * _aeFocalPx() / (cfg().tilePx * Math.pow(2, maxZoomOf(m)));
  }
  function floor() { return map && centre ? floorAt(centre.lat, map) : Infinity; }
  // The same rule for a place a ground stands on, as a height in km over it: null where no installed map holds it, undefined while that is still being asked.
  function floorKmAt(lat, lon) {
    var m = mapAt(lat, lon);
    if (m === undefined) { ask(lat, lon); return undefined; }
    return m ? (floorAt(lat, m) - 1) * AE_EARTH_RADIUS_KM : null;
  }
  // The Sun's direction in the Earth's own frame, for the patches' night side.
  var sunScratch = null;   // (reused: this runs every frame the roads fade in)
  function setSun() {
    if (!sunUni.value) sunUni.value = new THREE.Vector3();
    var p = S.earth.worldToLocal((sunScratch || (sunScratch = new THREE.Vector3())).copy(S.shared.sunPos.value));
    sunUni.value.copy(p.normalize());
  }
  // A map came into the library (or went): what was asked of the library is asked again, and the floor follows it.
  function libraryChanged() {
    none = {}; known = []; map = null; visibleZ = -1;
    if (typeof ZimiMapHere !== 'undefined' && ZimiMapHere.forget) ZimiMapHere.forget();
    for (var k in tiles) free(tiles[k]);
    queue = []; drawQueue = [];
    _ae.dirty = true;
    _aeRedraw();
  }

  // ── the frame ──
  function setOpacity(o) {
    if (o === opacity || (o > 0 && Math.abs(o - opacity) < 0.004)) return;   // small steps are skipped, but never the last one to nothing
    opacity = o;
    group.visible = o > 0;
    for (var k in tiles) if (tiles[k].mat) tiles[k].mat.uniforms.opacity.value = o;
  }
  function frame(Sx) {
    S = Sx;
    THREE = S.THREE;
    var alt = (_ae.dist - 1) * AE_EARTH_RADIUS_KM, fd = fadeKm();
    // Above where the roads begin nothing is drawn; but a camera held at the one map's own stop (_aeCloseStop) is still
    // told what is under it, so the stop can give way to an installed map and the chip can offer one to get.
    var far = alt > fd.start, watch = far && !!_ae.mapsWatch;
    if (_ae.target !== 'earth' || _ae.spin || (far && !watch)) {
      if (group) setOpacity(0);
      if (layer) layer.style.opacity = '0';
      if (chip) chip.hidden = true;
      restSince = 0;
      return;
    }
    if (!group) { group = new THREE.Group(); group.renderOrder = 5; S.earth.add(group); }
    _ae.drawFrame = (_ae.drawFrame || 0) + 1;
    var now = performance.now();
    if (!centre || now - centreAt >= CENTRE_EVERY_MS) {
      centre = centreOf();
      centreAt = now;
      var key = centre.lat.toFixed(2) + centre.lon.toFixed(2) + alt.toFixed(0);
      if (key !== lastCentreKey) { lastCentreKey = key; restSince = now; }
    }
    var held = mapAt(centre.lat, centre.lon);
    if (held === undefined) {
      if (watch || now - restSince >= LOOKUP_QUIET_MS) ask(centre.lat, centre.lon);   // from far up a degree of ground is a pixel: asked at once
      held = map;                       // the last map stays up while the camera moves on and the next is being asked
    }
    if (held !== map && held) { map = held; for (var k in tiles) free(tiles[k]); visibleZ = -1; queue = []; drawQueue = []; }
    if (held === null) map = null;
    var fade = map ? 1 - smooth((alt - fd.full) / (fd.start - fd.full)) : 0;
    if (fade > 0) setSun();
    if (map && !far) {
      var z = clamp(zoomFor(centre), Z_MIN, maxZoomOf(map)), list = wanted(z, centre), ready = 0;
      list.forEach(function (w) { var t = getTile(w.z, w.x, w.y); want(t); if (t.state === 'ready' || t.state === 'empty') ready++; });   // an empty tile (open sea) is as done as a drawn one
      // The level stays until the new one is mostly in: no bare globe between two zooms.
      if (visibleZ < 0 || z === visibleZ || ready * 2 >= list.length) visibleZ = z;
      var show = visibleZ === z ? list : wanted(visibleZ, centre);
      for (var key2 in tiles) if (tiles[key2].mesh) tiles[key2].mesh.visible = false;
      show.forEach(function (w) {
        var t = tiles[keyOf(w.z, w.x, w.y)];
        if (t && t.mesh) { t.mesh.visible = true; t.used = _ae.drawFrame; }
      });
      if (drawQueue.length) { var next = drawQueue.shift(); if (tiles[next.key] === next) { paint(next); trim(); } _ae.dirty = true; }
      pump();
    }
    setOpacity(fade);
    placeNames(!!map && !far);
    // The chip, after the camera has rested.
    var rested = now - restSince >= HINT_QUIET_MS;
    if (map) { if (fade > 0.05) setChip('credit'); else if (chip) chip.hidden = true; }
    else if (rested && held === null && _ae.atStop) {
      var n = none[cellOf(centre.lat, centre.lon)];
      var has = n && ZimiMapHere.outcome(n.answer) === 'offer';
      setChip(has ? 'offer' : 'none', n && n.answer);
    } else if (chip) chip.hidden = true;
    if (drawQueue.length || queue.length || loads) _aeRedraw();
  }
  function release() {
    if (layer) { layer.style.opacity = '0'; layer.textContent = ''; spans = {}; }
    for (var k in tiles) free(tiles[k]);
    queue = []; drawQueue = []; visibleZ = -1;
    if (group) { setOpacity(0); }
    if (chip) chip.hidden = true;
  }
  return { maxLat: MERC_MAX_LAT, frame: frame, release: release, floor: floor, floorKmAt: floorKmAt, fadeKm: fadeKm, libraryChanged: libraryChanged, groundNames: groundNames, groundTiles: groundTiles, _paint: paint, _free: free, _tileBudget: tileBudget, _labelLevel: labelLevel, _labelClasses: LABEL_CLASSES, covers: function () { return !!map && opacity > 0; }, under: under, _known: function () { return !!S && here() !== undefined; }, _tiles: function () { return tiles; }, _map: function () { return map; }, _state: function () { return { map: map && map.name, opacity: opacity, centre: centre, none: none }; } };
})();
