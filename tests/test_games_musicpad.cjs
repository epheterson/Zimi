// Music pad's tunes: every note is one of the eight bars, every note has its beats, and following a tune moves on only
// with the right bar. Run: node tests/test_games_musicpad.cjs
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const box = {};
box.self = box;
vm.createContext(box);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'zimi', 'builtin', 'games', 'musicpad.js'), 'utf8'), box);
const E = box.MusicPadEngine;

assert.strictEqual(E.HZ.length, 8);
E.HZ.forEach((hz, i) => { if (i) assert.ok(hz > E.HZ[i - 1], 'the bars rise in pitch'); });
assert.ok(Math.abs(E.HZ[7] / E.HZ[0] - 2) < 0.001, 'the eight bars span one octave');

const ids = Object.keys(E.TUNES);
assert.ok(ids.length >= 3, 'a few tunes to follow');
for (const id of ids) {
  const t = E.TUNES[id];
  assert.strictEqual(t.bars.length, t.beats.length, `${id}: a beat count for every note`);
  assert.ok(t.bars.every((b) => Number.isInteger(b) && b >= 0 && b < 8), `${id}: every note is a bar on the pad`);
  assert.ok(t.beats.every((b) => b > 0), `${id}: every note sounds for a while`);

  const f = E.startFollow(id);
  t.bars.forEach((bar, k) => {
    const wrong = (bar + 1) % 8;
    assert.strictEqual(E.follow(f, wrong), 'other', `${id}: a wrong bar does not move the tune on`);
    assert.strictEqual(f.at, k);
    assert.strictEqual(E.follow(f, bar), k === t.bars.length - 1 ? 'done' : 'next');
  });
  assert.strictEqual(E.follow(f, t.bars[0]), 'other', `${id}: a finished tune takes no more notes`);
}
// "Next tune" goes round every tune and comes back
let at = ids[0];
const seen = [];
do { seen.push(at); at = E.tuneAfter(at); } while (at !== ids[0]);
assert.deepStrictEqual(seen, ids);
console.log('ok test_games_musicpad');
