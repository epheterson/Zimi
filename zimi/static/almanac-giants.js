// The gas giants' look from close (Jupiter and Saturn), in a file of its own: loaded when one's disc is big enough to show it (never with the view). Until it
// arrives the world is drawn plain (the map, lit); then its fragment shader is rebuilt here with limb darkening, colour and fine cloud-deck streaks near the
// cloud tops, and haze toward the horizon, and a thin shell of glow is added past its limb. If the file never comes, nothing else changes.
var AG_LOOK = {
  jupiter: { atmo: [0.88, 0.82, 0.72], limb: 0.5 },
  saturn: { atmo: [0.9, 0.85, 0.72], limb: 0.45 }
};
var AG_STREAKS = [800, 4000];   // cloud streaks: cells round the longitude and from pole to pole (finer octaves are multiples of them): tens of kilometres, as the stop sees them
var AG_CLOSE = [0.02, 0.6];   // the eye's distance from the surface, in radii, where the deck's detail is full and where it has gone
var AG_SATURATION = 0.6, AG_STREAK_GAIN = 0.9, AG_STREAK_TINT = 0.6;   // the colour the bands keep, the streaks' strength at the stop and their cream-to-rust tint
var AG_HAZE = [3.5, 0.28];   // how sharply the haze gathers toward the horizon, and its brightness
var AG_HALO = [1.06, 0.32, 0.3, 0.8];   // the glow's shell, in the world's radii, how bright it is, and the slants (cosine) where it peaks and is gone
var AG_HALO_FRAG = [
  'precision highp float;',
  'uniform vec3 atmo; uniform vec3 sunDir; uniform float dim;',
  'varying vec2 vUv; varying vec3 vWorld; varying vec3 vNormal; varying vec3 vView; varying vec3 vRel;',
  'void main() {',
  '  vec3 N = normalize(vNormal);',
  // Brightest at the world's own limb (where the shell's far side is seen at a slant of the shell's radius over the world's), fading to nothing at the shell's edge and up the sky.
  '  float slant = -dot(N, normalize(vView));',
  '  float edge = smoothstep(0.0, ' + _aeGlslNum(AG_HALO[2]) + ', slant) * (1.0 - smoothstep(' + _aeGlslNum(AG_HALO[2]) + ', ' + _aeGlslNum(AG_HALO[3]) + ', slant));',
  '  float lit = 0.25 + 0.75 * smoothstep(-0.3, 0.5, dot(normalize(vRel), sunDir));',
  '  vec3 light = atmo * edge * lit * ' + _aeGlslNum(AG_HALO[1]) + ' * dim;',
  AE_GLSL_LIGHT_OUT,
  '}'
].join('\n');
// The cloud deck's fine detail (the map is a thousand texels round: each is hundreds of kilometres): streaks along the bands, made of value noise that repeats
// round the longitude so there is no seam.
var AG_GLSL_FUNCS = [
  'uniform float limb; uniform float deck; uniform float radius;',
  'float hash2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }',
  'float vnoise(vec2 p, float per) {',
  '  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);',
  '  float x0 = mod(i.x, per), x1 = mod(i.x + 1.0, per);',
  '  return mix(mix(hash2(vec2(x0, i.y)), hash2(vec2(x1, i.y)), f.x), mix(hash2(vec2(x0, i.y + 1.0)), hash2(vec2(x1, i.y + 1.0)), f.x), f.y);',
  '}',
  'float deckStreaks(vec2 uv) {',
  '  float a = vnoise(vec2(uv.x * ' + _aeGlslNum(AG_STREAKS[0]) + ', uv.y * ' + _aeGlslNum(AG_STREAKS[1]) + '), ' + _aeGlslNum(AG_STREAKS[0]) + ');',
  '  float b = vnoise(vec2(uv.x * ' + _aeGlslNum(AG_STREAKS[0] * 2) + ', uv.y * ' + _aeGlslNum(AG_STREAKS[1] * 2.3) + '), ' + _aeGlslNum(AG_STREAKS[0] * 2) + ');',
  '  float c = vnoise(vec2(uv.x * ' + _aeGlslNum(AG_STREAKS[0] * 5) + ', uv.y * ' + _aeGlslNum(AG_STREAKS[1] * 5.7) + '), ' + _aeGlslNum(AG_STREAKS[0] * 5) + ');',
  '  return a * 0.5 + b * 0.3 + c * 0.2 - 0.5;',
  '}'
].join('\n') + '\n';
var AG_GLSL_BODY = [
  '  float mu = max(dot(N, normalize(vView)), 0.0);',
  // How close the eye is, in the world's radii: the detail and the colour it keeps come in from there.
  '  float close = deck * (1.0 - smoothstep(' + _aeGlslNum(AG_CLOSE[0]) + ', ' + _aeGlslNum(AG_CLOSE[1]) + ', length(vView) / radius));',
  '  base = mix(vec3(dot(base, vec3(0.299, 0.587, 0.114))), base, 1.0 + ' + _aeGlslNum(AG_SATURATION) + ' * close);',
  '  float streak = deckStreaks(vUv);',
  '  base *= 1.0 + close * ' + _aeGlslNum(AG_STREAK_GAIN) + ' * streak;',
  '  base += close * ' + _aeGlslNum(AG_STREAK_TINT) + ' * streak * vec3(0.5, 0.1, -0.4);',   // the streaks run from cream to rust, as the belts do
  // Limb darkening: the disc falls off toward its edge, as a cloud top seen slantwise is higher and cooler.
  '  base *= 1.0 - limb * (1.0 - pow(mu, 0.75));'
].join('\n') + '\n';
// Haze toward the horizon from the cloud tops: the deck thins into the air's own colour where it is seen edge-on.
var AG_GLSL_HAZE = '  col = mix(col, atmo * (0.3 + 0.7 * smoothstep(-0.1, 0.3, ndl)) * ' + _aeGlslNum(AG_HAZE[1]) + ', close * pow(1.0 - mu, ' + _aeGlslNum(AG_HAZE[0]) + '));\n';
// The plain fragment shader with the deck's pieces set in at three of its lines (before the first, after the second, before the third); null if one of
// the lines has moved, and the world then stays plain.
function _agDeckFrag() {
  var src = AE_PLANET_FRAG, at = [['void main() {', AG_GLSL_FUNCS, 1], ['  vec3 base = mapped > 0.5 ? whitenFill(texture2D(map, vUv).rgb) : color;\n', AG_GLSL_BODY, 0], ['  gl_FragColor = vec4(col * dim, 1.0);', AG_GLSL_HAZE, 1]];
  for (var i = 0; i < at.length; i++) {
    var k = src.indexOf(at[i][0]);
    if (k < 0) return null;
    if (!at[i][2]) k += at[i][0].length;
    src = src.slice(0, k) + at[i][1] + src.slice(k);
  }
  return src;
}
var _agFrag;
// The installed HD tiles draw over the sphere with the plain shader (almanac-hd.js: the stencil hides the sphere under a tile): they take the deck's too,
// read through their own boxes, the tiles already made and the ones made later (b.frag), with the deck's uniforms. Where no tile is in, the dressed sphere shows.
var AG_DECK_UNIFORMS = ['atmo', 'limb', 'deck', 'radius'];
function _agDressHd(p) {
  var hd = _ae.gl && _ae.gl.hd;
  if (!hd || typeof _aeHdFrag !== 'function') return;
  hd.bodies.forEach(function (b) {
    if (b.key !== p.b.key) return;
    b.frag = _aeHdFrag(_agFrag, b.maps);
    Object.keys(b.nodes).forEach(function (k) {
      var mesh = b.nodes[k].mesh;
      if (!mesh) return;
      AG_DECK_UNIFORMS.forEach(function (u) { mesh.material.uniforms[u] = p.uni[u]; });
      mesh.material.fragmentShader = b.frag;
      mesh.material.needsUpdate = true;
    });
  });
}
// The shader a body's HD tiles start from (almanac-hd.js _aeHdBodies): the deck's once the planet is dressed, else the plain one.
function _agTileFrag(p) { return p.dressed && _agFrag ? _agFrag : null; }
// Dress one planet's mesh (called each frame it shows big enough; done once): the deck's shader and uniforms, and the glow shell as a child of its sphere.
function _aeGiantDress(p) {
  if (p.dressed) return;
  var look = AG_LOOK[p.b.key], THREE = _ae.gl.THREE;
  if (!look) return;
  if (_agFrag === undefined) _agFrag = _agDeckFrag();
  p.dressed = true;
  if (!_agFrag) return;
  var uni = p.uni, mat = p.mesh.material;
  uni.atmo.value = look.atmo;
  uni.limb = { value: look.limb }; uni.deck = { value: 1 }; uni.radius = { value: p.b.r };
  mat.fragmentShader = _agFrag;
  mat.needsUpdate = true;
  _agDressHd(p);
  var hg = new THREE.SphereGeometry(p.b.r * AG_HALO[0], AE_ATMO_SEGMENTS[0], AE_ATMO_SEGMENTS[1]);
  hg.rotateX(Math.PI / 2);
  p.halo = new THREE.Mesh(hg, _aeAddLight(new THREE.ShaderMaterial({
    uniforms: { atmo: uni.atmo, sunDir: uni.sunDir, dim: uni.dim }, vertexShader: AE_SPHERE_VERT, fragmentShader: AG_HALO_FRAG,
    side: AE_THREE_BACK_SIDE, transparent: true, depthWrite: false })));
  p.mesh.add(p.halo);   // it turns and hides with the sphere
}
