// Bubble Pop: the rules, with no DOM. Hex neighbours, the snap cell, groups, orphans, the ceiling, the line, dealing only the
// kinds still on the field, the traced shot and the autopilot's choice.
//
// Run: node tests/test_games_bubbles.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const sandbox = {};
vm.createContext(sandbox);
['util.js', 'bubbles.js'].forEach(f => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sandbox, { filename: f }));
const B = sandbox.BubblesEngine;

let failures = 0, passes = 0;
const check = (ok, label) => {
  if (ok) { passes++; console.log('ok: ' + label); }
  else { console.error('FAIL: ' + label); failures++; }
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const sorted = (list) => list.map(p => [p[0], p[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);

// A game whose field is laid out by hand: rows of kinds, '.' empty.
function field(rows, opts) {
  const g = B.createGame(7);
  g.cells = B.emptyCells();
  rows.forEach((row, r) => row.split('').forEach((ch, c) => { g.cells[r][c] = ch === '.' ? null : +ch; }));
  Object.assign(g, { drop: 0, misses: 0, missMax: 6, chain: 0, swapped: false, status: 'aim' }, opts || {});
  return g;
}

// ── geometry ──
check(B.rowLen(0) === 8 && B.rowLen(1) === 7, 'an odd row holds one fewer bubble');
check(B.cellX(1, 0) === B.cellX(0, 0) + B.R, 'an odd row sits half a bubble to the right');
check(Math.abs(Math.hypot(B.cellX(1, 0) - B.cellX(0, 0), B.cellY(1, 0) - B.cellY(0, 0)) - 2 * B.R) < 1e-9, 'diagonal neighbours touch: two radii apart');
check(B.LINE_Y < B.SHOOT_Y - B.R && B.SHOOT_Y < B.H, 'the launcher sits under the line, inside the field');

// ── hex neighbours ──
check(same(sorted(B.neighbours(2, 3)), sorted([[2, 2], [2, 4], [1, 2], [1, 3], [3, 2], [3, 3]])), 'an even row\'s neighbours lean left');
check(same(sorted(B.neighbours(1, 3)), sorted([[1, 2], [1, 4], [0, 3], [0, 4], [2, 3], [2, 4]])), 'an odd row\'s neighbours lean right');
check(same(sorted(B.neighbours(0, 0)), sorted([[0, 1], [1, 0]])), 'a corner of the ceiling has two neighbours');
check(B.neighbours(1, 6).every(p => B.inGrid(p[0], p[1])) && B.neighbours(1, 6).length === 5, 'the last cell of an odd row: five neighbours, all in the grid');
for (let r = 0; r < B.NROWS; r++) for (let c = 0; c < B.rowLen(r); c++) {
  const ok = B.neighbours(r, c).every(q => B.neighbours(q[0], q[1]).some(p => p[0] === r && p[1] === c) &&
    Math.abs(Math.hypot(B.cellX(r, c) - B.cellX(q[0], q[1]), B.cellY(r, 0) - B.cellY(q[0], 0)) - 2) < 1e-9);
  if (!ok) { check(false, 'neighbours are mutual and touching at ' + r + ',' + c); break; }
}
check(true, 'every neighbour is mutual and exactly touching');

// ── groups and orphans ──
{
  const g = field(['00111222', '0011.22', '...1']);
  check(same(sorted(B.groupAt(g.cells, 0, 0)), sorted([[0, 0], [0, 1], [1, 0], [1, 1]])), 'a group is every joined bubble of one kind');
  check(B.groupAt(g.cells, 2, 3).length === 6, 'a group joins across rows');
  check(B.groupAt(g.cells, 1, 4).length === 0, 'an empty cell has no group');
  check(B.orphans(g.cells).length === 0, 'everything joined to the ceiling hangs');
  const h = field(['0.......', '0', '1', '2', '3']);
  check(same(sorted(B.orphans(h.cells)), []), 'a chain hanging from the ceiling hangs');
  h.cells[1][0] = null;
  check(same(sorted(B.orphans(h.cells)), [[2, 0], [3, 0], [4, 0]]), 'cut the chain and everything under the cut falls');
}

// ── resolve: pops and drops ──
{
  const g = field(['11111111', '2002000', '.3']);
  const res = B.resolve(g.cells, 2, 2, 3);
  check(res.popped.length === 0, 'two of a kind does not pop');
  const g2 = field(['00111111', '2002000', '.3', '.33']);
  const r2 = B.resolve(g2.cells, 2, 0, 2);   // 2 joins (1,0) and makes three with... only two: no pop
  check(r2.popped.length === 0, 'two plus one of another kind does not pop');
  const g3 = field(['11111111', '.002000', '.3', '.33']);
  const r3 = B.resolve(g3.cells, 1, 0, 0);   // three 0s in row 1 now (1,0),(1,1),(1,2)
  check(r3.popped.length === 3 && same(sorted(r3.popped), [[1, 0], [1, 1], [1, 2]]), 'three of a kind pop');
  check(same(sorted(r3.dropped), [[2, 1], [3, 1], [3, 2]]), 'what hung only from the popped group falls');
  check(r3.cells[1][0] === null && g3.cells[1][0] === null && g3.cells[2][1] === 3, 'resolve works on a copy');
}

// ── stage rules and dealing ──
{
  const s1 = B.stageRule(1), s5 = B.stageRule(5);
  check(s5.kinds > s1.kinds && s5.rows > s1.rows && s5.misses < s1.misses, 'a later stage has more kinds, more rows and fewer misses');
  check(B.stageRule(40).kinds === 6 && B.stageRule(40).misses >= 3, 'the rules level off');
  const g = field(['33333333', '5']);
  for (let i = 0; i < 50; i++) { const k = B.deal(g); if (k !== 3 && k !== 5) { check(false, 'deal only kinds on the field'); break; } }
  check(same(B.liveKinds(g.cells), [3, 5]), 'the live kinds are the ones on the field');
  const a = B.createGame(99), b = B.createGame(99);
  check(same(a.cells, b.cells) && a.cur === b.cur && a.next === b.next, 'one seed is one stage');
  check(B.liveKinds(a.cells).indexOf(a.cur) >= 0 && B.liveKinds(a.cells).indexOf(a.next) >= 0, 'the first two bubbles are kinds on the field');
}

// ── the line ──
{
  const g = field(['1']);
  g.cells[B.LOSE_ROW - 1][0] = 2;
  check(!B.lost(g), 'a bubble in the last row above the line is safe');
  g.drop = 1;
  check(B.lost(g), 'the ceiling coming down a row puts it over the line');
  check(Math.abs(B.cellY(B.LOSE_ROW - 1, 0) + B.R - B.LINE_Y) < 1e-9, 'the line is the foot of the last safe row');
}

// ── snap ──
{
  const g = field(['11111111']);
  check(same(B.snapCell(g, B.cellX(1, 2) + 0.3, B.cellY(1, 0) - 0.2), [1, 2]), 'a shot stopping by a free cell sticks there');
  check(same(B.snapCell(g, B.cellX(0, 3), B.cellY(1, 0) + 0.4), [1, 2]) || same(B.snapCell(g, B.cellX(0, 3), B.cellY(1, 0) + 0.4), [1, 3]), 'under a ceiling row it hangs from it');
  const e = field(['']);
  check(same(B.snapCell(e, B.cellX(0, 5) + 0.2, B.R), [0, 5]), 'an empty field: the ceiling row');
  const f = field(['1.......']);
  check(same(B.snapCell(f, B.cellX(2, 4), B.cellY(2, 0)), [1, 0]), 'a cell joined to nothing is never chosen');
}

// ── the traced shot ──
{
  const e = field(['']);
  const t = B.trace(e, 0);
  check(t.path.length === 2 && same(t.cell, [0, 4]) || same(t.cell, [0, 3]), 'straight up into an empty field: the ceiling over the launcher');
  const wall = B.trace(e, 1.2);
  check(wall.path.length >= 3 && Math.abs(wall.path[1][0] - (B.W - B.R)) < 1e-9, 'a steep shot bounces off the right wall at the wall');
  check(wall.path[2][0] < wall.path[1][0], 'and comes back');
  // never tunnels: a shot always stops touching a bubble or the ceiling
  const g = B.createGame(5);
  let ok = true;
  for (let a = -B.MAX_AIM; a <= B.MAX_AIM; a += 0.013) {
    const tr = B.trace(g, a), end = tr.path[tr.path.length - 1];
    let touch = end[1] - B.R <= g.drop * B.ROW_H + 1e-9;
    g.cells.forEach((row, r) => row.forEach((k, c) => { if (k !== null && Math.hypot(B.cellX(r, c) - end[0], B.cellY(r, g.drop) - end[1]) < B.HIT_DIST) touch = true; }));
    let through = false;
    for (let i = 1; i < tr.path.length; i++) {   // no step along the way came nearer a bubble than the touch distance, but the last
      const p = tr.path[i - 1], q = tr.path[i], n = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / 0.05);
      for (let j = 0; j < n - 1; j++) {
        const x = p[0] + (q[0] - p[0]) * j / n, y = p[1] + (q[1] - p[1]) * j / n;
        g.cells.forEach((row, r) => row.forEach((k, c) => { if (k !== null && Math.hypot(B.cellX(r, c) - x, B.cellY(r, g.drop) - y) < B.HIT_DIST - 2 * B.TRACE_STEP) through = true; }));
      }
    }
    if (!touch || through || !tr.cell || B.cellY(tr.cell[0], g.drop) > B.SHOOT_Y) { ok = false; break; }
  }
  check(ok, 'at every aim the shot stops touching something, never passes through a bubble, and sticks above the launcher');
  check(B.clampAim(9) === B.MAX_AIM && B.clampAim(-9) === -B.MAX_AIM, 'the aim is held inside its arc');
}

// ── a whole shot: pop, drop, score, misses, the ceiling ──
{
  // Two 0s over the launcher with a 1 hanging from one of them; shoot a 0 straight up between them.
  const g = field(['...00...', '..1']);
  g.cur = 0; g.next = 0;
  const res = B.shoot(g, 0);
  check(res.popped.length === 3, 'the third 0 pops the pair');
  check(res.dropped.length === 1, 'the 1 hanging from them falls');
  check(res.status === 'cleared' && g.status === 'cleared' && B.count(g.cells) === 0, 'an empty field clears the stage');
  check(g.score === B.popScore(3, 1) + B.dropScore(1) + B.clearScore(1), 'the score: pops, drops and the stage bonus');
  check(B.dropScore(6) === 2 * 6 * 20 && B.dropScore(5) === 5 * 20, 'a big drop is worth double');
  B.nextStage(g);
  check(g.stage === 2 && g.status === 'aim' && g.drop === 0 && B.count(g.cells) > 0, 'the next stage is dealt deeper');
}
{
  const g = field(['11111111', '1111111'], { missMax: 2 });
  g.cur = 2; g.next = 2;
  let r1 = B.shoot(g, 0);
  check(r1.miss && g.misses === 1 && !r1.ceiling, 'a shot that pops nothing is a miss');
  check(B.liveKinds(g.cells).indexOf(g.cur) >= 0 && B.liveKinds(g.cells).indexOf(g.next) >= 0, 'the dealt bubbles are kinds still on the field');
  g.cur = 2;
  const before = g.drop, r2 = B.shoot(g, 0.5);
  check(r2.ceiling && g.drop === before + 1 && g.misses === 0, 'the last miss allowed brings the ceiling down a row and resets the count');
}
{
  // lose: a stack near the line, a miss that brings the ceiling over it
  const rows = []; for (let r = 0; r < B.LOSE_ROW; r++) rows.push(r % 2 ? '1212121' : '12121212');
  const g = field(rows, { missMax: 1 });
  g.cur = 0; g.next = 0; g.cells[0][0] = 0;
  const res = B.shoot(g, 0);
  check(res.status === 'over' && g.status === 'over', 'a bubble over the line ends the game');
  check(B.shoot(g, 0) === null, 'no shot after the end');
}
{
  // swap: once per shot
  const g = field(['01010101']);
  g.cur = 0; g.next = 1;
  check(B.swap(g) && g.cur === 1 && g.next === 0, 'swap trades the launcher\'s bubble for the next');
  check(!B.swap(g) && g.cur === 1, 'and only once per shot');
  B.shoot(g, 0);
  check(!g.swapped && B.swap(g), 'the next shot may swap again');
}
{
  // the traced cell is the cell the shot sticks in, at every aim
  const g = B.createGame(11);
  let ok = true;
  for (let a = -B.MAX_AIM; a <= B.MAX_AIM; a += 0.05) {
    const c = JSON.parse(JSON.stringify(g.cells)), t = B.trace(g, a);
    const h = B.createGame(11); h.cells = c;
    const res = B.shoot(h, a);
    if (!same(res.cell, t.cell)) { ok = false; break; }
  }
  check(ok, 'the aim line\'s cell is where the shot sticks');
}

// ── the autopilot ──
{
  // A pair of 2s holding up a hanging chain: the drop is worth more than the plain pop of the 1s.
  const g = field(['11.22...', '1..2', '...3', '...3', '...3']);
  g.cur = 1; g.next = 2;
  const b = B.bestShot(g);
  check(b && b.swap && b.kind === 2 && b.dropped === 3, 'the autopilot swaps for the shot that drops the most');
  const t = B.trace(g, b.angle), res = B.resolve(g.cells, t.cell[0], t.cell[1], b.kind);
  check(res.dropped.length === b.dropped && res.popped.length === b.popped, 'and its aim lands where it said');
  const lone = field(['01010101']);
  lone.cur = 2; lone.next = 2;
  const p = B.bestShot(lone);
  check(p && p.popped === 0 && p.cell[0] <= 1, 'with nothing to pop it builds high');
}

console.log('\n' + passes + ' passed, ' + failures + ' failed');
process.exit(failures ? 1 : 0);
