/* ZimiGames: Watch and learn, Dots and Boxes. One sentence for a line, from what the board says: it closes a box (and
   goes again), it is safe (no box gets a third side), it hands boxes over because every line left does, or it hands
   them over on purpose because the end of the game comes out ahead. Our own code, GPL-3.0.

     ZimiExplain.dots(E, state, edge, where, side) -> { text, facts }

   E is DotsAndBoxesEngine (dotsandboxes.js), state the position before the line, where the line's name, side the player's. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  // A line is safe when no box it borders is left with three sides.
  function safe(E, s, e) { return !E.edgeBoxes(s.n, e).some(function (bx) { return E.sides(s, bx) === 2; }); }
  // How many boxes the other side takes straight away after a line that gives some.
  function given(E, s, e) {
    var t = E.play(s, e).state, n = 0, c;
    while ((c = E.takes(t)).length) { var r = E.play(t, c[0]); n += r.taken.length; t = r.state; }
    return n;
  }

  function dotsExplain(E, s, e, where, side) {
    var r = E.play(s, e), v = { side: side, where: where }, kind, n = r.taken.length;
    if (n) { kind = 'take'; v.boxes = T('explain.dots.boxes', { n: n }); }
    else if (safe(E, s, e)) kind = 'safe';
    else {
      n = given(E, s, e); v.boxes = T('explain.dots.boxes', { n: n });
      kind = E.legal(s).some(function (x) { return safe(E, s, x); }) ? 'sacrifice' : 'forced';
    }
    return { text: T('explain.dots.' + kind, v), facts: { kind: kind, boxes: n } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.dots = dotsExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = dotsExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
