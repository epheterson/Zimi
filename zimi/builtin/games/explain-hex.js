/* ZimiGames: Watch and learn, Hex. One sentence for a stone, from the shortest chains the board holds: it completes the
   chain and wins, it shortens the player's own chain and lengthens the opponent's at once, only one of those, or it opens
   in the middle. The sentence is picked by the same distances the computer plays by. Our own code, GPL-3.0.

     ZimiExplain.hex(E, board, n, player, idx, where, side) -> { text, facts }

   E is HexEngine (hex.js), board the position before the stone (0 empty, 1 red, 2 blue), n the side of the board, player 1 or 2,
   idx where the stone lands, where its name in the game's words, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function hexExplain(E, b, n, p, idx, where, side) {
    var q = 3 - p, after = Array.prototype.slice.call(b), stones = 0, i;
    for (i = 0; i < b.length; i++) if (b[i]) stones++;
    var mineBefore = E.dist(b, n, p), theirsBefore = E.dist(b, n, q);
    after[idx] = p;
    var mine = E.dist(after, n, p), theirs = E.dist(after, n, q), key;
    if (!mine) key = 'win';
    else if (!stones) key = 'first';
    else if (mine < mineBefore && theirs > theirsBefore) key = 'both';
    else if (mine < mineBefore) key = 'build';
    else if (theirs > theirsBefore) key = 'block';
    else key = 'plain';
    var v = { side: side, where: where, mine: T('explain.hex.stones', { n: mine }), theirs: T('explain.hex.stones', { n: theirs }) };
    return { text: T('explain.hex.' + key, v), facts: { kind: key, mine: mine, theirs: theirs } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.hex = hexExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = hexExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
