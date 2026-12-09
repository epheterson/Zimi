/* ZimiGames: Watch and learn, Sokoban. A level's known solution cut into pieces, each a walk to a crate and the pushes of
   that crate in one direction, with one sentence for each piece from what the pushes do: a crate reaches a ring, leaves
   one (to make room), or is moved on. The sentence is picked from the states before and after the piece, by the engine.
   Our own code, GPL-3.0.

     ZimiExplain.sokobanPieces(E, st, seq) -> [ { moves, dir, walked, pushed } ]   moves in order, as 'u' 'd' 'l' 'r'
     ZimiExplain.sokoban(E, st, piece)     -> { text, after, facts }               after: the state once the piece is played

   E is ZimiSokoban (the engine), st the position, seq the solution string (lower case walks, upper case pushes). */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function play(E, st, moves) {
    moves.forEach(function (d) { st = E.move(st, d); });
    return st;
  }
  function onRings(st) { var n = 0; for (var i = 0; i < st.box.length; i++) if (st.box[i] && st.goal[i]) n++; return n; }

  function pieces(E, st, seq) {
    var out = [], cur = null, i, d, lower, next;
    for (i = 0; i < seq.length; i++) {
      d = seq.charAt(i); lower = d.toLowerCase();
      next = E.move(st, lower);
      if (!next) break;
      var pushed = !!next.pushed;
      if (pushed && cur && cur.pushed && cur.dir === lower) { cur.moves.push(lower); cur.pushed++; }
      else {
        if (cur && cur.pushed) { out.push(cur); cur = null; }
        if (!cur) cur = { moves: [], dir: lower, walked: 0, pushed: 0 };
        cur.moves.push(lower);
        if (pushed) { cur.pushed = 1; cur.dir = lower; } else cur.walked++;
      }
      st = next;
    }
    if (cur) out.push(cur);
    return out;
  }

  function sokobanExplain(E, st, piece) {
    var after = play(E, st, piece.moves), was = onRings(st), now = onRings(after);
    var how = now > was ? 'ring' : now < was ? 'off' : 'on';
    var key = (piece.walked ? 'walk.' : 'push.') + how;
    return { text: T('explain.sokoban.' + key, { dir: T('explain.sokoban.dir.' + piece.dir) }), after: after, facts: { kind: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.sokoban = sokobanExplain;
  root.ZimiExplain.sokobanPieces = pieces;
  if (typeof module !== 'undefined' && module.exports) module.exports = sokobanExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
