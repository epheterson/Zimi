// ZimiGames Kakuro: the rules with no DOM. The digit sets a sum allows, the runs a grid makes, layouts (symmetric, joined,
// no run of one, none too long), fills with no digit twice in a run, the three steps of reasoning and the grade they give,
// 200 puzzles of every size with exactly one solution each (a counting search, not the generator's own reasoning, says
// so) made within the time budget, the same puzzle for the same seed, the mistakes a run shows, and the hint's next step
// with its reason, followed from an empty grid to the solution.
//
// Run: node tests/test_games_kakuro.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const sb = {};
vm.createContext(sb);
['util.js', 'kakuro-engine.js'].forEach(f => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sb, { filename: f }));
const E = sb.KakuroEngine;

let failures = 0;
const check = (ok, label) => { if (ok) console.log('ok: ' + label); else { console.error('FAIL: ' + label); failures++; } };
const digits = m => Array.from(E.digitsOf(m)).join('');
const now = () => Number(process.hrtime.bigint()) / 1e6;

// A puzzle from rows of text: '#' a clue cell, a digit a white cell's answer.
function grid(rows) {
  const h = rows.length, w = rows[0].length, sol = [];
  rows.forEach(r => [...r].forEach(ch => sol.push(ch === '#' ? 0 : +ch)));
  return E.build(w, h, sol);
}

// ── digit sets ──
check(E.combos(3, 2).map(digits).join() === '12', '3 in 2 is only 1 and 2');
check(E.combos(17, 2).map(digits).join() === '89', '17 in 2 is only 8 and 9');
check(E.combos(10, 2).map(digits).join() === '19,28,37,46', '10 in 2 has four sets, smallest first');
check(E.combos(45, 9).map(digits).join() === '123456789', '45 in 9 uses every digit');
check(E.combos(6, 3).map(digits).join() === '123' && E.combos(24, 3).map(digits).join() === '789', '6 and 24 in 3 are one set each');
check(E.combos(2, 2).length === 0 && E.combos(18, 2).length === 0, 'no two distinct digits add to 2 or 18');

// ── runs ──
{
  const P = grid(['###', '#12', '#3#']);
  // across: row 1 "12" sum 3; down: column 1 "13" sum 4. Column 2 and row 2 are runs of one (not a legal layout, but build reads them).
  const across = P.runs.filter(r => r.dir === 'a'), down = P.runs.filter(r => r.dir === 'd');
  check(across[0].sum === 3 && across[0].cells.join() === '4,5' && across[0].clue === 3, 'an across run: its cells, its sum and the clue on its left');
  check(down[0].sum === 4 && down[0].cells.join() === '4,7' && down[0].clue === 1, 'a down run: its cells, its sum and the clue above');
  check(P.clue[3].a === 3 && P.clue[1].d === 4, 'the clue cells carry the sums');
  check(P.runOf[4][0] === P.runs.indexOf(across[0]) && P.runOf[4][1] === P.runs.indexOf(down[0]), 'a white cell knows its two runs');
}

// ── layouts ──
function runLengths(P) { return P.runs.map(r => r.cells.length); }
function symmetric(P) {
  for (let r = 1; r < P.h; r++) for (let c = 1; c < P.w; c++) {
    if (!!P.sol[r * P.w + c] !== !!P.sol[(P.h - r) * P.w + (P.w - c)]) return false;
  }
  return true;
}
function joined(P) {
  const white = E.whites(P), seen = new Set([white[0]]), stack = [white[0]];
  while (stack.length) {
    const x = stack.pop();
    [x - 1, x + 1, x - P.w, x + P.w].forEach(y => {
      if (y < 0 || y >= P.sol.length || !P.sol[y] || seen.has(y)) return;
      if ((y === x - 1 || y === x + 1) && Math.floor(y / P.w) !== Math.floor(x / P.w)) return;
      seen.add(y); stack.push(y);
    });
  }
  return seen.size === white.length;
}
function noRepeats(P) { return P.runs.every(r => new Set(r.cells.map(x => P.sol[x])).size === r.cells.length); }
function frame(P) {
  for (let c = 0; c < P.w; c++) if (P.sol[c]) return false;
  for (let r = 0; r < P.h; r++) if (P.sol[r * P.w]) return false;
  return true;
}

// ── generating: every size, every level, unique, on time ──
const PER_SIZE = 200;
// Budget: a page makes one attempt per frame (maker.step), so what matters is a whole puzzle on a phone, about four times this
// machine. The average stays well under it; the slowest seed is allowed more, since the page spreads it over frames. A shared
// CI runner is about twice as slow as a desktop, and the average was 62 ms there.
const AVG_MS = 90, WORST_MS = 600;
for (const size of E.SIZE_KEYS) {
  let unique = 0, shapes = 0, filled = 0, framed = 0, levels = { easy: 0, medium: 0, hard: 0 }, total = 0, worst = 0, n = 0;
  for (let k = 0; k < PER_SIZE; k++) {
    const diff = E.DIFFICULTIES[k % 3], t0 = now();
    const g = E.generate(size, diff, 1000 + k * 7919);
    const ms = now() - t0;
    total += ms; worst = Math.max(worst, ms); n++;
    const P = E.build(g.w, g.h, g.sol);
    if (E.countSolutions(P, 2) === 1) unique++;
    const lens = runLengths(P);
    if (symmetric(P) && joined(P) && lens.every(l => l >= 2 && l <= 9)) shapes++;
    if (noRepeats(P) && E.whites(P).every(x => g.sol[x] >= 1 && g.sol[x] <= 9)) filled++;
    if (frame(P) && g.w === E.SIZES[size].w && g.h === E.SIZES[size].h) framed++;
    if (g.diff === diff && E.grade(P) === E.LEVEL[diff]) levels[diff]++;
  }
  check(unique === PER_SIZE, size + ': ' + PER_SIZE + ' puzzles, each with exactly one solution (' + unique + ')');
  check(shapes === PER_SIZE, size + ': every layout is symmetric, joined, runs 2 to 9 long (' + shapes + ')');
  check(filled === PER_SIZE, size + ': no run holds a digit twice (' + filled + ')');
  check(framed === PER_SIZE, size + ': the grid is ' + E.SIZES[size].w + ' by ' + E.SIZES[size].h + ' with clues along the top and left');
  const asked = Math.ceil(PER_SIZE / 3);
  check(levels.easy >= asked - 1 && levels.medium >= asked - 1 && levels.hard >= asked - 2, size + ': each level is what was asked, by its grade ' + JSON.stringify(levels));
  check(total / n < AVG_MS, size + ': made in ' + (total / n).toFixed(1) + ' ms on average (budget ' + AVG_MS + ')');
  check(worst < WORST_MS, size + ': the slowest in ' + worst.toFixed(1) + ' ms (budget ' + WORST_MS + ')');
}

// ── the same seed, the same puzzle; a maker gives the same as generate ──
{
  const a = E.generate('medium', 'hard', 42), b = E.generate('medium', 'hard', 42), c = E.generate('medium', 'hard', 43);
  check(a.sol.join() === b.sol.join(), 'one seed is one puzzle');
  check(a.sol.join() !== c.sol.join(), 'another seed is another puzzle');
  const m = E.maker('medium', 'hard', 42);
  let got = null, steps = 0;
  while (!got) { got = m.step(); steps++; }
  check(got.sol.join() === a.sol.join() && steps === a.tries, 'made a step at a time, the same puzzle');
}

// ── the levels of reasoning ──
{
  // 3 in 2 across over 4 in 2 across, 4 in 2 down and 3 in 2 down: every run has one set, so the first step alone solves it
  const P = grid(['###', '#12', '#31']);
  check(E.grade(P) === 1 && E.countSolutions(P, 2) === 1, 'runs of one set each need only the first step');
  const easy = E.generate('small', 'easy', 7), Pe = E.build(easy.w, easy.h, easy.sol);
  const r1 = E.reason(Pe, E.freshCandidates(Pe), 1);
  check(r1.solved && !r1.broken && E.whites(Pe).every(x => r1.cand[x] === E.bit(easy.sol[x])), 'an easy puzzle reasons out to its solution with the first step');
  const hard = E.generate('medium', 'hard', 9), Ph = E.build(hard.w, hard.h, hard.sol);
  check(!E.reason(Ph, E.freshCandidates(Ph), 2).solved && E.reason(Ph, E.freshCandidates(Ph), 3).solved, 'a hard puzzle needs the third step');
  // a wrong digit breaks the reasoning
  const g = Pe.sol.slice(), x = E.whites(Pe)[0];
  g[x] = g[x] === 9 ? 8 : 9;
  const run = Pe.runs[Pe.runOf[x][0]];
  const twice = run.cells.some(y => y !== x && Pe.sol[y] === g[x]);
  check(E.reason(Pe, E.freshCandidates(Pe, g), 3).broken || twice || !E.reason(Pe, E.freshCandidates(Pe, g), 3).solved, 'a wrong digit leads nowhere');
}

// ── mistakes ──
{
  const P = grid(['####', '#12#', '#34#', '####']);   // across 3 and 7, down 4 and 6
  const g = P.sol.map(() => 0);
  g[5] = 1; g[6] = 1;
  let m = E.mistakes(P, g);
  check(m.runs.length === 1 && m.cells[5] && m.cells[6], 'a digit twice in a run marks the run');
  g[6] = 3;
  m = E.mistakes(P, g);
  check(m.runs.length === 1 && P.runs[m.runs[0]].dir === 'a', 'a full run whose sum is wrong is marked (1 + 3 is not 3)');
  g[6] = 2;
  check(E.mistakes(P, g).runs.length === 0, 'a right run is not marked');
  g[9] = 9;
  m = E.mistakes(P, g);
  check(m.runs.length === 2 && m.cells[9], 'a run already over its sum before it is full is marked');
  check(!E.solved(P, g), 'not solved while wrong');
  check(E.solved(P, P.sol.slice()), 'solved when every white cell is its answer');
  check(E.runSets(P.runs[0], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]).map(digits).join() === '12', 'the sets a run can still be: 3 in 2 is 1 and 2');
}

// ── hints: the next step and its reason, followed to the end ──
{
  const P = grid(['####', '#12#', '#34#', '####']);
  const g = P.sol.map(() => 0);
  const s = E.nextStep(P, g);
  check(s && s.why === 'one' && digits(s.set) === '12' && P.sol[s.cell] === s.digit, 'with an empty grid the hint names the run of one set: 3 in 2 is 1 and 2');
  g[5] = 1;
  const s2 = E.nextStep(P, g);
  check(s2.why === 'last' && s2.cell === 6 && s2.digit === 2, 'a run with one cell left: the clue less the rest');
  g[5] = 2;   // a wrong digit is set aside, never built on
  check(E.nextStep(P, g).digit === P.sol[E.nextStep(P, g).cell], 'a wrong digit is not built on');
  for (const [size, diff, seed] of [['small', 'easy', 3], ['medium', 'medium', 4], ['large', 'hard', 5]]) {
    const p = E.generate(size, diff, seed), Q = E.build(p.w, p.h, p.sol), play = Q.sol.map(() => 0), whys = {};
    let st, steps = 0;
    while ((st = E.nextStep(Q, play)) && steps < 200) { whys[st.why] = (whys[st.why] || 0) + 1; play[st.cell] = st.digit; steps++; }
    check(E.solved(Q, play) && steps === E.whites(Q).length, size + ' ' + diff + ': the hints alone fill the grid, one right digit each ' + JSON.stringify(whys));
  }
  const p = E.generate('small', 'easy', 11), Q = E.build(p.w, p.h, p.sol), play = Q.sol.map(() => 0);
  let reasons = 0, st;
  while ((st = E.nextStep(Q, play))) { if (st.why === 'reason') reasons++; play[st.cell] = st.digit; }
  check(reasons === 0, 'an easy puzzle is hinted with the plain reasons only (last digit, one set, two runs crossing)');
}

if (failures) { console.error(failures + ' failed'); process.exit(1); }
console.log('all passed');
