/* ZimiGames: Watch and learn for Truco. One sentence per action: a card led or played (the middle card first, the best one when it
   must win, the weakest that beats the lead, the weakest when nothing does), an envido call with the count behind it, the answer
   to a call with what it settles, a truco call and its answer. The rules reach this file through G (the game's own functions), so
   the words and the play cannot disagree. Our own code, GPL-3.0.

     ZimiExplain.truco(G, st, seat, action) -> { text, facts }   action: { type, id? } as aiAct returns it

   G = { name(seat), card(id), power(id), pts(seat), word(index) -> 'truco' | 'retruco' | 'vale cuatro', chainValue(st, chain), mano } */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var THIN_COUNT = 23, THIN_HAND = 6;   // an envido count this low, or a hand this weak, that still calls is partly a bluff
  var other = function (seat) { return 1 - seat; };

  function card(G, st, seat, id) {
    var v = { who: G.name(seat), card: G.card(id) }, key, foe;
    if (st.trick.length) {
      foe = st.trick[0].id; v.foe = G.card(foe);
      key = G.power(id) > G.power(foe) ? 'beat' : G.power(id) === G.power(foe) ? 'tie' : 'lose';
    } else key = st.done.length === 0 && st.hands[seat].length === 3 ? 'leadMid' : 'leadBest';
    var text = T('explain.truco.' + key, v);
    if (st.trick.length) {   // the second card closes the trick
      var win = G.power(id) === G.power(foe) ? -1 : G.power(id) > G.power(foe) ? seat : other(seat);
      text += ' ' + (win < 0 ? T('explain.truco.trickTied') : T('explain.truco.trickTakes', { who: G.name(win) }));
    }
    return text;
  }

  function envidoCall(G, st, seat, type) {
    var pts = G.pts(seat), v = { who: G.name(seat), pts: pts, n: type === 'falta' ? G.faltaPoints(st) : type === 'real' ? 3 : 2 };
    return T('explain.truco.' + type, v) + (pts <= THIN_COUNT ? ' ' + T('explain.truco.thin') : '');
  }

  function envidoAnswer(G, st, seat, accept) {
    var c = st.call, by = c.by, v = { who: G.name(seat), pts: G.pts(seat) };
    if (accept) {
      var a = G.pts(0), b = G.pts(1), win = a === b ? st.mano : a > b ? 0 : 1;
      return T('explain.truco.quieroEnvido', { who: v.who, a: G.name(0), pa: a, b: G.name(1), pb: b, winner: G.name(win), n: G.chainValue(st, c.chain) });
    }
    var prior = c.chain.slice(0, -1);
    v.other = G.name(by); v.n = prior.length ? G.chainValue(st, prior) : 1;
    return T('explain.truco.noEnvido', v);
  }

  function trucoAnswer(G, st, seat, accept) {
    var v = { who: G.name(seat), other: G.name(other(seat)), n: accept ? st.call.level + 1 : st.call.level };
    return T(accept ? 'explain.truco.quieroTruco' : 'explain.truco.noTruco', v);
  }

  function trucoCall(G, st, seat) {
    var raise = st.call && st.call.kind === 'truco', index = raise ? st.call.level : st.truco.level;
    var text = T('explain.truco.truco', { who: G.name(seat), word: G.word(index), n: index + 2 });
    return text + (G.strength(st, seat) <= THIN_HAND ? ' ' + T('explain.truco.thin') : '');
  }

  function truco(G, st, seat, a) {
    var answering = st.call && st.ask === seat, text;
    if (a.type === 'play') text = card(G, st, seat, a.id);
    else if (a.type === 'envido' || a.type === 'real' || a.type === 'falta') text = envidoCall(G, st, seat, a.type);
    else if (a.type === 'truco') text = trucoCall(G, st, seat);
    else if (answering && st.call.kind === 'envido') text = envidoAnswer(G, st, seat, a.type === 'quiero');
    else text = trucoAnswer(G, st, seat, a.type === 'quiero');
    return { text: text, facts: { seat: seat, type: a.type } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.truco = truco;
  if (typeof module !== 'undefined' && module.exports) module.exports = { truco: truco };
})(typeof globalThis !== 'undefined' ? globalThis : window);
