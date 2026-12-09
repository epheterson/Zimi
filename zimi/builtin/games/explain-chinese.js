/* ZimiGames: Watch and learn, Chinese Checkers. One sentence for the marble the computer moves, from the facts of the move
   itself: it enters the goal camp, shuffles deeper inside it, chains several jumps, jumps once, brings up the marble
   furthest behind, steps towards the goal, or shifts sideways. Our own code, GPL-3.0.

     ZimiExplain.chinese(E, st, seat, move, name) -> { text, facts }

   E is ChineseCheckersEngine, st the table before the move, move one of allMoves ({ from, to, path }). */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function chineseExplain(E, st, seat, mv, name) {
    var goal = E.goalOf(st, seat), apex = E.CELLS[E.APEX[goal]], cells = E.CELLS;
    function away(i) { return E.hexDistance(cells[i], apex); }
    var inGoal = function (i) { return cells[i].camp === goal; };
    var gain = away(mv.from) - away(mv.to), jumps = mv.path.length - 1, key;
    var rearmost = E.marblesOf(st, seat).every(function (i) { return away(i) <= away(mv.from); });
    if (inGoal(mv.to) && !inGoal(mv.from)) key = 'enter';
    else if (inGoal(mv.from) && inGoal(mv.to)) key = 'deeper';
    else if (E.hexDistance(cells[mv.from], cells[mv.to]) > 1 && jumps >= 2) key = 'chain';
    else if (E.hexDistance(cells[mv.from], cells[mv.to]) > 1) key = 'jump';
    else if (rearmost) key = 'rear';
    else key = gain > 0 ? 'step' : 'side';
    return { text: T('explain.chinese.' + key, { name: name, n: jumps, gain: gain }), facts: { kind: key, gain: gain } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.chinese = chineseExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = chineseExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
