/* ZimiGames: Watch and learn, the betting games (Blackjack, Texas Hold'em, Teen Patti). One sentence per decision, from facts
   checked on the hand: the total against the dealer's card for Blackjack; the strength of the hand, the price of the call and
   the pot for the poker games. Our own code, GPL-3.0.

     ZimiExplain.poker.blackjack(C, st, action) -> { text, facts }   action: hit | stand | double | split

   C = { handValue(cards) -> { total, soft }, cardValue(id), rankName(id) } */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var STAND_AT = 17, HIT_SAFE = 11;

  function blackjack(C, st, action) {
    var hand = st.hands[st.active], hv = C.handValue(hand.cards), up = C.cardValue(st.dealer[0]), key;
    var v = { total: hv.total, up: up, card: C.rankName(hand.cards[0]) };
    if (action === 'split') key = 'explain.bj.split';
    else if (action === 'double') key = 'explain.bj.double';
    else if (action === 'stand') key = hv.total >= STAND_AT ? 'explain.bj.standHigh' : 'explain.bj.standWeak';
    else if (hv.soft) key = 'explain.bj.hitSoft';
    else key = hv.total <= HIT_SAFE ? 'explain.bj.hitLow' : 'explain.bj.hitStrong';
    return { text: T(key, v), facts: { action: action, total: hv.total, soft: hv.soft, up: up } };
  }

  // Texas Hold'em: the action the computer takes (fold, call or check, raise or bet, all in) with what it costs and what it holds.
  // H = { name(seat), handName(cards) -> 'a pair of kings' }; o = the seat's options (toCall, maxTo, pot).
  function holdem(H, st, seat, action, o) {
    var p = st.players[seat], v = { who: H.name(seat), hand: H.handName(p.hole.concat(st.board)), toCall: o.toCall, pot: o.pot, to: action.to }, key;
    if (action.type === 'fold') key = 'explain.holdem.fold';
    else if (action.type === 'raise') key = action.to >= o.maxTo ? 'explain.holdem.allIn' : st.currentBet ? 'explain.holdem.raise' : 'explain.holdem.bet';
    else key = o.toCall === 0 ? 'explain.holdem.check' : 'explain.holdem.call';
    return { text: T(key, v), facts: { seat: seat, action: action.type, toCall: o.toCall } };
  }

  // Teen Patti: one sentence for a bet (see, blind, blindRaise, chaal, raise, sideshow, show, pack) or the answer to a side show
  // (accept, refuse). P = { name(seat), hand(seat) -> 'pair', cost(seat, type) -> chips, compare(a, b) -> a number }; st is the
  // position before the action; the stake after a raise is the doubled one.
  function teenpatti(P, st, seat, type) {
    var side = st.side, to = side ? side.to : P.prev(st, seat), v = { who: P.name(seat), hand: P.hand(seat), n: P.cost(seat, type), stake: st.stake * 2, pot: st.pot, paid: st.paid[seat], to: P.name(to) }, key;
    if (type === 'accept') {
      v.loser = P.name(P.compare(side.from, side.to) > 0 ? side.to : side.from);
      key = 'explain.tp.accept';
    } else if (type === 'pack') { key = st.seen[seat] ? 'explain.tp.pack' : 'explain.tp.packBlind'; v.n = st.stake; }
    else key = 'explain.tp.' + type;
    return { text: T(key, v), facts: { seat: seat, type: type } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.poker = { blackjack: blackjack, holdem: holdem, teenpatti: teenpatti };
})(typeof globalThis !== 'undefined' ? globalThis : window);
