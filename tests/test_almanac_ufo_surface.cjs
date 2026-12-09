// The UFO at a world's surface pitches up to the horizon and stays near it: hands off it never moves by itself, and
// on the forward thumb it goes round the world at the pace of its height. Maths on the real almanac-fly.js, no browser.
//
// Run: node tests/test_almanac_ufo_surface.cjs   (exit 0 = pass)

const { fly, check, finish } = require('./ufo_world.cjs');

// acos of a dot product a rounding short of 1 reads about 1e-6 degrees for a craft that did not move at all
const NOISE_DEG = 1e-4;

// A craft lying on Mars's surface, nose down and a little to the side, then `steps` frames of 0.05 s with throttle f.
const RUN = `(f, steps) => {
  const sh = _afNewShip([0, 0, 0], [0, 0, 1], [0, 0, 1]); _ae.ship = sh;
  const bodies = _afBodies(_ae.scene), b = _afBody(bodies, 'mars'), near = () => _afOverShip(sh, bodies);
  const up = _aeNorm([0.4, 0.3, 0.86]);
  sh.hold = null; sh.pos = [0, 1, 2].map(i => b.pos[i] + up[i] * b.r * 1.0001);
  const side = _aeNorm(_aeCross(up, [0, 0, 1])); sh.view = _aeNorm(_aeAdd(_aeScale(up, -0.9), _aeScale(side, 0.3))); sh.up = up; sh.free = true;
  sh.auto = null; sh.dive = null; sh.landing = null; sh.lookDown = 0; sh.ask = { f: f, t: 0, u: 0 };
  const away = () => { const d = [0, 1, 2].map(i => sh.pos[i] - b.pos[i]), l = Math.hypot(...d); return d.map(v => v / l); };
  const down0 = -_aeDot(sh.view, away()), a0 = away();
  for (let i = 0; i < steps; i++) _afMove(sh, bodies, 0.05);
  const a1 = away();
  return { down0: down0, down1: -_aeDot(sh.view, away()), alt: near().alt / b.r, moved: Math.acos(Math.min(1, a0[0] * a1[0] + a0[1] * a1[1] + a0[2] * a1[2])) * 180 / Math.PI };
}`;

for (const f of [0, 1]) {   // hands off, and the forward thumb
  const out = fly(RUN, f, 100);
  const who = f === 0 ? 'hands off' : 'forward thumb';
  check(out.down0 > 0.5, who + ': it started nose down', out);
  check(Math.abs(out.down1) < 0.1, who + ': level, the nose is at the horizon', out);
  check(out.alt < 0.05, who + ': still near the surface', out);
  check(f === 0 ? out.moved < NOISE_DEG : out.moved > 0.1, who + (f === 0 ? ': never moves by itself' : ': goes round the world'), out);
}

finish();
