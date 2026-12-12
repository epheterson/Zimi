/* ZimiGames: Watch and learn, the Royal Game of Ur. One sentence for the piece the computer moves after a throw, from what the
   move does: it takes an opponent's piece back to the start, brings a piece home, lands on a rosette (a free throw), enters a
   new piece, or advances one. The sentence is picked by the same facts the engine's legal moves carry. Our own code, GPL-3.0.

     ZimiExplain.ur(move, roll, side) -> { text, facts }

   move is one of the engine's legalMoves ({ from, to, capture, rosette, off }), roll the throw, side the player's name. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var START = 0;

  function urExplain(m, roll, side) {
    var key = m.capture ? 'capture' : m.off ? 'home' : m.rosette ? 'rosette' : m.from === START ? 'enter' : 'advance';
    return { text: T('explain.ur.' + key, { side: side, n: roll, from: m.from, to: m.to }), facts: { kind: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.ur = urExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = urExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
