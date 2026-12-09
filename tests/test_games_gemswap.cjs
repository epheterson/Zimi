// ZimiGames Gem Swap: the rules with no DOM. Matches across and down, L and T shapes, the power each match makes and where,
// powers firing each other, cascades and their multiplier, refused swaps, no board without a move, the level goals, a saved
// game falling the same way again, and the Watch to learn board showing a swap, a cascade, a power made and a power fired.
//
// Run: node tests/test_games_gemswap.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const sb = {};
vm.createContext(sb);
['util.js', 'gemswap-engine.js'].forEach(f => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sb, { filename: f }));
const E = sb.GemSwapEngine;

let failures = 0;
const check = (ok, label) => { if (ok) console.log('ok: ' + label); else { console.error('FAIL: ' + label); failures++; } };

// A board from rows of letters: a..f are kinds 0..5, a capital letter adds a power after it (H row, V column, B burst), P a prism.
function board(rows, extra) {
  const g = E.createGame('endless', 0, 1);
  let id = 1;
  g.cells = [];
  rows.forEach(r => {
    const toks = r.match(/[a-f][HVB]?|P/g);
    if (toks.length !== E.W) throw new Error('row width ' + r);
    toks.forEach(t => g.cells.push(t === 'P' ? { id: id++, k: -1, s: 'p' } : { id: id++, k: t.charCodeAt(0) - 97, s: t[1] ? t[1].toLowerCase() : '' }));
  });
  g.nextId = id;
  Object.assign(g, extra || {});
  return g;
}
const i = (x, y) => y * E.W + x;
// A filler that never lines up three: rows of a shifting pattern of kinds 2..5.
const FILL = ['cdecdec', 'decdecd', 'ecdecde', 'cdecdec', 'decdecd', 'ecdecde', 'cdecdec', 'decdecd'];
function withRows(over) { return board(FILL.map((r, y) => over[y] || r)); }

// ── matches ──
{
  check(!E.matches(withRows({})).length, 'the filler has no match');
  const g = withRows({ 7: 'aaadecd' });
  const ms = E.matches(g);
  check(ms.length === 1 && ms[0].cells.join() === [i(0, 7), i(1, 7), i(2, 7)].join() && ms[0].power === '', 'three across is a match with no power');
  const g4 = withRows({ 7: 'aaaaecd' });
  check(E.matches(g4)[0].power === 'h', 'four across makes a row clearer');
  const gv = withRows({ 4: 'adecdec', 5: 'acdecde', 6: 'adecdec', 7: 'acdecde' });
  check(E.matches(gv)[0].power === 'v', 'four down makes a column clearer');
  const g5 = withRows({ 7: 'aaaaacd' });
  check(E.matches(g5)[0].power === 'p', 'five in a line makes a prism');
  // an L: three across at the bottom left, three down from its corner
  const gl = withRows({ 5: 'aecdecd', 6: 'adecdec', 7: 'aaadecd' });
  const ml = E.matches(gl);
  check(ml.length === 1 && ml[0].power === 'b' && ml[0].cells.length === 5 && ml[0].spot === i(0, 7), 'an L is one match that makes a burst where its lines cross');
  // a T
  const gt = withRows({ 5: 'cdeaecd', 6: 'decadec', 7: 'cdaaacd' });
  check(E.matches(gt).length === 1 && E.matches(gt)[0].power === 'b', 'a T makes a burst');
  // where a power is made: the swapped cell when it is in the match
  const gp = withRows({ 7: 'aaaaecd' });
  check(E.matches(gp, [i(1, 7)])[0].spot === i(1, 7), 'the power is made where the swapped gem landed');
  check(!E.matches(withRows({ 7: 'PPPdecd' })).length, 'prisms never match each other');
}

// ── swaps ──
{
  const g = withRows({ 7: 'aacadec', 6: 'decadec' });
  // swap (2,7) c with (3,7) a: makes a a a at 0..2
  const before = JSON.stringify(g.cells);
  const bad = E.swap(g, i(0, 0), i(2, 0));
  check(!bad.ok && JSON.stringify(g.cells) === before, 'two gems that do not touch are refused and the board is unchanged');
  const none = E.swap(g, i(0, 0), i(1, 0));
  check(!none.ok && JSON.stringify(g.cells) === before && g.moves === 0, 'a swap that makes no match slides back and costs no move');
  const res = E.swap(g, i(2, 7), i(3, 7));
  check(res.ok && g.moves === 1 && res.steps.length >= 1 && res.steps[0].cleared.length >= 3, 'a swap that lines up three clears them and costs a move');
  check(res.steps[0].gain === res.steps[0].cleared.length * E.POINTS + res.steps[0].fired.length * E.POINTS * 3, 'the first step scores ten a gem');
  check(g.cells.every(Boolean) && g.cells.length === E.W * E.H, 'the board is full again after the falls');
  check(!E.matches(g).length, 'nothing stands matched once the cascade has run');
  check(res.steps.every((s, n) => s.combo === n + 1), 'each cascade step counts up the multiplier');
}

// ── powers ──
{
  // a row clearer in a match fires: its whole row goes (the a above comes down beside a, a-with-row-clearer)
  const g3 = withRows({ 7: 'aaHdcdec', 6: 'cdacdec' });
  const r3 = E.swap(g3, i(2, 6), i(2, 7));
  const first = r3.ok && r3.steps[0];
  check(r3.ok && first.fired.some(f => f.s === 'h') && first.cleared.filter(c => Math.floor(c.at / E.W) === 7).length === E.W, 'a row clearer caught in a match clears its whole row');
  // a burst fires the 3 x 3 around it
  const gb = withRows({ 7: 'aaBdcdec', 6: 'cdacdec' });
  const rb = E.swap(gb, i(2, 6), i(2, 7));
  check(rb.ok && rb.steps[0].fired.some(f => f.s === 'b') && rb.steps[0].cleared.length === 6, 'a burst caught in a match on the bottom row clears the six cells around it');
  // a power fired by another: the row clearer's row holds a column clearer
  const gc = withRows({ 7: 'aaHdcdVec', 6: 'cdacdec' });
  const rc = E.swap(gc, i(2, 6), i(2, 7));
  const col = rc.steps[0].cleared.filter(c => c.at % E.W === 4).length;
  check(rc.ok && rc.steps[0].fired.length === 2 && col === E.H, 'a power set off by another fires too (the column clearer in the row)');
  // a prism swapped with a gem clears every gem of that kind
  const gp = withRows({ 7: 'Pcdecde' });
  const kind = gp.cells[i(1, 7)].k, count = gp.cells.filter(c => c.k === kind && c.s !== 'p').length;
  const rp = E.swap(gp, i(0, 7), i(1, 7));
  check(rp.ok && rp.steps[0].cleared.filter(c => c.k === kind).length === count, 'a prism swapped with a gem clears every gem of its kind');
  // two line clearers swapped: a cross
  const gx = withRows({ 7: 'cHdVecdec' });
  const rx = E.swap(gx, i(0, 7), i(1, 7));
  const crossed = rx.steps[0].cleared.map(c => c.at);
  check(rx.ok && E.W + E.H - 1 <= crossed.length, 'two powers swapped together go off with no match needed');
  // two prisms clear the board
  const gpp = withRows({ 7: 'PPdecde' });
  const rpp = E.swap(gpp, i(0, 7), i(1, 7));
  check(rpp.ok && rpp.steps[0].cleared.length === E.W * E.H, 'two prisms clear the whole board');
}

// ── no dead boards ──
{
  for (let s = 0; s < 40; s++) {
    const g = E.createGame('endless', 0, s);
    if (E.matches(g).length || !E.findMoves(g).length) { check(false, 'a new board has a move and no match (seed ' + s + ')'); break; }
  }
  check(true, 'forty new boards each have a move and nothing matched');
  // a board with no move is shuffled into one with a move
  const dead = board(['abcabca', 'cabcabc', 'bcabcab', 'abcabca', 'cabcabc', 'bcabcab', 'abcabca', 'cabcabc']);
  check(!E.findMoves(dead).length, 'a striped board of three kinds has no move');
  dead.kinds = 3;
  const where = E.reshuffle(dead);
  check(E.findMoves(dead).length > 0 && !E.matches(dead).length && where.length === E.W * E.H, 'a reshuffle leaves a move and no match');
  // whole games never end up stuck
  let stuck = 0;
  for (let s = 0; s < 20; s++) {
    const g = E.createGame('endless', 0, 100 + s);
    while (!g.over) { const m = E.findMoves(g)[0]; if (!m) { stuck++; break; } E.swap(g, m.a, m.b); }
  }
  check(stuck === 0, 'twenty endless games played to the end never run out of moves');
}

// ── goals ──
{
  const spec1 = E.levelSpec(1), spec30 = E.levelSpec(E.LEVELS);
  check(E.LEVELS === 30 && spec1.score > 0 && spec1.kinds === 5 && spec30.kinds === 6, 'thirty levels from five kinds to six');
  const kinds = new Set();
  for (let n = 1; n <= E.LEVELS; n++) { const s = E.levelSpec(n); kinds.add((s.score ? 's' : '') + (s.collect ? 'c' : '')); }
  check(kinds.has('s') && kinds.has('c') && kinds.has('sc'), 'there are score levels, gem levels and levels that want both');
  const g = E.createGame('levels', 2, 3);
  check(g.goal.collect && g.goal.collect.n > 0 && !g.goal.score, 'level 2 asks for gems of one kind');
  g.collected[g.goal.collect.k] = g.goal.collect.n;
  const m = E.findMoves(g)[0];
  E.swap(g, m.a, m.b);
  check(g.over && g.won, 'meeting the goal wins the level at once');
  const h = E.createGame('levels', 1, 3);
  h.moves = h.goal.moves - 1;
  const m2 = E.findMoves(h)[0];
  E.swap(h, m2.a, m2.b);
  check(h.over && !h.won, 'the last move without the goal loses the level');
  const e = E.createGame('endless', 0, 4);
  check(e.goal.moves === E.ENDLESS_MOVES && !e.goal.score, 'Endless is a fixed number of moves for points');
  // the greedy player clears level 1 almost always and level 30 far less often
  const rate = n => { let w = 0; for (let s = 0; s < 30; s++) { const q = E.createGame('levels', n, 900 + s); while (!q.over) { const mm = E.findMoves(q)[0]; E.swap(q, mm.a, mm.b); } if (q.won) w++; } return w / 30; };
  const r1 = rate(1), r30 = rate(30);
  check(r1 >= 0.9 && r30 < r1 && r30 > 0.1, 'the levels ramp: a plain greedy player wins level 1 ' + Math.round(r1 * 100) + '% and level 30 ' + Math.round(r30 * 100) + '%');
}

// ── saved games ──
{
  const g = E.createGame('levels', 5, 42);
  const m = E.findMoves(g)[0];
  const kept = E.restore(JSON.parse(JSON.stringify(E.snapshot(g))));
  E.swap(g, m.a, m.b); E.swap(kept, m.a, m.b);
  check(JSON.stringify(g.cells) === JSON.stringify(kept.cells) && g.score === kept.score, 'a kept game falls exactly as the live one would');
  let threw = false;
  try { E.restore({ cells: [1, 2], rng: { seed: 1, draws: 0 } }); } catch (err) { threw = true; }
  check(threw, 'a damaged save is refused');
}

// ── Watch to learn ──
{
  const g = E.createGame('endless', 0, 7);
  const seen = { cascade: false, made: false, fired: false };
  for (let n = 0; n < 8 && !g.over; n++) {
    const p = E.demoMove(g);
    const res = E.swap(g, p.m.a, p.m.b);
    if (res.steps.length > 1) seen.cascade = true;
    if (res.steps.some(s => s.made.length)) seen.made = true;
    if (res.steps.some(s => s.fired.length)) seen.fired = true;
  }
  check(seen.cascade && seen.made && seen.fired, 'the demo board shows a cascade, a power made and a power fired in eight moves: ' + JSON.stringify(seen));
}

if (failures) { console.error(failures + ' failed'); process.exit(1); }
console.log('all passed');
