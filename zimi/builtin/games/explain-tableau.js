/* ZimiGames: Watch and learn for the solitaire games built on columns (FreeCell, Spider, Yukon, and the rest of the solitaire kit).
   Two functions that share one description of a move:

     ZimiExplain.tableauMove(cfg, Z, state, move) -> { text, kind, next }
     ZimiExplain.tableau(cfg, Z, state, ctx) -> { text, kind, next, move } | null

   tableauMove words a move that something else chose (FreeCell's solver). tableau chooses one by a short list of rules and
   words it with the same code, so the sentence and the play cannot disagree: send a card up to a foundation, turn over a
   face-down card, empty a column onto another, build on a card it fits (the same suit first where suits count), bring a card
   back out of a free cell, the waste or the reserve, use an empty column, park a card in a free cell. When only low moves are
   left it looks a few moves ahead for a sequence that ends in a good one and plays the first step of it; with nothing useful
   anywhere, it turns the stock or deals a new row if the game has one. It never returns to a position it has been in, and
   says it is stuck (null) when it has run out. Our own code, GPL-3.0.

   cfg: { rules (the game's rules: legalMove, applyMove, canPick, isWon), tableau, foundation, cells (piles; [] when none),
          waste, reserve (pile names, optional: their top card is a source), joins(upperId, lowerId) (are two cards one built
          sequence), sameSuit (suits matter when building), draw (state -> state | null),
          words ({ kind: string id }: a game's own sentence for a kind of move, e.g. foundation, deal) }
   move: { from, idx, to }; ctx is a plain object kept between calls ({}). */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  // What each kind of move is worth when choosing: the higher, the sooner.
  var SCORE = { foundation: 100, reveal: 60, clear: 45, fromReserve: 35, fromCell: 30, fromWaste: 22, build: 20, suitBonus: 10, runBonusMax: 5, breaksRun: -40, toEmpty: 8, toCell: 3 };
  var GOOD_ENOUGH = 20, MAX_LOW_MOVES = 12, REVEAL_BASE = 'explain.solitaire.reveal';
  // The look-ahead: how many moves deep, how many of the best moves are tried at each position, and how many positions in all.
  var LOOK_DEPTH = 5, LOOK_BEAM = 6, LOOK_NODES = 250, MAX_PLANNED_RUN = 24;
  // A game with no hidden cards and no stock (Beleaguered Castle, Eight Off) can be searched whole: depth first with the best
  // moves tried first, backing out of a dead end, for up to this many positions. A game that sets cfg.solve walks the line it finds.
  var SOLVE_NODES = 12000, MAX_STEPS = 140, SOLVE_HOME = 4;
  // A card in a pile is {id, up}, or a bare id when every card lies face up (FreeCell).
  var idOf = function (c) { return typeof c === 'object' ? c.id : c; };
  var isUp = function (c) { return typeof c !== 'object' || c.up; };
  var top = function (p) { return p[p.length - 1]; };
  var has = function (list, name) { return !!list && list.indexOf(name) >= 0; };

  // What kind of move this is, from the facts on the table (no words yet: the look-ahead asks this thousands of times).
  function kindOf(cfg, Z, state, m) {
    var P = state.piles, src = P[m.from], dest = P[m.to], first = idOf(src[m.idx]);
    var column = cfg.tableau.indexOf(m.from) >= 0, fromCell = has(cfg.cells, m.from);
    if (has(cfg.foundation, m.to)) return 'foundation';
    if (has(cfg.cells, m.to)) return 'cell';
    if (column && m.idx > 0 && !isUp(src[m.idx - 1])) return 'reveal';
    if (m.from === cfg.waste || m.from === cfg.reserve) return (m.from === cfg.waste ? 'fromWaste' : 'fromReserve') + (dest.length ? '' : 'Empty');
    if (!dest.length) return fromCell ? 'fromCellEmpty' : 'toEmpty';
    if (fromCell) return 'fromCell';
    if (m.idx === 0) return 'clear';
    if (cfg.sameSuit && Z.suit(first) === Z.suit(idOf(top(dest)))) return 'buildSuit';
    return src.length - m.idx > 1 ? 'buildRun' : 'build';
  }

  function wordsFor(cfg, Z, state, m, kind) {
    var P = state.piles, src = P[m.from], moving = src.slice(m.idx), dest = P[m.to];
    var v = { card: Z.cardName(idOf(moving[0])), dest: dest.length ? Z.cardName(idOf(top(dest))) : '', col: cfg.tableau.indexOf(m.from) + 1 };
    if (kind === 'reveal') return T(REVEAL_BASE + (moving.length > 1 ? 'Run' : 'One') + (dest.length ? 'Onto' : 'Empty'), v);
    return T((cfg.words && cfg.words[kind]) || 'explain.tableau.' + kind, v);
  }

  function describe(cfg, Z, state, m) {
    var kind = kindOf(cfg, Z, state, m);
    return { kind: kind, text: wordsFor(cfg, Z, state, m, kind) };
  }

  function tableauMove(cfg, Z, state, m) {
    var d = describe(cfg, Z, state, m);
    return { text: d.text, kind: d.kind, next: cfg.rules.applyMove(state, m.from, m.idx, m.to) };
  }

  function score(cfg, Z, state, m, kind) {
    var src = state.piles[m.from], n = src.length - m.idx, s = 0, first = idOf(src[m.idx]);
    if (kind === 'foundation') return SCORE.foundation;
    if (kind === 'reveal') s = SCORE.reveal + src.filter(function (c) { return !isUp(c); }).length;
    else if (kind === 'clear') s = SCORE.clear;
    else if (kind === 'fromReserve' || kind === 'fromReserveEmpty') s = SCORE.fromReserve;
    else if (kind === 'fromWaste' || kind === 'fromWasteEmpty') s = SCORE.fromWaste;
    else if (kind === 'fromCell' || kind === 'fromCellEmpty') s = kind === 'fromCell' ? SCORE.fromCell : SCORE.toEmpty;
    else if (kind === 'toEmpty') s = SCORE.toEmpty;
    else if (kind === 'cell') s = SCORE.toCell;
    else s = SCORE.build + Math.min(n, SCORE.runBonusMax) + (kind === 'buildSuit' ? SCORE.suitBonus : 0);
    // Pulling a card out of a sequence that was already built undoes work.
    if (m.idx > 0 && isUp(src[m.idx - 1]) && cfg.joins && cfg.joins(idOf(src[m.idx - 1]), first) && kind !== 'reveal') s += SCORE.breaksRun;
    return s;
  }

  function stateKey(state) { return JSON.stringify(state.piles); }

  // Every legal move in a position with its kind and worth, best first.
  function candidates(cfg, Z, state) {
    var R = cfg.rules, P = state.piles, out = [], i, j, k;
    var sources = cfg.tableau.concat(cfg.cells, cfg.waste ? [cfg.waste] : [], cfg.reserve ? [cfg.reserve] : []);
    var dests = cfg.foundation.concat(cfg.tableau, cfg.cells);
    for (i = 0; i < sources.length; i++) {
      for (j = 0; j < P[sources[i]].length; j++) {
        if (!R.canPick(state, sources[i], j)) continue;
        for (k = 0; k < dests.length; k++) {
          if (!R.legalMove(state, sources[i], j, dests[k])) continue;
          var m = { from: sources[i], idx: j, to: dests[k] }, kind = kindOf(cfg, Z, state, m);
          out.push({ score: score(cfg, Z, state, m, kind), move: m, kind: kind });
        }
      }
    }
    return out.sort(function (a, b) { return b.score - a.score; });
  }

  // Only low moves are left: a short breadth-first search for a sequence that ends where a good move is on offer. Returns the first
  // move of the shortest one, or null when there is none within reach.
  function lookAhead(cfg, Z, state, ctx) {
    var R = cfg.rules, queue = [{ s: state, first: null, depth: 0 }], seen = {}, at = 0, nodes = 0;
    seen[stateKey(state)] = true;
    while (at < queue.length && nodes++ < LOOK_NODES) {
      var node = queue[at++], list = candidates(cfg, Z, node.s), n, c, next, key;
      if (node.first && list.length && list[0].score >= GOOD_ENOUGH) return node.first;
      if (node.depth >= LOOK_DEPTH) continue;
      for (n = 0; n < list.length && n < LOOK_BEAM; n++) {
        c = list[n];
        next = R.applyMove(node.s, c.move.from, c.move.idx, c.move.to);
        key = stateKey(next);
        if (seen[key] || (!node.first && ctx.seen[key])) continue;
        seen[key] = true;
        queue.push({ s: next, first: node.first || c, depth: node.depth + 1 });
      }
    }
    return null;
  }

  // A stock that only turns cards over changes nothing on the table: keep turning, in one step, until a good move shows or the
  // stock has been all the way round (a position seen before).
  function turnUntilPlayable(cfg, Z, state, ctx) {
    var seen = {}, s = state, more;
    while (!hasGoodMove(cfg, Z, s)) {
      seen[stateKey(s)] = true;
      more = cfg.draw(s);
      if (!more || seen[stateKey(more)] || ctx.seen[stateKey(more)]) break;
      s = more;
    }
    return s;
  }
  function hasGoodMove(cfg, Z, state) { var list = candidates(cfg, Z, state); return list.length > 0 && list[0].score >= GOOD_ENOUGH; }

  // The moves of a whole deal from this position to a win, or null when the search ran out of room. Best first: the position
  // with the most cards home and the fewest cards lying on top of a lower one is tried next (a heap), so it backs out of a dead
  // end by itself and a position that led nowhere is never tried again.
  function solve(cfg, Z, state) {
    var R = cfg.rules, seen = {}, heap = [], nodes = 0, rankOf = function (c) { return Z.rank(idOf(c)); };
    // Two deals that differ only in which column or cell holds which pile are one position.
    function key(s) {
      var P = s.piles, pile = function (n) { return JSON.stringify(P[n]); };
      return cfg.foundation.map(pile).join('|') + '#' + cfg.tableau.map(pile).sort().join('|') + '#' + cfg.cells.map(pile).sort().join('|');
    }
    function cost(s) {
      var home = 0, buried = 0, P = s.piles;
      cfg.foundation.forEach(function (f) { home += P[f].length; });
      cfg.tableau.forEach(function (t) {
        var col = P[t], i, j;
        for (i = 0; i < col.length; i++) for (j = i + 1; j < col.length; j++) if (rankOf(col[j]) > rankOf(col[i])) buried++;
      });
      return buried - SOLVE_HOME * home;
    }
    function push(node) {
      var i = heap.push(node) - 1, p;
      while (i > 0 && heap[(p = (i - 1) >> 1)].cost > node.cost) { heap[i] = heap[p]; i = p; }
      heap[i] = node;
    }
    function pop() {
      var top = heap[0], last = heap.pop(), i = 0, c;
      if (heap.length) {
        while ((c = 2 * i + 1) < heap.length) {
          if (c + 1 < heap.length && heap[c + 1].cost < heap[c].cost) c++;
          if (heap[c].cost >= last.cost) break;
          heap[i] = heap[c]; i = c;
        }
        heap[i] = last;
      }
      return top;
    }
    function lineTo(node) {
      var path = [];
      for (; node && node.up; node = node.up) path.unshift(node.line);
      return path.slice(0, MAX_STEPS);
    }
    var nearest = null;
    seen[key(state)] = true;
    push({ s: state, cost: cost(state), up: null });
    while (heap.length && nodes++ < SOLVE_NODES) {
      var node = pop(), list, i, next, k;
      if (!nearest || node.cost < nearest.cost) nearest = node;
      if (R.isWon(node.s)) return lineTo(node);
      list = candidates(cfg, Z, node.s);
      for (i = 0; i < list.length; i++) {
        next = R.applyMove(node.s, list[i].move.from, list[i].move.idx, list[i].move.to);
        k = key(next);
        if (seen[k]) continue;
        seen[k] = true;
        push({ s: next, cost: cost(next), up: node, line: { move: list[i].move, kind: list[i].kind, state: node.s, next: next } });
      }
    }
    return lineTo(nearest);   // no win in reach: play the best position found, then say the game is stuck
  }

  function tableau(cfg, Z, state, ctx) {
    var R = cfg.rules, list, best = null, i, next;
    if (cfg.solve) {
      if (ctx.path === undefined) ctx.path = solve(cfg, Z, state);
      if (ctx.path && ctx.path.length) {
        var line = ctx.path.shift();
        ctx.steps = (ctx.steps || 0) + 1;
        return { kind: line.kind, move: line.move, next: line.next, text: wordsFor(cfg, Z, line.state, line.move, line.kind) };
      }
    }
    if (cfg.solve && ctx.steps >= MAX_STEPS) return null;   // no whole line was found: the greedy walk gets only so long
    ctx.steps = (ctx.steps || 0) + 1;
    ctx.seen = ctx.seen || {}; ctx.low = ctx.low || 0;
    ctx.seen[stateKey(state)] = true;
    list = candidates(cfg, Z, state);
    for (i = 0; i < list.length && !best; i++) {
      next = R.applyMove(state, list[i].move.from, list[i].move.idx, list[i].move.to);
      if (!ctx.seen[stateKey(next)]) best = { score: list[i].score, move: list[i].move, kind: list[i].kind, next: next };
    }
    if (best && best.score < GOOD_ENOUGH) {
      var plan = lookAhead(cfg, Z, state, ctx);
      if (plan) best = { score: plan.score, move: plan.move, kind: plan.kind, next: R.applyMove(state, plan.move.from, plan.move.idx, plan.move.to), planned: true };
    }
    var dealt = cfg.draw && cfg.draw(state);
    if (dealt && ctx.seen[stateKey(dealt)]) dealt = null;
    if (best && (best.score >= GOOD_ENOUGH || best.planned || !dealt)) {
      // Planned steps are not stuck, but a run of them that never reaches a good move is a shuffle, not a plan.
      ctx.low = best.score >= GOOD_ENOUGH || best.planned ? 0 : ctx.low + 1;
      ctx.planned = best.planned ? (ctx.planned || 0) + 1 : best.score >= GOOD_ENOUGH ? 0 : ctx.planned || 0;
      if (ctx.low > MAX_LOW_MOVES || ctx.planned > MAX_PLANNED_RUN) return null;
      best.text = wordsFor(cfg, Z, state, best.move, best.kind);
      return best;
    }
    if (dealt && cfg.waste) dealt = turnUntilPlayable(cfg, Z, dealt, ctx);
    if (dealt) {
      var shown = cfg.waste && dealt.piles[cfg.waste].length ? Z.cardName(idOf(top(dealt.piles[cfg.waste]))) : '';
      ctx.low = 0;
      return { kind: 'deal', text: T((cfg.words && cfg.words.deal) || (cfg.waste ? 'explain.tableau.turn' : 'explain.tableau.deal'), { card: shown }), next: dealt, move: null };
    }
    return null;
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.tableauMove = tableauMove;
  root.ZimiExplain.tableau = tableau;
  if (typeof module !== 'undefined' && module.exports) module.exports = { tableau: tableau, tableauMove: tableauMove };
})(typeof globalThis !== 'undefined' ? globalThis : this);
