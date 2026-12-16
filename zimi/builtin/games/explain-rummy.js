/* ZimiGames: Watch and learn, the rummy games (Gin Rummy, Canasta). One sentence per take, draw, meld, discard and knock, read
   off the state the computer's move leads to: which card went where, what the deadwood is once the hand is arranged, which melds
   grew. Our own code, GPL-3.0.

     ZimiExplain.rummy.gin(G, st, next) -> { text, facts }   st is before the move, next the state after it

   G = { name(seat), cardName(id), deadwood(cards) -> points } */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function gin(G, st, next) {
    var l = next.last, hand = next.hands[l.seat], v = { who: G.name(l.seat), card: l.id === undefined ? '' : G.cardName(l.id), n: G.deadwood(hand) }, key;
    if (l.act === 'took') { v.card = G.cardName(l.id); key = 'explain.gin.took'; }
    else if (l.act === 'passed') { v.card = G.cardName(st.discard[st.discard.length - 1]); key = 'explain.gin.passed'; }
    else if (l.act === 'drew') { v.top = G.cardName(st.discard[st.discard.length - 1]); key = 'explain.gin.drew'; }
    else if (l.act === 'gin') key = 'explain.gin.gin';
    else if (l.act === 'knocked') key = 'explain.gin.knocked';
    else key = 'explain.gin.discarded';
    return { text: T(key, v), facts: { act: l.act, deadwood: v.n } };
  }

  // Canasta: the step the computer's move leads to (draw two, take the pile, meld, discard), read off the states before and after.
  // C = { name(seat), cardName(id), rankName(rank), requirement(score) -> points the first meld needs }
  function canasta(C, st, next) {
    var side = st.turn, v = { who: C.name(side) }, key;
    if (st.step === 'draw') {
      if (next.stock.length < st.stock.length) key = 'explain.canasta.drew';
      else { v.n = st.pile.length; key = 'explain.canasta.took'; }
    } else {
      var grown = next.melds[side].filter(function (m) {
        var was = st.melds[side].filter(function (x) { return x.rank === m.rank; })[0];
        return !was || was.cards.length !== m.cards.length;
      });
      if (grown.length) {
        v.ranks = grown.map(function (m) { return C.rankName(m.rank); }).join(', ');
        v.req = C.requirement(st.scores[side]);
        key = !st.melded[side] ? 'explain.canasta.meldFirst' : 'explain.canasta.meld';
      } else { v.card = C.cardName(next.pile[next.pile.length - 1]); key = 'explain.canasta.discard'; }
    }
    return { text: T(key, v), facts: { seat: side, key: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.rummy = { gin: gin, canasta: canasta };
})(typeof globalThis !== 'undefined' ? globalThis : window);
