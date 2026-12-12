// Io's volcanic plumes (Pele and Prometheus, AE_PHEN.plumes in almanac-earth.js, the sources in the Almanac's reference), drawn from orbit and from the ground. Loaded when
// Io's disc is big enough to show one, or a visit to Io's ground opens (never with the view).
//
// A plume's shape is the one the physics gives: gas leaves the vent at a speed that carries it to the plume's height H against Io's gravity, and what is thrown at every
// angle falls back along ballistic arcs whose outer envelope is a paraboloid, z = H - r^2 / (4 H): an umbrella that stands H high over the vent and lands a ring 2 H
// away (Pele's 300 km gives a ring 1,200 km wide, the width the Voyager and Galileo pictures show). Distance r is along the surface and z over it, so the umbrella
// follows the world's curve. A thin bright column stands in the middle. Only the outline is drawn, as a faint shell of fine dust: the real density is not known.
var AP_SHELL_SEG = 64, AP_SHELL_RINGS = 24, AP_CORE_SEG = 12, AP_CORE_RINGS = 12;
var AP_TINT = [1.0, 0.96, 0.78], AP_ALPHA = 0.7, AP_CORE_ALPHA = 0.85, AP_CORE_WIDTH = 0.03, AP_CORE_TOP = 0.8;   // pale sulphur-bright dust, not the grey a thin dark tint gives over black space (set by eye); the column's radius and top as shares of H
var AP_STAND_LIT = 0.9;     // the dust's radiance as a share of the sunlit ground's (set by eye)
var AP_ORBIT_LIT = 0.95;

var AP_VERT = [
  'attribute vec3 aP; attribute float aKind;',
  'uniform vec3 uC, uU, uE, uN, uSun; uniform float uR, uH;',
  'varying float vS; varying float vKind; varying float vLit; varying float vEdge; varying vec3 vNv; varying vec3 vView;',
  'void main() {',
  '  float s = aP.z, rr, z, dz;',
  '  if (aKind < 0.5) { rr = 2.0 * uH * s; z = uH * (1.0 - s * s); dz = -2.0 * uH * s; }',   // the umbrella: s 0 at the top, 1 at the ring on the ground
  '  else { rr = uH * ' + AP_CORE_WIDTH + ' * (1.0 - 0.5 * s); z = uH * ' + AP_CORE_TOP + ' * s; dz = 0.0; }',   // the column: s 0 at the foot
  '  float a = rr / uR;',
  '  vec3 T = aP.x * uE + aP.y * uN, up = uU * cos(a) + T * sin(a), outw = -uU * sin(a) + T * cos(a);',
  '  vec3 pos = uC + (uR + z) * up;',
  '  vec3 n = aKind < 0.5 ? normalize(outw * (-dz) + up * 2.0 * uH) : outw;',
  '  vS = s; vKind = aKind; vLit = smoothstep(-0.12, 0.1, dot(up, uSun));',
  '  vec4 mv = modelViewMatrix * vec4(pos, 1.0);',
  '  vNv = normalize(mat3(modelViewMatrix) * n); vView = normalize(-mv.xyz);',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
var AP_FRAG = [
  'uniform vec3 uTint; uniform float uAlpha, uCoreAlpha, uLitK, uFade;',
  'varying float vS; varying float vKind; varying float vLit; varying vec3 vNv; varying vec3 vView;',
  'void main() {',
  '  float edge = 1.0 - abs(dot(normalize(vNv), normalize(vView)));',
  '  float a;',
  '  if (vKind < 0.5) a = uAlpha * (0.2 + 0.8 * pow(edge, 1.5)) * mix(1.0, 0.4, vS) * smoothstep(0.0, 0.06, 1.0 - vS);',
  '  else a = uCoreAlpha * (0.3 + 0.7 * pow(edge, 0.7)) * (1.0 - vS * 0.7) * smoothstep(0.0, 0.05, vS);',
  '  gl_FragColor = vec4(uTint * uLitK, a * vLit * uFade);',
  '}'
].join('\n');

// One plume's mesh: the umbrella then the column, one draw, placed by the uniforms (a world's centre, radius, the vent's up and tangents, the plume's height).
function _apPlumeMesh(THREE) {
  var pos = [], kind = [], idx = [], v = 0;
  function shell(seg, rings, k) {
    var base = v;
    for (var j = 0; j <= rings; j++) for (var i = 0; i < seg; i++) { var ang = i / seg * 2 * Math.PI; pos.push(Math.cos(ang), Math.sin(ang), j / rings); kind.push(k); v++; }
    for (var j2 = 0; j2 < rings; j2++) for (var i2 = 0; i2 < seg; i2++) {
      var p = base + j2 * seg + i2, q = base + j2 * seg + (i2 + 1) % seg;
      idx.push(p, q, p + seg, q, q + seg, p + seg);
    }
  }
  shell(AP_SHELL_SEG, AP_SHELL_RINGS, 0);
  shell(AP_CORE_SEG, AP_CORE_RINGS, 1);
  var geo = new THREE.BufferGeometry();
  geo.setAttribute('aP', new THREE.BufferAttribute(new Float32Array(pos), 3));
  geo.setAttribute('aKind', new THREE.BufferAttribute(new Float32Array(kind), 1));
  geo.setIndex(idx);
  var uni = {
    uC: { value: new THREE.Vector3() }, uU: { value: new THREE.Vector3(0, 0, 1) }, uE: { value: new THREE.Vector3(1, 0, 0) }, uN: { value: new THREE.Vector3(0, 1, 0) },
    uSun: { value: new THREE.Vector3(0, 0, 1) }, uR: { value: 1 }, uH: { value: 1 }, uTint: { value: new THREE.Vector3(AP_TINT[0], AP_TINT[1], AP_TINT[2]) },
    uAlpha: { value: AP_ALPHA }, uCoreAlpha: { value: AP_CORE_ALPHA }, uLitK: { value: 1 }, uFade: { value: 1 }
  };
  var mesh = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms: uni, vertexShader: AP_VERT, fragmentShader: AP_FRAG, transparent: true, depthWrite: false, side: AE_THREE_DOUBLE_SIDE }));
  mesh.frustumCulled = false; mesh.renderOrder = 5;
  return { mesh: mesh, uni: uni, geo: geo };
}

// The vent as a unit vector from the world's centre, in the frame whose up is (lat0, lon0)'s and whose x, y are east, north there: the angle from there and the bearing.
function _apVentFrom(lat0, lon0, lat1, lon1) {
  var gc = _aeGreatCircle(lat0, lon0, lat1, lon1, 1), c = gc.d, brg = gc.bearing;
  return { c: c, brg: brg, km: c * AE_STAND_BODIES.io.km, u: [Math.sin(c) * Math.sin(brg), Math.sin(c) * Math.cos(brg), Math.cos(c)] };
}
// Two unit tangents at a point with unit up u (any pair that makes a right-handed set).
function _apTangents(u) {
  var ref = Math.abs(u[2]) > 0.99 ? [1, 0, 0] : [0, 0, 1], e = _aeNorm(_aeCross(ref, u));
  return [e, _aeCross(u, e)];
}
function _apSet(P, centre, R, u, h, sun) {
  var t = _apTangents(u), U = P.uni;
  U.uC.value.set(centre[0], centre[1], centre[2]); U.uR.value = R; U.uH.value = h;
  U.uU.value.set(u[0], u[1], u[2]); U.uE.value.set(t[0][0], t[0][1], t[0][2]); U.uN.value.set(t[1][0], t[1][1], t[1][2]);
  U.uSun.value.set(sun[0], sun[1], sun[2]);
}

// ── From orbit ──
// Children of Io's sphere (body-fixed, so they turn with it): the world's radius is its own in Earth radii and the height the same in those.
function _aePlumeOrbit(p, sun) {
  var THREE = _ae.gl.THREE, b = p.b, E = p.mesh.matrix.elements, ls = [sun[0] * E[0] + sun[1] * E[1] + sun[2] * E[2], sun[0] * E[4] + sun[1] * E[5] + sun[2] * E[6], sun[0] * E[8] + sun[1] * E[9] + sun[2] * E[10]];
  if (!p.plumes) {
    p.plumes = AE_PHEN.plumes.map(function (v) {
      var P = _apPlumeMesh(THREE), u = _aeUnitVec(v.lat, v.lon);
      _apSet(P, [0, 0, 0], b.r, u, v.km / AE_EARTH_RADIUS_KM, ls);
      P.uni.uLitK.value = AP_ORBIT_LIT; P.vent = v;
      p.mesh.add(P.mesh);
      return P;
    });
  }
  p.plumes.forEach(function (P) { P.uni.uSun.value.set(ls[0], ls[1], ls[2]); });
}

// ── From the ground ──
var AP_STAND_FAR_KM = 4000;   // a plume farther than this (round Io's far side: the world is in the way anyway) is not made
function _aePlumeStand(st, view, now) {
  if (st.key !== 'io' || !st.scene || !st.fr || !st.photo) return;
  var THREE = _ae.gl.THREE, R = st.b.km * 1000, centre = [0, 0, -(R + st.h0)];
  if (!st.plumes) {
    st.plumes = AE_PHEN.plumes.map(function (v) {
      var P = _apPlumeMesh(THREE), f = _apVentFrom(st.lat, st.lon, v.lat, v.lon);
      _apSet(P, centre, R, f.u, v.km * 1000, st.fr.sun);
      P.vent = v; P.km = f.km;
      st.scene.add(P.mesh); st.geo.push(P.geo); st.mats.push(P.mesh.material);
      return P;
    });
  }
  var ph = st.photo, L = AP_STAND_LIT * ph.sunE[0] / Math.PI, k = _aeStandKg(st, ph), lit = Math.pow(1 - Math.exp(-L * k), 1 / AE_ST_GAMMA_N);
  st.plumes.forEach(function (P) { P.uni.uSun.value.set(st.fr.sun[0], st.fr.sun[1], st.fr.sun[2]); P.uni.uLitK.value = lit; P.mesh.visible = P.km < AP_STAND_FAR_KM; });
}
