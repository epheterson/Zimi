/* ZimiGames: Watch and learn, the trick-taking games (Spades, Oh Hell, Euchre). One sentence per card led or
   played and per trick taken, from facts checked on the hand: what was led, what the player could legally play,
   whether it follows suit, trumps in or discards, and whether its card wins the trick so far. The rules of a
   game reach this file through R, so the same words serve every game that takes tricks. Our own code, GPL-3.0.

     ZimiExplain.tricks.play(R, Z, state, seat, id)   -> { text, facts }   a card played
     ZimiExplain.tricks.trick(R, Z, state, trick)     -> { text, facts }   a trick taken
     ZimiExplain.tricks.bid(kind, vars)               -> { text }          a bid or call, worded

   R = { legal(st, seat) -> ids, trump(st) -> suit or -1, suit(id, st), power(id, st), winner(trick, st) -> seat,
         partner(seat, st) -> seat or -1, suitName(suit) -> word (optional) }
   Z is ZimiCards (cards.js), state the state before the card. */
(function (root) {
  'use strict';
  var SEAT_KEYS = ['bridge.seat.south', 'cards.seat.west', 'cards.seat.north', 'cards.seat.east'], FACT_SEAT = ['South', 'West', 'North', 'East'];
  var ACE_POWER = 14;

  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var nm = function (R, i) { return R.name ? R.name(i) : T(SEAT_KEYS[i]); };
  var cardWord = function (Z, id) { return T('explain.hearts.card', { card: Z.cardName(id) }); };
  var suitWord = function (Z, suit) { return T('cards.suit.' + Z.SUITS[suit]); };

  // The card now winning the trick, or null when nothing is down.
  function winningNow(R, st) {
    if (!st.trick.length) return null;
    var seat = R.winner(st.trick, st);
    return st.trick.filter(function (t) { return t.seat === seat; })[0];
  }

  function lead(R, st, seat, id) {
    var legal = R.legal(st, seat), trump = R.trump(st), power = R.power(id, st);
    var weakest = legal.every(function (c) { return R.power(c, st) >= power; });
    if (legal.length === 1) return 'explain.tricks.leadOnly';
    if (trump >= 0 && R.suit(id, st) === trump) return 'explain.tricks.leadTrump';
    if (power >= ACE_POWER) return 'explain.tricks.leadAce';
    return weakest ? 'explain.tricks.leadLow' : 'explain.tricks.lead';
  }

  function follow(R, Z, st, seat, id, v, facts) {
    var legal = R.legal(st, seat), win = winningNow(R, st), partner = R.partner ? R.partner(seat, st) : -1;
    var after = R.winner(st.trick.concat([{ seat: seat, id: id }]), st), wins = after === seat;
    var beaters = legal.filter(function (c) { return R.winner(st.trick.concat([{ seat: seat, id: c }]), st) === seat; });
    v.high = cardWord(Z, win.id);
    if (legal.length === 1) { facts.forced = true; return 'explain.tricks.forced'; }
    if (!wins) {
      facts.ducks = true;
      if (win.seat === partner) { v.partner = nm(R, partner); return 'explain.tricks.duckPartner'; }
      return 'explain.tricks.duck';
    }
    var cheapest = beaters.every(function (c) { return R.power(c, st) >= R.power(id, st); });
    return cheapest ? 'explain.tricks.winLow' : 'explain.tricks.winHigh';
  }

  function play(R, Z, st, seat, id) {
    var trick = st.trick, trump = R.trump(st), v = { who: nm(R, seat), card: cardWord(Z, id) };
    var facts = { seat: FACT_SEAT[seat], card: Z.cardName(id), led: !trick.length, legal: R.legal(st, seat).length, void: false, ducks: false, forced: false };
    var key;
    if (!trick.length) key = lead(R, st, seat, id);
    else {
      var ledSuit = R.suit(trick[0].id, st), mine = R.suit(id, st), hand = st.hands[seat];
      v.suit = R.suitName ? R.suitName(ledSuit) : suitWord(Z, ledSuit);   // a game whose trump is a suit of its own (Skat's jacks) names it
      var follows = hand.some(function (c) { return R.suit(c, st) === ledSuit; });
      if (follows) key = follow(R, Z, st, seat, id, v, facts);
      else {
        facts.void = true;
        if (trump >= 0 && mine === trump) key = 'explain.tricks.ruff';
        else if (R.partner && R.partner(seat, st) >= 0 && R.partner(seat, st) === winningNow(R, st).seat) { v.partner = nm(R, R.partner(seat, st)); key = 'explain.tricks.discardPartner'; }
        else key = 'explain.tricks.discard';
      }
    }
    return { text: T(key, v), facts: facts };
  }

  function trick(R, Z, st, tr) {
    var win = R.winner(tr, st), w = tr.filter(function (t) { return t.seat === win; })[0], trump = R.trump(st);
    var led = R.suit(tr[0].id, st), byTrump = trump >= 0 && R.suit(w.id, st) === trump && led !== trump;
    var key = byTrump ? 'explain.tricks.takenTrump' : 'explain.tricks.taken';
    return { text: T(key, { who: nm(R, win), card: cardWord(Z, w.id) }), facts: { winner: FACT_SEAT[win], trump: byTrump } };
  }

  // A bid or a call: the key is the game's own line (explain.tricks.bid.*), vars its figures.
  function bid(kind, vars) { return { text: T('explain.tricks.bid.' + kind, vars || {}) }; }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.tricks = { play: play, trick: trick, bid: bid };
})(typeof globalThis !== 'undefined' ? globalThis : window);
