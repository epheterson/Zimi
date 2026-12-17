/* ZimiGames: Watch and learn, Go Problems. One sentence for each move of a problem's proved solution, from the facts of the
   move: whose it is, whether it opens the solution (the key point), whether it captures, whether White passes, and what
   the solver has proved about it (whatever White does, the group cannot make two eyes, or can). Our own code, GPL-3.0.

     ZimiExplain.tsumego({ black, sq, pass, captured, first, kind }) -> { text, facts }

   black: the move is Black's; sq: the point's name; pass: the move is a pass; captured: stones came off the board; first:
   the opening move; kind: 'kill' or 'live', the problem's goal. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function tsumegoExplain(m) {
    var key;
    if (!m.black) key = m.pass ? 'white.pass' : m.captured ? 'white.capture' : 'white.reply';
    else if (m.first) key = 'black.first.' + m.kind;
    else key = m.captured ? 'black.capture' : 'black.next.' + m.kind;
    return { text: T('explain.tsumego.' + key, { sq: m.sq }), facts: { kind: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.tsumego = tsumegoExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = tsumegoExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
