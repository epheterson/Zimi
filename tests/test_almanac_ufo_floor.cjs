// The UFO at a world's floor holds still under a held forward lever pointed at the world, and its nose comes up
// to the horizon, on every world (gas giants and the Sun too). The motion is maths over a handful of bodies, so it
// runs on the real almanac-fly.js here, not in a browser.
//
// Run: node tests/test_almanac_ufo_floor.cjs   (exit 0 = pass)

const { fly, check, finish } = require('./ufo_world.cjs');

// Fly at the world from 3 radii, nose at its centre, forward lever held, 60 frames a second; report each frame's height and nose.
const APPROACH = `(key, secs) => {
  const sh = _afNewShip([0, 0, 0], [-1, 0, 0], [0, 0, 1]); _ae.ship = sh;
  const bodies = _afBodies(_ae.scene), b = _afBody(bodies, key);
  sh.hold = null; sh.auto = null; sh.dive = null; sh.landing = null; sh.rise = null; sh.ask = { f: 1, t: 0, u: 0 };
  sh.pos = [b.pos[0] + b.r * 3, b.pos[1], b.pos[2]]; sh.view = [-1, 0, 0]; sh.up = [0, 0, 1]; sh.vel = [0, 0, 0];
  const out = [];
  for (let i = 0; i < secs * 60; i++) {
    const was = sh.pos.slice();
    _afMove(sh, bodies, 1 / 60);
    const d = [0, 1, 2].map(k => sh.pos[k] - b.pos[k]), r = Math.hypot(...d);
    const pitch = -Math.asin(Math.max(-1, Math.min(1, (sh.view[0] * d[0] + sh.view[1] * d[1] + sh.view[2] * d[2]) / r))) * 180 / Math.PI;
    out.push({ alt: (r - b.r) / b.r, floor: _afFloor(b) / b.r, step: Math.hypot(...[0, 1, 2].map(k => sh.pos[k] - was[k])) / b.r, pitch });
  }
  return out;
}`;

for (const key of ['neptune', 'mars', 'sun']) {
  const fr = fly(APPROACH, key, 120);
  const floor = fr[0].floor;
  const on = fr.map((f, i) => (f.alt <= floor * 1.001 ? i : -1)).filter(i => i >= 0);
  check(on.length > 0, key + ': it reaches the floor', fr[fr.length - 1]);
  if (!on.length) continue;
  // at the floor with the nose still down at the world: held still, not shuffling in and out
  const held = fr.slice(on[0]).filter(f => f.pitch > 15);
  check(held.length > 0, key + ': frames held with the nose down', fr[on[0]]);
  if (!held.length) continue;
  check(Math.max(...held.map(f => f.alt)) < floor * 1.001, key + ': no bobbing off the floor', held.slice(0, 3));
  check(Math.max(...held.map(f => f.step)) < floor * 0.05, key + ': still, not moving', held.slice(0, 3));
  check(Math.abs(fr[fr.length - 1].pitch) < 11, key + ': the nose comes up to level', fr[fr.length - 1]);
}

finish();
