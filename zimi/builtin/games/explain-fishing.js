/* ZimiGames: Watch and learn, the asking, taking and capturing games (Go Fish, Old Maid, Scopa, Koi-Koi). One sentence per ask,
   take or capture, from facts checked on the hands and the table: what the asker already holds, what another player was seen
   asking for, whether a taken card pairs with one in the taker's hand, and what a played card matches on the table.
   Our own code, GPL-3.0.

     ZimiExplain.fishing.goFish(C, st, seat, mv)  -> { text, facts }   mv = { target, rank }
     ZimiExplain.fishing.oldMaid(C, st, seat, idx) -> { text, facts }  idx = the card taken from the next holder's hand

   C = { name(seat), rank(r), cards(n), count(hand, rank), source(st) -> seat, rankOf(id), isQueen(id), cardName(id) } */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function goFish(C, st, seat, mv) {
    var seen = st.known[mv.target].indexOf(mv.rank) >= 0, mine = C.count(st.hands[seat], mv.rank);
    var v = { who: C.name(seat), target: C.name(mv.target), rank: C.rank(mv.rank), cards: C.cards(mine) };
    return { text: T(seen ? 'explain.fish.askSeen' : 'explain.fish.askMost', v), facts: { target: mv.target, rank: mv.rank, seen: seen, mine: mine } };
  }

  function oldMaid(C, st, seat, idx) {
    var from = C.source(st), card = st.hands[from][idx], rank = C.rankOf(card);
    var paired = st.hands[seat].some(function (c) { return C.rankOf(c) === rank; });
    var v = { who: C.name(seat), from: C.name(from), card: C.cardName(card) };
    var key = paired ? 'explain.maid.pair' : C.isQueen(card) ? 'explain.maid.queen' : 'explain.maid.keep';
    return { text: T(key, v), facts: { from: from, paired: paired, queen: C.isQueen(card) } };
  }

  // Scopa: the play `mv` ({ id, set }) and the state after it. A same-value card must be taken, else a sum, else the card stays down.
  // S = { name(seat), card(id), value(id), list(ids), isSette(id) }
  function scopa(S, st, seat, mv, next) {
    var v = { who: S.name(seat), card: S.card(mv.id), value: S.value(mv.id), taken: S.list(mv.set), n: mv.set.length }, key;
    if (!mv.set.length) key = 'explain.scopa.leave';
    else key = mv.set.length === 1 && S.value(mv.set[0]) === S.value(mv.id) ? 'explain.scopa.same' : 'explain.scopa.sum';
    var text = T(key, v), sette = mv.set.concat([mv.id]).some(S.isSette), clears = !!(next.lastPlay && next.lastPlay.scopa);
    if (sette) text += ' ' + T('explain.scopa.sette');
    if (clears) text += ' ' + T('explain.scopa.clear');
    return { text: text, facts: { seat: seat, captured: mv.set.length, scopa: clears, sette: sette } };
  }

  // Koi-Koi: a card played from the hand (mv = { id, target }) or turned from the deck (id = the top card), by what is on the table
  // of its month; then the choice to end the month or call koi-koi. K = { name(seat), card(id), month(id), matches(table, id) -> ids, list(ids) }
  function koiPlay(K, st, seat, id, target, fromDeck) {
    var m = K.matches(st.table, id), taken = m.length === 2 ? [target] : m;
    var v = { who: K.name(seat), card: K.card(id), month: K.month(id), taken: K.list(taken) }, key;
    if (!m.length) key = fromDeck ? 'explain.koi.drawLeave' : 'explain.koi.leave';
    else if (m.length === 3) key = 'explain.koi.takeAll';
    else if (m.length === 2) key = 'explain.koi.choose';
    else key = fromDeck ? 'explain.koi.drawTake' : 'explain.koi.take';
    return { text: T(key, v), facts: { seat: seat, matches: m.length, deck: !!fromDeck } };
  }
  // calls: koi-koi (play on); else shobu, ending the month. list = [{ name, pts }] the sets just made.
  function koiDecide(K, st, seat, calls, list) {
    var pts = list.reduce(function (n, y) { return n + y.pts; }, 0);
    var v = { who: K.name(seat), yaku: list.map(function (y) { return y.name + ' ' + y.pts; }).join(', '), points: pts, n: st.hands[seat].length };
    return { text: T(calls ? 'explain.koi.koi' : 'explain.koi.shobu', v), facts: { seat: seat, calls: calls, points: pts } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.fishing = { goFish: goFish, oldMaid: oldMaid, scopa: scopa, koiPlay: koiPlay, koiDecide: koiDecide };
})(typeof globalThis !== 'undefined' ? globalThis : window);
