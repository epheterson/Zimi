// Mars dust devils over a visit's ground (loaded with a visit to Mars, almanac-sites.js). They wander across the ground the way the rovers' cameras saw them:
// a few metres to over a hundred wide, a tall dim column of tan dust that drifts with the wind, a minute to ten minutes each, and only when the ground is warm
// (the Sun well up) and in the dusty season of the hemisphere (northern spring and summer in the north, southern spring and summer in the south: AE_PHEN, almanac-earth.js,
// with the sources in the Almanac's reference). Seeded by the place, so the same sky holds the same devils for everyone; none stand over the walker.
var AS_DEVIL_RING_M = [80, 1400];    // a new devil starts this far from where the walker is (m)
var AS_DEVIL_SPIN_RAD_S = 2.2, AS_DEVIL_SWAY = 0.22, AS_DEVIL_ALPHA = 0.34, AS_DEVIL_FADE_FRAC = 0.15, AS_DEVIL_SLOTS_SEG = 28, AS_DEVIL_SLOTS_RINGS = 10;
var AS_DEVIL_LS_REFRESH_MS = 6 * 3600000;   // Ls moves half a degree a day: read again when the clock has moved this far
var AS_DEVIL_COL = [0.8, 0.58, 0.4];   // the dust's colour in full sun (the ground's own, a little lifted)

// Mars's solar longitude Ls (degrees; 0 = northern spring equinox) at a moment (ms since 1970): the Mars24 algorithm's mean terms, good to about half a degree.
function _asMarsLs(ms) {
  var d = _aeDaysJ2000(ms), M = _aeRad(19.3871 + 0.52402073 * d), fms = 270.3863 + 0.52403840 * d;
  var eoc = 10.691 * Math.sin(M) + 0.623 * Math.sin(2 * M) + 0.050 * Math.sin(3 * M) + 0.005 * Math.sin(4 * M) + 0.0005 * Math.sin(5 * M);
  return ((fms + eoc) % 360 + 360) % 360;
}
// How dusty-devilish the season is at a latitude, from AE_PHEN.dustOff (the off-season share) to 1: spring and summer of the hemisphere (Ls 0 to 200 in the north, 180 to 360 in the south).
function _asDevilSeason(latDeg, ls) {
  var on = latDeg >= 0 ? (ls >= 0 && ls <= 200) : (ls >= 180 && ls <= 360), edge = latDeg >= 0 ? Math.min(ls, 200 - ls) : Math.min(ls - 180, 360 - ls);
  return on ? AE_PHEN.dustOff + (1 - AE_PHEN.dustOff) * _smoothstep(0, 25, edge) : AE_PHEN.dustOff;
}
// The ground warms with the Sun: no devils in the dark, a few as it rises, most at midday (the Sun's height as a share of 1).
function _asDevilDay(sunZ) { return _smoothstep(0.12, 0.6, sunZ); }
// How many of the slots are spinning one now.
function _asDevilCount(latDeg, ls, sunZ) { return Math.round(AE_PHEN.dustMax * _asDevilSeason(latDeg, ls) * _asDevilDay(sunZ)); }
// The devil a slot raises for one generation: where (from the walker), how wide and tall, which way and how fast, how long it lives. Width is log-uniform over the stated range.
function _asDevilBorn(seed, slot, gen) {
  var r = _osMulberry(seed * 7919 + slot * 104729 + gen * 1299709), D = AE_PHEN.dustD, V = AE_PHEN.dustV, L = AE_PHEN.dustLifeS;
  var d = D[0] * Math.pow(D[1] / D[0], r()), ang = r() * 2 * Math.PI, rad = AS_DEVIL_RING_M[0] + (AS_DEVIL_RING_M[1] - AS_DEVIL_RING_M[0]) * Math.sqrt(r());
  var life = L[0] + (L[1] - L[0]) * r(), speed = V[0] + (V[1] - V[0]) * r(), head = r() * 2 * Math.PI, gap = r() * 60;
  return { d: d, h: d * AE_PHEN.dustH, x: Math.sin(ang) * rad, y: Math.cos(ang) * rad, vx: Math.sin(head) * speed, vy: Math.cos(head) * speed, life: life, gap: gap, spin: AS_DEVIL_SPIN_RAD_S * (0.6 + r() * 0.8) };
}

var AS_DEVIL_VERT = [
  'uniform vec3 base; uniform vec2 dims; uniform float time; uniform float spin;',
  'varying float vZ; varying float vAng; varying vec3 vN; varying vec3 vView;',
  'void main() {',
  '  float z = position.z, rad = 0.5 * dims.x * mix(0.5, 1.0, pow(z, 0.7));',
  '  float sway = ' + AS_DEVIL_SWAY + ' * dims.x * z * z;',
  '  vec3 p = base + vec3(position.x * rad + sway * sin(time * 0.5 + z * 3.0), position.y * rad + sway * cos(time * 0.43 + z * 2.4), z * dims.y);',
  '  vZ = z; vAng = atan(position.y, position.x) + spin * time;',
  '  vN = vec3(position.xy, 0.0);',
  '  vec4 mv = modelViewMatrix * vec4(p, 1.0);',
  '  vView = normalize(-mv.xyz);',
  '  gl_Position = projectionMatrix * mv;',
  '}'
].join('\n');
var AS_DEVIL_FRAG = [
  'uniform vec3 tint; uniform float alpha; uniform float lit; uniform float fade;',
  'varying float vZ; varying float vAng; varying vec3 vN; varying vec3 vView;',
  'void main() {',
  '  float wisp = 0.55 + 0.45 * sin(vAng * 3.0 + vZ * 9.0) * sin(vAng * 5.0 - vZ * 4.0 + 1.3);',
  '  float body = pow(1.0 - vZ, 0.65) * smoothstep(0.0, 0.04, vZ);',
  '  float edge = clamp(abs(dot(normalize(vN), normalize(vView.xyz))), 0.0, 1.0);',   // (the shell's rim is thin to look through, its middle thick)
  '  float a = alpha * body * wisp * (0.3 + 0.7 * pow(edge, 0.6)) * fade;',
  '  gl_FragColor = vec4(sqrt(tint * (0.25 + 0.75 * lit)), a);',
  '}'
].join('\n');

// One devil's mesh: a tapering shell (z 0 at the foot, 1 at the top), sized and placed in the shader.
function _asDevilMesh(st) {
  var THREE = _ae.gl.THREE, geo = new THREE.BufferGeometry(), seg = AS_DEVIL_SLOTS_SEG, rings = AS_DEVIL_SLOTS_RINGS, pos = [], idx = [];
  for (var j = 0; j <= rings; j++) for (var i = 0; i < seg; i++) { var a = i / seg * 2 * Math.PI; pos.push(Math.cos(a), Math.sin(a), j / rings); }
  for (var j2 = 0; j2 < rings; j2++) for (var i2 = 0; i2 < seg; i2++) { var p = j2 * seg + i2, q = j2 * seg + (i2 + 1) % seg; idx.push(p, q, p + seg, q, q + seg, p + seg); }
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  geo.setIndex(idx);
  var uni = { base: { value: new THREE.Vector3() }, dims: { value: new THREE.Vector2(1, 1) }, time: { value: 0 }, spin: { value: AS_DEVIL_SPIN_RAD_S },
    tint: { value: new THREE.Vector3(AS_DEVIL_COL[0], AS_DEVIL_COL[1], AS_DEVIL_COL[2]) }, alpha: { value: AS_DEVIL_ALPHA }, lit: st.shared.lit, fade: { value: 0 } };
  var mesh = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms: uni, vertexShader: AS_DEVIL_VERT, fragmentShader: AS_DEVIL_FRAG, transparent: true, depthWrite: false, side: AE_THREE_DOUBLE_SIDE }));
  mesh.frustumCulled = false; mesh.visible = false; mesh.renderOrder = 4;
  st.group.add(mesh);
  return { mesh: mesh, uni: uni, gen: 0, born: null, t0: 0 };
}
// A visit's devils: how many slots the season and the Sun call for, each born, drifting and fading in turn.
function _asDevilStep(st, sc, dt) {
  if (st.body !== 'mars' || !st.group || !st.fr || !st.shared) return;
  var D = st.devils || (st.devils = { slots: [], seed: Math.round(Math.abs(st.lat) * 100 + Math.abs(st.lon) * 10) + 1, clock: 0, ls: _asMarsLs(sc.ms), lsMs: sc.ms });
  D.clock += dt;
  if (Math.abs(sc.ms - D.lsMs) > AS_DEVIL_LS_REFRESH_MS) { D.ls = _asMarsLs(sc.ms); D.lsMs = sc.ms; }   // (the clock moved on or was sent elsewhere: the season is read again)
  var want = _asDevilCount(st.lat, D.ls, st.fr.sunLocal[2]), mine = st.followPos ? st.followPos : st.eye && st.eye.on ? [st.eye.x, st.eye.y] : [0, 0];
  for (var s = 0; s < AE_PHEN.dustMax; s++) {
    var S = D.slots[s] || (D.slots[s] = _asDevilMesh(st)), u = S.uni;
    if (S.born) {
      var age = D.clock - S.t0, k = age / S.born.life;
      if (k >= 1 || s >= want && k > 1 - AS_DEVIL_FADE_FRAC) { S.born = null; S.mesh.visible = false; S.gen++; S.wait = D.clock + S.gen % 5 * 3; }
    }
    if (!S.born && s < want && D.clock >= (S.wait || 0)) {
      S.born = _asDevilBorn(D.seed, s, S.gen); S.t0 = D.clock;
      S.x = mine[0] + S.born.x; S.y = mine[1] + S.born.y;
      S.t0 -= S.born.gap;   // (some are already part way through their life as the visit opens)
    }
    if (!S.born) continue;
    var b = S.born, a = D.clock - S.t0, kk = a / b.life, fadeIn = _smoothstep(0, AS_DEVIL_FADE_FRAC, kk), fadeOut = 1 - _smoothstep(1 - AS_DEVIL_FADE_FRAC, 1, kk);
    S.x += b.vx * dt; S.y += b.vy * dt;
    u.base.value.set(S.x, S.y, _asGroundAt(st, S.x, S.y, false) - 0.5);
    u.dims.value.set(b.d, b.h);
    u.time.value = D.clock; u.spin.value = b.spin;
    u.fade.value = fadeIn * fadeOut * (st.shared.fade ? st.shared.fade.value : 1);
    S.mesh.visible = true;
  }
}
