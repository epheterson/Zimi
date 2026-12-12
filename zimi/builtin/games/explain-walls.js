/* ZimiGames: Watch and learn, Walls. One sentence for a move, from the shortest routes the board holds: the pawn reaches the far
   row, steps along its shortest route, goes sideways round a wall, or a wall lengthens the opponent's shortest route (or leaves
   it as it was). The sentence is picked by the same distances the computer plays by. Our own code, GPL-3.0.

     ZimiExplain.walls(E, pos, move, side) -> { text, facts }

   E is ZimiWallsEngine, pos the position before the move (left as it was), move the engine's move, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function wallsExplain(E, pos, mv, side) {
    var us = pos.turn, them = 1 - us, p = E.clone(pos), key, v = { side: side, sq: E.isWall(mv) ? '' : E.squareName(mv) };
    var mineBefore = E.distance(p, us), theirsBefore = E.distance(p, them);
    E.make(p, mv);
    var mine = E.distance(p, us), theirs = E.distance(p, them);
    v.mine = mine; v.theirs = theirs; v.was = theirsBefore; v.left = p.left[us];
    if (E.isWall(mv)) key = theirs > theirsBefore ? 'wall' : 'wallIdle';
    else if (p.win === us) key = 'win';
    else key = mine < mineBefore ? 'step' : 'side';
    return { text: T('explain.walls.' + key, v), facts: { kind: key, mine: mine, theirs: theirs } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.walls = wallsExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = wallsExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
