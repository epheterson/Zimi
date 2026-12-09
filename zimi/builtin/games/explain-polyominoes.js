/* ZimiGames: Watch and learn, Polyominoes. One sentence for a piece, from the corners the board holds: the first piece covers the
   start corner, a piece opens new corners for its own colour and takes corners from the opponent at once, only one of those, a
   large piece goes early while there is room, or the player must pass. The sentence is picked by counting corners before and
   after, the way the computer weighs a placement. Our own code, GPL-3.0.

     ZimiExplain.polyominoes(E, pos, move, side) -> { text, facts }

   E is ZimiPolyominoesEngine, pos the position before the move (left as it was), move the engine's move, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var BIG_PIECE = 5;

  function polyominoesExplain(E, pos, mv, side) {
    var us = pos.turn, them = 1 - us, key, v = { side: side };
    if (mv === E.PASS) return { text: T('explain.polyominoes.pass', v), facts: { kind: 'pass' } };
    var p = E.clone(pos), mineBefore = E.corners(p, us).length, theirsBefore = E.corners(p, them).length, piece = E.pieceOf(mv);
    E.make(p, mv);
    var mine = E.corners(p, us).length, theirs = E.corners(p, them).length;
    v.size = E.SIZE[piece]; v.mine = mine; v.theirs = theirs;
    if (!pos.placed[us]) key = 'first';
    else if (mine > mineBefore && theirs < theirsBefore) key = 'both';
    else if (mine > mineBefore) key = 'open';
    else if (theirs < theirsBefore) key = 'block';
    else key = v.size >= BIG_PIECE ? 'big' : 'plain';
    return { text: T('explain.polyominoes.' + key, v), facts: { kind: key, mine: mine, theirs: theirs } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.polyominoes = polyominoesExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = polyominoesExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
