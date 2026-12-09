/* ZimiGames: Watch and learn, Nine Men's Morris. One sentence for a turn, from what the board says: it closes a mill (and
   takes a man), it plugs the point where the opponent was about to close one, it lines up two men with the third point
   empty, or it is an ordinary placing, slide or flight. The sentence is picked by the same checks that name it. Our own
   code, GPL-3.0.

     ZimiExplain.morris(E, state, move, name, side) -> { text, facts }

   E is MorrisEngine (morris.js), state the position before the turn, move { from (-1 when placed), to, rem (-1 when none) },
   name a function from a point to its name in the game's words, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  // Lines through `to` whose other two points hold: both the opponent's (block), or one of ours and one empty (two).
  function linesThrough(E, board, to, mine, theirs) {
    var block = false, two = false;
    E.MILLS.forEach(function (m) {
      if (m.indexOf(to) < 0) return;
      var others = m.filter(function (i) { return i !== to; }), vals = others.map(function (i) { return board[i]; });
      if (vals[0] === theirs && vals[1] === theirs) block = true;
      else if ((vals[0] === mine && !vals[1]) || (vals[1] === mine && !vals[0])) two = true;
    });
    return { block: block, two: two };
  }

  function morrisExplain(E, s, mv, name, side) {
    var p = s.turn, phase = E.phase(s, p), moving = mv.from >= 0;
    var pt = E.partial(s, mv.from, mv.to), lines = linesThrough(E, pt.state.board, mv.to, p + 1, 2 - p);
    var v = { side: side, where: name(mv.to), from: moving ? name(mv.from) : '', rem: mv.rem >= 0 ? name(mv.rem) : '' }, key;
    if (mv.rem >= 0) key = phase === 'place' ? 'millPlace' : phase === 'fly' ? 'millFly' : 'millSlide';
    else if (lines.block) key = moving ? 'blockSlide' : 'blockPlace';
    else if (lines.two) key = moving ? 'twoSlide' : 'twoPlace';
    else key = phase === 'place' ? 'place' : phase === 'fly' ? 'fly' : 'slide';
    return { text: T('explain.morris.' + key, v), facts: { kind: key, takes: mv.rem >= 0 } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.morris = morrisExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = morrisExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
