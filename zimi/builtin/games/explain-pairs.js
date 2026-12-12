/* ZimiGames: Watch and learn for the solitaires that match cards instead of building columns (Accordion, Monte Carlo). Each
   function picks the move to make and words it from the same facts, so the sentence and the play cannot disagree:

     ZimiExplain.pairs.accordion(R, Z, state) -> { text, next, kind } | null   R = ZimiAccordion
     ZimiExplain.pairs.montecarlo(R, Z, state) -> { text, next, kind } | null  R = ZimiMonteCarlo

   Accordion: of the moves on offer, the one that leaves the most moves afterward (the far jump first on a tie), worded by how far
   it goes and whether suit or rank matched. Monte Carlo: the first pair that touches (reading the grid from the top left), and
   when none does, the stock. null when nothing is left to do. Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var FAR_JUMP = 3;

  function accordion(R, Z, state) {
    var row = R.row(state), best = null;
    row.forEach(function (name, at) {
      R.targets(state, name).forEach(function (to) {
        var next = R.applyMove(state, name, state.piles[name].length - 1, to), gap = at - row.indexOf(to);
        var open = R.row(next).filter(function (n) { return R.targets(next, n).length; }).length;
        if (!best || open > best.open || (open === best.open && gap > best.gap)) best = { name: name, to: to, next: next, gap: gap, open: open };
      });
    });
    if (!best) return null;
    var a = state.piles[best.name][state.piles[best.name].length - 1].id, b = state.piles[best.to][state.piles[best.to].length - 1].id;
    var how = Z.suit(a) === Z.suit(b) ? 'Suit' : 'Rank', kind = (best.gap === FAR_JUMP ? 'far' : 'near') + how;
    return { kind: kind, next: best.next, text: T('explain.accordion.' + kind, { card: Z.cardName(a), dest: Z.cardName(b) }) };
  }

  function montecarlo(R, Z, state) {
    var P = state.piles, i, j, pair = null;
    for (i = 0; i < R.GRID.length && !pair; i++) {
      if (!P[R.GRID[i]].length) continue;
      var mates = R.partners(state, R.GRID[i]);
      if (mates.length) pair = { from: R.GRID[i], to: mates[0] };
    }
    if (pair) {
      return { kind: 'pair', next: R.applyMove(state, pair.from, 0, pair.to),
        text: T('explain.montecarlo.pair', { card: Z.cardName(P[pair.from][0].id), dest: Z.cardName(P[pair.to][0].id) }) };
    }
    j = R.drawStock(state);
    return j ? { kind: 'fill', next: j, text: T('explain.montecarlo.fill') } : null;
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.pairs = { accordion: accordion, montecarlo: montecarlo };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.pairs;
})(typeof globalThis !== 'undefined' ? globalThis : this);
