/* ZimiGames: Watch and learn, Hnefatafl. One sentence for a move, from what the board says after it: the king reaches a corner,
   the king is taken, a man is taken, the king gets two open lines (a fork) or one line to a corner, the attackers shut the king's
   line, or it is an ordinary move. The sentence is picked by the same checks that name it. Our own code, GPL-3.0.

     ZimiExplain.hnefatafl(E, pos, move, side) -> { text, facts }

   E is ZimiHnefataflEngine, pos the position before the move (left as it was), move the engine's move, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function hnefataflExplain(E, pos, mv, side) {
    var moverIsAtt = pos.turn === E.ATT, movedKing = pos.sq[E.from(mv)] === E.KING;
    var before = E.kingLines(pos.sq), p = E.clone(pos), key, caps;
    E.make(p, mv);
    caps = E.lastCaptures(p).length;
    var st = E.status(p), after = E.kingLines(p.sq);
    var v = { side: side, move: E.notation(pos, mv), n: caps };
    if (st.over && st.result === 'corner') key = 'corner';
    else if (st.over && st.result === 'king taken') key = 'kingTaken';
    else if (st.over && st.result === 'ringed') key = 'ringed';
    else if (caps) key = moverIsAtt ? 'takeDef' : 'takeAtt';
    else if (!moverIsAtt && after.corners >= 2) key = 'fork';
    else if (!moverIsAtt && after.corners === 1) key = 'line';
    else if (moverIsAtt && before.corners > 0 && !after.corners) key = 'shut';
    else if (movedKing) key = 'king';
    else key = moverIsAtt ? 'attack' : 'defend';
    return { text: T('explain.hnefatafl.' + key, v), facts: { kind: key, takes: caps } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.hnefatafl = hnefataflExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = hnefataflExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
