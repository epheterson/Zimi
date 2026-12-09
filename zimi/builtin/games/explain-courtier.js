/* ZimiGames: Watch and learn for Courtier. The computer's own choice (CourtierEngine.aiMove) is worded from the hand it holds, the
   card it plays and what that card does, so the sentence and the play cannot disagree:

     ZimiExplain.courtier.move(Engine, g, m, ev, hx) -> string    g = the table before the play, m = aiMove's choice,
                                                                  ev = the event of that play (on a copy of the table),
                                                                  hx = { nm(seat), rankName(rank), outcome(ev) }
     ZimiExplain.courtier.round(g, hx)               -> string    how the round that just ended was won

   Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var DOWAGER = 7;

  function move(Engine, g, m, ev, hx) {
    var me = g.turn, hand = g.players[me].hand, card = hand[m.idx], kept = hand[1 - m.idx], name = hx.nm(me);
    var vars = { name: name, card: hx.rankName(card), kept: hx.rankName(kept), other: hx.rankName(kept), guess: m.guess ? hx.rankName(m.guess) : '', target: ev.target >= 0 ? hx.nm(ev.target) : '' };
    var key;
    if (Engine.needsTarget(card) && ev.target < 0) key = 'none';
    else if (card === DOWAGER) key = Engine.forcedIndex(hand) === m.idx ? 'r7f' : 'r7';
    else if (ev.target === me) key = 'r' + card + 'self';
    else key = 'r' + card;
    var parts = [T('explain.courtier.holds', { name: name, a: hx.rankName(hand[0]), b: hx.rankName(hand[1]) }), T('explain.courtier.' + key, vars)];
    if (ev.peek) parts.push(T('explain.courtier.peek', { target: vars.target, card: hx.rankName(ev.peek) }));
    var out = key === 'none' || key === 'r4' ? '' : hx.outcome(ev);   // those two sentences already say what happened
    if (out) parts.push(out);
    return parts.join(' ');
  }

  function round(g, hx) {
    var re = g.roundEnd, names = re.winners.map(hx.nm).join(', ');
    if (re.why === 'last') return T('explain.courtier.roundLast', { name: names });
    if (re.winners.length > 1) return T('explain.courtier.roundTie', { names: names });
    return T('explain.courtier.roundDeck', { name: names, card: hx.rankName(re.hands[re.winners[0]][0]) });
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.courtier = { move: move, round: round };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.courtier;
})(typeof globalThis !== 'undefined' ? globalThis : this);
