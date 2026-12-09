/* ZimiGames: Watch and learn for the solitaires that clear a layout card by card (Golf, TriPeaks, Pyramid). Each function picks
   the move to make and words it from the same facts, so the sentence and the play cannot disagree:

     ZimiExplain.clearing.golf(R, Z, state)     -> { text, next, kind } | null   R = ZimiGolf
     ZimiExplain.clearing.tripeaks(R, Z, state) -> { text, next, kind } | null   R = ZimiTriPeaks
     ZimiExplain.clearing.pyramid(R, Z, state)  -> { text, next, kind } | null   R = ZimiPyramid

   The move is the one that opens the longest run of further moves (a short search over the moves the layout offers, the first on a
   tie); when none is on offer it turns the stock, and null means the deal is over. Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var SEARCH_DEPTH = 7, SEARCH_NODES = 1500, RUN_WORTH_SAYING = 3;

  // Longest run of moves (no stock turns) from a state, by depth-first search with a node budget.
  function longestRun(movesOf, apply, state, depth, budget) {
    if (!depth || budget.left <= 0) return 0;
    var best = 0;
    movesOf(state).forEach(function (m) {
      if (budget.left-- <= 0) return;
      best = Math.max(best, 1 + longestRun(movesOf, apply, apply(state, m), depth - 1, budget));
    });
    return best;
  }

  // The first move with the longest run after it: { move, next, run } or null.
  function choose(movesOf, apply, state) {
    var best = null, budget = { left: SEARCH_NODES };
    movesOf(state).forEach(function (m) {
      var next = apply(state, m), run = 1 + longestRun(movesOf, apply, next, SEARCH_DEPTH, budget);
      if (!best || run > best.run) best = { move: m, next: next, run: run };
    });
    return best;
  }

  var wasteTop = function (state) { var w = state.piles.waste; return w[w.length - 1]; };
  var topOf = function (state, pile) { var p = state.piles[pile]; return p[p.length - 1]; };

  // Golf and TriPeaks: a card from the layout onto the waste when it is one rank away.
  function layoutMoves(R) {
    return function (state) {
      return Object.keys(state.piles).filter(function (p) {
        var pile = state.piles[p];
        return p !== 'stock' && p !== 'waste' && pile.length && R.legalMove(state, p, pile.length - 1, 'waste');
      });
    };
  }
  var applyToWaste = function (R) { return function (state, p) { return R.applyMove(state, p, state.piles[p].length - 1, 'waste'); }; };

  function ontoWaste(R, Z, state, game) {
    var pick = choose(layoutMoves(R), applyToWaste(R), state), id, dest, d, kind, from;
    if (!pick) {
      var drawn = R.drawStock(state);
      return drawn ? { kind: 'draw', next: drawn, text: T('explain.' + game + '.draw', { dest: Z.cardName(wasteTop(state)) }) } : null;
    }
    from = pick.move; id = topOf(state, from); dest = wasteTop(state);
    d = Z.rank(id) - Z.rank(dest);
    kind = Math.abs(d) === Z.KING - 1 ? 'wrap' : d > 0 ? 'up' : 'down';
    if (game === 'tripeaks' && R.PEAK_TOPS.indexOf(from) >= 0 && kind !== 'wrap') kind = 'peak';
    else if (pick.run >= RUN_WORTH_SAYING && kind !== 'wrap') kind += 'Run';
    return { kind: kind, next: pick.next, text: T('explain.' + game + '.' + kind, { card: Z.cardName(id), dest: Z.cardName(dest), n: pick.run }) };
  }

  var golf = function (R, Z, state) { return ontoWaste(R, Z, state, 'golf'); };
  var tripeaks = function (R, Z, state) { return ontoWaste(R, Z, state, 'tripeaks'); };

  // Pyramid: a free king alone, or two free cards that add up to 13.
  function pyramidMoves(R) {
    return function (state) {
      var av = R.PYRAMID.concat(['waste']).filter(function (p) { return R.isFree(state, p); }), out = [], i, j;
      for (i = 0; i < av.length; i++) {
        if (R.isKing(state, av[i])) out.push({ from: av[i], to: 'out' });
        for (j = i + 1; j < av.length; j++) if (R.isPair(state, av[i], av[j])) out.push({ from: av[i], to: av[j] });
      }
      return out;
    };
  }

  function pyramid(R, Z, state) {
    var pick = choose(pyramidMoves(R), function (st, m) { return R.applyMove(st, m.from, 0, m.to); }, state), m, drawn;
    if (pick) {
      m = pick.move;
      if (m.to === 'out') return { kind: 'king', next: pick.next, text: T('explain.pyramid.king', { card: Z.cardName(topOf(state, m.from)) }) };
      return { kind: pick.run >= RUN_WORTH_SAYING ? 'pairRun' : 'pair', next: pick.next,
        text: T('explain.pyramid.' + (pick.run >= RUN_WORTH_SAYING ? 'pairRun' : 'pair'), { card: Z.cardName(topOf(state, m.from)), dest: Z.cardName(topOf(state, m.to)), n: pick.run }) };
    }
    drawn = R.drawStock(state);
    if (!drawn) return null;
    return state.piles.stock.length ? { kind: 'draw', next: drawn, text: T('explain.pyramid.draw', { n: drawn.piles.stock.length }) }
      : { kind: 'redeal', next: drawn, text: T('explain.pyramid.redeal', { n: R.MAX_REDEALS - drawn.redeals }) };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.clearing = { golf: golf, tripeaks: tripeaks, pyramid: pyramid };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.clearing;
})(typeof globalThis !== 'undefined' ? globalThis : this);
