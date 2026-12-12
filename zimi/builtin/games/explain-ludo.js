/* ZimiGames: Watch and learn, Ludo. One sentence for the token the computer moves after a throw, from the same facts the
   engine's move scoring weighs: it captures, reaches home, leaves the yard on a six, enters the home column, runs from a
   token that could capture it, lands on a safe square, or simply advances. Our own code, GPL-3.0.

     ZimiExplain.ludo(E, st, seat, move, die, name, captured) -> { text, facts }

   E is LudoEngine, st the table before the move, move one of legalMoves, name the colour's name, captured the names of
   the colours whose tokens it sends back. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function ludoExplain(E, st, seat, mv, die, name, captured) {
    var color = st.seats[seat], key;
    function threatenedAt(p) { return p >= 0 && p <= E.LAST_RING && E.threatened(st, seat, E.ringIndex(color, p)); }
    if (mv.captures.length) key = 'capture';
    else if (mv.to === E.HOME) key = 'home';
    else if (mv.exits) key = 'exit';
    else if (mv.to >= E.HOME_COLUMN) key = 'column';
    else if (threatenedAt(mv.from) && !threatenedAt(mv.to)) key = 'escape';
    else if (mv.to <= E.LAST_RING && E.isSafeSquare(E.ringIndex(color, mv.to))) key = 'safe';
    else key = 'advance';
    return { text: T('explain.ludo.' + key, { name: name, n: die, list: (captured || []).join(', ') }), facts: { kind: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.ludo = ludoExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = ludoExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
