/* ZimiGames: Watch and learn, Cribbage. One sentence per stage of a hand: the throw to the crib, the cut, each card pegged
   (the game's own line for what it scored, then why the computer chose it), a restarted count, and each count of the show.
   Our own code, GPL-3.0.

     ZimiExplain.cribbage.discard(C, st)        -> { text }   both sides throw two cards to the crib
     ZimiExplain.cribbage.cut(C, st, next)      -> { text }   the starter is cut (next is the state after it)
     ZimiExplain.cribbage.peg(C, st, next)      -> { text, facts }   a card pegged
     ZimiExplain.cribbage.newCount()            -> { text }
     ZimiExplain.cribbage.show(C, st)           -> { text, facts }   st is the state after the count was entered

   C = { name(seat), then(a, b), card(id), itemText(item), heelsRank } */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var Z = function () { return root.ZimiCards; };

  function discard(C, st) { return { text: T('explain.crib.discard', { dealer: C.name(st.dealer) }) }; }

  function cut(C, st, next) {
    var jack = Z().rank(next.starter) === C.heelsRank;
    return { text: T(jack ? 'explain.crib.cutJack' : 'explain.crib.cut', { card: C.card(next.starter), dealer: C.name(st.dealer) }) };
  }

  function peg(C, st, next) {
    var seat = st.turn, gained = next.scores[seat] - st.scores[seat];
    return { text: C.then(next.msg, T(gained > 0 ? 'explain.crib.pegScore' : 'explain.crib.pegQuiet')), facts: { seat: seat, gained: gained } };
  }

  function newCount() { return { text: T('explain.crib.newCount') }; }

  function show(C, st) {
    var r = st.showRes, crib = st.showStep === 2, v = { who: C.name(st.showWho), list: r.items.map(C.itemText).join('; '), total: r.total };
    var key = crib ? (r.total ? 'explain.crib.showCrib' : 'explain.crib.showCribNone') : (r.total ? 'explain.crib.showHand' : 'explain.crib.showHandNone');
    return { text: T(key, v), facts: { step: st.showStep, total: r.total } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.cribbage = { discard: discard, cut: cut, peg: peg, newCount: newCount, show: show };
})(typeof globalThis !== 'undefined' ? globalThis : window);
