// Light Trails: the rules, with no DOM. Moving on the grid, the turn queue and no reversing, boosts, every kind of crash
// (walls, trails, two riders into one cell, head on), rounds and the match, trails that clear, the three computers, and a
// match that goes on the same after a save.
//
// Run: node tests/test_games_lighttrails.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
function load(files) {
  const sandbox = {};
  vm.createContext(sandbox);
  ['util.js'].concat(files).forEach(f => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sandbox, { filename: f }));
  return sandbox;
}

let failures = 0, passes = 0;
const check = (ok, label) => {
  if (ok) { passes++; console.log('ok: ' + label); }
  else { console.error('FAIL: ' + label); failures++; }
};

const L = load(['lighttrails.js']).LightTrailsEngine;
const people = n => Array.from({ length: n }, () => 'person');
// A running match: the count down skipped.
function running(o) {
  const st = L.createMatch(Object.assign({ cols: 20, rows: 20, kinds: people(2), seed: 7 }, o));
  while (st.status === 'countdown') L.step(st);
  st.events = [];
  return st;
}
// Put rider i at x, y heading dir, its start cell freed and its new cell marked.
function place(st, i, x, y, dir) {
  const r = st.riders[i];
  st.grid[r.y * st.cols + r.x] = 0;
  r.x = x; r.y = y; r.dir = dir; r.queue = [];
  st.grid[y * st.cols + x] = i + 1;
}
const move = st => { for (let k = 0; k < L.MOVE_EVERY; k++) L.step(st); };
const names = st => st.events.map(e => e.name);

// ── starts ──
{
  const s2 = L.starts(48, 64, 2), s4 = L.starts(48, 64, 4);
  check(s2.length === 2 && s4.length === 4, 'starts: one start a rider');
  const keys = s4.map(s => s.x + ',' + s.y);
  check(new Set(keys).size === 4 && s4.every(s => s.x >= 0 && s.y >= 0 && s.x < 48 && s.y < 64), 'starts: four distinct cells on the board');
  check(s4.map(s => s.dir).join() === 'up,down,right,left', 'starts: each rider rides in from its own side');
  check(s2[0].x !== s2[1].x, 'starts: the two who face each other are offset, so riding straight is no head-on');
  const st = L.createMatch({ cols: 48, rows: 64, kinds: ['person', 'cpu', 'cpu'], seed: 1 });
  check(st.grid.filter(Boolean).length === 3 && st.status === 'countdown', 'a match opens counting down, each start cell already a wall');
}

// ── the count down, then steady movement ──
{
  const st = L.createMatch({ cols: 20, rows: 20, kinds: people(2), seed: 3 });
  for (let k = 0; k < L.COUNTDOWN_TICKS - 1; k++) L.step(st);
  check(st.status === 'countdown', 'the count down lasts its ticks');
  L.step(st);
  check(st.status === 'running' && names(st).includes('go'), 'then the round runs');
  const y0 = st.riders[0].y;
  L.step(st);
  check(st.riders[0].y === y0, 'a rider does not move every tick');
  L.step(st);
  check(st.riders[0].y === y0 - 1, 'it moves one cell every MOVE_EVERY ticks, the way it heads');
  check(st.grid[(y0 - 1) * st.cols + st.riders[0].x] === 1 && st.grid[y0 * st.cols + st.riders[0].x] === 1, 'and leaves a wall behind it');
}

// ── turns ──
{
  const st = running();
  const r = st.riders[0];
  check(r.dir === 'up', 'rider one heads up');
  check(!L.turn(st, 0, 'down'), 'a reversal is refused');
  check(!L.turn(st, 0, 'up'), 'a repeat is refused');
  check(L.turn(st, 0, 'left') && L.turn(st, 0, 'up'), 'two quick turns both queue');
  check(!L.turn(st, 0, 'right'), 'a third waits for the first to be taken');
  check(!L.turn(st, 0, 'down') || r.queue.length <= 2, 'the queue holds two at most');
  const x0 = r.x;
  move(st);
  check(r.dir === 'left' && r.x === x0 - 1, 'the first queued turn is taken on the next move');
  move(st);
  check(r.dir === 'up', 'the second on the move after');
  const st2 = running();
  check(L.turnRel(st2, 0, 'left') && st2.riders[0].queue[0] === 'left', 'turning left of up is left');
  check(L.turnRel(st2, 0, 'left') && st2.riders[0].queue[1] === 'down', 'and left again, from the queued way, is down: a U-turn in two steps');
  const st3 = running();
  check(L.turnRel(st3, 1, 'right') && st3.riders[1].queue[0] === 'left', 'right of down is left');
  check(!L.turn(st3, 5, 'left') && !L.turn(st3, 0, 'sideways'), 'no such rider, no such way');
}

// ── boost ──
{
  const st = running();
  const r = st.riders[0];
  check(r.charges === L.CHARGES, 'each rider starts a round with its charges');
  check(L.boost(st, 0) && r.charges === L.CHARGES - 1 && names(st).includes('boost'), 'a boost spends a charge');
  check(!L.boost(st, 0), 'one boost at a time');
  const y0 = r.y;
  for (let k = 0; k < 5; k++) L.step(st);
  check(r.y === y0 - 5, 'a boosting rider moves every tick');
  for (let k = 0; k < L.BOOST_TICKS; k++) L.step(st);
  check(r.boost === 0, 'the burst runs out');
  r.charges = 0;
  check(!L.boost(st, 0), 'no charges, no boost');
  const cd = L.createMatch({ cols: 20, rows: 20, kinds: people(2), seed: 1 });
  check(!L.boost(cd, 0), 'no boost during the count down');
}

// ── crashes ──
{
  const st = running();
  place(st, 0, 3, 0, 'up');
  move(st);
  check(!st.riders[0].alive && st.riders[0].crash && st.riders[0].crash.y === -1, 'riding off the board is a crash');
  check(st.status === 'rest' && st.roundWinner === 1 && st.wins[1] === 1 && st.wins[0] === 0, 'the last rider moving takes the round');

  const t = running();
  place(t, 0, 5, 10, 'right'); place(t, 1, 15, 2, 'down');
  t.grid[10 * t.cols + 6] = 2;   // rival's trail right ahead
  move(t);
  check(!t.riders[0].alive && t.riders[1].alive && t.roundWinner === 1, 'riding into a trail is a crash');

  const own = running();
  place(own, 0, 5, 10, 'up'); place(own, 1, 15, 2, 'down');
  own.grid[9 * own.cols + 5] = 1;
  move(own);
  check(!own.riders[0].alive, 'its own trail too');

  const gap = running();
  place(gap, 0, 5, 10, 'right'); place(gap, 1, 7, 10, 'left');
  move(gap);
  check(!gap.riders[0].alive && !gap.riders[1].alive, 'head on with one cell between: both enter it, both crash');
  check(gap.status === 'rest' && gap.roundWinner === -1 && gap.wins.join() === '0,0', 'and the round is a draw: nobody scores');

  const touch = running();
  place(touch, 0, 5, 10, 'right'); place(touch, 1, 6, 10, 'left');
  move(touch);
  check(!touch.riders[0].alive && !touch.riders[1].alive && touch.roundWinner === -1, 'head on, nose to nose: both crash, a draw');

  const fast = running();
  place(fast, 0, 5, 10, 'right'); place(fast, 1, 6, 12, 'up');
  // rider 1 sits one below the cell rider 0 will boost into... make rider 1's head the cell ahead of the booster
  place(fast, 1, 6, 10, 'up');
  fast.tick = 0;   // the next tick is odd: only a booster moves
  L.boost(fast, 0);
  L.step(fast);
  check(!fast.riders[0].alive && fast.riders[1].alive && fast.roundWinner === 1, 'a booster that runs into a standing head crashes alone');

  const three = running({ kinds: people(3) });
  place(three, 0, 2, 0, 'up');
  move(three);
  check(!three.riders[0].alive && three.status === 'running', 'with three riders one crash leaves the round running');
}

// ── trails stay or clear ──
{
  const stay = running({ kinds: people(3) });
  place(stay, 0, 2, 0, 'up'); stay.grid[5 * stay.cols + 2] = 1;
  move(stay);
  check(stay.grid.includes(1), 'trails stay: a crashed rider leaves its wall');
  const clear = running({ kinds: people(3), clear: true });
  place(clear, 0, 2, 0, 'up'); clear.grid[5 * clear.cols + 2] = 1;
  move(clear);
  check(!clear.grid.includes(1) && clear.grid.includes(2), 'trails clear: its wall goes, the others stay');
}

// ── rounds and the match ──
{
  const st = running({ target: 2 });
  place(st, 0, 3, 0, 'up');
  move(st);
  check(st.status === 'rest' && st.champion === -1, 'one round won of two: no champion yet');
  for (let k = 0; k < L.REST_TICKS; k++) L.step(st);
  check(st.status === 'countdown' && st.round === 2 && names(st).includes('round'), 'after the rest the next round counts down');
  check(st.riders.every(r => r.alive && r.charges === L.CHARGES) && st.grid.filter(Boolean).length === 2, 'on a fresh board with fresh boosts');
  while (st.status === 'countdown') L.step(st);
  place(st, 0, 3, 0, 'up');
  move(st);
  check(st.champion === 1 && st.status === 'rest', 'the second round won makes the champion');
  st.events = [];
  for (let k = 0; k < L.REST_TICKS; k++) L.step(st);
  check(st.status === 'over' && names(st).includes('match'), 'and the match ends');
  L.step(st);
  check(st.status === 'over', 'an ended match stays ended');
}

// ── the computers ──
{
  // Easy looks a step ahead: a wall in front, it turns.
  for (const level of L.LEVELS) {
    const st = running({ kinds: ['person', 'cpu'], level });
    place(st, 1, 10, 19, 'down'); place(st, 0, 2, 2, 'right');
    const d = L.decide(st, 1, level);
    check(d.dir === 'left' || d.dir === 'right', level + ': a wall ahead, it turns aside');
  }
  // Medium and hard take the side with room: left is a three-cell pocket, right the open board.
  for (const level of ['medium', 'hard']) {
    const st = running({ kinds: ['person', 'cpu'], level });
    place(st, 1, 10, 10, 'down'); place(st, 0, 1, 1, 'right');
    const wall = (x, y) => { st.grid[y * st.cols + x] = 2; };
    // West of the rider, x = 9 from y = 9 to 12, is a pocket of four cells; straight on is blocked; east is the open board.
    for (let y = 7; y <= 13; y++) wall(8, y);
    for (let x = 8; x <= 11; x++) wall(x, 13);
    for (let x = 8; x <= 10; x++) wall(x, 8);
    wall(10, 9); wall(10, 11); wall(10, 12);
    const d = L.decide(st, 1, level);
    check(d.dir === 'right', level + ': it leaves the pocket for the open board (' + d.dir + ')');
  }
  // Hard cuts across a rival's way: given two open ways, it takes the one that claims more of the board than the rival keeps.
  {
    const st = running({ kinds: ['person', 'cpu'], level: 'hard', cols: 30, rows: 30 });
    place(st, 1, 15, 14, 'down'); place(st, 0, 3, 17, 'right');
    const d = L.decide(st, 1, 'hard');
    check(d.dir !== 'right', 'hard: with a rival to its left it does not hand it that side (' + d.dir + ')');
    check(d.why === 'cut' || d.why === 'room' || d.why === 'boost', 'hard says what it is doing: ' + d.why);
  }
  // Walled off alone, hard fills its own space.
  {
    const st = running({ kinds: ['person', 'cpu'], level: 'hard' });
    for (let y = 0; y < 20; y++) st.grid[y * st.cols + 10] = 3;
    place(st, 0, 3, 10, 'up'); place(st, 1, 15, 10, 'down');
    const d = L.decide(st, 1, 'hard');
    check(d.why === 'fill', 'hard alone in its half fills it: ' + d.why);
  }
  // Boxed in: no way out, it says so.
  {
    const st = running({ kinds: ['person', 'cpu'], level: 'medium' });
    place(st, 1, 0, 19, 'down');
    st.grid[19 * st.cols + 1] = 1;
    check(L.decide(st, 1, 'medium').why === 'doomed', 'no way out is doomed');
  }
  // Who beats whom: many rounds between two computers on a phone-sized board, the stronger wins most.
  function duel(a, b, rounds) {
    let wa = 0, wb = 0;
    for (let s = 0; s < rounds; s++) {
      const st = L.createMatch({ cols: 48, rows: 64, kinds: ['cpu', 'cpu'], levels: s % 2 ? [b, a] : [a, b], target: 1, seed: 1000 + s });
      let guard = 0;
      while (st.status !== 'over' && guard++ < 20000) L.step(st);
      const aSeat = s % 2 ? 1 : 0;
      if (st.champion === aSeat) wa++; else if (st.champion === 1 - aSeat) wb++;
    }
    return [wa, wb];
  }
  const he = duel('hard', 'easy', 16), me = duel('medium', 'easy', 16), hm = duel('hard', 'medium', 16);
  check(he[0] >= 12, 'hard beats easy in most rounds: ' + he);
  check(me[0] >= 10, 'medium beats easy in most rounds: ' + me);
  check(hm[0] > hm[1], 'hard beats medium more often than not: ' + hm);
}

// ── determinism and saving ──
{
  const play = seed => { const st = L.createMatch({ cols: 30, rows: 40, kinds: ['cpu', 'cpu', 'cpu'], level: 'easy', seed }); for (let k = 0; k < 900; k++) L.step(st); return JSON.stringify(st); };
  check(play(5) === play(5), 'the same seed plays the same match');
  check(play(5) !== play(6), 'another seed plays another');
  const a = L.createMatch({ cols: 30, rows: 40, kinds: ['cpu', 'cpu', 'cpu', 'cpu'], level: 'easy', seed: 9 });
  for (let k = 0; k < 300; k++) L.step(a);
  const b = JSON.parse(JSON.stringify(a));
  for (let k = 0; k < 600; k++) { L.step(a); L.step(b); }
  check(JSON.stringify(a) === JSON.stringify(b), 'a match saved as JSON and loaded goes on exactly as it would have');
  const c = L.createMatch({ cols: 20, rows: 20, kinds: ['person', 'cpu', 'cpu', 'cpu', 'cpu'], seed: 1 });
  check(c.kinds.length === 4 && c.riders.length === 4, 'four riders at most');
}

console.log('\n' + passes + ' passed, ' + failures + ' failed');
process.exit(failures ? 1 : 0);
