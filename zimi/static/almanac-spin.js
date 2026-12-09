// Planets side by side, fetched with the first tap on it (almanac-earth.js _aeEnterSpin asks). What the rest of the view needs of it
// before then (the key, the planets' order, their axes and spin facts, the way out) stays in almanac-earth.js; this is the layout, the
// faces, the scene and full screen. Nothing here runs until _ae.spin is set.
// Its labels' looks, put in the page when this file first runs (the view's own stylesheet is almanac-earth.js AE_CSS).
_aeCss('ae-spin-style', [
  '.ae-sp{position:absolute;box-sizing:border-box;pointer-events:auto;display:flex;flex-direction:column;justify-content:flex-start;align-items:center;gap:1px;padding:0 2px;margin:0;border:0;background:none;font:inherit;color:#dfe6f0;text-align:center;cursor:pointer;border-radius:10px;overflow:hidden}',
  '.ae-sp b{font-size:13px;font-weight:600;color:#f1f4f9;line-height:1.3}',
  '.ae-sp span{font-size:10.5px;line-height:1.25;color:rgba(223,230,240,.72)}',
  '.ae-sp .ae-sp-back{color:' + AE_AMBER_HEX + '}',
  '.ae-sp i{font-style:normal}',
  '.ae-sp span{white-space:nowrap;letter-spacing:-.01em}',
  '.ae-sp:focus-visible{outline:2px solid var(--amber);outline-offset:-2px}',
  '.night-red .ae-sp,.night-red .ae-sp b,.night-red .ae-sp span{color:var(--text)}',
  '.ae-spin-full .ae-sp b{font-size:15px}',
  '.ae-spin-full .ae-sp span{display:none}'
].join('\n'));
// ── Planets side by side ──
// Mercury to Neptune in rows, each turning at its real sidereal rate (the IAU rotation AE_PLANETS places the maps by) for
// the shown date, which the time row runs: an hour a second shows Jupiter and the Earth spinning, Venus barely moving.
// Every planet stands in one frame, up the normal of its own orbit, so each tilt is drawn as it is to that orbit, leaning
// right: a thin line through the poles (the north end, the IAU pole the maps are placed by, as in the main view, in amber
// with an arrowhead) and a ring in the plane of its orbit. Seen from its arrowhead each planet turns counter-clockwise,
// except Venus and Uranus, which turn backwards (their spin vectors lie 177 and 98 degrees from the orbit's normal); the
// sense of every turn is the one seen from the north ecliptic pole. Sizes are true
// (equatorial radii), or the same for all; the rows are packed to make the planets biggest (_aeSpinLayout).
var AE_SPIN_SPEED = 3600;                // what the view starts at from real time: an hour a second
var AE_SPIN_ELEV_DEG = 20;               // the camera stands this far above every orbital plane
var AE_SPIN_CAM_DIST = 20000;            // px: far enough that the perspective camera is, for a sphere, an orthographic one
var AE_SPIN_SUN = [-0.35, 0.3, 0.89];    // the light, one for all, from the camera's side so the art shows whole
var AE_SPIN_LABEL_W = 112, AE_SPIN_LABEL_H = 46, AE_SPIN_GAP = 8;   // px: a cell's least width, the name and its line under it, between cells
var AE_SPIN_MAX_ROWS = 4, AE_SPIN_NARROW_PX = 600, AE_SPIN_TOP_MIN_PX = 48;
var AE_SPIN_FIT_ITER = 50, AE_SPIN_FIT_MAX = 1e4;
var AE_SPIN_ROW_TOLERANCE = 0.08;       // a layout this near the biggest is as good: fewer rows, then more even ones, are preferred
var AE_SPIN_SAME_KEY = 'zimi_ae_spin_same';
var AE_SPIN_HOURS_BELOW = 100;           // a day shorter than this many hours is told in hours, else in days
var AE_SPIN_YEARS_ABOVE_DAYS = 730;      // a year longer than this is told in years
var AE_SPIN_DECIMALS_BELOW = 30;         // years are told with a decimal below this many
var AE_SPIN_METRICS = { labelW: AE_SPIN_LABEL_W, labelH: AE_SPIN_LABEL_H, gap: AE_SPIN_GAP };
var AE_SPIN_FULL_METRICS = { labelW: 56, labelH: 30, gap: 6 };   // full screen: the name alone under each planet
var AE_SPIN_FULL_TOOL_PX = 46;           // the corner tools' strip, taken from the side with room to spare
var AE_FACE_PX = 512;                     // the face texture's side; it spans the planet's disc (2 radii) seen square on
var AE_FACE_LIFT = 1.004;                 // the face's shell, in radii: just off the surface it is painted on
var AE_FACE_ORDER = 1, AE_FACE_RING_ORDER = 2;   // drawn after the planet, before the rings: painted on it, under the ring that crosses it
var AE_FACE_BLINK_MS = 150, AE_FACE_BLINK_GAP_MS = [2200, 5200];
// Each planet's own silly face: eyes (round, googly, crossed, wink, spiral) and mouth (smile, tongue, o, teeth).
var AE_FACE_LOOKS = {
  mercury: { eyes: 'googly', mouth: 'teeth' }, venus: { eyes: 'round', mouth: 'tongue' }, earth: { eyes: 'round', mouth: 'smile' },
  mars: { eyes: 'cross', mouth: 'tongue' }, jupiter: { eyes: 'googly', mouth: 'o' }, saturn: { eyes: 'wink', mouth: 'smile' },
  uranus: { eyes: 'spiral', mouth: 'o' }, neptune: { eyes: 'round', mouth: 'teeth' }
};
var AE_FACE_INK = '#2a1620', AE_FACE_MOUTH = '#6a2233', AE_FACE_TONGUE = '#f08aa0', AE_FACE_CHEEK = 'rgba(255,120,150,.55)';
function _aeSpinMapUrl(b) { return b.mapUrl || _aePlanetMapUrl(b); }
// A span as it reads on a label: hours with a decimal, days, or years.
function _aeSpinDuration(sec) {
  var h = sec / SECONDS_PER_HOUR, d = sec / SECONDS_PER_DAY;
  if (h < AE_SPIN_HOURS_BELOW) return _orrNum(h, 'hour', 1);
  if (d < AE_SPIN_YEARS_ABOVE_DAYS) return _orrNum(d, 'day');
  var y = d / 365.25;
  return _orrNum(y, 'year', y < AE_SPIN_DECIMALS_BELOW ? 1 : 0);
}
// The words (for a screen reader) and the one short line under the planet: the turn, the year, the tilt, as
// "23.9h · 365d · 23.4°"; a planet that turns backwards ends it with ↺ in amber instead of saying so.
var AE_SPIN_TURN_BACK = '↺';
function _aeSpinNarrow(sec) {
  var h = sec / SECONDS_PER_HOUR, d = sec / SECONDS_PER_DAY, y = d / 365.25;
  var v = h < AE_SPIN_HOURS_BELOW ? [h, 'hour', 1] : d < AE_SPIN_YEARS_ABOVE_DAYS ? [d, 'day', 0] : [y, 'year', y < AE_SPIN_DECIMALS_BELOW ? 1 : 0];
  try { return new Intl.NumberFormat(_orrLang(), { style: 'unit', unit: v[1], unitDisplay: 'narrow', maximumFractionDigits: v[2] }).format(v[0]); }
  catch (e) { return _aeSpinDuration(sec); }
}
function _aeSpinLines(b, jd) {
  var f = _aeSpinFacts(b, jd), d = f.tiltDeg < 1 ? 2 : 1, back = f.periodS < 0;
  var tilt = (typeof fmtNum === 'function' ? fmtNum(f.tiltDeg, { minimumFractionDigits: d, maximumFractionDigits: d }) : f.tiltDeg.toFixed(d)) + '°';
  var words = [_aeT('alm_spin_day', { v: _aeSpinDuration(Math.abs(f.periodS)) })];
  words.push(_aeT('alm_spin_year', { v: _aeSpinDuration(f.yearDays * SECONDS_PER_DAY) }));
  words.push(_aeT('alm_spin_tilt', { v: tilt }));
  if (back) words.push(_aeT('alm_spin_retro'));
  var parts = [_almEsc(_aeSpinNarrow(Math.abs(f.periodS))), _almEsc(_aeSpinNarrow(f.yearDays * SECONDS_PER_DAY)), _almEsc(tilt)];
  var html = parts.join('\u2009·\u2009') + (back ? '\u2009<i class="ae-sp-back">' + AE_SPIN_TURN_BACK + '</i>' : '');
  return { words: words, html: html };   // thin spaces: one line under a phone's cell
}
function _aeSpinSame() {
  var v = _rawGet(AE_SPIN_SAME_KEY);
  if (v === '1' || v === '0') return v === '1';
  return _ae.w < AE_SPIN_NARROW_PX || _aeFullOn();   // a phone's width cannot hold the true sizes: the small planets would be specks
}
function _aeSpinSetSame(on) {
  try { localStorage.setItem(AE_SPIN_SAME_KEY, on ? '1' : '0'); } catch (e) {}
  _aeSpinMarkSame();
  _aeRedraw();
}
function _aeSpinMarkSame() {
  var btn = _aeById('ae-spin-same');
  if (btn) btn.setAttribute('aria-pressed', String(_aeSpinSame()));
}
// What a planet occupies, in the layout's unit (km, or radii when all are the same size): its radius, its rings, and the
// half width and height of the picture round it (the plane line, the axis line, the rings).
function _aeSpinSize(b, same) {
  var rad = same ? 1 : b.km, ring = b.rings ? b.rings[1] / b.km * rad : 0;
  return { rad: rad, ring: ring, plane: Math.max(AE_SPIN_PLANE_R * rad, ring * AE_SPIN_RING_PAD),
    hh: Math.max(AE_SPIN_AXIS_R * rad, ring * AE_SPIN_RING_TILT) };
}
// Whether rows (lists of sizes) fit the room at s px a unit.
function _aeSpinFits(rows, s, W, H, m) {
  var total = -m.gap;
  for (var r = 0; r < rows.length; r++) {
    var w = -m.gap, tall = 0;
    for (var i = 0; i < rows[r].length; i++) {
      w += Math.max(2 * rows[r][i].plane * s, m.labelW) + m.gap;
      tall = Math.max(tall, 2 * rows[r][i].hh * s);
    }
    if (w > W) return false;
    total += tall + m.labelH + m.gap;
  }
  return total <= H;
}
// The planets, in order, in rows: of every split of the order into up to AE_SPIN_MAX_ROWS runs, those that make the planets
// biggest (within AE_SPIN_ROW_TOLERANCE of the most), then the fewest rows, then the most even. Returns the scale (px a
// unit) and a cell per planet: { left, top, width, height, cx, cy, r, labelTop } in px from the room's corner (r: the
// planet's radius). A row's planets stand on one line; each name hangs under its own planet.
function _aeSpinLayout(sizes, W, H, m) {
  var n = sizes.length, found = [];
  for (var mask = 0; mask < 1 << (n - 1); mask++) {
    var runs = [[0]];
    for (var i = 1; i < n; i++) { if ((mask >> (i - 1)) & 1) runs.push([i]); else runs[runs.length - 1].push(i); }
    if (runs.length > AE_SPIN_MAX_ROWS) continue;
    var rows = runs.map(function (run) { return run.map(function (k) { return sizes[k]; }); });
    var lo = 0, hi = AE_SPIN_FIT_MAX;
    for (var it = 0; it < AE_SPIN_FIT_ITER; it++) {
      var mid = (lo + hi) / 2;
      if (_aeSpinFits(rows, mid, W, H, m)) lo = mid; else hi = mid;
    }
    var lens = runs.map(function (r) { return r.length; });
    found.push({ s: lo, runs: runs, uneven: Math.max.apply(null, lens) - Math.min.apply(null, lens) });
  }
  var top = Math.max.apply(null, found.map(function (f) { return f.s; }));
  var best = found.filter(function (f) { return f.s >= top * (1 - AE_SPIN_ROW_TOLERANCE); }).sort(function (a, b) {
    return a.runs.length - b.runs.length || a.uneven - b.uneven || b.s - a.s;
  })[0];
  var s = best.s || 1 / AE_SPIN_FIT_MAX, cells = [];
  var heights = best.runs.map(function (run) { return Math.max.apply(null, run.map(function (k) { return 2 * sizes[k].hh * s; })); });
  var total = heights.reduce(function (a, h) { return a + h + m.labelH; }, 0) + m.gap * (best.runs.length - 1);
  var y = Math.max(0, (H - total) / 2);
  best.runs.forEach(function (run, r) {
    var widths = run.map(function (k) { return Math.max(2 * sizes[k].plane * s, m.labelW); });
    var x = (W - widths.reduce(function (a, w) { return a + w; }, 0) - m.gap * (run.length - 1)) / 2;
    run.forEach(function (k, j) {
      var half = sizes[k].hh * s, cy = y + heights[r] / 2;
      cells[k] = { left: x, top: cy - half, width: widths[j], height: 2 * half + m.labelH, cx: x + widths[j] / 2, cy: cy, r: sizes[k].rad * s };
      x += widths[j] + m.gap;
    });
    y += heights[r] + m.labelH + m.gap;
  });
  return { s: s, cells: cells };
}
// The scene (once, with the context): a planet's sphere, its rings, its axis and its orbital plane, in a group tipped to
// the camera's elevation; its label a button over it. Maps come as the planets' own do.
// A face, as a square canvas that spans a planet's disc seen square on (a radius is half the side): `look` from
// AE_FACE_LOOKS. White eyes with dark pupils read on pale Venus and deep Neptune alike. ``blink``: the eyes shut.
function _aeFaceCanvas(look, blink) {
  var c = document.createElement('canvas'), n = AE_FACE_PX, k = n / 2;
  c.width = c.height = n;
  var g = c.getContext('2d');
  var X = function (u) { return k + u * k; }, Y = function (v) { return k - v * k; };   // in radii from the middle, up positive
  var ink = function (w) { g.strokeStyle = AE_FACE_INK; g.lineWidth = w * k; g.lineCap = g.lineJoin = 'round'; };
  var dot = function (x, y, r, fill) { g.fillStyle = fill; g.beginPath(); g.arc(X(x), Y(y), r * k, 0, 2 * Math.PI); g.fill(); };
  g.fillStyle = AE_FACE_CHEEK;
  [-1, 1].forEach(function (sx) { g.beginPath(); g.ellipse(X(sx * 0.5), Y(-0.1), 0.11 * k, 0.075 * k, 0, 0, 2 * Math.PI); g.fill(); });
  [-1, 1].forEach(function (sx) {
    var ex = sx * 0.3, ey = 0.17, big = look.eyes === 'googly' ? 0.21 : 0.17;
    var shut = blink || (look.eyes === 'wink' && sx > 0);
    if (shut) { ink(0.06); g.beginPath(); g.arc(X(ex), Y(ey + 0.04), 0.13 * k, 0.15 * Math.PI, 0.85 * Math.PI); g.stroke(); return; }
    g.fillStyle = '#fff'; ink(0.03);
    g.beginPath(); g.arc(X(ex), Y(ey), big * k, 0, 2 * Math.PI); g.fill(); g.stroke();
    if (look.eyes === 'spiral') {
      ink(0.028); g.beginPath();
      for (var a = 0; a < 5.5 * Math.PI; a += 0.2) { var rr = 0.012 + a * 0.0085; g.lineTo(X(ex + sx * rr * Math.cos(a)), Y(ey + rr * Math.sin(a))); }
      g.stroke(); return;
    }
    // Where each pupil looks: in the middle, crossed toward the nose, or googly (each its own way).
    var px = look.eyes === 'cross' ? -sx * 0.07 : look.eyes === 'googly' ? (sx < 0 ? -0.07 : 0.05) : sx * -0.02;
    var py = look.eyes === 'googly' ? (sx < 0 ? 0.06 : -0.08) : -0.015;
    dot(ex + px, ey + py, 0.095, AE_FACE_INK);
    dot(ex + px - 0.035, ey + py + 0.04, 0.032, '#fff');
  });
  var mouth = function () {
    g.beginPath();
    if (look.mouth === 'o') { g.ellipse(X(0), Y(-0.3), 0.12 * k, 0.15 * k, 0, 0, 2 * Math.PI); return; }
    g.moveTo(X(-0.27), Y(-0.17)); g.quadraticCurveTo(X(0), Y(-0.2), X(0.27), Y(-0.17));
    g.bezierCurveTo(X(0.25), Y(-0.45), X(-0.25), Y(-0.45), X(-0.27), Y(-0.17)); g.closePath();
  };
  mouth(); g.fillStyle = AE_FACE_MOUTH; g.fill();
  g.save(); g.clip();
  if (look.mouth === 'teeth') { g.fillStyle = '#fff'; g.fillRect(X(-0.12), Y(-0.17), 0.11 * k, 0.11 * k); g.fillRect(X(0.01), Y(-0.17), 0.11 * k, 0.11 * k); }
  else if (look.mouth !== 'tongue') { g.fillStyle = AE_FACE_TONGUE; g.beginPath(); g.ellipse(X(0), Y(-0.42), 0.15 * k, 0.1 * k, 0, 0, 2 * Math.PI); g.fill(); }
  g.restore();
  ink(0.04); mouth(); g.stroke();
  if (look.mouth === 'teeth') { ink(0.025); g.beginPath(); g.moveTo(X(0.005), Y(-0.18)); g.lineTo(X(0.005), Y(-0.28)); g.stroke(); }
  if (look.mouth === 'tongue') {
    // Sticking out, past the lip: a raspberry.
    g.fillStyle = AE_FACE_TONGUE; ink(0.03);
    g.beginPath(); g.moveTo(X(-0.12), Y(-0.33)); g.lineTo(X(-0.12), Y(-0.48)); g.arc(X(0), Y(-0.48), 0.12 * k, Math.PI, 0, true); g.lineTo(X(0.12), Y(-0.33)); g.fill(); g.stroke();
    g.beginPath(); g.moveTo(X(0), Y(-0.36)); g.lineTo(X(0), Y(-0.5)); g.stroke();
  }
  return c;
}
// The face is painted on the planet: a shell just off its surface, turning with it about its axis, upright to its north.
// Seen square on at its longitude (lon, from +x in the sphere's own frame, north +z) it is the canvas; it slides round the limb
// and away as the planet turns. Lit as the surface is, never quite dark, so it can be found on the night side.
var AE_FACE_VERT = 'varying vec3 vLocal; varying vec3 vNormal; void main() { vLocal = position; vNormal = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
var AE_FACE_FRAG = [
  'uniform sampler2D map; uniform float tint; uniform vec3 sunDir; uniform float lon; uniform float up; varying vec3 vLocal; varying vec3 vNormal;',
  'void main() {',
  '  vec3 n = normalize(vLocal), d = vec3(cos(lon) * n.x + sin(lon) * n.y, (-sin(lon) * n.x + cos(lon) * n.y) * up, n.z * up);',
  '  if (d.x <= 0.0) discard;',
  '  vec4 t = texture2D(map, vec2(d.y, d.z) * 0.5 + 0.5);',
  '  float light = 0.45 + 0.55 * max(dot(normalize(vNormal), sunDir), 0.0);',
  '  gl_FragColor = vec4(t.rgb * light * tint, t.a * smoothstep(0.0, 0.15, d.x));',
  '}'
].join('\n');
// Faces: the person's own choice (kept with them), else on in full screen only: a kid's view of the planets wants them, the
// reference for the numbers (Day, Year, Tilt) does not.
function _aeSpinFacesOn() {
  var v = _rawGet(AE_SPIN_FACES_KEY);
  if (v === '1' || v === '0') return v === '1';
  return _aeFullOn();
}
function _aeSpinSetFaces(on) {
  _prefWrite(AE_SPIN_FACES_KEY, on ? '1' : '0');
  _aeSpinMarkFaces();
}
function _aeSpinMarkFaces() {
  var on = String(_aeSpinFacesOn());
  Array.prototype.forEach.call(document.querySelectorAll('[data-ae-faces]'), function (b) { b.setAttribute('aria-pressed', on); });
  _aeSpinBlinkStart();
  if (_ae) _aeRedraw();
}
// A blink now and then, one planet at a time (not under reduced motion): a timer, not a frame loop, so the view stays idle between.
function _aeSpinBlinkStop() { var s = _ae && _ae.spin; if (s && s.blinkTimer) { clearTimeout(s.blinkTimer); s.blinkTimer = 0; } }
function _aeSpinBlink(c) {
  c.blinkUntil = performance.now() + AE_FACE_BLINK_MS;
  _aeRedraw();
  setTimeout(function () { if (_ae) _aeRedraw(); }, AE_FACE_BLINK_MS + 20);
}
function _aeSpinBlinkStart() {
  var s = _ae && _ae.spin, sp = _ae && _ae.gl && _ae.gl.spin;
  _aeSpinBlinkStop();
  if (!s || !sp || !_aeSpinFacesOn() || _aeReduceMotion()) return;
  var gap = AE_FACE_BLINK_GAP_MS;
  s.blinkTimer = setTimeout(function () {
    s.blinkTimer = 0;
    _aeSpinBlink(sp.cells[Math.floor(Math.random() * sp.cells.length)]);
    _aeSpinBlinkStart();
  }, gap[0] + Math.random() * (gap[1] - gap[0]));
}
function _aeSpinBuild(S) {
  var THREE = S.THREE, V = THREE.Vector3;
  var sp = { scene: new THREE.Scene(), camera: new THREE.PerspectiveCamera(30, 1, AE_SPIN_CAM_DIST / 2, AE_SPIN_CAM_DIST * 1.5), cells: [], key: '', faces: false };
  var geo = new THREE.SphereGeometry(1, AE_PLANET_SEGMENTS[0], AE_PLANET_SEGMENTS[1]);
  geo.rotateX(Math.PI / 2);
  var ringMap = { value: null }, sun = new V(AE_SPIN_SUN[0], AE_SPIN_SUN[1], AE_SPIN_SUN[2]).normalize();
  sp.v = [new V(), new V(), new V()];
  AE_SPIN_ORDER.forEach(function (key) {
    var b = _aeSpinBody(key);
    var G = new THREE.Group(), lines = new THREE.Group();
    G.rotation.x = _aeRad(AE_SPIN_ELEV_DEG);
    var pm = _aePlanetMesh(THREE, b, geo, 1, sun, ringMap), mesh = pm.mesh, uni = pm.uni;
    G.add(mesh);
    var cell = { b: b, G: G, mesh: mesh, uni: uni, lines: lines, plane: _aeSpinSize(b, false).plane / b.km };
    if (pm.ring) {
      cell.ring = pm.ring;
      cell.ring.renderOrder = AE_FACE_RING_ORDER;
      G.add(cell.ring);
    }
    // The face: its own silly one (open eyes, shut eyes), on a shell that turns with the planet; the rings cross it.
    cell.faceTex = [null, null];
    [false, true].forEach(function (blink, i) {
      _aeLoadTexture(THREE, _aeFaceCanvas(AE_FACE_LOOKS[key], blink).toDataURL()).then(function (tx) {
        if (_ae.gl !== S) { tx.dispose(); return; }
        tx.anisotropy = S.aniso;
        cell.faceTex[i] = tx; _aeRedraw();
      });
    });
    cell.faceUni = { map: { value: null }, tint: { value: 1 }, sunDir: uni.sunDir, lon: { value: 0 }, up: { value: 1 } };   // up: toward the drawn north arrow (the IAU pole, for Venus and Uranus too)
    cell.face = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms: cell.faceUni, vertexShader: AE_FACE_VERT, fragmentShader: AE_FACE_FRAG,
      transparent: true, depthWrite: false }));
    cell.face.matrixAutoUpdate = false;
    cell.face.renderOrder = AE_FACE_ORDER;
    cell.face.visible = false;
    G.add(cell.face);
    // The orbital plane, edge on: one line through the planet in it (y is the orbit's normal), hidden where the planet
    // stands in front. A ring here read as rings on Jupiter, Uranus and Neptune.
    cell.orbit = _aeLine(THREE, THREE.Line, 2, AE_PLANET_ORBIT_COLOR, AE_SPIN_PLANE_ALPHA);
    var pts = cell.orbit.geometry.attributes.position.array;
    pts[0] = -cell.plane; pts[3] = cell.plane;
    cell.orbit.geometry.setDrawRange(0, 2);
    cell.south = _aeLine(THREE, THREE.Line, 2, AE_PLANET_ORBIT_COLOR, AE_SPIN_AXIS_S_ALPHA);
    cell.north = _aeLine(THREE, THREE.LineSegments, 6, AE_SPIN_AXIS_COLOR, AE_SPIN_AXIS_ALPHA);
    cell.south.geometry.setDrawRange(0, 2);
    cell.north.geometry.setDrawRange(0, 6);
    lines.add(cell.orbit); lines.add(cell.south); lines.add(cell.north);
    G.add(lines);
    sp.scene.add(G);
    sp.cells.push(cell);
    _aeLoadTexture(THREE, _aeSpinMapUrl(b)).then(function (tx) {
      if (_ae.gl !== S) { tx.dispose(); return; }
      tx.anisotropy = S.aniso;
      uni.map.value = tx; uni.mapped.value = 1;
      _aeRedraw();
    }, function () {});
  });
  _aeLoadTexture(THREE, _aeRingCanvas().toDataURL()).then(function (tx) {
    if (_ae.gl !== S) { tx.dispose(); return; }
    ringMap.value = tx; _aeRedraw();
  });
  return sp;
}
// The axis line through a planet's poles and its north arrowhead, in planet radii, for the axis a (unit, in the frame's
// xy plane).
function _aeSpinSetAxis(cell, a) {
  var R = AE_SPIN_AXIS_R, tip = [a[0] * R, a[1] * R], rad = _aeRad(AE_SPIN_BARB_DEG);
  var barb = function (sign) {
    var c = Math.cos(sign * rad), s = Math.sin(sign * rad);
    return [tip[0] + AE_SPIN_BARB * (-a[0] * c + a[1] * s), tip[1] + AE_SPIN_BARB * (-a[0] * s - a[1] * c), 0];
  };
  cell.north.geometry.attributes.position.array.set([0, 0, 0, tip[0], tip[1], 0, tip[0], tip[1], 0].concat(barb(1), tip[0], tip[1], 0, barb(-1)));
  cell.south.geometry.attributes.position.array.set([0, 0, 0, -tip[0], -tip[1], 0]);
  cell.north.geometry.attributes.position.needsUpdate = true;
  cell.south.geometry.attributes.position.needsUpdate = true;
}
// The room the planets have: under the controls at the top, above the foot.
function _aeSpinRoom() {
  if (_aeFullOn()) return _aeSpinFullRoom();
  // On its side the round tools are a strip at the right, not a band over the planets.
  if (_ae.w > _ae.h) {
    var right = Math.max.apply(null, [0].concat((_ae.topBoxes || []).filter(function (b) { return b[0] > _ae.w / 2; }).map(function (b) { return _ae.w - b[0]; })));
    var left = (_ae.sidePx || 0) + AE_SPIN_GAP;
    var under = Math.max(AE_SPIN_GAP, _ae.pinPx || 0);   // the strip runs along the top
    return { x: left, y: under, w: Math.max(1, _ae.w - left - Math.max(AE_SPIN_GAP, right)), h: Math.max(1, _ae.h - _ae.footPx - under) };
  }
  var top = Math.max.apply(null, [AE_SPIN_TOP_MIN_PX].concat((_ae.topBoxes || []).filter(function (b) { return b[1] < _ae.h / 3; }).map(function (b) { return b[3]; })));
  return { x: AE_SPIN_GAP, y: top, w: _ae.w - 2 * AE_SPIN_GAP, h: Math.max(1, _ae.h - _ae.footPx - top) };
}
// Full screen: the whole view inside its safe areas, less the corner tools' strip on the side with room (the top in
// portrait, the right in landscape).
function _aeSpinFullRoom() {
  var m = AE_SPIN_FULL_METRICS, safe = _aeById('ae-safe'), cs = safe && getComputedStyle(safe), inset = function (side) { return cs ? parseFloat(cs['padding' + side]) || 0 : 0; };
  var x = inset('Left') + m.gap, y = inset('Top'), w = _ae.w - x - inset('Right') - m.gap, h = _ae.h - y - inset('Bottom');
  if (_ae.w > _ae.h) w -= AE_SPIN_FULL_TOOL_PX; else { y += AE_SPIN_FULL_TOOL_PX; h -= AE_SPIN_FULL_TOOL_PX; }
  return { x: x, y: y, w: w, h: Math.max(1, h) };
}
// Lay the planets out again when what decides it has changed (size, setting, language), and write the labels.
function _aeSpinFit(sp, jd) {
  var room = _aeSpinRoom(), same = _aeSpinSame();
  var full = _aeFullOn(), m = full ? AE_SPIN_FULL_METRICS : AE_SPIN_METRICS;
  var key = [room.x, room.y, room.w, room.h, same, full, _orrLang()].join('|');
  if (key === sp.key) return;
  sp.key = key;
  var fit = _aeSpinLayout(sp.cells.map(function (c) { return _aeSpinSize(c.b, same); }), room.w, room.h, m);
  var cam = sp.camera;
  cam.fov = _aeDeg(2 * Math.atan(_ae.h / 2 / AE_SPIN_CAM_DIST));
  cam.aspect = _ae.w / _ae.h;
  cam.position.set(_ae.w / 2, _ae.h / 2, AE_SPIN_CAM_DIST);
  cam.updateProjectionMatrix();
  var host = _aeById('ae-spin'), html = '';
  sp.cells.forEach(function (c, i) {
    var l = fit.cells[i], b = c.b, name = _aeBodyName(b), said = _aeSpinLines(b, jd);
    c.r = l.r;
    c.G.position.set(room.x + l.cx, _ae.h - (room.y + l.cy), 0);
    c.lines.scale.set(l.r, l.r, l.r);
    c.orbit.visible = true;
    c.axisDay = null;
    c.uni.center.value.copy(c.G.position);
    c.uni.ringR.value = b.rings ? [b.rings[0] / b.km * l.r, b.rings[1] / b.km * l.r] : [0, 1];
    html += '<button type="button" class="ae-sp" data-ae-spin="' + b.key + '" style="left:' + Math.round(room.x + l.left) + 'px;top:' + Math.round(room.y + l.top) +
      'px;width:' + Math.round(l.width) + 'px;height:' + Math.round(l.height) + 'px;padding-top:' + Math.round(l.height - m.labelH) + 'px" aria-label="' + _almEsc([name].concat(said.words).join(', ')) + '"><b>' +
      _almEsc(name) + '</b>' + (full ? '' : '<span aria-hidden="true">' + said.html + '</span>') + '</button>';
  });
  if (host) host.innerHTML = html;
}
// One planet this frame: its turn at the shown date, in the frame all stand in.
function _aeSpinPlace(sp, c, jd) {
  var b = c.b, g = _aeSpinGeometry(b, jd), f = _aePlanetFrameEcl(b, jd), v = sp.v, r = c.r;
  var x = g.to(f.x), y = g.to(f.y), z = g.pole;
  v[0].set(x[0], x[1], x[2]); v[1].set(y[0], y[1], y[2]); v[2].set(z[0], z[1], z[2]);
  var m = c.mesh.matrix;
  m.makeBasis(v[0], v[1], v[2]);
  var e = m.elements, squash = b.flat ? 1 - b.flat : 1;
  for (var i = 0; i < 3; i++) { e[i] *= r; e[4 + i] *= r; e[8 + i] *= r * squash; }
  c.mesh.matrixWorldNeedsUpdate = true;
  c.face.matrix.copy(m);
  for (var j = 0; j < 12; j++) if (j % 4 !== 3) c.face.matrix.elements[j] *= AE_FACE_LIFT;
  c.face.matrixWorldNeedsUpdate = true;
  // Each face starts where the planet faces you when faces come on, then turns away with it (slow Venus keeps hers in view).
  if (sp.faces && c.faceLon == null) {
    var ce0 = Math.cos(_aeRad(AE_SPIN_ELEV_DEG)), se0 = Math.sin(_aeRad(AE_SPIN_ELEV_DEG));
    var toCam = [0, se0, ce0];   // the camera's way (+z on screen) in the planet's tipped group
    c.faceLon = Math.atan2(toCam[0] * v[1].x + toCam[1] * v[1].y + toCam[2] * v[1].z, toCam[0] * v[0].x + toCam[1] * v[0].y + toCam[2] * v[0].z);
    c.faceUni.lon.value = c.faceLon;
  }
  if (!sp.faces) c.faceLon = null;
  if (c.ring) {
    c.ring.matrix.makeBasis(v[0], v[1], v[2]);
    var re = c.ring.matrix.elements;
    for (var k = 0; k < 12; k++) if (k % 4 !== 3) re[k] *= r;
    c.ring.matrixWorldNeedsUpdate = true;
  }
  var ce = Math.cos(_aeRad(AE_SPIN_ELEV_DEG)), se = Math.sin(_aeRad(AE_SPIN_ELEV_DEG));
  c.uni.ringN.value.set(z[0], z[1] * ce - z[2] * se, z[1] * se + z[2] * ce);
  c.uni.dim.value = _aeRedOn() ? AE_RED_EARTH_LIGHT : 1;
  if (c.axisDay !== g.day) { c.axisDay = g.day; _aeSpinSetAxis(c, g.pole); }   // the IAU north, as the main view draws it: Venus visibly turns backwards about it
  var tx = c.faceTex[c.blinkUntil > performance.now() ? 1 : 0] || c.faceTex[0];
  c.face.visible = sp.faces && !!tx;
  c.faceUni.tint.value = c.uni.dim.value;
  c.faceUni.map.value = tx;
}
function _aeSpinDraw() {
  var S = _ae.gl, sp = S.spin || (S.spin = _aeSpinBuild(S));
  var jd = _aeDisplayMs() / MS_PER_DAY + JD_UNIX_EPOCH;
  sp.jd = jd;   // the date this was drawn at
  _aeSpinFit(sp, jd);
  sp.faces = _aeSpinFacesOn();
  if (sp.faces && !_ae.spin.blinkTimer) _aeSpinBlinkStart();
  sp.cells.forEach(function (c) { _aeSpinPlace(sp, c, jd); });
  S.renderer.render(sp.scene, sp.camera);
}
// Side by side opens and closes as a cross-fade of that copy over the first picture of the other layout: not a flight, the grid is a
// layout and not a place. Reduced motion keeps the cut.
var AE_SPIN_XFADE_MS = 300;
function _aeSpinCross(change) {
  var still = null;
  if (_aeIsOpen && _ae.gl && !_aeReduceMotion()) {
    try { _aeDraw(performance.now(), true); } catch (e) {}   // the copy is read off the canvas, blank unless drawn in this task
    still = _aeStandStill();
  }
  change();
  _aeStillFadeByFrames(still, AE_SPIN_XFADE_MS);
}
// The same fade, counted in frames: a frame that takes longer than AE_XFADE_MAX_STEP_MS (the change builds a scene, and on a slow
// device or software GL that one frame is a quarter of a second) counts as that much, so the blend is seen, not skipped. A clock-timed
// fade is over before the first frame of the new layout. (A hidden page gets no frames: the timer removes the copy.)
var AE_XFADE_MAX_STEP_MS = 50;
function _aeStillFadeByFrames(el, ms) {
  if (!el) return;
  var elapsed = 0, last = null;
  var done = function () { if (el.parentNode) el.parentNode.removeChild(el); };
  var step = function (now) {
    if (!el.parentNode) return;
    if (last !== null) elapsed += Math.min(now - last, AE_XFADE_MAX_STEP_MS);
    last = now;
    if (elapsed >= ms) { done(); return; }
    var t = elapsed / ms;
    el.style.opacity = String(1 - t * t * (3 - 2 * t));
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
  setTimeout(done, ms * 4 + 1000);
}
// `from`: the place the view stood at when it was chosen, where the way back goes.
function _aeSpinEnter(from) {
  if (_ae.spin || !_ae.gl) return;
  _aeSpinCross(function () { _aeEnterSpinNow(from); });
}
function _aeEnterSpinNow(from) {
  _ae.spin = { autoRun: false, prevFocus: null, from: from || 'planets' };
  // From real time the clock starts at an hour a second, or nothing would seem to turn (the grid's default speed from real time;
  // a speed the person already set, time travel included, stays as it is). Not under reduced motion. Leaving puts the date back unless
  // the person touched the clock meanwhile.
  if (_almRate === 1 && !_aeReduceMotion()) {
    _ae.spin.prevFocus = _aeFocusSet() ? new Date(_almFocus) : null;
    _ae.spin.autoRun = true;
    _almClockSetRate(AE_SPIN_SPEED);
  }
  _ae.el.classList.add('ae-spinning');
  _aeById('ae-spinrow').hidden = false;
  _aeSpinMarkSame();
  _aeSpinMarkFaces();
  if (_ae.gl.spin) _ae.gl.spin.key = '';
  _aeResize();   // the foot has a row more
  _aeRenderRow();   // the row stands at the Sun now (what _aePreset drew was the row before the file came)
  _aeMarkViews();
  if (_ae.spinFull) { _ae.spinFull = false; _aeFullEnter(); }   // a link to full screen that came before this file
}
function _aeFullApply(on) {
  var s = _ae.spin;
  s.full = on;
  _ae.el.classList.toggle('ae-spin-full', on);
  document.documentElement.classList.toggle(AE_FULL_ROOT_CLASS, on);
  if (_ae.gl && _ae.gl.spin) _ae.gl.spin.key = '';
  _aeSpinMarkFaces();
  _aeSpinMarkSame();
  _aeResize();
  var focusId = on ? 'ae-fullbar' : 'ae-spin-same', target = on ? _ae.el.querySelector('#ae-fullbar [data-ae-full]') : _aeById(focusId);
  if (target) target.focus({ preventScroll: true });
}
function _aeFullEnter() {
  if (!_ae.spin || _ae.spin.full) return;
  _aeShowSettings(false);
  _aeFullApply(true);
  _aeFullStepIn();
  if (!_aeFullHeard) { _aeFullHeard = true; document.addEventListener('fullscreenchange', _aeFullChanged); }
  try {
    if (document.fullscreenEnabled && _ae.el.requestFullscreen) {
      var p = _ae.el.requestFullscreen({ navigationUI: 'hide' });
      if (p && p.catch) p.catch(function () {});
    }
  } catch (e) {}
}
// The browser's own full screen let go of, if the view holds it.
function _aeFullscreenLeave() {
  if (document.fullscreenElement === _ae.el && document.exitFullscreen) { var p = document.exitFullscreen(); if (p && p.catch) p.catch(function () {}); }
}
// Out of full screen by the person (the tool, Escape, the browser's own way out): ``history`` false when the back step has gone already.
function _aeFullExit(history) {
  if (!_aeFullOn()) return;
  _aeFullApply(false);
  _aeFullscreenLeave();
  if (history !== false) _aeFullStepOut();
}
// The view leaving Side by side or closing: full screen undone without touching history (the caller does).
function _aeFullDrop() {
  if (!_aeFullOn()) return;
  _ae.spin.full = false;
  _ae.el.classList.remove('ae-spin-full');
  document.documentElement.classList.remove(AE_FULL_ROOT_CLASS);
  _aeFullscreenLeave();
}
// The browser's own way out (its Escape) ends full screen here too. Listened for from the first entry, not at load.
var _aeFullHeard = false;
function _aeFullChanged() {
  if (!_ae || !_ae.spin) return;
  if (document.fullscreenElement === _ae.el) _ae.spin.api = true;
  else if (_ae.spin.api && _ae.spin.full) _aeFullExit();
}
function _aeLeaveSpinNow() {
  var s = _ae && _ae.spin;
  if (!s) return;
  _aeSpinBlinkStop();
  _aeFullDrop();
  _ae.spin = null;
  if (_ae.preset === AE_SPIN_KEY) _ae.preset = null;
  _ae.el.classList.remove('ae-spinning');
  _aeById('ae-spinrow').hidden = true;
  if (s.autoRun && _almRate === AE_SPIN_SPEED) { if (s.prevFocus) _aeGoTo(s.prevFocus.getTime()); else _aeNow(); }
  if (_ae.gl) _aeResize();
}
