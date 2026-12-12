// Almanac HD's tile engine, fetched when the server says the Almanac HD ZIM is installed (almanac-earth.js _aeHdStart); without it
// nothing here is ever asked for and the one map per body is the view. The constants, the manifest, the gear's row and the way the
// view comes nearer stay in almanac-earth.js; this is what draws, loads and frees the tiles. Nothing here runs until S.hd is set.
// The tiles let go (the Almanac HD ZIM was taken off the disk): their meshes and textures freed, each body's own map whole again.
function _aeHdDrop(S) {
  var hd = S.hd;
  S.hd = null;
  hd.bodies.forEach(function (b) {
    for (var k in b.nodes) {
      var n = b.nodes[k];
      _aeHdFreeMesh(n);
      for (var l in n.tex) if (n.tex[l] && n.tex[l].isTexture) n.tex[l].dispose();
    }
    b.nodes = {}; b.drawn = [];
    _aeHdMask(b.parent.material, 0, false);
  });
}
// Each body's tiled layers: the sampler each fills in the body's own shader, and the layer's folder in the ZIM.
function _aeHdBodies(S) {
  return [
    { key: 'earth', parent: S.earth, radius: 1, frag: AE_EARTH_FRAG, uni: S.earthUni,
      maps: [{ uni: 'dayMap', layer: 'earth/day' }, { uni: 'nightMap', layer: 'earth/night', red: true }],
      minDist: 1 + AE_HD_MIN_ALT_KM / AE_EARTH_RADIUS_KM },
    { key: 'moon', parent: S.moon, radius: AE_MOON_RADIUS_RE, frag: AE_MOON_FRAG, uni: S.moonUni,
      maps: [{ uni: 'moonMap', layer: 'moon/albedo', red: true }, { uni: 'reliefMap', layer: 'moon/relief', optional: true }],
      extra: { moonMapped: { value: 1 }, moonPole: { value: S.vz } }, relief: true,
      minDist: AE_MIN_DIST_MOON }
  ].concat(AE_PLANETS.filter(function (b) { return S.planets && S.planets[b.key]; }).map(function (b) {
    var p = S.planets[b.key];
    return { key: b.key, parent: p.mesh, radius: b.r, frag: (typeof _agTileFrag === 'function' && _agTileFrag(p)) || AE_PLANET_FRAG, uni: p.uni, cc: !!b.ccHd,   // (a gas giant already dressed: almanac-giants.js)
      maps: [{ uni: 'map', layer: 'planets/' + b.key }], extra: { mapped: { value: 1 } }, minDist: AE_TARGETS[b.key].min };
  }));
}
// Reads the ZIM's list of layers once the server says it is installed (the satellites answer, _aeHdShow: the library
// lists it nowhere, server.DATA_PACKS); a body whose layers are all there is drawn in tiles from then on.
function _aeHdLoad(S) {
  if (S.hd) return;
  S.hd = null;
  if (typeof fetch !== 'function') return;
  _aeHdManifestOnce().then(function (man) {
    if (_ae.gl !== S || !man || !man.layers) return;
    var bodies = _aeHdBodies(S).filter(function (b) {
      b.maps = b.maps.filter(function (m) { return man.layers[m.layer] || !m.optional; });
      return b.maps.every(function (m) { return man.layers[m.layer]; });
    });
    if (!bodies.length) return;
    S.hd = { man: man, bodies: bodies, queue: [], loading: 0, gpu: 0, frame: 0, fresh: [], budget: _aeHdBudget() };   // gpu: bytes held
    bodies.forEach(function (b) {
      b.max = man.layers[b.maps[0].layer].max;
      b.maps.forEach(function (m) {
        m.max = man.layers[m.layer].max;
        m.base = man.layers[m.layer].base;
        m.deep = man.layers[m.layer].deep;
        // Inserts: tiles past the layer's max, only round some places (the Apollo sites), by level.
        m.ins = {};
        (man.layers[m.layer].inserts || []).forEach(function (e) { (m.ins[e.z] = m.ins[e.z] || []).push(e); });
      });
      b.nodes = {};
      b.drawn = [];
      b.holes = 0;
      b.ref = bodies.indexOf(b) + 1;
      _aeHdMask(b.parent.material, b.ref, false);
      b.frag = _aeHdFrag(b.relief && b.maps.some(function (m) { return m.uni === 'reliefMap'; }) ? _aeReliefFrag(b.frag) : b.frag, b.maps);
      AE_TARGETS[b.key].min = Math.min(AE_TARGETS[b.key].min, b.minDist);
    });
    _aeRedraw();
  }).catch(function () {});
}
function _aeHdMask(mat, ref, tile) {
  mat.stencilWrite = ref > 0;   // three's switch for the stencil test
  mat.stencilRef = ref;
  mat.stencilFunc = tile ? AE_THREE_ALWAYS_STENCIL : AE_THREE_NOT_EQUAL_STENCIL;
  mat.stencilZPass = tile ? AE_THREE_REPLACE_STENCIL : AE_THREE_KEEP_STENCIL;
}
// The body's shader with each map read through its tile's box: (offset u, offset v, width, height) of the tile in the
// whole map's uv, so a tile is drawn by the same lighting as the one map was.
function _aeHdFrag(frag, maps) {
  var decl = maps.map(function (m) { return 'uniform vec4 uBox_' + m.uni + ';'; }).join(' ');
  var out = frag.replace('precision highp float;', 'precision highp float;\n' + decl);
  maps.forEach(function (m) {
    out = out.split('texture2D(' + m.uni + ', vUv)').join('texture2D(' + m.uni + ', (vUv - uBox_' + m.uni + '.xy) / uBox_' + m.uni + '.zw)');
  });
  return out;
}
// A phone-sized device (a touch screen, or little memory) keeps fewer tiles.
function _aeHdBudget() {
  var phone = false;
  try { phone = (typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches) || (navigator.deviceMemory || 8) <= 4; } catch (e) {}
  return Math.min(phone ? AE_HD_GPU_MB_PHONE : AE_HD_GPU_MB_DESKTOP, _aeCapGet('hdMemMB', 1e9)) * 1048576;
}
// A layer's deepest level may be stored at its source's own size, smaller than AE_HD_TILE_PX (build_almanac_hd.py
// native_px): a tile is mapped by its box, so only what it holds on the GPU is counted from its own size.
function _aeHdTexBytes(tx, red) {
  var px = (tx.image && tx.image.width) || AE_HD_TILE_PX;
  return Math.round(px * px * (red ? 1 : AE_HD_RGBA_BYTES) * AE_HD_MIP_FACTOR);
}
function _aeHdKey(z, x, y) { return z + '/' + x + '/' + y; }
function _aeHdSpan(z) { return 180 / Math.pow(2, z); }
// A tile's box in the whole map's uv (u from longitude -180, v from latitude -90).
function _aeHdBox(z, x, y) {
  var w = 1 / Math.pow(2, z + 1), h = 1 / Math.pow(2, z);
  return [x * w, 1 - (y + 1) * h, w, h];
}
// One tile's patch of sphere, with the whole map's uv (the shader picks the tile's part), and a skirt round its edges.
function _aeHdGeometry(THREE, z, x, y, radius, flat) {
  var span = _aeHdSpan(z), n = Math.max(AE_HD_MIN_SEG, Math.ceil(span / AE_HD_SEG_DEG));
  var lon0 = -180 + x * span, lat0 = 90 - y * span;
  var pos = [], nor = [], uv = [], idx = [];
  var vert = function (lat, lon, r) {
    var p = _aeLatLonVec(lat, lon, flat);
    pos.push(p[0] * r, p[1] * r, p[2] * r);
    nor.push(p[0], p[1], p[2]);
    uv.push((lon + 180) / 360, (lat + 90) / 180);
    return pos.length / 3 - 1;
  };
  var grid = [];
  for (var i = 0; i <= n; i++) {
    grid.push([]);
    for (var j = 0; j <= n; j++) grid[i].push(vert(lat0 - span * i / n, lon0 + span * j / n, radius));
  }
  for (i = 0; i < n; i++) {
    for (j = 0; j < n; j++) {
      var a = grid[i][j], b = grid[i + 1][j], c = grid[i + 1][j + 1], d = grid[i][j + 1];
      idx.push(a, b, d, b, c, d);
    }
  }
  // The skirt: each edge again, hung below the surface, joined to the edge.
  var edges = [
    grid[0].slice(),
    grid.map(function (row) { return row[n]; }),
    grid[n].slice().reverse(),
    grid.map(function (row) { return row[0]; }).reverse()
  ];
  var low = radius * (1 - AE_HD_SKIRT);
  edges.forEach(function (edge) {
    var under = edge.map(function (k) {
      var u = uv[2 * k], v = uv[2 * k + 1];
      return vert(v * 180 - 90, u * 360 - 180, low);
    });
    for (var k = 0; k < edge.length - 1; k++) idx.push(edge[k], under[k], edge[k + 1], under[k], under[k + 1], edge[k + 1]);
  });
  var g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(nor), 3));
  g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(uv), 2));
  g.setIndex(idx);
  return g;
}
function _aeHdNode(b, z, x, y) {
  var key = _aeHdKey(z, x, y), n = b.nodes[key];
  if (!n) n = b.nodes[key] = { z: z, x: x, y: y, key: key, tex: {}, mesh: null, used: 0 };
  return n;
}
// A layer's tile for node n: the node's own, or (past the layer's deepest level) the ancestor's at that level.
function _aeHdLayerNode(b, n, m) {
  if (n.z <= m.max || _aeHdInInsert(m, n.z, n.x, n.y)) return n;
  var up = n.z - m.max;
  return _aeHdNode(b, m.max, n.x >> up, n.y >> up);
}
function _aeHdInInsert(m, z, x, y) {
  var list = m.ins && m.ins[z];
  if (!list) return false;
  for (var i = 0; i < list.length; i++) { var e = list[i]; if (x >= e.x0 && x <= e.x1 && y >= e.y0 && y <= e.y1) return e; }
  return false;
}
// A tile gives way to its four when they are there: below the layer's max everywhere, past it inside an insert.
function _aeHdCanSplit(b, z, x, y) {
  var m = b.maps[0];
  if (z < b.max) return true;
  for (var k = 0; k < 4; k++) if (!_aeHdInInsert(m, z + 1, 2 * x + (k & 1), 2 * y + (k >> 1))) return false;
  return true;
}
// The body in view: its closest approach is the one over the point below the camera, and a camera that has moved off
// an insert is eased back out to the body's own limit.
function _aeHdKeepAbove(S, b) {
  var inv = new S.THREE.Matrix4().copy(b.parent.matrixWorld).invert();
  var c = S.camera.position.clone().applyMatrix4(inv), r = Math.hypot(c.x, c.y, c.z);
  if (!(r > 0)) return;   // the camera has no place yet (the first frames): there is no point below it
  var min = _aeHdMinOver(b, _aeDeg(Math.asin(_aeClamp(c.z / r, -1, 1))), _aeDeg(Math.atan2(c.y, c.x)));
  if (!isFinite(min)) return;
  if (b.key === 'earth') min = Math.min(min, _aeMapsMin());
  min = Math.min(min, _aeStopCap(b.key));
  AE_TARGETS[b.key].min = min;
  if (_ae.dist < min) { _ae.dist = min; _ae.dirty = true; }
}
function _aeHdTexelMin(b, level) {
  var texelKm = _aeRad(180 / Math.pow(2, level) / AE_HD_TILE_PX) * b.radius * AE_EARTH_RADIUS_KM;
  var cam = _ae.gl.camera, hPx = _ae.h * _ae.gl.dpr;
  var altKm = Math.max(AE_HD_INSERT_MIN_ALT_KM, texelKm * hPx / (AE_HD_TEXEL_PX * _aeRad(cam.fov)));
  return Math.min(b.minDist, b.radius + altKm / AE_EARTH_RADIUS_KM);
}
function _aeHdMinOver(b, lat, lon) {
  var m = b.maps[0], deepest = m.max;
  for (var z in m.ins) {
    var span = 180 / Math.pow(2, +z), x = Math.floor((lon + 180) / span), y = Math.floor((90 - lat) / span);
    if (+z > deepest && _aeHdInInsert(m, +z, x, y)) deepest = +z;
  }
  return _aeHdTexelMin(b, deepest);
}
function _aeHdTileUrl(m, n) { return (m.deep && n.z >= m.deep.from ? m.deep.base : m.base || _aeHdBase()) + m.layer + '/' + n.z + '/' + n.x + '/' + n.y + '.webp'; }
function _aeHdReady(b, n) {
  return b.maps.every(function (m) { var t = _aeHdLayerNode(b, n, m).tex[m.layer]; return t && t.isTexture; });
}
// `until`: the last frame the ask holds for (the globe's own: this one). A keeper that asks before the frame's count moves on
// (the ground under a craft, almanac-standhost.js) asks through the next, as it marks the tiles in use: its entries were
// dropped as stale every frame and the ground never had its HD tiles.
function _aeHdWant(S, b, n, pri, until) {
  var seen = until === undefined ? S.hd.frame : until;
  b.maps.forEach(function (m) {
    var ln = _aeHdLayerNode(b, n, m);
    var qe = ln.qe || (ln.qe = {});
    if (ln.tex[m.layer] === undefined) {
      ln.tex[m.layer] = 'queued';
      qe[m.layer] = { b: b, n: ln, m: m, pri: pri, seen: seen };
      S.hd.queue.push(qe[m.layer]);
    } else if (ln.tex[m.layer] === 'queued' && qe[m.layer]) {
      qe[m.layer].pri = Math.min(qe[m.layer].pri, pri);
      qe[m.layer].seen = Math.max(qe[m.layer].seen, seen);
    }
  });
}
// Whether asking for this tile would add to the queue or keep an entry in it (not one already in, or failed, or missing).
function _aeHdNeedsLoad(b, n) {
  return b.maps.some(function (m) { var t = _aeHdLayerNode(b, n, m).tex[m.layer]; return t === undefined || t === 'queued'; });
}
// What the camera no longer wants is not loaded: an entry nobody asked for this frame goes (and is asked for again if the
// view comes back to it). Near the horizon from the station the queue held 900 tiles for 28 s, most of them from where the
// camera had been.
function _aeHdDropStale(hd) {
  hd.queue = hd.queue.filter(function (q) {
    if (q.seen >= hd.frame) return true;
    if (q.n.tex[q.m.layer] === 'queued') delete q.n.tex[q.m.layer];
    if (q.n.qe) delete q.n.qe[q.m.layer];
    return false;
  });
}
// The server out of reach (the phone offline, the server down): no tile is asked for, and none spins, until it may be back.
// navigator.onLine false waits for the browser's own 'online'; a network failure while online waits a doubling while.
function _aeHdAway(hd) { return (typeof navigator !== 'undefined' && navigator.onLine === false) || performance.now() < (hd.waitUntil || 0); }
function _aeHdUnreachable(hd) {
  if (performance.now() < (hd.waitUntil || 0)) return;   // the other tiles of the same burst: one wait for all of them, not one doubling each
  hd.away = Math.min(AE_HD_RETRY_MAX_MS, hd.away ? hd.away * 2 : AE_HD_RETRY_MS);
  hd.waitUntil = performance.now() + hd.away;
  setTimeout(function () { if (_ae && _ae.gl && _ae.gl.hd === hd) _aeRedraw(); }, hd.away + 30);
}
function _aeHdPump(S) {
  var hd = S.hd;
  _aeHdDropStale(hd);
  if (_aeHdAway(hd)) return;
  hd.queue.sort(function (a, b) { return a.pri - b.pri; });
  while (hd.loading < AE_HD_LOADS && hd.queue.length) {
    var q = hd.queue.shift();
    hd.loading++;
    (function (q) {
      _aeLoadTexture(S.THREE, _aeHdTileUrl(q.m, q.n)).then(function (tx) {
        if (_ae.gl !== S) { tx.dispose(); return; }
        tx.anisotropy = S.aniso;
        if (q.m.red) tx.format = AE_THREE_RED_FORMAT;   // one channel on the GPU: a quarter of the memory
        tx.userData = { bytes: _aeHdTexBytes(tx, q.m.red) };
        q.n.tex[q.m.layer] = tx;
        hd.gpu += tx.userData.bytes;
        hd.fresh.push(tx);
        if (q.n.fails) q.n.fails[q.m.layer] = 0;
        hd.away = 0;
      }, function (e) {
        if (e && e.status === 404) q.n.tex[q.m.layer] = 'missing';   // not there: its parent's picture stands, and it is not asked for again
        else {
          _aeHdRetryLater(S, q.n, q.m);
          if (!(e && e.status)) _aeHdUnreachable(hd);   // no answer at all: the server is out of reach, not this tile
        }
      }).then(function () {
        hd.loading--;
        if (_ae.gl !== S) return;
        _aeRedraw();
      });
    })(q);
  }
}
// A tile that did not come (the server restarting under a deploy, a dropped connection) is not gone for the session:
// it is forgotten after a wait that doubles each time, and asked for again if the view still wants it then.
function _aeHdRetryLater(S, n, m) {
  var fails = n.fails || (n.fails = {});
  fails[m.layer] = (fails[m.layer] || 0) + 1;
  n.tex[m.layer] = 'failed';
  setTimeout(function () {
    if (n.tex[m.layer] === 'failed') delete n.tex[m.layer];
    if (_ae && _ae.gl === S) _aeRedraw();
  }, Math.min(AE_HD_RETRY_MAX_MS, AE_HD_RETRY_MS * Math.pow(2, fails[m.layer] - 1)));
}
function _aeHdMesh(S, b, n) {
  if (n.mesh) return n.mesh;
  var uniforms = {};
  for (var k in b.uni) uniforms[k] = b.uni[k];
  for (k in b.extra || {}) uniforms[k] = b.extra[k];
  b.maps.forEach(function (m) {
    var ln = _aeHdLayerNode(b, n, m);
    uniforms[m.uni] = { value: ln.tex[m.layer] };
    uniforms['uBox_' + m.uni] = { value: _aeHdBox(ln.z, ln.x, ln.y) };
  });
  n.mesh = new S.THREE.Mesh(_aeHdGeometry(S.THREE, n.z, n.x, n.y, b.radius, b.key === 'earth' ? AE_EARTH_FLATTENING : 0),
    new S.THREE.ShaderMaterial({ uniforms: uniforms, vertexShader: AE_SPHERE_VERT, fragmentShader: b.frag }));
  _aeHdMask(n.mesh.material, b.ref, true);
  n.mesh.renderOrder = AE_HD_TILE_ORDER + n.z * AE_HD_Z_ORDER;   // (a finer tile drawn over a coarser one that stands in under it while it is not in)
  n.mesh.visible = false;
  b.parent.add(n.mesh);
  return n.mesh;
}
function _aeHdFreeMesh(n) {
  if (!n.mesh) return;
  n.mesh.parent.remove(n.mesh);
  n.mesh.geometry.dispose();
  n.mesh.material.dispose();
  n.mesh = null;
}
// The tiles to draw this frame for one body: walk down from level 0, past what is behind the body or off screen,
// giving way to the four below while a tile covers more device pixels than it holds. A tile not in yet is stood in for
// by its nearest ancestor that is (levels 0 and 1 always are, once in).
function _aeHdSelect(S, b, ahead) {
  var cam = ahead || S.camera, inv = new S.THREE.Matrix4().copy(b.parent.matrixWorld).invert();
  var P = cam.position.clone().applyMatrix4(inv);
  var fwd = cam.position.clone().add(cam.getWorldDirection(new S.THREE.Vector3())).applyMatrix4(inv).sub(P).normalize();
  var p = [P.x / b.radius, P.y / b.radius, P.z / b.radius], d = _aeLen(p);
  var horizon = d > 1 ? Math.acos(Math.min(1, 1 / d)) : Math.PI;
  var focal = _aeFocalPx() * S.dpr;
  var halfDiag = Math.atan(_aeTanHalf(cam.fov) * Math.sqrt(1 + cam.aspect * cam.aspect));
  var leaves = [];
  var visit = function (z, x, y) {
    var span = _aeHdSpan(z), lon = _aeRad(-180 + (x + 0.5) * span), lat = _aeRad(90 - (y + 0.5) * span);
    var c = [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
    var reach = _aeRad(span) * AE_HD_TILE_REACH, chord = 2 * Math.sin(Math.min(reach, Math.PI / 2) / 2);
    var ang = Math.acos(_aeClamp(_aeDot(c, p) / d, -1, 1));
    if (z > 0 && ang - reach > horizon) return;                       // over the horizon
    var v = _aeSub(c, p), dist = _aeLen(v);
    if (z > 0 && dist > chord) {
      var off = Math.acos(_aeClamp((v[0] * fwd.x + v[1] * fwd.y + v[2] * fwd.z) / dist, -1, 1)) - Math.asin(Math.min(1, chord / dist));
      if (off > halfDiag) return;                                     // off the screen
    }
    var near = Math.max(dist - chord, (d - 1) * 0.5, 1e-6);
    var px = _aeRad(span) / near * focal;
    if (px > AE_HD_TILE_PX * AE_HD_SPLIT && _aeHdCanSplit(b, z, x, y)) {
      for (var dy = 0; dy < 2; dy++) for (var dx = 0; dx < 2; dx++) visit(z + 1, 2 * x + dx, 2 * y + dy);
      return;
    }
    leaves.push({ z: z, x: x, y: y, pri: z * 10 + near });
  };
  visit(0, 0, 0);
  visit(0, 1, 0);
  return leaves;
}
// What the last frame drew, by each ancestor it sits under: the finer tiles a coarser one that is not in yet must not take away.
function _aeHdDrawnUnder(b) {
  var under = {};
  b.drawn.forEach(function (d) {
    if (!d.mesh || !d.mesh.visible || !_aeHdReady(b, d)) return;
    for (var z = d.z - 1; z >= 0; z--) {
      var k = _aeHdKey(z, d.x >> (d.z - z), d.y >> (d.z - z));
      (under[k] || (under[k] = [])).push(d);
    }
  });
  return under;
}
function _aeHdWantAhead(S, b, camera) {
  var asked = 0;
  _aeHdSelect(S, b, camera).sort(function (p, q) { return p.pri - q.pri; }).forEach(function (l) {
    var n = _aeHdNode(b, l.z, l.x, l.y);
    if (_aeHdNeedsLoad(b, n) && ++asked > AE_HD_WANT_MAX) return;
    _aeHdWant(S, b, n, AE_HD_AHEAD_PRI + l.pri);
    _aeHdTouch(b, n, S.hd.frame);
  });
}
// A frame that asks for the tiles of the camera a move is flying to and loads them, with the globe itself not drawn (the ground covers it).
function _aeHdWarm(S) {
  var hd = S.hd;
  if (!hd.ahead || !_aeCapGet('hdTiles', true)) return;
  hd.frame++;
  hd.bodies.forEach(function (b) {
    if (b.key !== _ae.target || b.broken) return;
    b.parent.updateMatrixWorld(true);
    _aeHdWantAhead(S, b, hd.ahead);
  });
  _aeHdPump(S);
}
// In use this frame: the node, and the tiles of its other layers it reads (an ancestor's, past their deepest level).
function _aeHdTouch(b, n, frame) {
  b.maps.forEach(function (m) { _aeHdLayerNode(b, n, m).used = frame; });
}
// Whether the mesh's program has been tried and cannot run (three keeps what the driver said once it has drawn it).
function _aeHdProgramBad(S, mesh) {
  var pr = S.renderer.properties.get(mesh.material), cp = pr && pr.currentProgram;
  return !!(cp && cp.diagnostics && cp.diagnostics.runnable === false);
}
// A body's tiles out of the picture: its one map, drawn under them all along, is what is left.
function _aeHdHide(b) {
  b.drawn.forEach(function (n) { if (n.mesh) n.mesh.visible = false; });
  b.drawn = [];
  b.holes = 0;
}
// The frame's tiles, or none: with the tiles turned off (the device's level stepped down, capability.js) they leave in
// that frame. They are kept in memory, so they are back as soon as the level is.
function _aeHdFrame(S) {
  if (!S.hd || (_ae.site && _ae.site.pose)) return;   // on the ground at a landing site the tiles stay as they were
  if (_aeCapGet('hdTiles', true)) _aeHdUpdate(S);
  else S.hd.bodies.forEach(_aeHdHide);
}
function _aeHdUpdate(S) {
  var hd = S.hd;
  hd.frame++;
  var cam = S.camera, eye = _aeXyz(cam.position), pxPerRad = _aePxPerRad(cam);
  hd.bodies.forEach(function (b) {
    var e = b.parent.matrixWorld.elements, c = [e[12], e[13], e[14]];
    // A tile program the GPU would not link draws nothing: the body's one map, which the tiles replace, stays (a planet with only its grid showed).
    if (!b.broken && b.drawn.some(function (n) { return n.mesh && _aeHdProgramBad(S, n.mesh); })) b.broken = true;
    if (b.broken || !b.parent.visible || b.radius / Math.max(1e-9, _aeLen(_aeSub(c, eye))) * pxPerRad < AE_HD_MIN_BODY_PX) {
      _aeHdHide(b);
      return;
    }
    b.parent.updateMatrixWorld(true);
    // Levels 0 and 1 first, wanted always: the stand-ins for everything else.
    for (var z = 0; z <= AE_HD_KEEP_LEVEL; z++) {
      for (var y = 0; y < Math.pow(2, z); y++) {
        for (var x = 0; x < Math.pow(2, z + 1); x++) {
          var keep = _aeHdNode(b, z, x, y);
          _aeHdWant(S, b, keep, z - 10);
          _aeHdTouch(b, keep, hd.frame);
        }
      }
    }
    var draw = {};
    b.holes = 0;   // tiles in sight with nothing of their own to draw yet: the body's one map shows there
    var asked = 0, held = null;
    _aeHdSelect(S, b).sort(function (p, q) { return p.pri - q.pri; }).forEach(function (l) {
      var n = _aeHdNode(b, l.z, l.x, l.y);
      // Only so many new tiles asked for in a frame, the nearest and shallowest first: from the station the horizon alone
      // wants hundreds, and the ones under the camera waited behind them.
      if (!_aeHdNeedsLoad(b, n) || ++asked <= AE_HD_WANT_MAX) _aeHdWant(S, b, n, l.pri);
      _aeHdTouch(b, n, hd.frame);
      if (!_aeHdReady(b, n)) {
        // A coarser tile that is not in yet does not take the finer ones drawn there away: they stay until it is.
        var kept = (held || (held = _aeHdDrawnUnder(b)))[n.key];
        if (kept) { kept.forEach(function (k) { draw[k.key] = k; _aeHdTouch(b, k, hd.frame); }); return; }
      }
      while (n && !_aeHdReady(b, n)) n = n.z ? _aeHdNode(b, n.z - 1, n.x >> 1, n.y >> 1) : null;
      if (n) draw[n.key] = n;
      else b.holes++;
    });
    if (hd.ahead) _aeHdWantAhead(S, b, hd.ahead);
    // (An ancestor that stands in for a tile not in yet is drawn under the finer ones of its neighbours and the ones held over it: finer last, AE_HD_Z_ORDER.)
    b.drawn.forEach(function (n) { if (!draw[n.key] && n.mesh) n.mesh.visible = false; });
    b.drawn = [];
    for (var k in draw) {
      var n = draw[k];
      _aeHdMesh(S, b, n).visible = true;
      _aeHdTouch(b, n, hd.frame);
      b.drawn.push(n);
    }
    if (_ae.target === b.key && !_ae.fly) _aeHdKeepAbove(S, b);
  });
  _aeHdPump(S);
  _aeHdUpload(S);
  _aeHdEvict(S);
}
// Decoded tiles reach the GPU a few a frame, in the order they came (three would upload each at the first frame that
// draws it, all together): the pictures are already decoded off the main thread (createImageBitmap).
function _aeHdUpload(S) {
  var hd = S.hd, left = AE_HD_UPLOADS;
  while (left-- > 0 && hd.fresh.length) {
    var tx = hd.fresh.shift();
    if (S.renderer.initTexture) S.renderer.initTexture(tx);
  }
  if (hd.fresh.length) _aeRedraw();
}
// Over budget: the least recently drawn tiles give their GPU memory back (and are fetched again if needed). What was
// in sight this frame stays; a body left behind loses even its first two levels, which it asks for again on return.
function _aeHdEvict(S) {
  var hd = S.hd;
  if (hd.gpu <= hd.budget) return;
  var all = [];
  hd.bodies.forEach(function (b) {
    for (var k in b.nodes) {
      var n = b.nodes[k];
      if (n.used !== hd.frame && Object.keys(n.tex).some(function (l) { return n.tex[l] && n.tex[l].isTexture; })) all.push(n);
    }
  });
  all.sort(function (a, b) { return a.used - b.used || b.z - a.z; });
  for (var i = 0; i < all.length && hd.gpu > hd.budget; i++) {
    var n = all[i];
    _aeHdFreeMesh(n);
    for (var l in n.tex) {
      // Only what is on the GPU: a tile still on its way keeps its place in the queue.
      if (n.tex[l] && n.tex[l].isTexture) {
        hd.gpu -= n.tex[l].userData.bytes;
        hd.fresh = hd.fresh.filter(function (t) { return t !== n.tex[l]; });
        n.tex[l].dispose();
        delete n.tex[l];
      }
    }
    // A deeper tile's mesh may read this one's night or Moon map: it is built again with what is there.
    hd.bodies.forEach(function (b) {
      for (var k in b.nodes) {
        var m = b.nodes[k];
        if (m.mesh && m !== n && b.maps.some(function (mp) { return _aeHdLayerNode(b, m, mp) === n; })) _aeHdFreeMesh(m);
      }
    });
  }
}
