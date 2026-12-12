// Saturn's rings from the UFO (almanac-fly.js calls _aeRingsStep each step while the craft is within reach of them; loaded then, never with the view).
//
// What the craft passes through is the real structure at the real scale: three nested lattices of particles, from about 10 cm to metres across, whose counts come from each ring's
// optical depth and a power-law size distribution n(a) ~ a^-q, between the gaps that are there (the Cassini Division, the Encke Gap, the Keeler Gap). The flat sheet the planet
// view draws fades out within a few km of the craft, where the particles take over. The craft's pace follows its height over the ring plane: it slows toward the plane and
// crosses it at a pace a person can watch. Every number is a row of the Almanac reference with its source (almanac-tables.js: rings.*).
//
// Optical depth tau is the share of the sky a ring's particles cover looking straight through: tau = pi * N0 * integral of a^(2-q) da over the sizes, so a ring's particle
// count follows from tau, q and the largest and smallest sizes: N0 = tau / (pi * integral), and the number per square metre between two sizes is N0 * integral of a^-q da.
var AR_KM_FROM = 74491, AR_KM_TO = 136770;      // the C ring's inner edge and the A ring's outer edge, km from the planet's centre (PDS Rings Node table)
// The bands: edges (km), normal optical depth, power-law index q, the smallest and largest particle (m), the ring's thickness (m).
// The thickness of the Cassini Division is a dynamical estimate (3 to 5 m); the optical depth of the B ring runs 0.4 to 5 and one middle value stands for all of it.
var AR_BANDS = [
  { key: 'C', from: 74491, to: 91975, tau: 0.1, q: 3.16, aMin: 0.0042, aMax: 11, thick: 5 },
  { key: 'B', from: 91975, to: 117570, tau: 2, q: 2.8, aMin: 0.005, aMax: 7, thick: 10 },
  { key: 'CD', from: 117570, to: 122050, tau: 0.15, q: 2.85, aMin: 0.0041, aMax: 8.9, thick: 5 },
  { key: 'A', from: 122050, to: 133589 - 162.5, tau: 0.5, q: 2.9, aMin: 0.0025, aMax: 7.5, thick: 20 },
  { key: 'A', from: 133589 + 162.5, to: 136505 - 17.5, tau: 0.5, q: 3.05, aMin: 0.004, aMax: 7.5, thick: 20 },
  { key: 'A', from: 136505 + 17.5, to: 136770, tau: 0.5, q: 3.05, aMin: 0.004, aMax: 7.5, thick: 20 }
];
var AR_GAPS = [{ key: 'encke', centre: 133589, width: 325 }, { key: 'keeler', centre: 136505, width: 35 }];   // km
var AR_CLASSES = [[0.1, 0.6], [0.6, 3], [3, 13]];   // the three lattices' particle sizes (m): the smallest drawn is 10 cm, the largest in any ring is 11 m (a lattice of its own)
var AR_PER_LATTICE = 1500, AR_SIZE_Q = 3;           // particles in each lattice at the densest band; the index the sizes drawn follow
var AR_M_PER_KM = 1000;
function _arBandAt(km) {
  for (var i = 0; i < AR_BANDS.length; i++) if (km >= AR_BANDS[i].from && km < AR_BANDS[i].to) return AR_BANDS[i];
  return null;   // a gap, or off the rings
}
// Integral of a^p from lo to hi (p not -1).
function _arPow(p, lo, hi) { return (Math.pow(hi, p + 1) - Math.pow(lo, p + 1)) / (p + 1); }
// A band's particles per square metre of ring in each class (sizes clipped to what the band has), and the optical depth the class carries.
function _arCounts(band) {
  var n0 = band.tau / (Math.PI * _arPow(2 - band.q, band.aMin, band.aMax));
  return AR_CLASSES.map(function (c) {
    var lo = Math.max(c[0], band.aMin), hi = Math.min(c[1], band.aMax);
    if (hi <= lo) return { perM2: 0, tau: 0 };
    return { perM2: n0 * _arPow(-band.q, lo, hi), tau: Math.PI * n0 * _arPow(2 - band.q, lo, hi) };
  });
}
// The densest band's count in each class: what each lattice's size is set by. A thinner band keeps a share of the lattice's particles, a gap none.
var AR_REF = AR_BANDS.reduce(function (m, b) { var c = _arCounts(b); return c.map(function (x, i) { return Math.max(x.perM2, m[i] || 0); }); }, []);
function _arKeep(km, cls) { var b = _arBandAt(km); return b ? _arCounts(b)[cls].perM2 / AR_REF[cls] : 0; }
// Each lattice's side (m): its particles at the densest band's density fill AR_PER_LATTICE.
var AR_SIDE_M = AR_REF.map(function (n) { return Math.sqrt(AR_PER_LATTICE / n); });
function _arThickAt(km) { var b = _arBandAt(km); return b ? b.thick : 0; }
var AR_THICK_MAX = AR_BANDS.reduce(function (m, b) { return Math.max(m, b.thick); }, 0);

// The pace over the ring plane. The craft's law is its height over the nearest surface covered in AF_TAU_S; over the rings the surface that matters is the plane, so the speed limit is the height over the
// plane the same way, never under AR_PACE_MIN_MS (the pace it crosses at, m/s: slow enough to see a metre-sized particle go by, fast enough to cross). Returns the share of the usual speed (0..1].
var AR_PACE_MIN_MS = 30, AR_PACE_REACH_KM = 20000;   // the crossing pace; the height over the plane under which it applies
function _arPaceLimitMs(hM, tauS) { return Math.max(Math.abs(hM) / tauS, AR_PACE_MIN_MS); }
function _arPaceShare(hM, usualMs, tauS) { return Math.min(1, _arPaceLimitMs(hM, tauS) / Math.max(usualMs, 1e-9)); }

// ── The lattices as drawn ──
var AR_FADE_KM = [1, 6];       // the flat sheet is gone this close to the craft and whole this far
var AR_SHOW_KM = [10, 40];     // the particles show whole under the first height over the plane and are gone at the second
var AR_ICE = [0.86, 0.82, 0.76];
var AR_MAX_PX = 26;          // a point is a flat disc: the nearest particles are held to this size, or they read as balls
var AR_EDGE = [0.3, 0.5];     // a lattice fades out between these shares of its side from the craft, so its edge is never seen
function _arKeepGlsl() {
  var lines = ['float keepAt(float km, int cls) {'];
  AR_BANDS.forEach(function (b) {
    var c = _arCounts(b).map(function (x, i) { return (x.perM2 / AR_REF[i]).toFixed(6); });
    lines.push('  if (km >= ' + b.from.toFixed(1) + ' && km < ' + b.to.toFixed(1) + ') return cls == 0 ? ' + c[0] + ' : cls == 1 ? ' + c[1] + ' : ' + c[2] + ';');
  });
  lines.push('  return 0.0;', '}');
  lines.push('float thickAt(float km) {');
  AR_BANDS.forEach(function (b) { lines.push('  if (km >= ' + b.from.toFixed(1) + ' && km < ' + b.to.toFixed(1) + ') return ' + b.thick.toFixed(1) + ';'); });
  lines.push('  return 0.0;', '}');
  return lines.join('\n');
}
var AR_VERT = [
  'attribute vec3 aP; attribute float aA, aR;',
  'uniform vec2 uOff, uCxy; uniform float uL, uCz, uPx, uCls, uVis;',
  'varying float vPx; varying float vA;',
  _arKeepGlsl(),
  'void main() {',
  '  vec2 rel = mod(aP.xy * uL - uOff + 0.5 * uL, uL) - 0.5 * uL;',
  '  float km = length(uCxy + rel * ' + (1 / AR_M_PER_KM).toFixed(4) + ');',
  '  float H = thickAt(km);',
  '  if (aR > keepAt(km, int(uCls + 0.5)) || H <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); gl_PointSize = 0.0; return; }',
  '  vec4 mv = modelViewMatrix * vec4(rel, aP.z * H - uCz, 1.0);',
  '  float distM = -mv.z * ' + '6371000.0' + ';',
  '  float px = 2.0 * aA / max(distM, 0.01) * projectionMatrix[1][1] * uPx * 0.5;',
  '  float edge = 1.0 - smoothstep(' + AR_EDGE[0].toFixed(2) + ' * uL, ' + AR_EDGE[1].toFixed(2) + ' * uL, max(abs(rel.x), abs(rel.y)));',
  '  vPx = px; vA = uVis * edge * 0.85 * min(1.0, px);',
  '  gl_PointSize = clamp(px, 1.5, ' + AR_MAX_PX.toFixed(1) + ');',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
var AR_FRAG = [
  'precision highp float; uniform vec3 uIce; uniform float uLit;',
  'varying float vPx; varying float vA;',
  'void main() {',
  '  vec2 c = gl_PointCoord - 0.5; float d = length(c);',
  '  if (d > 0.5) discard;',
  '  vec3 n = vec3(c.x * 2.0, -c.y * 2.0, sqrt(max(0.0, 1.0 - 4.0 * d * d)));',
  '  float shade = 0.18 + 0.82 * max(dot(n, normalize(vec3(-0.45, 0.55, 0.7))), 0.0);',   // a lit ball's sides: the near ones read as solid chunks, not flat discs
  '  gl_FragColor = vec4(uIce * uLit * shade, vA);',
  '}'
].join('\n');
// A lattice's particles: x, y in 0..1 over the lattice's side, z in -0.5..0.5 of the ring's thickness, size (m) drawn from the power law over the class, and a number to keep or drop it by.
function _arLatticeGeometry(THREE, cls, seed) {
  var n = AR_PER_LATTICE, P = new Float32Array(n * 3), A = new Float32Array(n), R = new Float32Array(n), s = seed >>> 0 || 1;
  function rnd() { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }
  var lo = AR_CLASSES[cls][0], hi = AR_CLASSES[cls][1], e = 1 - AR_SIZE_Q;
  for (var i = 0; i < n; i++) {
    P[3 * i] = rnd(); P[3 * i + 1] = rnd(); P[3 * i + 2] = rnd() - 0.5;
    A[i] = Math.pow(Math.pow(lo, e) + rnd() * (Math.pow(hi, e) - Math.pow(lo, e)), 1 / e);
    R[i] = rnd();
  }
  var g = new THREE.BufferGeometry();
  g.setAttribute('aP', new THREE.BufferAttribute(P, 3)); g.setAttribute('aA', new THREE.BufferAttribute(A, 1)); g.setAttribute('aR', new THREE.BufferAttribute(R, 1));
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));   // (three wants one; the shader places the points)
  return g;
}
function _arBuild(S) {
  var T = S.THREE, rings = { lattices: [] };
  AR_CLASSES.forEach(function (c, i) {
    var uni = {
      uOff: { value: new T.Vector2() }, uCxy: { value: new T.Vector2() }, uL: { value: AR_SIDE_M[i] }, uCz: { value: 0 }, uPx: { value: 1 }, uCls: { value: i }, uVis: { value: 1 },
      uIce: { value: new T.Vector3(AR_ICE[0], AR_ICE[1], AR_ICE[2]) }, uLit: { value: 1 }
    };
    var pts = new T.Points(_arLatticeGeometry(T, i, 7919 * (i + 1)), new T.ShaderMaterial({ uniforms: uni, vertexShader: AR_VERT, fragmentShader: AR_FRAG, transparent: true, depthWrite: false }));
    pts.frustumCulled = false; pts.matrixAutoUpdate = false; pts.visible = false; pts.renderOrder = 4;
    S.scene.add(pts);
    rings.lattices.push({ pts: pts, uni: uni });
  });
  return rings;
}
// The flat sheet loses its colour near the craft: the same shader, one more factor on its alpha.
var AR_SHEET_FROM = 'gl_FragColor = vec4(p.rgb * lit * 1.6 * shade * dim, p.a);';
function _arPatchSheet(S, p) {
  var m = p.ring.material;
  if (m.userData.arFade) return true;
  if (m.fragmentShader.indexOf(AR_SHEET_FROM) < 0) return false;
  m.fragmentShader = m.fragmentShader.replace('uniform vec2 ringR;', 'uniform vec2 ringR; uniform vec3 uCraftRel; uniform vec2 uFadeR;')
    .replace(AR_SHEET_FROM, 'gl_FragColor = vec4(p.rgb * lit * 1.6 * shade * dim, p.a * smoothstep(uFadeR.x, uFadeR.y, distance(vRel, uCraftRel)));');
  m.uniforms.uCraftRel = { value: new S.THREE.Vector3() };
  m.uniforms.uFadeR = { value: new S.THREE.Vector2(0, 1e-12) };
  m.userData.arFade = true; m.needsUpdate = true;
  return true;
}
// Where a craft is over the rings: in the ring plane's own axes (m), its height over the plane (m) and its distance from the planet's centre in the plane (km).
function _arFrame(sh, p) {
  var E = p.mesh.matrix.elements, x = [E[0], E[1], E[2]], y = [E[4], E[5], E[6]], z = [E[8], E[9], E[10]], rel = _aeSub(sh.pos, p.pos), M = AE_EARTH_RADIUS_KM * AR_M_PER_KM;
  var u = _aeDot(rel, x) * M, v = _aeDot(rel, y) * M, h = _aeDot(rel, _aeNorm(z)) * M;
  return { x: x, y: y, z: _aeNorm(z), rel: rel, u: u, v: v, h: h, km: Math.hypot(u, v) / AR_M_PER_KM };
}
// One step with the craft near the rings (almanac-fly.js's _aeShipStep): the pace share, the lattices placed on the craft, the sheet's fade.
function _aeRingsStep(sh, p, usualReS, tauS) {
  var S = _ae.gl, f = _arFrame(sh, p), onRings = f.km > AR_KM_FROM - 2000 && f.km < AR_KM_TO + 2000, hKm = Math.abs(f.h) / AR_M_PER_KM;
  sh.ringPace = onRings && hKm < AR_PACE_REACH_KM ? _arPaceShare(f.h, usualReS * AE_EARTH_RADIUS_KM * AR_M_PER_KM, tauS) : 1;
  sh.ringAlt = onRings && hKm < AR_PACE_REACH_KM ? Math.abs(f.h) / (AE_EARTH_RADIUS_KM * AR_M_PER_KM) : null;   // (Earth radii: the craft and its camera scale with the height over the plane)
  if (!_arPatchSheet(S, p)) return;
  var fade = p.ring.material.uniforms, near = onRings && hKm < AR_FADE_KM[1] * 8;
  fade.uCraftRel.value.set(f.rel[0], f.rel[1], f.rel[2]);
  fade.uFadeR.value.set(near ? AR_FADE_KM[0] / AE_EARTH_RADIUS_KM : 0, near ? AR_FADE_KM[1] / AE_EARTH_RADIUS_KM : 1e-12);
  var show = onRings && hKm < AR_SHOW_KM[1];
  if (!show && !sh.rings) return;
  var R = sh.rings || (sh.rings = _arBuild(S)), vis = 1 - _smoothstep(AR_SHOW_KM[0], AR_SHOW_KM[1], hKm), lit = _aeInShadow(f.rel, p.sun, p.b.r) ? 0.03 : 1;
  var H = S.renderer.domElement.height, T = S.THREE, m = new T.Matrix4(), ax = new T.Vector3(f.x[0], f.x[1], f.x[2]), ay = new T.Vector3(f.y[0], f.y[1], f.y[2]), az = new T.Vector3(f.z[0], f.z[1], f.z[2]);
  var k = 1 / (AE_EARTH_RADIUS_KM * AR_M_PER_KM);
  m.makeBasis(ax.multiplyScalar(k), ay.multiplyScalar(k), az.multiplyScalar(k)).setPosition(sh.pos[0], sh.pos[1], sh.pos[2]);
  R.lattices.forEach(function (l) {
    var L = l.uni.uL.value;
    l.pts.visible = show; l.pts.matrix.copy(m); l.pts.matrixWorldNeedsUpdate = true;
    l.uni.uOff.value.set(((f.u % L) + L) % L, ((f.v % L) + L) % L); l.uni.uCxy.value.set(f.u / AR_M_PER_KM, f.v / AR_M_PER_KM);
    l.uni.uCz.value = f.h; l.uni.uPx.value = H; l.uni.uVis.value = vis; l.uni.uLit.value = lit;
  });
}
// The craft has left the rings: the lattices are hidden, the sheet whole.
function _aeRingsLeave(sh, p) {
  sh.ringPace = 1;
  if (sh.rings) sh.rings.lattices.forEach(function (l) { l.pts.visible = false; });
  if (p && p.ring && p.ring.material.userData.arFade) p.ring.material.uniforms.uFadeR.value.set(0, 1e-12);
}
