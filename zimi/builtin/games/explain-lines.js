/* ZimiGames: Watch and learn, the games of lines (Gomoku, Four in a Row, Tic-Tac-Toe). One sentence for a stone,
   from what the board says: whether it wins, stops the opponent winning, makes a line one short of winning,
   stops one of theirs, extends one of its own, or opens in the middle. The sentence is picked by the same checks
   that name it, so the words cannot disagree with the play. Our own code, GPL-3.0.

     ZimiExplain.lines(cfg, board, player, idx, where, side) -> { text, facts }

   cfg is { w, h, win } (width, height, the length that wins), board the position before the stone (0 empty, 1 and 2
   the players), player 1 or 2, idx where the stone lands, where its name in the game's words, side the player's name. */
(function (root) {
  'use strict';
  var DIRS = [[0, 1], [1, 0], [1, 1], [1, -1]];
  var SMALLEST_RUN = 2;

  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  // The longest run of one colour through idx, over the four directions.
  function longestRun(cfg, b, idx) {
    var p = b[idx], r0 = (idx / cfg.w) | 0, c0 = idx % cfg.w, best = 1;
    if (!p) return 0;
    DIRS.forEach(function (d) {
      var n = 1, r = r0 + d[0], c = c0 + d[1];
      while (r >= 0 && r < cfg.h && c >= 0 && c < cfg.w && b[r * cfg.w + c] === p) { n++; r += d[0]; c += d[1]; }
      r = r0 - d[0]; c = c0 - d[1];
      while (r >= 0 && r < cfg.h && c >= 0 && c < cfg.w && b[r * cfg.w + c] === p) { n++; r -= d[0]; c -= d[1]; }
      if (n > best) best = n;
    });
    return best;
  }
  function with_(b, idx, p) { var nb = Array.prototype.slice.call(b); nb[idx] = p; return nb; }

  function linesExplain(cfg, b, p, idx, where, side) {
    var q = 3 - p, mine = longestRun(cfg, with_(b, idx, p), idx), theirs = longestRun(cfg, with_(b, idx, q), idx);
    var stones = 0, i;
    for (i = 0; i < b.length; i++) if (b[i]) stones++;
    var v = { side: side, where: where, run: mine, foe: theirs }, key, wins = mine >= cfg.win;
    if (wins) key = 'win';
    else if (theirs >= cfg.win) key = 'blockWin';
    else if (mine === cfg.win - 1) key = 'threat';
    else if (theirs === cfg.win - 1) key = 'blockRun';
    else if (mine >= SMALLEST_RUN + (cfg.win > 4 ? 1 : 0)) key = 'extend';
    else if (theirs >= SMALLEST_RUN + (cfg.win > 4 ? 1 : 0)) key = 'blockSmall';
    else if (!stones) key = 'first';
    else key = 'plain';
    var facts = { kind: key, run: mine, foe: theirs, wins: wins };
    return { text: T('explain.lines.' + key, v), facts: facts };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.lines = linesExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = linesExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
