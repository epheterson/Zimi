/* ZimiGames: Gem Swap, the rules. Our own code, GPL-3.0. No network, no modules, no DOM, so node can test them.

   A board of W x H cells, each holding a gem { id, k, s }: k is its kind (0..5), s its power ('' none, 'h' clears its row,
   'v' clears its column, 'b' bursts the 3 x 3 around it, 'p' the prism, which has no kind and clears every gem of the kind
   it is swapped with). Swap two neighbours to line up three or more of a kind; matches clear, the gems above fall, new
   ones drop in from the top (drawn from the game's seeded generator, so a saved game falls the same way again), and every
   match the fall makes is a cascade with a higher multiplier. Four in a line makes a line clearer along the match, an L or
   a T a burst, five in a line a prism. A power cleared by anything fires; two powers swapped together fire as one. */
(function (root) {
  'use strict';
  var U = root.ZimiUtil;
  var W = 7, H = 8, KINDS = 6, POINTS = 10, LEVELS = 30, ENDLESS_MOVES = 30, RESHUFFLE_TRIES = 200;
  var LINE = { h: 1, v: 1 };

  function xy(g, i) { return [i % g.w, Math.floor(i / g.w)]; }
  function adjacent(g, a, b) {
    var p = xy(g, a), q = xy(g, b);
    return Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]) === 1;
  }
  function gem(g, k, s) { return { id: g.nextId++, k: k, s: s || '' }; }
  function draw(g) { return Math.floor(g.rng() * g.kinds); }
  function sameKind(a, b) { return !!a && !!b && a.s !== 'p' && b.s !== 'p' && a.k === b.k; }

  // Every run of three or more of a kind, across and down: { dir: 'h' | 'v', cells: [indexes in order] }.
  function runs(g) {
    var out = [];
    [['h', g.w, g.h, function (a, b) { return b * g.w + a; }], ['v', g.h, g.w, function (a, b) { return a * g.w + b; }]].forEach(function (d) {
      for (var line = 0; line < d[2]; line++) {
        var start = 0;
        for (var a = 1; a <= d[1]; a++) {
          if (a < d[1] && sameKind(g.cells[d[3](a, line)], g.cells[d[3](start, line)])) continue;
          if (a - start >= 3) {
            var cells = [];
            for (var k = start; k < a; k++) cells.push(d[3](k, line));
            out.push({ dir: d[0], cells: cells });
          }
          start = a;
        }
      }
    });
    return out;
  }

  // Runs that share a cell are one match (an L, a T, a cross). Each match knows the power it makes and where.
  function matches(g, prefer) {
    var rs = runs(g), parent = rs.map(function (r, i) { return i; }), owner = {}, groups = {};
    function top(i) { while (parent[i] !== i) i = parent[i] = parent[parent[i]]; return i; }
    rs.forEach(function (r, i) {
      r.cells.forEach(function (c) { if (owner[c] !== undefined) parent[top(i)] = top(owner[c]); else owner[c] = i; });
    });
    rs.forEach(function (r, i) { var t = top(i); (groups[t] = groups[t] || { runs: [] }).runs.push(r); });
    return Object.keys(groups).map(function (t) {
      var m = groups[t];
      var set = {};
      m.runs.forEach(function (r) { r.cells.forEach(function (c) { set[c] = true; }); });
      m.cells = Object.keys(set).map(Number).sort(function (a, b) { return a - b; });
      var longest = m.runs.reduce(function (a, r) { return r.cells.length > a.cells.length ? r : a; }, m.runs[0]);
      var crossed = m.runs.some(function (r) { return r.dir === 'h'; }) && m.runs.some(function (r) { return r.dir === 'v'; });
      m.k = g.cells[m.cells[0]].k;
      m.power = longest.cells.length >= 5 ? 'p' : crossed ? 'b' : longest.cells.length === 4 ? longest.dir : '';
      if (m.power) {
        var spot = (prefer || []).filter(function (c) { return set[c]; })[0];
        if (spot === undefined && crossed) {   // where the lines cross
          var count = {};
          m.runs.forEach(function (r) { r.cells.forEach(function (c) { count[c] = (count[c] || 0) + 1; }); });
          spot = m.cells.filter(function (c) { return count[c] > 1; })[0];
        }
        if (spot === undefined) spot = longest.cells[Math.floor((longest.cells.length - 1) / 2)];
        m.spot = spot;
      }
      return m;
    });
  }

  // What a power clears when it fires at cell i (the kind a prism takes when something else sets it off: the most common one).
  function blast(g, i, s, kindFor) {
    var p = xy(g, i), out = [], x, y;
    if (s === 'h') for (x = 0; x < g.w; x++) out.push(p[1] * g.w + x);
    else if (s === 'v') for (y = 0; y < g.h; y++) out.push(y * g.w + p[0]);
    else if (s === 'b') {
      for (y = p[1] - 1; y <= p[1] + 1; y++) for (x = p[0] - 1; x <= p[0] + 1; x++) if (x >= 0 && y >= 0 && x < g.w && y < g.h) out.push(y * g.w + x);
    } else if (s === 'p') {
      var k = kindFor === undefined ? commonest(g) : kindFor;
      g.cells.forEach(function (c, j) { if (c && c.s !== 'p' && c.k === k) out.push(j); });
      out.push(i);
    }
    return out;
  }
  function commonest(g) {
    var n = [];
    g.cells.forEach(function (c) { if (c && c.s !== 'p') n[c.k] = (n[c.k] || 0) + 1; });
    var best = 0;
    for (var k = 1; k < n.length; k++) if ((n[k] || 0) > (n[best] || 0)) best = k;
    return best;
  }

  // Clear a set of cells, firing every power among them (and every power those reach) once. `keep` is cells whose old gem goes
  // but which receive a new power at once (a match's spot). Returns the cleared gems and the powers fired, in order.
  function clearSet(g, start, fired) {
    var gone = {}, queue = start.slice(), out = { cleared: [], fired: [] };
    fired = fired || {};
    while (queue.length) {
      var i = queue.shift();
      if (gone[i] || !g.cells[i]) continue;
      gone[i] = true;
      var c = g.cells[i];
      out.cleared.push({ at: i, id: c.id, k: c.k, s: c.s });
      if (c.s && !fired[c.id]) {
        fired[c.id] = true;
        out.fired.push({ at: i, s: c.s, k: c.k });
        queue = queue.concat(blast(g, i, c.s));
      }
    }
    out.cleared.forEach(function (c) { g.cells[c.at] = null; });
    return out;
  }

  // Everything above a hole falls into it; the top is filled with new gems. Each new gem starts above the board (row < 0).
  function fall(g) {
    var falls = [], spawns = [];
    for (var x = 0; x < g.w; x++) {
      var to = g.h - 1;
      for (var y = g.h - 1; y >= 0; y--) {
        var c = g.cells[y * g.w + x];
        if (!c) continue;
        if (to !== y) { g.cells[to * g.w + x] = c; g.cells[y * g.w + x] = null; falls.push({ id: c.id, from: y * g.w + x, to: to * g.w + x, rows: to - y }); }
        to--;
      }
      for (var r = to; r >= 0; r--) {
        var n = gem(g, draw(g));
        g.cells[r * g.w + x] = n;
        spawns.push({ id: n.id, at: r * g.w + x, k: n.k, s: '', fromRow: r - to - 1 });
      }
    }
    return { falls: falls, spawns: spawns };
  }

  function addScore(g, step) {
    var n = step.cleared.length;
    step.gain = n * POINTS * step.combo + step.fired.length * POINTS * 3 * step.combo;
    g.score += step.gain;
    step.cleared.forEach(function (c) { if (c.s !== 'p' && c.k >= 0) g.collected[c.k] = (g.collected[c.k] || 0) + 1; });
    if (step.combo > g.bestCombo) g.bestCombo = step.combo;
  }

  // Clear the matches on the board, again and again while the falls make new ones. prefer: the swapped cells, where a power is made.
  function cascade(g, steps, prefer) {
    for (var guard = 0; guard < 200; guard++) {
      var ms = matches(g, prefer);
      if (!ms.length) return steps;
      var start = [], made = [], spots = {};
      ms.forEach(function (m) {
        start = start.concat(m.cells);
        if (m.power) { spots[m.spot] = true; made.push({ at: m.spot, k: m.power === 'p' ? -1 : m.k, s: m.power }); }
      });
      var step = clearSet(g, start);
      step.combo = steps.length + 1;
      step.made = made.map(function (p) { var n = gem(g, p.k, p.s); g.cells[p.at] = n; return { at: p.at, id: n.id, k: n.k, s: n.s }; });
      addScore(g, step);
      var f = fall(g);
      step.falls = f.falls; step.spawns = f.spawns;
      steps.push(step);
      prefer = null;
    }
    return steps;
  }

  // Two powers swapped together, or a prism with anything: they fire as one (no match needed).
  function comboStart(g, a, b) {
    var ca = g.cells[a], cb = g.cells[b], fired = {}, list;
    if (ca.s === 'p' || cb.s === 'p') {
      var prism = ca.s === 'p' ? a : b, other = prism === a ? b : a, co = g.cells[other];
      if (co.s === 'p') list = g.cells.map(function (c, i) { return i; });   // two prisms: the whole board
      else if (co.s) {   // a prism with a power: every gem of that kind becomes that power, and they all go off
        g.cells.forEach(function (c, i) { if (c && c.s !== 'p' && c.k === co.k && !c.s) c.s = LINE[co.s] ? (i % 2 ? 'h' : 'v') : co.s; });
        list = blast(g, prism, 'p', co.k);
        fired[g.cells[prism].id] = true;
      } else {
        list = blast(g, prism, 'p', co.k);
        fired[g.cells[prism].id] = true;
      }
      var out = clearSet(g, list, fired);
      out.fired.unshift({ at: prism, s: 'p', k: co.s === 'p' ? -1 : co.k });
      return out;
    }
    // line + line: a cross through the target; line + burst: three rows and three columns; burst + burst: 5 x 5.
    var p = xy(g, b), cells = [], x, y, kinds = [ca.s, cb.s].sort().join('');
    fired[ca.id] = true; fired[cb.id] = true;
    if (kinds === 'bb') {
      for (y = p[1] - 2; y <= p[1] + 2; y++) for (x = p[0] - 2; x <= p[0] + 2; x++) if (x >= 0 && y >= 0 && x < g.w && y < g.h) cells.push(y * g.w + x);
    } else {
      var wide = kinds.indexOf('b') >= 0 ? 1 : 0;
      for (var d = -wide; d <= wide; d++) {
        if (p[1] + d >= 0 && p[1] + d < g.h) cells = cells.concat(blast(g, (p[1] + d) * g.w + p[0], 'h'));
        if (p[0] + d >= 0 && p[0] + d < g.w) cells = cells.concat(blast(g, p[1] * g.w + p[0] + d, 'v'));
      }
    }
    cells.unshift(a, b);
    var res = clearSet(g, cells, fired);
    res.fired.unshift({ at: b, s: kinds, k: cb.k });
    return res;
  }

  function isCombo(ca, cb) { return ca.s === 'p' || cb.s === 'p' || (!!ca.s && !!cb.s); }

  // Swap a and b. Returns { ok: false } when they are not neighbours or make nothing (the board is as it was), else
  // { ok: true, steps: [...], reshuffle: [...] | null, over, won }.
  function swap(g, a, b) {
    if (g.over || a === b || !adjacent(g, a, b) || !g.cells[a] || !g.cells[b]) return { ok: false };
    var ca = g.cells[a], cb = g.cells[b], steps = [];
    g.cells[a] = cb; g.cells[b] = ca;
    if (isCombo(ca, cb)) {
      var first = comboStart(g, a, b);   // the dragged gem now sits at b: that is where they go off
      first.combo = 1; first.made = [];
      addScore(g, first);
      var f = fall(g);
      first.falls = f.falls; first.spawns = f.spawns;
      steps.push(first);
      cascade(g, steps, null);
    } else {
      if (!matches(g).length) { g.cells[a] = ca; g.cells[b] = cb; return { ok: false }; }
      cascade(g, steps, [b, a]);
    }
    g.moves++;
    var out = { ok: true, steps: steps, reshuffle: null };
    settle(g);
    if (!g.over && !findMoves(g).length) out.reshuffle = reshuffle(g);
    out.over = g.over; out.won = g.won;
    return out;
  }

  // ── the goal ──
  function goalMet(g) {
    var goal = g.goal;
    if (!goal) return false;
    return (!goal.score || g.score >= goal.score) && (!goal.collect || (g.collected[goal.collect.k] || 0) >= goal.collect.n);
  }
  function movesLeft(g) { return Math.max(0, g.goal.moves - g.moves); }
  function settle(g) {
    if (g.mode === 'levels' && goalMet(g)) { g.over = true; g.won = true; }
    else if (movesLeft(g) <= 0) { g.over = true; g.won = false; }
  }

  // ── moves on the board ──
  // Every swap that does something, best first: a prism or two powers together, else the most gems it lines up.
  function findMoves(g) {
    var out = [];
    for (var i = 0; i < g.cells.length; i++) {
      var p = xy(g, i);
      [[1, 0], [0, 1]].forEach(function (d) {
        if (p[0] + d[0] >= g.w || p[1] + d[1] >= g.h) return;
        var j = i + d[0] + d[1] * g.w, ci = g.cells[i], cj = g.cells[j];
        if (!ci || !cj) return;
        if (isCombo(ci, cj)) { out.push({ a: i, b: j, value: 20 + (ci.s === 'p' || cj.s === 'p' ? 10 : 0) }); return; }
        g.cells[i] = cj; g.cells[j] = ci;
        var ms = matches(g), value = 0;
        ms.forEach(function (m) { value += m.cells.length + (m.power ? 4 : 0) + m.cells.filter(function (c) { return g.cells[c].s; }).length * 3; });
        g.cells[i] = ci; g.cells[j] = cj;
        if (value) out.push({ a: i, b: j, value: value });
      });
    }
    out.sort(function (x, y) { return y.value - x.value || x.a - y.a; });
    return out;
  }

  // Watch to learn's pick: every move is tried a step ahead on a copy (the falls come from the seed, so the copy is what will
  // happen) and the one that shows the most is played: a power going off, then a power made, then a cascade, then the biggest line.
  var DEMO_LOOK = 24;
  function demoMove(g) {
    var best = null;
    findMoves(g).slice(0, DEMO_LOOK).forEach(function (m) {
      var res = swap(restore(snapshot(g)), m.a, m.b);
      if (!res.ok) return;
      var fired = 0, made = 0;
      res.steps.forEach(function (s) { fired += s.fired.length; made += s.made.length; });
      var score = fired * 100 + made * 60 + (res.steps.length - 1) * 30 + m.value;
      if (!best || score > best.score) best = { m: m, res: res, score: score, fired: fired, made: made };
    });
    return best;
  }

  // No move left: the same gems in a new order, with no match standing and at least one move. Returns where each went.
  function reshuffle(g) {
    var gems = g.cells.slice(), tries = 0;
    do {
      U.shuffle(gems, g.rng);
      g.cells = gems.slice();
      tries++;
    } while ((matches(g).length || !findMoves(g).length) && tries < RESHUFFLE_TRIES);
    if (tries >= RESHUFFLE_TRIES) fill(g);   // a board that cannot be shuffled into play (all powers gone, too few kinds): deal again
    return g.cells.map(function (c, i) { return { id: c.id, at: i, k: c.k, s: c.s }; });
  }

  // A fresh board with nothing lined up and at least one move.
  function fill(g) {
    do {
      g.cells = [];
      for (var y = 0; y < g.h; y++) {
        for (var x = 0; x < g.w; x++) {
          var k, left, up;
          do {
            k = draw(g);
            left = x >= 2 && g.cells[y * g.w + x - 1].k === k && g.cells[y * g.w + x - 2].k === k;
            up = y >= 2 && g.cells[(y - 1) * g.w + x].k === k && g.cells[(y - 2) * g.w + x].k === k;
          } while (left || up);
          g.cells.push(gem(g, k));
        }
      }
    } while (!findMoves(g).length);
  }

  // ── levels ──
  // Thirty levels that ramp: points, then gems of one kind, then both, with fewer moves and a sixth kind from level 7.
  // Each target is set from what a plain greedy player makes in that many moves (tests/test_games_gemswap.cjs measures it).
  var LEVEL_TABLE = [
    // [moves, score, collect n, kinds]  collect kind = level number mod kinds
    [20, 1000, 0, 5], [20, 0, 18, 5], [18, 1500, 0, 5], [20, 0, 24, 5], [18, 1600, 14, 5], [16, 1800, 0, 5],
    [22, 1100, 0, 6], [22, 0, 14, 6], [22, 1000, 12, 6], [22, 1200, 0, 6], [20, 0, 14, 6], [20, 1000, 12, 6],
    [20, 1200, 0, 6], [20, 0, 15, 6], [20, 1100, 13, 6], [20, 1300, 0, 6], [20, 0, 16, 6], [20, 1200, 14, 6],
    [18, 1300, 0, 6], [18, 0, 15, 6], [18, 1100, 13, 6], [18, 1400, 0, 6], [18, 0, 16, 6], [18, 1200, 14, 6],
    [18, 1400, 0, 6], [18, 0, 17, 6], [16, 1100, 13, 6], [16, 1400, 0, 6], [16, 0, 16, 6], [16, 1200, 14, 6]
  ];
  function levelSpec(n) {
    var row = LEVEL_TABLE[Math.max(1, Math.min(LEVELS, n)) - 1];
    return { level: n, moves: row[0], score: row[1], collect: row[2] ? { k: n % row[3], n: row[2] } : null, kinds: row[3] };
  }

  // mode: 'levels' (level n's goal) or 'endless' (ENDLESS_MOVES moves for the best score you can make).
  function createGame(mode, level, seed) {
    var spec = mode === 'levels' ? levelSpec(level || 1) : null;
    var g = {
      w: W, h: H, mode: mode === 'levels' ? 'levels' : 'endless', level: spec ? spec.level : 0, kinds: spec ? spec.kinds : KINDS,
      goal: spec ? { moves: spec.moves, score: spec.score, collect: spec.collect } : { moves: ENDLESS_MOVES, score: 0, collect: null },
      cells: [], nextId: 1, score: 0, moves: 0, collected: [], bestCombo: 0, over: false, won: false,
      rng: U.counted(seed === undefined ? U.newSeed() : seed)
    };
    fill(g);
    return g;
  }
  function snapshot(g) { return U.snapshot(g); }
  function restore(s) {
    var g = U.restore(s);
    if (!Array.isArray(g.cells) || g.cells.length !== g.w * g.h || g.cells.some(function (c) { return !c || typeof c.k !== 'number'; })) throw new Error('not a board');
    return g;
  }

  root.GemSwapEngine = {
    W: W, H: H, KINDS: KINDS, LEVELS: LEVELS, ENDLESS_MOVES: ENDLESS_MOVES, POINTS: POINTS,
    createGame: createGame, levelSpec: levelSpec, runs: runs, matches: matches, swap: swap, findMoves: findMoves, reshuffle: reshuffle,
    goalMet: goalMet, movesLeft: movesLeft, demoMove: demoMove, adjacent: adjacent, xy: xy, snapshot: snapshot, restore: restore, fill: fill
  };
})(this);
