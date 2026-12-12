// A launch watched from the ground (almanac-sites.js): the Saturn V on Launch Complex 39A as Apollo 11 left it, a
// countdown, ignition, the climb and the pitch-over, flame and smoke thrown from the engines, and a camera that stays
// where you stood and follows it up. Loaded at the first press of the launch button.
//
// The flight is the rocket's own equations, not a drawing of one: thrust over a mass that burns away, gravity and
// air drag, the thrust held along the nose and the nose pitched over to the east on a program (all the numbers are in
// AS_SATURN below and in the Almanac's reference). Stepped once at the start; the picture reads the result.

// ── Constants ──
var AS_SATURN = {
  thrustSeaN: AE_SITE_FACTS.saturnThrustN, thrustVacN: AE_SITE_FACTS.saturnThrustVacN,   // the five F-1 engines of the first stage, at the pad and in a vacuum
  massKg: AE_SITE_FACTS.saturnMassKg, burnKgS: AE_SITE_FACTS.saturnBurnKgS,   // lift-off mass and what the first stage burns each second
  cutoffS: AE_SITE_FACTS.saturnCutoffS,                              // the outboard engines' cut-off
  dragCd: AE_SITE_FACTS.saturnDragCd, areaM2: AE_SITE_FACTS.saturnAreaM2,                  // across its 10.1 m body
  tiltStartS: AE_SITE_FACTS.saturnTilt.startS, tiltPerS: AE_SITE_FACTS.saturnTilt.perS, tiltPow: AE_SITE_FACTS.saturnTilt.pow, tiltMaxDeg: AE_SITE_FACTS.saturnTilt.maxDeg,   // the pitch program: degrees from vertical after the tower is clear
  scaleHeightM: 7200, rho0: 1.225
};
var AS_NOSE_FOLLOW_MS = [5, 40];            // the speed (m/s) from which the shown nose turns from the program's pitch to the way the rocket is moving, and where it is whole
var AS_LAUNCH_COUNT_S = 5;                 // the count, in seconds
var AS_LAUNCH_IGNITION_S = 1.6;             // the engines light this long before lift-off
var AS_LAUNCH_STEP_S = 0.05;
var AS_LAUNCH_MAX_S = 175;
var AS_LAUNCH_EYE_M = 6;                    // the watcher's eye over the ground
var AS_LAUNCH_WATCH_M = 900;                // the nearest the watcher stands to the pad
var AS_LAUNCH_VIEW_DEG = [58, 16];          // the camera's field of view, wide at the pad and drawn in as the rocket climbs
var AS_LAUNCH_ZOOM_S = 55;
var AS_LAUNCH_WARP = [28, 70, 3.5];         // after this many seconds of flight, up to this many, the clock runs this much faster
var AS_LAUNCH_SHAKE = { s: 9, deg: 0.22 };  // the ground's tremor in the camera at lift-off, and how long it lasts
var AS_FLAME_MAX = 360, AS_SMOKE_MAX = 520, AS_CORE_MAX = 120;
var AS_FLAME_LIFE_S = [0.25, 0.55];
var AS_ROCKET_LEN_M = 110, AS_ROCKET_DIA_M = 10.1;   // the Saturn V's height with its escape tower and its first stage's width
var AS_FLAME_DRAG = 0.8, AS_FLAME_GAIN = 0.55;         // the flame points slow by this much a second; how opaque each is (many overlap, so each is faint)
var AS_FLAME_AIR_M = 9000;                            // the climb over which the air has thinned for the plume to open out
// What one flame point is at a height: thrown at `speed` m/s, `size` m across, widening by `grow` m/s, living `lifeK` times a sea-level flame's life.
// At the pad it is a short tight flame, a little wider than the rocket; in thin air it is a long, wide, pale plume.
function _asFlameLook(thin) { return { speed: 110 + 290 * thin, size: 8 + 4 * thin, grow: 5 + 30 * thin, lifeK: 1 + 1.2 * thin, spread: 14 + 30 * thin }; }
// How far from the engines a flame point of the longest life gets (m), and how wide it has grown by then.
function _asFlameReach(thin) {
  var f = _asFlameLook(thin), t = AS_FLAME_LIFE_S[1] * f.lifeK;
  return { lengthM: f.speed / AS_FLAME_DRAG * (1 - Math.exp(-AS_FLAME_DRAG * t)), widthM: f.size + f.grow * t };
}
var AS_CORE_LIFE_S = [0.08, 0.16], AS_CORE_SIZE_M = 7, AS_CORE_RATE = 70, AS_CORE_GAIN = 0.95;   // the flame's bright core: short, small, at the nozzles, inside the plume
var AS_SMOKE_LIFE_S = [30, 46];
var AS_LAUNCH_AZIMUTH_FALLBACK = AE_SITE_FACTS.launchAzimuthDeg;

var AS_PUFF_VERT = _asPointVert(1, 320);
var AS_FLAME_FRAG = [
  'uniform float fade;',
  'varying float vLife;',
  'void main() {',
  AS_GLSL_ROUND_POINT,
  '  vec3 hot = mix(vec3(1.0, 0.4, 0.08), vec3(1.0, 0.85, 0.5), smoothstep(0.55, 1.0, vLife));',
  '  gl_FragColor = vec4(hot, fade * (1.0 - r) * vLife * ' + AS_FLAME_GAIN.toFixed(2) + ');',
  '}'
].join('\n');
var AS_CORE_FRAG = [
  'uniform float fade;',
  'varying float vLife;',
  'void main() {',
  AS_GLSL_ROUND_POINT,
  '  gl_FragColor = vec4(1.0, 0.97, 0.78, fade * (1.0 - r * r) * min(1.0, vLife * 2.0) * ' + AS_CORE_GAIN.toFixed(2) + ');',
  '}'
].join('\n');
var AS_SMOKE_FRAG = [
  'uniform float fade; uniform float lit; uniform float ambient;',
  'varying float vLife;',
  'void main() {',
  AS_GLSL_ROUND_POINT,
  '  vec3 col = vec3(0.92, 0.9, 0.88) * (0.25 + 0.75 * lit + ambient);',
  '  gl_FragColor = vec4(sqrt(min(col, vec3(1.0))), fade * (1.0 - r) * (1.0 - r) * min(1.0, vLife * 1.6) * 0.4);',
  '}'
].join('\n');

// ── The flight, once, as a table of states every AS_LAUNCH_STEP_S seconds ──
function _asLaunchFlight(azimuthDeg, padZ) {
  var S = AS_SATURN, az = _aeRad(azimuthDeg), ex = Math.sin(az), ey = Math.cos(az), g0 = 9.80665;
  var pos = [0, 0, padZ], vel = [0, 0, 0], rows = [], t = 0, tiltDeg = 0;
  var mass = S.massKg;
  while (t <= AS_LAUNCH_MAX_S) {
    // The picture's nose is where the rocket is going once it is moving (the program's own pitch runs ahead of the path by up to a dozen
    // degrees): the flame goes out of the nose's axis and the smoke is left along the path, so they only share a direction if the two agree.
    var speed = Math.hypot(vel[0], vel[1], vel[2]), follow = _smoothstep(AS_NOSE_FOLLOW_MS[0], AS_NOSE_FOLLOW_MS[1], speed);
    rows.push({ t: t, x: pos[0], y: pos[1], z: pos[2], tilt: _aeRad(tiltDeg) + (Math.acos(_aeClamp(vel[2] / Math.max(speed, 1e-9), -1, 1)) - _aeRad(tiltDeg)) * follow, v: speed });
    var alt = Math.max(0, pos[2] - padZ), burning = t < S.cutoffS;
    // The nose: straight up till the tower is clear, then pitched over to the east on the program.
    tiltDeg = t < S.tiltStartS ? 0 : Math.min(S.tiltMaxDeg, S.tiltPerS * Math.pow(t - S.tiltStartS, S.tiltPow));
    var th = _aeRad(tiltDeg), dir = [Math.sin(th) * ex, Math.sin(th) * ey, Math.cos(th)];
    var air = Math.exp(-alt / S.scaleHeightM), thrust = burning ? S.thrustSeaN + (S.thrustVacN - S.thrustSeaN) * (1 - air) : 0;
    var sp = Math.hypot(vel[0], vel[1], vel[2]) || 1e-9, drag = 0.5 * S.rho0 * air * sp * sp * S.dragCd * S.areaM2;
    var g = g0 * Math.pow(6371000 / (6371000 + alt), 2);
    var a = [(thrust * dir[0] - drag * vel[0] / sp) / mass, (thrust * dir[1] - drag * vel[1] / sp) / mass, (thrust * dir[2] - drag * vel[2] / sp) / mass - g];
    // Held on the pad until the thrust beats the weight.
    if (t === 0 && a[2] <= 0) a = [0, 0, 0];
    for (var k = 0; k < 3; k++) { vel[k] += a[k] * AS_LAUNCH_STEP_S; pos[k] += vel[k] * AS_LAUNCH_STEP_S; }
    if (pos[2] < padZ) { pos[2] = padZ; vel[2] = Math.max(0, vel[2]); }
    if (burning) mass -= S.burnKgS * AS_LAUNCH_STEP_S;
    t += AS_LAUNCH_STEP_S;
  }
  return rows;
}
function _asLaunchAt(rows, t) {
  var i = Math.min(rows.length - 2, Math.max(0, Math.floor(t / AS_LAUNCH_STEP_S))), a = rows[i], b = rows[i + 1], f = Math.min(1, Math.max(0, (t - a.t) / AS_LAUNCH_STEP_S));
  var out = {};
  Object.keys(a).forEach(function (k) { out[k] = a[k] + (b[k] - a[k]) * f; });
  return out;
}

// ── Flame and smoke ──
function _asPuffs(st, max, frag, additive, vert) {
  var P = _asPoints(st, { age: new Float32Array(max), maxLife: new Float32Array(max), grow: new Float32Array(max), max: max },
    max, { fade: st.shared.fade, lit: st.shared.lit, ambient: st.shared.ambient }, vert || AS_PUFF_VERT, frag, additive);
  for (var i = 0; i < max; i++) P.pos[i * 3 + 2] = -1e6;
  return P;
}
var AE_THREE_ADDITIVE = 2;   // three's AdditiveBlending
function _asPuffEmit(P, x, y, z, vx, vy, vz, size, grow, life) {
  var i = P.next++ % P.max;
  P.pos[i * 3] = x; P.pos[i * 3 + 1] = y; P.pos[i * 3 + 2] = z;
  P.vel[i * 3] = vx; P.vel[i * 3 + 1] = vy; P.vel[i * 3 + 2] = vz;
  P.size[i] = size; P.grow[i] = grow; P.maxLife[i] = life; P.age[i] = 0; P.life[i] = 1;
}
function _asPuffStep(P, dt, drag) {
  for (var i = 0; i < P.max; i++) {
    if (P.life[i] <= 0) continue;
    P.age[i] += dt;
    P.life[i] = 1 - P.age[i] / P.maxLife[i];
    if (P.life[i] <= 0) { P.life[i] = 0; P.pos[i * 3 + 2] = -1e6; continue; }
    var k = Math.exp(-drag * dt);
    P.vel[i * 3] *= k; P.vel[i * 3 + 1] *= k; P.vel[i * 3 + 2] *= k;
    P.pos[i * 3] += P.vel[i * 3] * dt; P.pos[i * 3 + 1] += P.vel[i * 3 + 1] * dt; P.pos[i * 3 + 2] += P.vel[i * 3 + 2] * dt;
    P.size[i] += P.grow[i] * dt;
  }
  P.geo.attributes.position.needsUpdate = true; P.geo.attributes.size.needsUpdate = true; P.geo.attributes.life.needsUpdate = true;
}

// ── The launch, as the visit sees it ──
function _asLaunchRocket(st) { return st.siteParts.filter(function (p) { return p.model === st.def.launch.model; })[0] || null; }
// Start the count. The camera keeps the bearing it had, no nearer than AS_LAUNCH_WATCH_M, and stands there.
function _asLaunchStart(st) {
  var rocket = _asLaunchRocket(st);
  if (!rocket) return false;
  var L = st.def.launch, was = st.launch;
  if (was) { _asLaunchReset(st); }
  var cur = _asCameraLocal(st, 0).pos, bearing = Math.atan2(cur[1], cur[0]), dist = Math.max(AS_LAUNCH_WATCH_M, Math.hypot(cur[0], cur[1]));
  var vx = dist * Math.cos(bearing), vy = dist * Math.sin(bearing), vz = _asGroundAt(st, vx, vy, false) + AS_LAUNCH_EYE_M;
  st.launch = { phase: 'count', t: -AS_LAUNCH_COUNT_S, rows: _asLaunchFlight(L.azimuth || AS_LAUNCH_AZIMUTH_FALLBACK, L.z || 0), rocket: rocket, padZ: L.z || 0, az: _aeRad(L.azimuth || AS_LAUNCH_AZIMUTH_FALLBACK),
    view: [vx, vy, vz], focus: [0, 0, 60], flame: _asPuffs(st, AS_FLAME_MAX, AS_FLAME_FRAG, false), smoke: _asPuffs(st, AS_SMOKE_MAX, AS_SMOKE_FRAG, false), core: _asPuffs(st, AS_CORE_MAX, AS_CORE_FRAG, false), fov: AS_LAUNCH_VIEW_DEG[0], acc: { flame: 0, smoke: 0, core: 0 }, shake: 0, last: 0 };
  st.launch.flame.mesh.renderOrder = 1;
  st.launch.core.mesh.renderOrder = 2;   // over the plume it burns in   // after the smoke, so the cloud the engines make does not hide the fire in them
  st.camOverride = _asLaunchCamera;
  _asLaunchHud(st);
  return true;
}
function _asLaunchReset(st) {
  var l = st.launch;
  if (!l) return;
  st.group.remove(l.flame.mesh); st.group.remove(l.smoke.mesh); st.group.remove(l.core.mesh);
  l.flame.geo.dispose(); l.smoke.geo.dispose(); l.core.geo.dispose();
  st.launch = null; st.camOverride = null;
  _asPartPlace(st, l.rocket, 0, 0, l.padZ, 0, 0, 0, 0, l.padZ);
}
function _asLaunchCamera(st, dt) {
  var l = st.launch, k = 1 - Math.exp(-3 * dt), r = l.focus;
  var tgt = l.phase === 'fly' || l.phase === 'done' ? l.rocketPos || [0, 0, 60] : [0, 0, 60];
  l.focus = _aeLerp3(r, tgt, k);
  var shake = l.shake > 0 ? AS_LAUNCH_SHAKE.deg * l.shake : 0, jx = shake * (Math.random() - 0.5) * 30, jz = shake * (Math.random() - 0.5) * 30;
  var zoom = _smoothstep(0, AS_LAUNCH_ZOOM_S, Math.max(0, l.t));
  return { pos: l.view, focus: [l.focus[0] + jx, l.focus[1], l.focus[2] + jz], fov: AS_LAUNCH_VIEW_DEG[0] + (AS_LAUNCH_VIEW_DEG[1] - AS_LAUNCH_VIEW_DEG[0]) * zoom };
}
// One frame of the launch: the clock of the flight (faster once the rocket is far), the rocket's place, flame and smoke.
function _asLaunchStep(st, dt) {
  var l = st.launch;
  if (!l) return;
  var warp = l.t > AS_LAUNCH_WARP[0] ? 1 + (AS_LAUNCH_WARP[2] - 1) * _smoothstep(AS_LAUNCH_WARP[0], AS_LAUNCH_WARP[1], l.t) : 1;
  var sd = dt * warp;
  l.t += sd;
  l.shake = l.phase === 'fly' && l.t < AS_LAUNCH_SHAKE.s ? 1 - l.t / AS_LAUNCH_SHAKE.s : 0;
  var rocket = l.rocket, gz = st.shared;
  if (l.phase === 'count' && l.t >= 0) { l.phase = 'fly'; _asLaunchHud(st); }
  var ign = l.phase === 'count' && l.t > -AS_LAUNCH_IGNITION_S, flying = l.phase === 'fly';
  var s = flying ? _asLaunchAt(l.rows, Math.min(l.t, AS_LAUNCH_MAX_S - 0.2)) : { x: 0, y: 0, z: l.padZ, tilt: 0, v: 0, t: 0 };
  if (flying) {
    l.rocketPos = [s.x, s.y, s.z + 30];
    // The nose pitched toward the heading: tilt about the heading's axis; the model's heading turns it to the east.
    _asPartPlace(st, rocket, s.x, s.y, s.z, -l.az, -s.tilt, 0, 0, l.padZ);
    if (l.t > AS_LAUNCH_MAX_S - 1) { l.phase = 'done'; _asLaunchHud(st); }
  }
  _asLaunchPlume(st, l, s, ign || flying, sd, flying);
  _asPuffStep(l.flame, sd, AS_FLAME_DRAG);
  _asPuffStep(l.core, sd, AS_FLAME_DRAG);
  _asPuffStep(l.smoke, sd, 0.25);
  var pxr = _aePxPerRad(_ae.gl.camera);
  l.flame.uni.pxPerRad.value = l.smoke.uni.pxPerRad.value = l.core.uni.pxPerRad.value = pxr;
  _asLaunchCount(st, l);
}
// Flame: bright points from the nozzle, longer as the air thins. Smoke: at the pad a cloud thrown out along the ground, then a trail that stays where it was left.
function _asLaunchPlume(st, l, s, on, sd, flying) {
  if (!on) return;
  var alt = Math.max(0, s.z - l.padZ), thin = 1 - Math.exp(-alt / AS_FLAME_AIR_M), th = s.tilt, az = l.az;
  var dir = [Math.sin(th) * Math.sin(az), Math.sin(th) * Math.cos(az), Math.cos(th)], base = [s.x - dir[0] * 2, s.y - dir[1] * 2, s.z - dir[2] * 2];
  var power = flying ? 1 : 0.5 + 0.5 * _smoothstep(-AS_LAUNCH_IGNITION_S, 0, l.t);
  l.acc.flame += sd * 190 * power; l.acc.smoke += sd * 15 * power; l.acc.core += sd * AS_CORE_RATE * power;
  while (l.acc.flame >= 1) {
    l.acc.flame -= 1;
    var f = _asFlameLook(thin), life = AS_FLAME_LIFE_S[0] + Math.random() * (AS_FLAME_LIFE_S[1] - AS_FLAME_LIFE_S[0]), speed = f.speed + Math.random() * 60, spread = f.spread;
    _asPuffEmit(l.flame, base[0] + (Math.random() - 0.5) * 8, base[1] + (Math.random() - 0.5) * 8, base[2], -dir[0] * speed + (Math.random() - 0.5) * spread, -dir[1] * speed + (Math.random() - 0.5) * spread, -dir[2] * speed + (Math.random() - 0.5) * spread, f.size, f.grow, life * f.lifeK);
  }
  while (l.acc.core >= 1) {
    l.acc.core -= 1;
    var cf = _asFlameLook(thin), cs = cf.speed * 0.6;   // (slower and short-lived: a core a plume's length long is no core)
    _asPuffEmit(l.core, base[0] + (Math.random() - 0.5) * 4, base[1] + (Math.random() - 0.5) * 4, base[2], -dir[0] * cs, -dir[1] * cs, -dir[2] * cs, AS_CORE_SIZE_M, 0, AS_CORE_LIFE_S[0] + Math.random() * (AS_CORE_LIFE_S[1] - AS_CORE_LIFE_S[0]));
  }
  while (l.acc.smoke >= 1) {
    l.acc.smoke -= 1;
    var low = alt < 120, life2 = AS_SMOKE_LIFE_S[0] + Math.random() * (AS_SMOKE_LIFE_S[1] - AS_SMOKE_LIFE_S[0]);
    if (low) {
      var a = Math.random() * 6.2832, sp = 25 + Math.random() * 45;
      _asPuffEmit(l.smoke, (Math.random() - 0.5) * 12, (Math.random() - 0.5) * 12, l.padZ + 2 + Math.random() * 8, Math.cos(a) * sp, Math.sin(a) * sp, 2 + Math.random() * 4, 18 + Math.random() * 12, 3 + Math.random() * 2.5, life2 * 0.5);
    } else {
      _asPuffEmit(l.smoke, base[0] + (Math.random() - 0.5) * 6, base[1] + (Math.random() - 0.5) * 6, base[2], (Math.random() - 0.5) * 6, (Math.random() - 0.5) * 6, (Math.random() - 0.5) * 3, 16 + 8 * (1 - thin), 2.2 + 1.5 * thin, life2);
    }
  }
}
// The count, as figures on the picture: 5 4 3 2 1, nothing after.
function _asLaunchCount(st, l) {
  var el = _aeById('as-count');
  if (!el) return;
  var n = l.phase === 'count' ? Math.ceil(-l.t) : 0, txt = n > 0 && n <= AS_LAUNCH_COUNT_S ? String(n) : '';
  if (el.textContent !== txt) el.textContent = txt;
}
function _asLaunchHud(st) {
  var b = _aeById('as-launch'), l = st.launch;
  if (b) b.hidden = !!l && l.phase !== 'done';
}

// For the tests: the launch run on a fixed step (a software renderer draws a frame a second).
function _aeSiteLaunchAdvance(seconds) {
  var st = _ae && _ae.site;
  if (!st || !st.launch) return;
  for (var t = 0; t < seconds; t += 1 / 30) { _asLaunchStep(st, 1 / 30); _asLaunchCamera(st, 1 / 30); }
  _aeRedraw();
}
