// Maze's rules: every maze is perfect (one path between any two cells), a seed always draws the same maze,
// a walk never crosses a wall, and the way home really leads home. Run: node tests/test_games_maze.cjs
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const GAMES = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const box = {};
box.self = box;
vm.createContext(box);
for (const f of ['util.js', 'maze.js']) vm.runInContext(fs.readFileSync(path.join(GAMES, f), 'utf8'), box);
const E = box.MazeEngine;
const SEEDS = 40;

for (const n of Object.values(E.SIZES)) {
  for (let seed = 1; seed <= SEEDS; seed++) {
    const g = E.createGame(n, seed);
    // a tree over n*n cells has n*n - 1 passages, each counted from both of its ends
    const ends = g.open.reduce((sum, bits) => sum + [1, 2, 4, 8].filter((b) => bits & b).length, 0);
    assert.strictEqual(ends, 2 * (n * n - 1), `size ${n} seed ${seed}: a perfect maze has n*n - 1 passages`);
    assert.ok(g.left.every((steps) => steps >= 0), `size ${n} seed ${seed}: every cell reaches the house`);
    // a passage is open from both sides
    g.open.forEach((bits, cell) => E.DIRS.forEach((_, dir) => {
      if (bits & (1 << dir)) assert.ok(g.open[E.neighbour(n, cell, dir)] & (1 << ((dir + 2) % 4)), 'a passage opens both ways');
    }));
    assert.deepStrictEqual(Array.from(E.createGame(n, seed).open), Array.from(g.open), 'the same seed draws the same maze');
    // walking the way home arrives, in exactly the steps the flood counted
    const way = E.wayHome(g, n * n), far = g.left[0];
    assert.strictEqual(way.length, far);
    for (const cell of way) assert.strictEqual(E.follow(g, cell % n, Math.floor(cell / n)), 1, 'the next cell of the way is one step off');
    assert.ok(g.over && g.at === g.home && g.steps === far && g.trail.length === far + 1);
    assert.strictEqual(E.step(g, 0), false, 'a finished maze takes no more steps');
  }
}

// a wall stops a step and a finger: pointing through walls moves only as far as open ways lead closer
{
  const g = E.createGame(5, 7);
  for (let dir = 0; dir < 4; dir++) if (!(g.open[0] & (1 << dir))) assert.strictEqual(E.step(g, dir), false);
  assert.strictEqual(g.steps, 0);
  const taken = E.follow(g, 4, 4);
  assert.strictEqual(taken, g.steps);
  assert.strictEqual(g.trail[g.trail.length - 1], g.at);
  // stepping back along the trail shortens it
  if (g.steps > 0) {
    const before = g.trail.length, prev = g.trail[before - 2];
    E.follow(g, prev % 5, Math.floor(prev / 5));
    assert.strictEqual(g.trail.length, before - 1);
  }
}
console.log('ok test_games_maze');
