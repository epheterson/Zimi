/* ZimiGames: Watch and learn, the shedding games (Big Two, Tien Len, Durak and Cheat). One sentence per play and per pass, from
   facts checked on the hand: whether the table is open to a lead, which card the hand must open with, what the
   play beats, whether the player could have beaten the table and chose to wait, and whether the play empties the
   hand. Our own code, GPL-3.0.

     ZimiExplain.shedding.play(C, st, seat, ids)  -> { text, facts }   a combination played (or led)
     ZimiExplain.shedding.pass(C, st, seat)       -> { text, facts }   a pass

   C = { name(seat), classify(ids), describe(combo), legal(st, seat) -> combos, opening() -> card id, cardName(id) } */
(function (root) {
  'use strict';
  var FACT_SEAT = ['South', 'West', 'North', 'East'];
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function play(C, st, seat, ids) {
    var combo = C.classify(ids), what = C.describe(combo), v = { who: C.name(seat), what: what }, hand = st.hands[seat], key;
    var facts = { seat: FACT_SEAT[seat], what: what, led: !st.top, out: ids.length === hand.length };
    if (facts.out) key = 'explain.climbing.out';
    else if (st.opening) { v.card = C.cardName(C.opening()); key = 'explain.climbing.opening'; }
    else if (!st.top) key = ids.length > 1 ? 'explain.climbing.leadGroup' : 'explain.climbing.leadSingle';
    else { v.top = C.describe(st.top.combo); v.owner = C.name(st.top.seat); key = 'explain.climbing.beat'; }
    return { text: T(key, v), facts: facts };
  }

  function pass(C, st, seat) {
    var v = { who: C.name(seat), top: C.describe(st.top.combo), owner: C.name(st.top.seat) }, could = C.legal(st, seat).length > 0;
    return { text: T(could ? 'explain.climbing.passKeep' : 'explain.climbing.passCant', v), facts: { seat: FACT_SEAT[seat], could: could } };
  }

  // Durak: the move the computer made, read off the state after it (st.last: seat, act, id). D = { name(seat), cardName(id), isTrump(st, id) }.
  function durak(D, st, next) {
    var l = next.last, v = { who: D.name(l.seat), card: l.id === undefined ? '' : D.cardName(l.id) }, key;
    var open = st.table.filter(function (p) { return p.d === null; }), target = open.length ? D.cardName(open[open.length - 1].a) : '';
    v.target = target;
    if (l.act === 'attack') key = D.isTrump(st, l.id) ? 'explain.durak.attackTrump' : 'explain.durak.attack';
    else if (l.act === 'throw') key = 'explain.durak.throw';
    else if (l.act === 'defend') key = D.isTrump(st, l.id) ? 'explain.durak.defendTrump' : 'explain.durak.defend';
    else if (l.act === 'take') key = 'explain.durak.take';
    else key = 'explain.durak.done';
    return { text: T(key, v), facts: { seat: FACT_SEAT[l.seat], act: l.act } };
  }
  // The bout over: the table goes to the discard, or to the defender who could not beat it.
  function durakBout(D, st) { return { text: T(st.taken ? 'explain.durak.clearTaken' : 'explain.durak.clearBeaten', { who: D.name(st.defender) }) }; }

  // Cheat: a play (the seat to move puts `ids` down, saying the rank due) or a call decision (callers[0] calls the last play or lets it go).
  // K = { name(seat), rank(r), rankOf(id), count(hand, rank), wasTrue(last), maxPlay }; both read facts off the state, so the sentence is true of the step.
  function cheatPlay(K, st, ids) {
    var seat = st.turn, hand = st.hands[seat], r = st.claim, key;
    var real = ids.filter(function (c) { return K.rankOf(c) === r; }).length, v = { who: K.name(seat), count: ids.length, rank: K.rank(r) };
    if (ids.length === hand.length) key = 'explain.cheat.last';
    else if (!real) key = 'explain.cheat.bluff';
    else key = real === ids.length ? 'explain.cheat.playTrue' : 'explain.cheat.playExtra';
    return { text: T(key, v), facts: { seat: FACT_SEAT[seat], honest: real === ids.length } };
  }
  function cheatCall(K, st, calls) {
    var l = st.last, who = st.callers[0], mine = K.count(st.hands[who], l.rank), lying = !K.wasTrue(l);
    var v = { who: K.name(who), liar: K.name(l.seat), rank: K.rank(l.rank), count: l.count, mine: mine, pile: K.plural(st.pile.length) };
    if (!calls) return { text: T('explain.cheat.letGo', v), facts: { seat: FACT_SEAT[who], calls: false } };
    var why = mine + l.count > K.maxPlay ? 'explain.cheat.callImpossible' : st.hands[l.seat].length === 0 ? 'explain.cheat.callOut' : 'explain.cheat.callOdds';
    return { text: T(why, v) + ' ' + T(lying ? 'explain.cheat.callBluff' : 'explain.cheat.callTrue', v), facts: { seat: FACT_SEAT[who], calls: true, lying: lying } };
  }

  // Crazy Eights: what the computer did with `mv` ({ id, suit } to play, null to draw or pass) against the top card and the suit in force.
  // C = { name(seat), cardName(id), suitName(suit), isEight(id), top(st) -> card id }.
  function crazy(C, st, seat, mv, canDraw) {
    var v = { who: C.name(seat), top: C.cardName(C.top(st)), suit: C.suitName(st.suit), n: st.hands[seat].length }, key;
    if (!mv) key = canDraw ? 'explain.crazy.draw' : 'explain.crazy.pass';
    else {
      v.card = C.cardName(mv.id); v.called = C.suitName(mv.suit);
      if (st.hands[seat].length === 1) key = 'explain.crazy.out';
      else if (C.isEight(mv.id)) key = 'explain.crazy.eight';
      else key = Z().suit(mv.id) === st.suit ? 'explain.crazy.matchSuit' : 'explain.crazy.matchRank';
    }
    if (key === 'explain.crazy.draw') v.n++;
    return { text: T(key, v), facts: { seat: FACT_SEAT[seat], plays: !!mv } };
  }
  var Z = function () { return root.ZimiCards; };

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.shedding = { play: play, pass: pass, durak: durak, durakBout: durakBout, cheatPlay: cheatPlay, cheatCall: cheatCall, crazy: crazy };
})(typeof globalThis !== 'undefined' ? globalThis : window);
