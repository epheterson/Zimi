// The ground a site stands on and what stands on it (almanac-sites.js): the height of the ground at any place (swell,
// craters, the body's curve), the shaders that light it by the Sun's real direction, the patch of ground itself, the
// rocks, and the models placed on it with the shadows they throw. Loaded with almanac-sites.js.

// ── Noise and ground (the one height every wheel, rock and vertex reads) ──
function _asHash(ix, iy, seed) {
  var h = (Math.imul(ix | 0, 374761393) + Math.imul(iy | 0, 668265263) + Math.imul(seed | 0, 1013904223)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
function _asValueNoise(x, y, seed) {
  var ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy;
  fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
  var a = _asHash(ix, iy, seed), b = _asHash(ix + 1, iy, seed), c = _asHash(ix, iy + 1, seed), d = _asHash(ix + 1, iy + 1, seed);
  return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy;
}
// The shallow bowls and low rims of old craters, one to a cell of AS_CRATER_CELL_M, in the cell and its neighbours.
function _asCraters(x, y, density) {
  if (!density) return 0;
  var cx = Math.floor(x / AS_CRATER_CELL_M), cy = Math.floor(y / AS_CRATER_CELL_M), z = 0;
  for (var j = -1; j <= 1; j++) {
    for (var i = -1; i <= 1; i++) {
      var ix = cx + i, iy = cy + j;
      if (_asHash(ix, iy, 11) > 0.55 * density) continue;
      var px = (ix + _asHash(ix, iy, 12)) * AS_CRATER_CELL_M, py = (iy + _asHash(ix, iy, 13)) * AS_CRATER_CELL_M;
      var r = 4 + 12 * Math.pow(_asHash(ix, iy, 14), 2), t = Math.hypot(x - px, y - py) / r;
      if (t > 1.6) continue;
      var depth = 0.16 * r;
      z += t < 1 ? -depth * (1 - t * t) * (1 - t * t) : 0.22 * depth * Math.exp(-Math.pow((t - 1) * 4, 2));
    }
  }
  return z;
}
// The site's named craters (def.relief rows {x, y, r, d, w}: the middle in metres from the lander, the rim's radius, how
// deep the bowl is and how high the rim): a smooth bowl inside the rim, a low swell outside it.
var AS_RELIEF_RIM_K = 3;
function _asRelief(rows, x, y) {
  var z = 0;
  for (var i = 0; i < rows.length; i++) {
    var c = rows[i], t = Math.hypot(x - c.x, y - c.y) / c.r;
    if (t > 3) continue;
    z += t < 1 ? -c.d * (1 - t * t) * (1 - t * t) + c.w * (t * t) : c.w * Math.exp(-Math.pow((t - 1) * AS_RELIEF_RIM_K, 2));
  }
  return z;
}
// The body's own height at a place of the site (metres up from the tangent plane): the swell and craters of the
// ground, level at the lander, and the curve of the body away from the site. The stand's terrain, when it is
// there, adds its own relief over this.
function _asGroundAt(st, x, y, far) {
  if (st.terrainHere) {   // Stand here's ground, when this body has one (almanac-standhost.js): the one height everything reads
    var drawn = _asDrawnGroundAt(st, x, y);   // once it is drawn, the ground as drawn: a rover driven kilometres out sank into its faces, and the camera behind it went under them (all black)
    return drawn !== null ? drawn : st.terrainHere(x, y, far) + (st.relief ? _asRelief(st.relief, x, y) : 0);
  }
  var r2 = x * x + y * y, info = st.info;
  var h = -r2 / (2 * st.radiusM);
  var fade = _smoothstep(st.flatFrom || AS_FLAT_FROM_M, st.flatTo || AS_FLAT_TO_M, Math.sqrt(r2));
  if (fade > 0) {
    var rel = (_asValueNoise(x / 31, y / 31, 3) - 0.5) * 2.2 + (_asValueNoise(x / 9.7, y / 9.7, 5) - 0.5) * 0.7;
    if (!far) rel += (_asValueNoise(x / 3.1, y / 3.1, 7) - 0.5) * 0.18 + _asCraters(x, y, info.craters) * 1.0;
    h += rel * info.relief * fade;
  }
  if (st.terrain) h += st.terrain(x, y);
  if (st.relief) h += _asRelief(st.relief, x, y);
  return h;
}
// How many high-resolution terrain tiles the body has now: the ground's height under a site changes when it does.
function _asHdTileCount(body) {
  var t = typeof _aeTerr !== 'undefined' && _aeTerr[body];
  return t && t.hd ? Object.keys(t.hd.tiles).length : 0;
}
// The height of the visit's ground mesh at a local place while that ground is the one drawn (almanac-terrain.js _aeMeshHeightAt), else null.
function _asDrawnGroundAt(st, x, y) {
  var h = st.host, mesh = h && h.live && h.st && h.st.groundMesh;
  return mesh && typeof _aeMeshHeightAt === 'function' ? _aeMeshHeightAt(mesh.geometry.getAttribute('position').array, x, y) : null;
}
// What the ground's heights are read from: the tiles in (twice their count), and whether the drawn mesh is the ground yet (one more).
function _asGroundKey(st) { return _asHdTileCount(st.body) * 2 + (_asDrawnGroundAt(st, 0, 0) === null ? 0 : 1); }
// A tile that came in after the site's parts were put down moved the ground under them, as does the drawn ground taking over from the
// terrain's own heights: the parts, the footpaths and the patch go down again on the ground as it is now (the parts are kept, only set
// again; the next frame's placement does it).
function _asGroundTilesCheck(st) {
  if (!st.placed) return;
  var k = _asGroundKey(st);
  if (st.tilesKey === k) return;
  st.placed = false;
  if (st.tracksMesh) {
    if (st.tracksMesh.parent) st.tracksMesh.parent.remove(st.tracksMesh);
    st.tracksMesh.geometry.dispose(); st.tracksMesh.material.dispose();
    st.tracksMesh = null;
  }
  st.cx = 1e9;   // the patch is laid again round where it was
}
// The stand's terrain (a function of lat/lon, m above the reference radius), as a function of the local frame
// relative to the site's own height: absent, the ground is the procedural one alone.
function _asTerrainFn(st) {
  if (typeof _aeGroundHeight !== 'function') return null;
  if (typeof _aeTerrainLocal === 'function' && typeof _aeStandable === 'function' && _aeStandable(st.body)) {
    // The ground of Stand here, levelled round the lander as the site's own was: the height at a local place, the body's curve in it.
    var lod = function (x, y, far) { return far ? _aeTerrainLodKm(Math.hypot(x, y)) : 0; };
    // The height of the foot is the height the terrain gives there NOW: the high-resolution tiles come in after the visit begins and move it (by
    // 176 m at Apollo 15), and a foot height kept from before them put the camera that far under the ground the mesh is built on.
    var hKey = -1, h0 = 0, foot = function () {
      var k = _asHdTileCount(st.body);
      if (st.adopt) return st.adopt.h0;   // the ground stood on keeps the height it was built round
      if (k !== hKey) { hKey = k; h0 = _aeTerrainHeight(st.body, st.lat, st.lon, 0).h; }
      return h0;
    };
    st.terrainHere = function (x, y, far) { return _aeTerrainLocal(st.body, st.lat, st.lon, foot(), x, y, lod(x, y, far), st.adopt ? null : [st.flatFrom || AS_FLAT_FROM_M, st.flatTo || AS_FLAT_TO_M]); };   // (no lander on the ground stood on: not levelled)
    return null;
  }
  var lat0 = st.lat, lon0 = st.lon, R = st.radiusM, cosLat = Math.max(0.05, Math.cos(_aeRad(lat0)));
  var at = function (x, y) { return _aeGroundHeight(st.body, lat0 + _aeDeg(y / R), lon0 + _aeDeg(x / (R * cosLat))) || 0; };
  var base = at(0, 0);
  return function (x, y) { return at(x, y) - base; };
}

// ── Shaders ──
var AS_GROUND_NOISE = [
  'float h21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }',
  'float vn(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);',
  '  return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y); }',
  // The ground's grain: pebbles near, swell far; each octave fades before it would shimmer.
  'vec3 groundAlbedo(vec2 q, float dist, vec3 base) {',
  '  float g = 0.5 * vn(q * 0.35);',
  '  if (dist < 600.0) g += 0.25 * vn(q * 1.7) * (1.0 - smoothstep(120.0, 600.0, dist));',
  '  if (dist < 140.0) g += 0.25 * vn(q * 7.0) * (1.0 - smoothstep(25.0, 140.0, dist));',
  '  if (dist < 35.0) g += 0.18 * vn(q * 31.0) * (1.0 - smoothstep(6.0, 35.0, dist));',
  '  return base * (0.62 + 0.75 * g);',
  '}'
].join('\n');
var AS_GROUND_VERT = [
  'uniform float metre;',
  'varying vec3 vP; varying vec3 vN; varying float vDist;',
  'void main() {',
  '  vP = position; vN = normal;',
  '  vec4 mv = modelViewMatrix * vec4(position, 1.0);',
  '  vDist = length(mv.xyz) / metre;',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
// Lit by the Sun in the site's own frame; `fade` is the view's own (the hero hand-in), `tint` darkens a wheel's track.
var AS_GROUND_FRAG = [
  'uniform vec3 sun; uniform float lit; uniform vec3 albedo; uniform float ambient; uniform float fade; uniform float tint; uniform vec3 haze;',
  'varying vec3 vP; varying vec3 vN; varying float vDist;',
  AS_GROUND_NOISE,
  'void main() {',
  '  vec3 n = normalize(vN);',
  '  float d = max(dot(n, sun), 0.0) * lit;',
  '  vec3 col = groundAlbedo(vP.xy, vDist, albedo) * tint * (d + ambient);',
  '  col = mix(col, haze * (0.15 + 0.85 * lit), smoothstep(2000.0, 20000.0, vDist) * step(0.001, dot(haze, haze)));',
  '  gl_FragColor = vec4(sqrt(min(col, vec3(1.0))), fade);',
  '}'
].join('\n');
// A shadow: the model's own triangles flattened along the Sun onto the ground, painted as the ground without the
// Sun, so overlapping triangles never darken twice.
var AS_SHADOW_VERT = [
  'uniform mat4 model; uniform vec3 sun; uniform float ground; uniform float lift; uniform float metre;',
  'varying vec3 vP; varying float vDist;',
  'void main() {',
  '  vec3 p = (model * vec4(position, 1.0)).xyz;',
  '  float k = max(p.z - ground, 0.0) / sun.z;',
  '  p -= sun * k;',
  '  p.z = ground + lift;',
  '  vP = p;',
  '  vec4 mv = modelViewMatrix * vec4(p, 1.0);',
  '  vDist = length(mv.xyz) / metre;',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
var AS_SHADOW_FRAG = [
  'uniform vec3 albedo; uniform float ambient; uniform float fade; uniform vec3 haze;',
  'varying vec3 vP; varying float vDist;',
  AS_GROUND_NOISE,
  'void main() {',
  '  vec3 col = groundAlbedo(vP.xy, vDist, albedo) * ambient;',
  '  gl_FragColor = vec4(sqrt(min(col, vec3(1.0))), fade);',
  '}'
].join('\n');
var AS_ROCK_VERT = [
  'attribute float tone;',
  'uniform float metre;',
  'varying vec3 vP; varying float vTone; varying float vDist;',
  'void main() {',
  '  vP = position; vTone = tone;',
  '  vec4 mv = modelViewMatrix * vec4(position, 1.0);',
  '  vDist = length(mv.xyz) / metre;',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
var AS_ROCK_FRAG = [
  'uniform vec3 sun; uniform float lit; uniform vec3 albedo; uniform float ambient; uniform float fade;',
  'varying vec3 vP; varying float vTone; varying float vDist;',
  'void main() {',
  '  vec3 n = normalize(cross(dFdx(vP), dFdy(vP)));',
  '  if (n.z < 0.0) n = -n;',
  '  float d = max(dot(n, sun), 0.0) * lit;',
  '  vec3 col = albedo * vTone * (d + ambient);',
  '  gl_FragColor = vec4(sqrt(min(col, vec3(1.0))), fade);',
  '}'
].join('\n');
// An atmosphere's sky: a colour from the Sun's height, the horizon's brighter than overhead. Drawn first, the rest over it.
var AS_SKY_VERT = [
  'varying vec3 vDir;',
  'void main() { vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }'
].join('\n');
var AS_SKY_FRAG = [
  'uniform vec3 day; uniform vec3 high; uniform vec3 dusk; uniform float sunZ; uniform float fade;',
  'varying vec3 vDir;',
  'void main() {',
  '  float up = clamp(normalize(vDir).z, 0.0, 1.0);',
  '  float lightness = smoothstep(-0.12, 0.25, sunZ);',
  '  vec3 col = mix(day, high, pow(up, 0.55));',
  '  col = mix(dusk * 0.4, col, lightness);',
  '  col *= 0.05 + 0.95 * smoothstep(-0.25, 0.1, sunZ);',
  '  gl_FragColor = vec4(sqrt(col), fade);',
  '}'
].join('\n');

// ── The scene: a group in the site's frame, built when the first frame of a visit needs it ──
function _asGroupBuild(st) {
  var S = _ae.gl, THREE = S.THREE, info = st.info;
  var grp = new THREE.Group();
  grp.matrixAutoUpdate = false;
  grp.frustumCulled = false;
  S.scene.add(grp);
  var shared = {
    sun: { value: new THREE.Vector3(0, 0, 1) }, lit: { value: 1 }, ambient: { value: info.ambient }, fade: { value: 1 },
    albedo: { value: new THREE.Vector3(info.albedo[0], info.albedo[1], info.albedo[2]) }, metre: { value: AS_MRE }
  };
  st.shared = shared;
  st.group = grp;
  // The ground: rings spaced growing outward (fine at your feet, a long reach to the horizon), turned about the middle.
  var nv = (AS_PATCH_RINGS + 1) * AS_PATCH_SEGS, geo = new THREE.BufferGeometry();
  st.ringR = [];
  var g = Math.pow(AS_PATCH_R_M / AS_PATCH_R0_M, 1 / AS_PATCH_RINGS);
  for (var i = 0; i <= AS_PATCH_RINGS; i++) st.ringR.push(i === 0 ? 0 : AS_PATCH_R0_M * Math.pow(g, i - 1) * (i === 1 ? 1 : 1));
  st.ringR[AS_PATCH_RINGS] = AS_PATCH_R_M;
  st.gpos = new Float32Array(nv * 3); st.gnor = new Float32Array(nv * 3);
  geo.setAttribute('position', new THREE.BufferAttribute(st.gpos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(st.gnor, 3));
  var idx = [];
  for (var r = 0; r < AS_PATCH_RINGS; r++) {
    for (var s = 0; s < AS_PATCH_SEGS; s++) {
      var a = r * AS_PATCH_SEGS + s, b = r * AS_PATCH_SEGS + (s + 1) % AS_PATCH_SEGS, c = a + AS_PATCH_SEGS, d = b + AS_PATCH_SEGS;
      idx.push(a, c, b, b, c, d);
    }
  }
  geo.setIndex(new THREE.BufferAttribute(new Uint32Array(idx), 1));
  st.groundGeo = geo;
  var uni = { sun: shared.sun, lit: shared.lit, albedo: shared.albedo, ambient: shared.ambient, fade: shared.fade, tint: { value: 1 }, haze: { value: new THREE.Vector3(info.haze ? info.haze[0] : 0, info.haze ? info.haze[1] : 0, info.haze ? info.haze[2] : 0) }, metre: shared.metre };
  st.groundUni = uni;
  var ground = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms: uni, vertexShader: AS_GROUND_VERT, fragmentShader: AS_GROUND_FRAG }));
  ground.frustumCulled = false;
  grp.add(ground);
  st.ground = ground;
  st.cx = st.cy = 1e9;   // forces the first build
  // Rocks: one merged mesh, rebuilt with the ground.
  st.rockGeo = new THREE.BufferGeometry();
  st.rockPos = new Float32Array(AS_ROCK_MAX * 12 * 3); st.rockTone = new Float32Array(AS_ROCK_MAX * 12);
  st.rockGeo.setAttribute('position', new THREE.BufferAttribute(st.rockPos, 3));
  st.rockGeo.setAttribute('tone', new THREE.BufferAttribute(st.rockTone, 1));
  var rIdx = new Uint16Array(AS_ROCK_MAX * 20 * 3);
  for (var k = 0; k < AS_ROCK_MAX; k++) for (var t = 0; t < 20; t++) for (var v = 0; v < 3; v++) rIdx[(k * 20 + t) * 3 + v] = k * 12 + AS_ICO_F[t * 3 + v];
  st.rockGeo.setIndex(new THREE.BufferAttribute(rIdx, 1));
  st.rockGeo.setDrawRange(0, 0);
  var rocks = new THREE.Mesh(st.rockGeo, new THREE.ShaderMaterial({ uniforms: { sun: shared.sun, lit: shared.lit, albedo: { value: new THREE.Vector3(info.albedo[0] * 0.8, info.albedo[1] * 0.8, info.albedo[2] * 0.8) },
    ambient: shared.ambient, fade: shared.fade, metre: shared.metre }, vertexShader: AS_ROCK_VERT, fragmentShader: AS_ROCK_FRAG }));
  rocks.frustumCulled = false;
  grp.add(rocks);
  st.rocks = rocks;
  if (st.adopt) rocks.visible = false;   // the ground stood on had no scattered stones of the site's: none appear as the rover is called up
  // An atmosphere's sky, when the body has one.
  if (info.sky) {
    var sk = info.sky;
    st.skyUni = { day: { value: new THREE.Vector3(sk.day[0], sk.day[1], sk.day[2]) }, high: { value: new THREE.Vector3(sk.high[0], sk.high[1], sk.high[2]) },
      dusk: { value: new THREE.Vector3(sk.dusk[0], sk.dusk[1], sk.dusk[2]) }, sunZ: { value: 1 }, fade: shared.fade };
    var domeGeo = new THREE.SphereGeometry(1, 24, 12);
    domeGeo.rotateX(Math.PI / 2);
    var dome = new THREE.Mesh(domeGeo, new THREE.ShaderMaterial({ uniforms: st.skyUni, vertexShader: AS_SKY_VERT, fragmentShader: AS_SKY_FRAG,
      side: AE_THREE_BACK_SIDE, depthWrite: false, depthTest: false }));
    dome.renderOrder = -10;
    dome.frustumCulled = false;
    dome.matrixAutoUpdate = false;
    st.dome = dome;
    S.scene.add(dome);
  }
  st.parts = [];
  st.models = {};
  st.tracks = null;
}
// The 12 corners and 20 faces of the icosahedron a rock is made from.
var AS_ICO_T = (1 + Math.sqrt(5)) / 2;
var AS_ICO_V = [[-1, AS_ICO_T, 0], [1, AS_ICO_T, 0], [-1, -AS_ICO_T, 0], [1, -AS_ICO_T, 0], [0, -1, AS_ICO_T], [0, 1, AS_ICO_T],
  [0, -1, -AS_ICO_T], [0, 1, -AS_ICO_T], [AS_ICO_T, 0, -1], [AS_ICO_T, 0, 1], [-AS_ICO_T, 0, -1], [-AS_ICO_T, 0, 1]].map(function (v) { var l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; });
var AS_ICO_F = [0, 11, 5, 0, 5, 1, 0, 1, 7, 0, 7, 10, 0, 10, 11, 1, 5, 9, 5, 11, 4, 11, 10, 2, 10, 7, 6, 7, 1, 8,
  3, 9, 4, 3, 4, 2, 3, 2, 6, 3, 6, 8, 3, 8, 9, 4, 9, 5, 2, 4, 11, 6, 2, 10, 8, 6, 7, 9, 8, 1];

// What stands on the ground now (the site's own parts and the rover's); rebuilt around a new middle when the view moves off.
function _asRebuildGround(st, cx, cy) {
  st.cx = cx; st.cy = cy;
  // With the ground view under the visit (almanac-standhost.js) the site's own patch is not drawn: only the rocks follow.
  if (st.host && st.host.live) { _asRebuildRocks(st, cx, cy); return; }
  var pos = st.gpos, nor = st.gnor, nr = AS_PATCH_RINGS + 1, ns = AS_PATCH_SEGS, i, s;
  for (i = 0; i < nr; i++) {
    var r = st.ringR[i], far = r > AS_PATCH_NEAR_RINGS_M;
    for (s = 0; s < ns; s++) {
      var a = s / ns * 2 * Math.PI, x = cx + r * Math.cos(a), y = cy + r * Math.sin(a), o = (i * ns + s) * 3;
      pos[o] = x; pos[o + 1] = y; pos[o + 2] = _asGroundAt(st, x, y, far);
    }
  }
  // Normals from the neighbours in the grid: along the ring and across it.
  for (i = 0; i < nr; i++) {
    for (s = 0; s < ns; s++) {
      var o2 = (i * ns + s) * 3, ip = Math.min(nr - 1, i + 1), im = Math.max(0, i - 1);
      var o3 = (i * ns + (s + 1) % ns) * 3, o4 = (i * ns + (s + ns - 1) % ns) * 3, o5 = (ip * ns + s) * 3, o6 = (im * ns + s) * 3;
      var t1 = [pos[o3] - pos[o4], pos[o3 + 1] - pos[o4 + 1], pos[o3 + 2] - pos[o4 + 2]];
      var t2 = i === 0 ? [pos[o5] - pos[o2], pos[o5 + 1] - pos[o2 + 1], pos[o5 + 2] - pos[o2 + 2]] : [pos[o5] - pos[o6], pos[o5 + 1] - pos[o6 + 1], pos[o5 + 2] - pos[o6 + 2]];
      var n = _aeCross(t1, t2);
      if (n[2] < 0) n = [-n[0], -n[1], -n[2]];
      n = _aeLen(n) < 1e-12 ? [0, 0, 1] : _aeNorm(n);
      nor[o2] = n[0]; nor[o2 + 1] = n[1]; nor[o2 + 2] = n[2];
    }
  }
  st.groundGeo.attributes.position.needsUpdate = true;
  st.groundGeo.attributes.normal.needsUpdate = true;
  _asRebuildRocks(st, cx, cy);
}
function _asRebuildRocks(st, cx, cy) {
  var pos = st.rockPos, tone = st.rockTone, count = 0, cell = AS_ROCK_CELL_M, reach = AS_ROCK_REACH_M;
  var i0 = Math.floor((cx - reach) / cell), i1 = Math.floor((cx + reach) / cell), j0 = Math.floor((cy - reach) / cell), j1 = Math.floor((cy + reach) / cell);
  for (var j = j0; j <= j1 && count < AS_ROCK_MAX; j++) {
    for (var i = i0; i <= i1 && count < AS_ROCK_MAX; i++) {
      var n = _asHash(i, j, 21) > 0.5 * st.info.rocks ? 0 : _asHash(i, j, 22) < 0.7 ? 1 : 2;
      for (var k = 0; k < n && count < AS_ROCK_MAX; k++) {
        var x = (i + _asHash(i, j, 30 + k)) * cell, y = (j + _asHash(i, j, 40 + k)) * cell;
        if (Math.hypot(x - cx, y - cy) > reach) continue;
        var keep = true;
        for (var p = 0; p < st.keepOut.length; p++) if (Math.hypot(x - st.keepOut[p][0], y - st.keepOut[p][1]) < st.keepOut[p][2]) keep = false;
        if (!keep) continue;
        var size = 0.07 + 0.55 * Math.pow(_asHash(i, j, 50 + k), 3.2), z = _asGroundAt(st, x, y, false) - size * 0.3;
        var sx = size * (0.8 + 0.6 * _asHash(i, j, 60 + k)), sy = size * (0.8 + 0.6 * _asHash(i, j, 70 + k)), sz = size * (0.5 + 0.4 * _asHash(i, j, 80 + k));
        var rot = _asHash(i, j, 90 + k) * 6.2832, c = Math.cos(rot), s = Math.sin(rot), tn = 0.7 + 0.5 * _asHash(i, j, 100 + k);
        for (var v = 0; v < 12; v++) {
          var w = 0.85 + 0.3 * _asHash(i + v * 7, j + v * 13, 110 + k), q = AS_ICO_V[v], o = (count * 12 + v) * 3;
          var lx = q[0] * sx * w, ly = q[1] * sy * w;
          pos[o] = x + lx * c - ly * s; pos[o + 1] = y + lx * s + ly * c; pos[o + 2] = z + sz * (q[2] * w + 0.3);
          tone[count * 12 + v] = tn * (0.85 + 0.3 * _asHash(i + v, j, 120 + k));
        }
        count++;
      }
    }
  }
  st.rockGeo.setDrawRange(0, count * 20 * 3);
  st.rockGeo.attributes.position.needsUpdate = true;
  st.rockGeo.attributes.tone.needsUpdate = true;
}

// ── Parts: a model standing in the frame, with its shadow ──
function _asModelUrlKey(m) { return /^(ms|site)-/.test(m) ? m : 'site-' + m; }   // a mission's own model (ms-*, almanac-missions.js) stands in a visit too (almanac-padview.js)
function _asModelReady(st, m) {
  var key = _asModelUrlKey(m);
  if (st.models[m]) return st.models[m];
  _aeCraftLoad(key);
  var d = _aeCraftData(key);
  if (!d) return null;
  var S = _ae.gl, I = _aeCraftBuild(S, key);
  S.scene.remove(I.root);
  I.root.visible = true;
  I.uni.fill.value = 0.1;
  I.root.children.forEach(function (c) { if (c.material) c.material.side = AE_THREE_DOUBLE_SIDE; });   // the written models are not wound one way
  st.models[m] = I;
  I.data = d;
  return I;
}
// A part of `model` at (x, y) heading hdg (degrees from north, clockwise), standing on the ground there.
function _asPartAdd(st, model, x, y, hdgDeg, opts) {
  var I = _asModelReady(st, model);
  if (!I) return null;
  var S = _ae.gl, THREE = S.THREE, d = I.data;
  var holder = new THREE.Group();
  holder.rotation.order = 'ZXY';
  var root = I.root.clone();
  if (typeof _aeCraftSiteHd === 'function') _aeCraftSiteHd(I, root);   // the HD ZIM's full model, when it has one (almanac-earth.js)
  root.scale.setScalar(d.metres);
  root.position.set(d.mid[0], d.mid[1], d.mid[2]);
  holder.add(root);
  st.group.add(holder);
  var su = { model: { value: new THREE.Matrix4() }, sun: { value: new THREE.Vector3(0, 0, 1) }, ground: { value: 0 }, lift: { value: AS_SHADOW_LIFT_M }, metre: st.shared.metre,
    albedo: st.shared.albedo, ambient: st.shared.ambient, fade: st.shared.fade, haze: st.groundUni.haze };
  var shadow = new THREE.Mesh(I.root.children[0].geometry, new THREE.ShaderMaterial({ uniforms: su, vertexShader: AS_SHADOW_VERT, fragmentShader: AS_SHADOW_FRAG }));
  shadow.frustumCulled = false;
  shadow.material.polygonOffset = true; shadow.material.polygonOffsetFactor = -2; shadow.material.polygonOffsetUnits = -4;
  st.group.add(shadow);
  var part = { model: model, holder: holder, shadow: shadow, su: su, mid: d.mid, x: x, y: y, z: 0, hdg: _aeRad(-hdgDeg), pitch: 0, roll: 0, spin: 0, opts: opts || {}, size: Math.max(d.span * d.metres, 0.5) };
  st.parts.push(part);
  return part;
}
function _asPartPlace(st, p, x, y, z, hdg, pitch, roll, spin, groundZ) {
  p.x = x; p.y = y; p.z = z; p.hdg = hdg; p.pitch = pitch || 0; p.roll = roll || 0; p.spin = spin || 0;
  var h = p.holder;
  h.position.set(x, y, z);
  h.rotation.set(p.pitch + p.spin, p.roll, hdg);
  h.updateMatrix();
  // The shadow's matrix: the holder's own placement, then the box's centre (the model is stored centred on its box).
  var m = p.su.model.value;
  m.copy(h.matrix);
  var e = m.elements, mx = p.mid[0], my = p.mid[1], mz = p.mid[2];
  e[12] += e[0] * mx + e[4] * my + e[8] * mz; e[13] += e[1] * mx + e[5] * my + e[9] * mz; e[14] += e[2] * mx + e[6] * my + e[10] * mz;
  p.su.ground.value = groundZ == null ? z : groundZ;
}
// A rover's meshes: its body and a wheel for each hub (the assemblies table of sites-v1.json, or the rover this body drives).
function _asRoverModels(rover) {
  var bm = _asData.models[rover.body], wm = _asData.models[rover.wheel];
  return { body: rover.body, wheel: rover.wheel, at: wm && wm.at ? wm.at : bm.wheels.at, radius: wm && wm.radius ? wm.radius : bm.wheels.radius };
}
function _asRoverPartsAdd(st, rm, x, y, hdgDeg) {
  var body = _asPartAdd(st, rm.body, x, y, hdgDeg), wheels = [];
  if (!body) return null;
  for (var i = 0; i < rm.at.length; i++) {
    var w = _asPartAdd(st, rm.wheel, x, y, hdgDeg);
    if (!w) { _asPartRemove(st, body); wheels.forEach(function (q) { _asPartRemove(st, q); }); return null; }
    wheels.push(w);
  }
  return { body: body, wheels: wheels, rm: rm, hubs: rm.at };
}
function _asPartRemove(st, p) {
  p.holder.parent.remove(p.holder); p.shadow.parent.remove(p.shadow);
  st.parts.splice(st.parts.indexOf(p), 1);
}
// Where a rover's wheels stand: the ground under each hub, the body's height (their mean) and the plane through them.
function _asWheelsGround(st, at, x, y, hdg) {
  var n = at.length, c = Math.cos(hdg), sn = Math.sin(hdg), hs = [], mean = 0, i;
  for (i = 0; i < n; i++) {
    var wx = x + at[i][0] * c - at[i][1] * sn, wy = y + at[i][0] * sn + at[i][1] * c;
    hs.push(_asGroundAt(st, wx, wy, false));
    mean += hs[i] / n;
  }
  var sf = 0, sr = 0, df = 0, dr = 0;
  for (i = 0; i < n; i++) { sf += at[i][1] * (hs[i] - mean); df += at[i][1] * at[i][1]; sr += at[i][0] * (hs[i] - mean); dr += at[i][0] * at[i][0]; }
  return { hs: hs, mean: mean, pitch: Math.atan(df ? sf / df : 0), roll: -Math.atan(dr ? sr / dr : 0) };
}
// Put a rover's meshes down: body at z tilted by pitch and roll, each wheel on its ground (or, airborne, hanging from the body).
// A wheel hangs from its mount on the body by a suspension that travels this share of the wheel's radius either way: on ground
// the body cannot follow (steeper than its tilt allows, or carried a long way in one frame) the wheel stays with the body, short of
// the ground, instead of leaving it ("going up hills and driving fast the thing don't stay together").
var AS_WHEEL_TRAVEL_R = 0.6;
// The height a hub's mount stands at, in the body's own tilt (the holder turns pitch about x, then roll about y: three's 'ZXY').
function _asMountZ(z, pitch, roll, lx, ly) {
  return z + ly * Math.sin(pitch) - lx * Math.sin(roll) * Math.cos(pitch);
}
// The body's height held where every wheel can still reach the ground: the suspension's stops. The body eases toward the
// wheels' mean height and its tilt eases toward the slope, so on a climb, a crest or a long step it is behind the ground; its
// mounts are carried to within a wheel's travel of the ground under each, instead of the wheel being clamped below the surface.
function _asRideSpan(pitch, roll, hubs, hs, travel) {
  var lo = -Infinity, hi = Infinity;
  for (var i = 0; i < hubs.length; i++) {
    var want = hs[i] - _asMountZ(0, pitch, roll, hubs[i][0], hubs[i][1]);
    lo = Math.max(lo, want - travel); hi = Math.min(hi, want + travel);
  }
  return [lo, hi];
}
function _asRideZ(z, pitch, roll, hubs, hs, travel) {
  var s = _asRideSpan(pitch, roll, hubs, hs, travel);
  return s[0] > s[1] ? s[0] : _aeClamp(z, s[0], s[1]);   // (a body this far from the ground's plane rides on its highest wheel)
}
function _asRoverPlace(st, R, x, y, hdg, z, pitch, roll, spin, gnd, airborne) {
  var at = R.hubs, c = Math.cos(hdg), sn = Math.sin(hdg), travel = AS_WHEEL_TRAVEL_R * R.rm.radius;
  if (!airborne) z = _asRideZ(z, pitch, roll, at, gnd.hs, travel);
  _asPartPlace(st, R.body, x, y, z, hdg, pitch, roll, 0, gnd.mean);
  for (var i = 0; i < at.length; i++) {
    var wx = x + at[i][0] * c - at[i][1] * sn, wy = y + at[i][0] * sn + at[i][1] * c;
    var base = airborne ? Math.max(gnd.hs[i], z) : gnd.hs[i], rest = _asMountZ(z, pitch, roll, at[i][0], at[i][1]) + at[i][2];
    _asPartPlace(st, R.wheels[i], wx, wy, _aeClamp(base + at[i][2], rest - travel, rest + travel), hdg, 0, 0, spin, gnd.mean);
  }
}
// A part stands only between its `from` and `until` instants (sites-v1.json, ms): nothing before a landing, the Lunar Module's
// ascent stage until its liftoff (after it only the descent stage stays), a flag or a rover from the landing on.
function _asHasTimedParts(st) { return !!(st.def && st.def.parts || []).some(function (pd) { return pd.from !== undefined || pd.until !== undefined; }); }
// Whether a part's time is known: a site with parts that come and go sets each one's `timeOn` (_asPartsByTime), and until it has, the part is neither shown nor drawn anywhere.
function _asPartTimeSet(st, p) { return p.timeOn !== undefined || !_asHasTimedParts(st); }
function _asPartsByTime(st) {
  if (st.pvActive && typeof _pvShow === 'function') _pvShow(st);   // the pad view's vehicle parts (almanac-padview.js)
  var defs = st.def ? st.def.parts : [];
  if (!st.placed || !_asHasTimedParts(st)) return;
  var ms = st.ascent ? st.ascent.ms : _aeDisplayMs();   // a liftoff being watched has its own time
  defs.forEach(function (pd, n) {
    var got = st.siteParts[n];
    if (!got) return;
    var on = (pd.from === undefined || ms >= pd.from) && (pd.until === undefined || ms < pd.until);
    if (st.ascent && pd.m === 'lm-ascent') { on = true; _asAscentPlace(st, pd, got); }
    (got.hubs ? [got.body].concat(got.wheels) : [got]).forEach(function (p) { p.timeOn = on; p.holder.visible = on; p.shadow.visible = on; });   // (timeOn: _aeSiteLight folds it into the one visibility it gives each part)
  });
}
// The ascent stage where the flight has it: up the Lunar Module's way and forward along the bearing it faces.
function _asAscentPlace(st, pd, got) {
  var a = st.ascent, row = _asAscentRow(a), x = (pd.x || 0) + Math.sin(a.front) * row[1], y = (pd.y || 0) + Math.cos(a.front) * row[1], z0 = _asGroundAt(st, pd.x || 0, pd.y || 0, false);
  _asPartPlace(st, got, x, y, z0 + row[2] + (pd.z || 0), got.hdg, -row[3], 0, 0, z0);
}
// ── Footpaths and rover tracks (def.tracks rows {pts: [[x, y], ...], w}): faint dark ribbons laid on the ground ──
var AS_TRACK_STEP_M = 1.5, AS_TRACK_UP_M = 0.04, AS_TRACK_OPACITY = 0.14, AS_TRACK_WIDTH_M = 0.4;   // a person's trail: a slight darkening, soft at the edges
var AS_TRACK_FADE_M = [40, 260];   // gone from the picture by here: far off a trail is a pixel, and a pixel flickers
// A row's points as a ribbon: a pair of vertices every AS_TRACK_STEP_M along the line, each pair draped on the ground.
function _asTrackRibbon(st, row, pos, side, idx) {
  var hw = AS_TRACK_WIDTH_M / 2, pts = row.pts, base = pos.length / 3, n = 0;
  for (var i = 0; i < pts.length - 1; i++) {
    var a = pts[i], b = pts[i + 1], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, steps = Math.max(1, Math.ceil(len / AS_TRACK_STEP_M));
    var nx = -(b[1] - a[1]) / len * hw, ny = (b[0] - a[0]) / len * hw;
    for (var k = i ? 1 : 0; k <= steps; k++) {
      var x = a[0] + (b[0] - a[0]) * k / steps, y = a[1] + (b[1] - a[1]) * k / steps;
      pos.push(x + nx, y + ny, _asGroundAt(st, x + nx, y + ny, false) + AS_TRACK_UP_M, x - nx, y - ny, _asGroundAt(st, x - nx, y - ny, false) + AS_TRACK_UP_M);
      side.push(1, -1);
      if (n) { var v = base + n * 2; idx.push(v - 2, v - 1, v, v - 1, v + 1, v); }
      n++;
    }
  }
}
function _asTracksBuild(st) {
  var rows = st.def && st.def.tracks;
  if (!rows || !rows.length || st.tracksMesh) return;
  var THREE = _ae.gl.THREE, pos = [], side = [], idx = [];
  rows.forEach(function (row) { _asTrackRibbon(st, row, pos, side, idx); });
  var geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  geo.setAttribute('side', new THREE.BufferAttribute(new Float32Array(side), 1));
  geo.setIndex(idx);
  // The shipped three has no MeshBasicMaterial: a shader that paints one dark, mostly clear colour.
  var mat = new THREE.ShaderMaterial({ uniforms: { opacity: { value: AS_TRACK_OPACITY }, metre: st.shared.metre, fade: { value: new THREE.Vector2(AS_TRACK_FADE_M[0], AS_TRACK_FADE_M[1]) } },
    side: AE_THREE_DOUBLE_SIDE, transparent: true, depthWrite: false,
    vertexShader: 'uniform float metre; attribute float side; varying float vSide; varying float vDist;\nvoid main() { vSide = side; vec4 mv = modelViewMatrix * vec4(position, 1.0); vDist = length(mv.xyz) / metre; gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'uniform float opacity; uniform vec2 fade; varying float vSide; varying float vDist;\nvoid main() { float a = opacity * (1.0 - smoothstep(0.2, 1.0, abs(vSide))) * (1.0 - smoothstep(fade.x, fade.y, vDist)); gl_FragColor = vec4(0.05, 0.05, 0.05, a); }' });
  mat.polygonOffset = true; mat.polygonOffsetFactor = -3; mat.polygonOffsetUnits = -6;
  var mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false;
  st.group.add(mesh);
  st.tracksMesh = mesh;
}
// The parts the site stands: each where sites-v1.json says, on the ground there.
function _asPlaceSiteParts(st) {
  if (st.placed) return;
  var defs = st.def ? st.def.parts : [], ok = true;
  defs.forEach(function (pd, n) {
    if (st.siteParts[n] || n === st.parkedIdx) return;   // (a parked vehicle that is the one driven is not put down)
    var asm = _asData.rovers && _asData.rovers[pd.m];
    var got = asm ? _asRoverPartsAdd(st, _asRoverModels(asm), pd.x || 0, pd.y || 0, pd.h || 0) : _asPartAdd(st, pd.m, pd.x || 0, pd.y || 0, pd.h || 0, pd);
    if (!got) { ok = false; return; }
    st.siteParts[n] = got;
  });
  if (!ok) return;
  st.keepOut = [];
  defs.forEach(function (pd, n) {
    var got = st.siteParts[n], x = pd.x || 0, y = pd.y || 0, hdg = _aeRad(-(pd.h || 0));
    if (!got) return;
    if (got.hubs) {
      var g = _asWheelsGround(st, got.hubs, x, y, hdg);
      _asRoverPlace(st, got, x, y, hdg, g.mean, g.pitch, g.roll, 0, g, false);
      st.keepOut.push([x, y, 3.5]);
    } else {
      var z = _asGroundAt(st, x, y, false);
      _asPartPlace(st, got, x, y, z + (pd.z || 0), got.hdg, 0, 0, 0, z);
      st.keepOut.push([x, y, got.size * 0.6 + 1.5]);
    }
  });
  st.placed = true;
  st.tilesKey = _asGroundKey(st);
  _asTracksBuild(st);
  st.cx = 1e9;   // the rocks keep clear of them
}

