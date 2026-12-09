// Close to Jupiter or Saturn the planet is dressed with the cloud deck's shader (almanac-giants.js). With the HD set installed the
// tiles draw over the sphere with their own shader (almanac-hd.js), so the deck's streaks, limb darkening and haze were lost
// wherever a tile drew. The tiles made before the dressing and those made after it take the deck's shader, read through
// their boxes. Executed from the shipped source.
//
// Run: node tests/test_almanac_giants_hd.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const giants = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-giants.js'), 'utf8');
const hd = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-hd.js'), 'utf8');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
function extractFn(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function ' + name + ' not found');
  let depth = 0;
  for (let j = src.indexOf('{', start); j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}' && --depth === 0) return src.slice(start, j + 1);
  }
  throw new Error('unbalanced braces in ' + name);
}

const ctx = { console };
vm.createContext(ctx);
// The plain planet shader, reduced to the lines the deck is set in at (almanac-earth.js AE_PLANET_FRAG has them).
vm.runInContext('var AE_PLANET_FRAG = "precision highp float;\\nuniform sampler2D map;\\nvoid main() {\\n  vec3 base = mapped > 0.5 ? whitenFill(texture2D(map, vUv).rgb) : color;\\n  gl_FragColor = vec4(col * dim, 1.0);\\n}";' +
  'function _aeGlslNum(n) { return String(n); } var AE_GLSL_LIGHT_OUT = ""; var AE_ATMO_SEGMENTS = [8, 8], AE_SPHERE_VERT = "", AE_THREE_BACK_SIDE = 1;' +
  'function _aeAddLight(m) { return m; }', ctx);
const decl = giants.slice(giants.indexOf('var AG_LOOK'), giants.indexOf('function _aeGiantDress('));
vm.runInContext(decl, ctx);
vm.runInContext(extractFn(giants, '_aeGiantDress'), ctx);
vm.runInContext(extractFn(hd, '_aeHdFrag'), ctx);
vm.runInContext(
  'function mat(frag) { return { fragmentShader: frag, uniforms: {}, needsUpdate: false }; }' +
  'var tile = { mesh: { material: mat("plain") } };' +
  'var THREE = { SphereGeometry: function () { this.rotateX = function () {}; }, Mesh: function () {}, ShaderMaterial: function () {} };' +
  'var uni = { atmo: { value: null }, sunDir: {}, dim: {} };' +
  'var p = { b: { key: "jupiter", r: 11 }, uni: uni, mesh: { material: mat("plain"), add: function () {} } };' +
  'var body = { key: "jupiter", maps: [{ uni: "map" }], nodes: { "3/1/1": tile, "3/1/2": { mesh: null } }, frag: "plain" };' +
  'var _ae = { gl: { THREE: THREE, hd: { bodies: [body] } } };', ctx);
const run = (s) => vm.runInContext(s, ctx);

run('_aeGiantDress(p)');
check(run('p.mesh.material.fragmentShader').indexOf('deckStreaks') >= 0, 'the sphere is dressed');
check(run('tile.mesh.material.fragmentShader').indexOf('deckStreaks') >= 0 && run('tile.mesh.material.needsUpdate') === true, 'a tile already drawn takes the deck\'s shader');
check(run('tile.mesh.material.fragmentShader').indexOf('uBox_map') >= 0, '... reading the map through its own box');
check(run('tile.mesh.material.uniforms.limb === uni.limb && tile.mesh.material.uniforms.deck === uni.deck && tile.mesh.material.uniforms.radius === uni.radius'), '... with the deck\'s uniforms');
check(run('body.frag').indexOf('deckStreaks') >= 0, 'the tiles made later start from it too');
process.exit(failures ? 1 : 0);
