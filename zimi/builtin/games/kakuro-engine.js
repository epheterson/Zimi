/* ZimiGames: Kakuro's rules. Our own code, GPL-3.0. No DOM, no network, no modules, so node can test every piece.

   A puzzle is a w by h grid whose first row and first column are clue cells. It is kept as its solution alone:
   sol[i] is 0 for a clue cell and the digit 1..9 for a white cell, and every clue is the sum of the run it heads.

   The pieces:
     layout     a 180 degree symmetric pattern of white cells, all joined, every run 2 or more long
     fill       distinct digits in every run, at random from a seed
     logic      what a person can reason, in three steps of strength:
                  1 combos   a run's sum and length allow these digit sets; a cell takes only digits both its runs allow
                  2 fit      a set is dropped when the cells cannot hold it; a digit every set needs, with one cell left for it, goes there
                  3 places   every way of placing the run's digits is tried; a cell keeps only the digits some placing gives it
     uniqueness the generator changes a digit where logic gets stuck until logic alone solves the puzzle, which proves it unique
                (a counting search checks the same in the tests)
     difficulty the strongest step the puzzle needs: easy 1, medium 2, hard 3
     hints      the one deduction to show next, with its reason, from the digits a player has right so far */
(function (root) {
  'use strict';

  var ALL = 0x3FE;   // bits 1..9
  var SIZES = { small: { w: 7, h: 7 }, medium: { w: 9, h: 9 }, large: { w: 9, h: 11 } };
  var SIZE_KEYS = ['small', 'medium', 'large'];
  var DIFFICULTIES = ['easy', 'medium', 'hard'];
  var LEVEL = { easy: 1, medium: 2, hard: 3 };
  // A layout's share of clue cells inside the frame, and its longest run: short runs on a small grid, longer ones as it grows.
  var SHAPE = { small: { black: 0.3, maxRun: 5 }, medium: { black: 0.32, maxRun: 6 }, large: { black: 0.32, maxRun: 6 } };
  var LAYOUT_TRIES = 60, FILL_NODES = 4000, REPAIRS = 120, ATTEMPTS = 40;

  var mulberry32 = root.ZimiUtil.mulberry32, shuffle = root.ZimiUtil.shuffle;

  function bit(d) { return 1 << d; }
  function popcount(m) { var n = 0; while (m) { m &= m - 1; n++; } return n; }
  function digitsOf(m) { var out = []; for (var d = 1; d <= 9; d++) if (m & bit(d)) out.push(d); return out; }
  function only(m) { for (var d = 1; d <= 9; d++) if (m === bit(d)) return d; return 0; }
  function maskSum(m) { var s = 0; for (var d = 1; d <= 9; d++) if (m & bit(d)) s += d; return s; }

  // COMBOS[len][sum]: every set of len distinct digits adding to sum, as masks, smallest digits first.
  var COMBOS = [];
  (function () {
    for (var l = 0; l <= 9; l++) { COMBOS.push([]); for (var s = 0; s <= 45; s++) COMBOS[l].push([]); }
    for (var m = 0; m < 512; m++) { var mask = m << 1; COMBOS[popcount(mask)][maskSum(mask)].push(mask); }
    COMBOS.forEach(function (byLen) { byLen.forEach(function (list) { list.sort(function (a, b) { return digitsOf(a).join('') < digitsOf(b).join('') ? -1 : 1; }); }); });
  })();
  function combos(sum, len) { return len >= 0 && len <= 9 && sum >= 0 && sum <= 45 ? COMBOS[len][sum] : []; }

  // ── the grid's runs ──
  // From a solution (or any grid of white cells marked non-zero): the runs across and down, each with its cells, its sum
  // and the clue cell that heads it; runOf[i] = [across run, down run] for a white cell, clue[i] = { a, d } sums for a clue cell.
  function build(w, h, sol) {
    var runs = [], runOf = [], clue = [], i, r, c;
    for (i = 0; i < w * h; i++) { runOf.push(sol[i] ? [-1, -1] : null); clue.push(sol[i] ? null : { a: 0, d: 0 }); }
    function scan(dir, outer, inner, at) {
      for (var o = 0; o < outer; o++) {
        var cells = [];
        for (var k = 0; k <= inner; k++) {
          var j = k < inner ? at(o, k) : -1;
          if (j >= 0 && sol[j]) { cells.push(j); continue; }
          if (cells.length) {
            var head = dir === 'a' ? cells[0] - 1 : cells[0] - w, sum = 0;
            cells.forEach(function (x) { sum += sol[x]; runOf[x][dir === 'a' ? 0 : 1] = runs.length; });
            runs.push({ dir: dir, cells: cells, sum: sum, clue: head });
            clue[head][dir] = sum;
          }
          cells = [];
        }
      }
    }
    scan('a', h, w, function (o, k) { return o * w + k; });
    scan('d', w, h, function (o, k) { return k * w + o; });
    for (r = 0; r < h; r++) for (c = 0; c < w; c++) if (!sol[r * w + c] && !clue[r * w + c].a && !clue[r * w + c].d) clue[r * w + c] = null;
    return { w: w, h: h, sol: sol, runs: runs, runOf: runOf, clue: clue };
  }
  function whites(P) { var out = []; for (var i = 0; i < P.sol.length; i++) if (P.sol[i]) out.push(i); return out; }

  // ── layout ──
  // Start with every cell inside the frame white; blacken a cell and its mirror at random while no run of one appears and
  // the white cells stay joined, until the share of black is reached; keep it if no run is longer than maxRun.
  function runLengthsOk(w, h, white, maxRun, strict) {
    var r, c, n;
    for (r = 1; r < h; r++) {
      n = 0;
      for (c = 1; c <= w; c++) {
        if (c < w && white[r * w + c]) { n++; continue; }
        if (n === 1 || (strict && n > maxRun)) return false;
        n = 0;
      }
    }
    for (c = 1; c < w; c++) {
      n = 0;
      for (r = 1; r <= h; r++) {
        if (r < h && white[r * w + c]) { n++; continue; }
        if (n === 1 || (strict && n > maxRun)) return false;
        n = 0;
      }
    }
    return true;
  }
  function joined(w, h, white) {
    var start = -1, total = 0, i;
    for (i = 0; i < w * h; i++) if (white[i]) { total++; if (start < 0) start = i; }
    if (start < 0) return false;
    var seen = new Uint8Array(w * h), stack = [start], count = 0;
    seen[start] = 1;
    while (stack.length) {
      var x = stack.pop(), r = Math.floor(x / w), c = x % w;
      count++;
      [[r - 1, c], [r + 1, c], [r, c - 1], [r, c + 1]].forEach(function (p) {
        if (p[0] < 0 || p[1] < 0 || p[0] >= h || p[1] >= w) return;
        var y = p[0] * w + p[1];
        if (white[y] && !seen[y]) { seen[y] = 1; stack.push(y); }
      });
    }
    return count === total;
  }
  function mirror(w, h, i) { var r = Math.floor(i / w), c = i % w; return (h - r) * w + (w - c); }
  function makeLayout(w, h, shape, rng) {
    var inside = [], i, r, c;
    for (r = 1; r < h; r++) for (c = 1; c < w; c++) inside.push(r * w + c);
    for (var t = 0; t < LAYOUT_TRIES; t++) {
      var white = new Uint8Array(w * h), black = 0, want = Math.round(inside.length * shape.black);
      inside.forEach(function (x) { white[x] = 1; });
      var order = shuffle(inside.slice(), rng);
      // Cells in a run longer than maxRun go first, so the cap is met, then the rest at random.
      for (var pass = 0; pass < 2; pass++) {
        for (var k = 0; k < order.length && black < want; k++) {
          i = order[k];
          if (!white[i]) continue;
          if (pass === 0 && !inLongRun(w, h, white, i, shape.maxRun)) continue;
          var m = mirror(w, h, i);
          white[i] = 0; white[m] = 0;
          if (runLengthsOk(w, h, white, shape.maxRun, false) && joined(w, h, white)) black += i === m ? 1 : 2;
          else { white[i] = 1; white[m] = 1; }
        }
      }
      if (runLengthsOk(w, h, white, shape.maxRun, true) && joined(w, h, white)) return white;
    }
    return null;
  }
  function inLongRun(w, h, white, i, maxRun) {
    var r = Math.floor(i / w), c = i % w, a = 0, d = 0, k;
    for (k = c; k < w && white[r * w + k]; k++) a++;
    for (k = c - 1; k > 0 && white[r * w + k]; k--) a++;
    for (k = r; k < h && white[k * w + c]; k++) d++;
    for (k = r - 1; k > 0 && white[k * w + c]; k--) d++;
    return a > maxRun || d > maxRun;
  }

  // ── fill ──
  // Distinct digits along every run, by a search that tries digits in random order (most constrained cell first).
  function fill(w, h, white, rng) {
    var sol = [], i;
    for (i = 0; i < w * h; i++) sol.push(white[i] ? 9 : 0);   // a stand-in so build() finds the runs
    var P = build(w, h, sol), cells = whites(P), used = P.runs.map(function () { return 0; }), nodes = 0;
    cells.forEach(function (x) { sol[x] = 0; });
    function rec() {
      if (++nodes > FILL_NODES) return false;
      var best = -1, bestMask = 0, bestN = 10;
      for (var k = 0; k < cells.length; k++) {
        var x = cells[k];
        if (sol[x]) continue;
        var m = ALL & ~(used[P.runOf[x][0]] | used[P.runOf[x][1]]), n = popcount(m);
        if (n < bestN) { best = x; bestMask = m; bestN = n; }
      }
      if (best < 0) return true;
      var ds = shuffle(digitsOf(bestMask), rng), ra = P.runOf[best][0], rd = P.runOf[best][1];
      for (var j = 0; j < ds.length; j++) {
        sol[best] = ds[j]; used[ra] |= bit(ds[j]); used[rd] |= bit(ds[j]);
        if (rec()) return true;
        sol[best] = 0; used[ra] &= ~bit(ds[j]); used[rd] &= ~bit(ds[j]);
      }
      return false;
    }
    return rec() ? sol : null;
  }

  // ── logic ──
  // Candidates are masks per cell (0 for a clue cell). Each step works on one run and narrows its cells; it returns
  // -1 on a contradiction, 1 if anything changed, 0 if not.
  function narrow(cand, x, m) {
    var next = cand[x] & m;
    if (next === cand[x]) return 0;
    cand[x] = next;
    return next ? 1 : -1;
  }
  function placedIn(run, cand) {
    var placed = 0;
    for (var k = 0; k < run.cells.length; k++) {
      var d = only(cand[run.cells[k]]);
      if (!d) continue;
      if (placed & bit(d)) return -1;
      placed |= bit(d);
    }
    return placed;
  }
  // The sets the run's sum and length allow that hold every digit already placed in it.
  function setsWith(run, placed) {
    return combos(run.sum, run.cells.length).filter(function (m) { return (m & placed) === placed; });
  }
  function stepCombos(run, cand) {
    var placed = placedIn(run, cand);
    if (placed < 0) return -1;
    var union = 0;
    setsWith(run, placed).forEach(function (m) { union |= m; });
    if (!union) return -1;
    var changed = 0;
    for (var k = 0; k < run.cells.length; k++) {
      var x = run.cells[k];
      if (only(cand[x])) continue;
      var got = narrow(cand, x, union & ~placed);
      if (got < 0) return -1;
      changed |= got;
    }
    return changed;
  }
  // The sets that the cells, as they stand, could hold: every cell can take one of its digits and every digit has a cell.
  function setsThatFit(run, cand) {
    var placed = placedIn(run, cand);
    if (placed < 0) return null;
    return setsWith(run, placed).filter(function (m) {
      var cover = 0;
      for (var k = 0; k < run.cells.length; k++) { var c = cand[run.cells[k]] & m; if (!c) return false; cover |= c; }
      return cover === m;
    });
  }
  function stepFit(run, cand) {
    var sets = setsThatFit(run, cand);
    if (!sets || !sets.length) return -1;
    var union = 0, need = ALL, changed = 0, k, x;
    sets.forEach(function (m) { union |= m; need &= m; });
    for (k = 0; k < run.cells.length; k++) {
      var got = narrow(cand, run.cells[k], union);
      if (got < 0) return -1;
      changed |= got;
    }
    for (var d = 1; d <= 9; d++) {
      if (!(need & bit(d))) continue;
      var spots = run.cells.filter(function (y) { return cand[y] & bit(d); });
      if (!spots.length) return -1;
      if (spots.length === 1 && cand[spots[0]] !== bit(d)) { cand[spots[0]] = bit(d); changed = 1; }
    }
    return changed;
  }
  // Every placing of distinct digits that adds up: what each cell can be in at least one of them. A cell's digit already
  // seen is not tried again in a branch that cannot add anything new, which keeps long open runs quick.
  function placings(run, cand) {
    var cells = run.cells, n = cells.length, seen = new Array(n).fill(0), pick = new Array(n);
    var full = cells.map(function (x) { return cand[x]; });
    function rec(k, used, sum) {
      if (k === n) {
        if (sum !== run.sum) return false;
        for (var j = 0; j < n; j++) seen[j] |= bit(pick[j]);
        return true;
      }
      var m = cand[cells[k]] & ~used, left = n - k - 1, any = false;
      for (var d = 1; d <= 9; d++) {
        if (!(m & bit(d))) continue;
        var s = sum + d;
        // the smallest and largest the cells still to come could add, as distinct digits
        if (s + left * (left + 1) / 2 > run.sum || s + left * (19 - left) / 2 < run.sum) continue;
        // once every cell from here on has shown all its digits, one more placing teaches nothing
        if (any && laterDone(k)) return true;
        pick[k] = d;
        if (rec(k + 1, used | bit(d), s)) any = true;
      }
      return any;
    }
    function laterDone(k) { for (var j = k; j < n; j++) if ((seen[j] & full[j]) !== full[j]) return false; return true; }
    rec(0, 0, 0);
    return seen;
  }
  function stepPlaces(run, cand) {
    var seen = placings(run, cand), changed = 0;
    for (var k = 0; k < run.cells.length; k++) {
      var got = narrow(cand, run.cells[k], seen[k]);
      if (got < 0) return -1;
      changed |= got;
    }
    return changed;
  }
  var STEPS = [null, stepCombos, stepFit, stepPlaces];

  function freshCandidates(P, grid) {
    var cand = [];
    for (var i = 0; i < P.sol.length; i++) cand.push(P.sol[i] ? (grid && grid[i] ? bit(grid[i]) : ALL) : 0);
    return cand;
  }
  // Reason as a person would, the weakest step first and a stronger one only when the weaker ones are stuck.
  // Returns { cand, level (strongest used, 0 if nothing was needed), solved, broken }.
  // A run whose cells are as they were when a step last found nothing in it is not looked at again by that step.
  function runPrint(run, cand) {
    var h = 0;
    for (var k = 0; k < run.cells.length; k++) h = (Math.imul(h, 1031) + cand[run.cells[k]]) | 0;
    return h;
  }
  function reason(P, cand, maxLevel) {
    var level = 0, quiet = [null, [], [], []];
    for (;;) {
      var did = 0;
      for (var lv = 1; lv <= maxLevel && !did; lv++) {
        for (var r = 0; r < P.runs.length; r++) {
          var print = runPrint(P.runs[r], cand);
          if (quiet[lv][r] === print) continue;
          var got = STEPS[lv](P.runs[r], cand);
          if (!got) quiet[lv][r] = print;
          if (got < 0) return { cand: cand, level: Math.max(level, lv), solved: false, broken: true };
          if (got) did = lv;
        }
      }
      if (!did) break;
      level = Math.max(level, did);
    }
    var solved = cand.every(function (m) { return !m || popcount(m) === 1; });
    return { cand: cand, level: level, solved: solved, broken: false };
  }
  // How hard: 1 to 3 for the strongest step the puzzle needs, 4 when reasoning alone cannot finish it.
  function grade(P) {
    for (var lv = 1; lv <= 3; lv++) { var got = reason(P, freshCandidates(P), lv); if (got.solved) return lv; }
    return 4;
  }

  // ── counting solutions (the tests' independent check) ──
  function countSolutions(P, limit) {
    limit = limit || 2;
    var count = 0;
    function rec(cand) {
      if (count >= limit) return;
      var got = reason(P, cand, 2);
      if (got.broken) return;
      var best = -1, bestN = 10;
      for (var i = 0; i < cand.length; i++) { var n = popcount(cand[i]); if (n > 1 && n < bestN) { best = i; bestN = n; } }
      if (best < 0) { if (P.runs.every(function (run) { return placings(run, cand).every(Boolean); })) count++; return; }
      digitsOf(cand[best]).forEach(function (d) { if (count < limit) { var next = cand.slice(); next[best] = bit(d); rec(next); } });
    }
    rec(freshCandidates(P));
    return count;
  }

  // ── generation ──
  // A digit of the fill changes where reasoning got stuck: the new digit is the one that leaves its two runs the fewest
  // digit sets (ties at random), which is what makes a run's clue tell more.
  // Several stuck cells change at once (one in every REPAIR_SPREAD), none sharing a run with another, so a wide stuck patch
  // is not mended one cell per round of reasoning.
  var REPAIR_SPREAD = 3;
  function repair(P, sol, stuck, rng) {
    shuffle(stuck, rng);
    var want = Math.max(1, Math.ceil(stuck.length / REPAIR_SPREAD)), done = 0, touched = {};
    for (var s = 0; s < stuck.length && done < want; s++) {
      var x = stuck[s], ia = P.runOf[x][0], id = P.runOf[x][1];
      if (touched['a' + ia] || touched['d' + id]) continue;
      var ra = P.runs[ia], rd = P.runs[id], used = 0, sa = 0, sd = 0;
      ra.cells.forEach(function (y) { sa += sol[y]; if (y !== x) used |= bit(sol[y]); });
      rd.cells.forEach(function (y) { sd += sol[y]; if (y !== x) used |= bit(sol[y]); });
      var options = shuffle(digitsOf(ALL & ~used & ~bit(sol[x])), rng), best = 0, bestScore = 1e9;
      for (var k = 0; k < options.length; k++) {
        var d = options[k], score = combos(sa - sol[x] + d, ra.cells.length).length + combos(sd - sol[x] + d, rd.cells.length).length;
        if (score < bestScore) { bestScore = score; best = d; }
      }
      if (best) { sol[x] = best; done++; touched['a' + ia] = touched['d' + id] = true; }
    }
    return done > 0;
  }
  function attempt(size, level, rng) {
    var dim = SIZES[size], white = makeLayout(dim.w, dim.h, SHAPE[size], rng);
    if (!white) return null;
    var sol = fill(dim.w, dim.h, white, rng);
    if (!sol) return null;
    for (var t = 0; t < REPAIRS; t++) {
      var P = build(dim.w, dim.h, sol), got = reason(P, freshCandidates(P), level);
      // The weakest step first, a stronger one only when stuck: the strongest used is the least the puzzle needs (grade).
      if (got.solved) return { P: P, level: Math.max(1, got.level), repairs: t };
      var stuck = [];
      got.cand.forEach(function (m, i) { if (popcount(m) > 1) stuck.push(i); });
      if (!repair(P, sol, stuck, rng)) return null;
    }
    return null;
  }
  // A puzzle of the size and difficulty asked, the same one for the same seed, made one attempt at a time so a page can
  // spread the work over several frames: maker.step() makes one attempt and returns the puzzle once it has one
  // ({ w, h, sol, size, diff, level, tries }), else null. When no attempt lands on the asked level within ATTEMPTS, the
  // nearest below it is kept; an attempt that finds no puzzle at all is rare, and the maker keeps going until one does.
  function maker(size, diff, seed) {
    if (!SIZES[size]) size = 'small';
    if (!LEVEL[diff]) diff = 'easy';
    var rng = mulberry32(seed === undefined ? root.ZimiUtil.newSeed() : seed >>> 0), want = LEVEL[diff], kept = null, tries = 0;
    return {
      step: function () {
        tries++;
        var got = attempt(size, want, rng);
        if (got && (!kept || got.level > kept.level)) kept = got;
        if (!kept || (kept.level !== want && tries < ATTEMPTS)) return null;
        return { w: kept.P.w, h: kept.P.h, sol: kept.P.sol.slice(), size: size, diff: DIFFICULTIES[kept.level - 1], level: kept.level, tries: tries };
      }
    };
  }
  function generate(size, diff, seed) {
    var m = maker(size, diff, seed), got = null;
    while (!got) got = m.step();
    return got;
  }

  // ── play ──
  // Runs that are wrong as they stand: a digit twice, or every cell filled and the sum not the clue's. { runs: [index],
  // cells: { i: true } } for the cells of those runs.
  function mistakes(P, grid) {
    var bad = [], cells = {};
    P.runs.forEach(function (run, k) {
      var seen = 0, sum = 0, full = true, twice = false;
      run.cells.forEach(function (x) {
        var d = grid[x];
        if (!d) { full = false; return; }
        if (seen & bit(d)) twice = true;
        seen |= bit(d); sum += d;
      });
      if (twice || (full && sum !== run.sum) || (!full && sum >= run.sum)) {
        bad.push(k);
        run.cells.forEach(function (x) { if (grid[x]) cells[x] = true; });
      }
    });
    return { runs: bad, cells: cells };
  }
  function solved(P, grid) {
    for (var i = 0; i < P.sol.length; i++) if (P.sol[i] && grid[i] !== P.sol[i]) return false;
    return true;
  }
  // The sets a run can still be, given the digits in it now (for the line under the grid): masks.
  function runSets(run, grid) {
    var placed = 0;
    for (var k = 0; k < run.cells.length; k++) { var d = grid[run.cells[k]]; if (d) { if (placed & bit(d)) return []; placed |= bit(d); } }
    return setsWith(run, placed);
  }

  // The next deduction from the digits the player has right (wrong ones are set aside): { cell, digit, why, ... }.
  //   why 'last'   the run has one empty cell: its digit is the clue less the others   { run, rest }
  //   why 'one'    the run's sum and length allow one set of digits, and the other run leaves one of them   { run, set, other }
  //   why 'cross'  the across run allows these digits and the down run those: one is in both   { a, d, aDigits, dDigits }
  //   why 'reason' worked out from the runs around it
  // null when the grid is full.
  function nextStep(P, grid) {
    var right = P.sol.map(function (v, i) { return v && grid[i] === v ? v : 0; });
    var empty = whites(P).filter(function (x) { return !right[x]; });
    if (!empty.length) return null;
    var k, x, ri;
    // 1. a run with one cell left
    for (k = 0; k < empty.length; k++) {
      x = empty[k];
      for (ri = 0; ri < 2; ri++) {
        var run = P.runs[P.runOf[x][ri]], rest = run.cells.filter(function (y) { return y !== x; });
        if (rest.every(function (y) { return right[y]; })) return { cell: x, digit: P.sol[x], why: 'last', run: P.runOf[x][ri], rest: rest.map(function (y) { return right[y]; }) };
      }
    }
    // 2 and 3. the two runs' sets, from their sums and the digits placed
    var cand = freshCandidates(P, right);
    P.runs.forEach(function (run) { stepCombos(run, cand); });
    for (k = 0; k < empty.length; k++) {
      x = empty[k];
      if (popcount(cand[x]) !== 1) continue;
      var a = P.runOf[x][0], dn = P.runOf[x][1];
      var aSets = runSets(P.runs[a], right), dSets = runSets(P.runs[dn], right);
      var aU = aSets.reduce(function (u, m) { return u | m; }, 0), dU = dSets.reduce(function (u, m) { return u | m; }, 0);
      if (aSets.length === 1 && popcount(aU & dU) === 1) return { cell: x, digit: P.sol[x], why: 'one', run: a, set: aU, other: dn };
      if (dSets.length === 1 && popcount(aU & dU) === 1) return { cell: x, digit: P.sol[x], why: 'one', run: dn, set: dU, other: a };
      return { cell: x, digit: P.sol[x], why: 'cross', a: a, d: dn, aDigits: aU, dDigits: dU };
    }
    // 4. the stronger steps: the empty cell they narrow most
    var got = reason(P, freshCandidates(P, right), 3), best = empty[0], bestN = 10;
    for (k = 0; k < empty.length; k++) { var n = popcount(got.cand[empty[k]]) || 10; if (n < bestN) { bestN = n; best = empty[k]; } }
    return { cell: best, digit: P.sol[best], why: 'reason', options: got.cand[best] };
  }

  root.KakuroEngine = {
    SIZES: SIZES, SIZE_KEYS: SIZE_KEYS, DIFFICULTIES: DIFFICULTIES, LEVEL: LEVEL,
    bit: bit, digitsOf: digitsOf, popcount: popcount, combos: combos, build: build, whites: whites,
    makeLayout: function (size, seed) { var d = SIZES[size]; return makeLayout(d.w, d.h, SHAPE[size], mulberry32(seed)); },
    fill: fill, reason: reason, freshCandidates: freshCandidates, grade: grade, countSolutions: countSolutions,
    generate: generate, maker: maker, mistakes: mistakes, solved: solved, runSets: runSets, nextStep: nextStep
  };
})(this);
