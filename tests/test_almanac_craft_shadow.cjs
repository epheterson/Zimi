// A craft's shadow map is a 1024 square of colour and depth on the GPU. Executed from the shipped source with a stand-in
// for three.js: a craft that stops casting its shadow (out of view, or too small) gives the target back, so a tour of
// the craft holds one at a time, not one for every craft passed.
//
// Run: node tests/test_almanac_craft_shadow.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', 'almanac-craft.js'), 'utf8');
let failures = 0;
function check(ok, label) {
  if (!ok) { console.error('FAIL: ' + label); failures++; }
  else console.log('ok: ' + label);
}
function extractFn(name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function ' + name + ' not found');
  let depth = 0;
  for (let j = src.indexOf('{', start); j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}' && --depth === 0) return src.slice(start, j + 1);
  }
  throw new Error('unbalanced braces in ' + name);
}

const live = { targets: 0, depth: 0, materials: 0 };
class V3 {
  constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; }
  applyQuaternion() { return this; }
  normalize() { return this; }
  crossVectors() { return this; }
}
const THREE = {
  Vector3: V3,
  WebGLRenderTarget: class { constructor(w, h, o) { live.targets++; this.depthTexture = o.depthTexture; } dispose() { live.targets--; } },
  DepthTexture: class { constructor() { live.depth++; } dispose() { live.depth--; } },
  NearestFilter: 0,
  Scene: class { constructor() { this.children = []; } add(m) { this.children.push(m); } remove(m) { this.children = this.children.filter((c) => c !== m); } },
  Mesh: class { constructor(g, m) { this.material = m; } },
  ShaderMaterial: class { constructor() { live.materials++; } dispose() { live.materials--; } },
};
const renderer = { getRenderTarget() { return null; }, setRenderTarget() {}, clear() {}, render() {} };
const S = { THREE, renderer, camera: {} };
const ctx = { Math, _ae: { gl: S }, AE_CRAFT_SHADOW_PX: 1024, AE_CRAFT_SHADOW_MIN_PX: 40, AE_CRAFT_SHADOW_NORMAL: 0.01,
  AE_CRAFT_DEPTH_VERT: '', AE_CRAFT_DEPTH_FRAG: '', AE_THREE_DOUBLE_SIDE: 2 };
vm.createContext(ctx);
for (const f of ['_aeCraftShadowTarget', '_aeCraftShadowFree', '_aeCraftShadowScene', '_aeCraftLocals', '_aeCraftShadow']) vm.runInContext(extractFn(f), ctx);

function craft() {
  const u = (v) => ({ value: v });
  const mat = { set() {} };
  const root = { visible: true, quaternion: { clone() { return { invert() { return {}; } }; } } };
  return { root, d: { radius: 1, nrm: true }, parts: [{ mesh: { parent: root, geometry: {} }, local: { identity() {} } }],
    uni: { lit: u(1), shadowOn: u(0), shadowOffset: u(0), shadowMat: u(mat), shadowMap: u(null) } };
}
const a = craft(), b = craft();
ctx.A = a; ctx.B = b;
vm.runInContext('_aeCraftShadow(A, [1, 0, 0], 200)', ctx);
check(live.targets === 1 && a.uni.shadowMap.value, 'a craft close up casts its shadow from one target');
vm.runInContext('_aeCraftShadow(A, [1, 0, 0], 5)', ctx);
check(live.targets === 0 && live.depth === 0 && live.materials === 0 && a.shadow === null, 'too small to shadow: its target, depth and materials are given back');
vm.runInContext('_aeCraftShadow(A, [1, 0, 0], 200); A.root.visible = false; _aeCraftShadow(A, [1, 0, 0], 200); _aeCraftShadow(B, [1, 0, 0], 200)', ctx);
check(live.targets === 1, 'passing from one craft to the next holds one target, got ' + live.targets);

process.exit(failures ? 1 : 0);
