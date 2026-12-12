/* ZimiGames: Watch and learn, Fourfold. One sentence for a turn (the piece it places and the piece it hands over), from what the
   board says after it: the placement completes a line that shares a trait and wins, the board is full, the opening gift, or the
   piece handed over cannot finish any line (or every piece left could, so it hands one over anyway). The sentence is picked by the
   same checks the computer plays by. Our own code, GPL-3.0.

     ZimiExplain.fourfold(E, pos, move, hx) -> { text, facts }

   E is ZimiFourfoldEngine, pos the position before the move (left as it was), hx = { side, piece(n), trait(t, v) }: the player's
   name, a piece's name in the game's words, a trait's word. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var SIDE = 4;

  function fourfoldExplain(E, pos, mv, hx) {
    var p = E.clone(pos), v = { side: hx.side }, key, s, g;
    if (E.isOpening(mv)) return { text: T('explain.fourfold.open', { side: hx.side, give: hx.piece(E.giveOf(mv)) }), facts: { kind: 'open' } };
    s = E.squareOf(mv); g = E.giveOf(mv);
    v.piece = hx.piece(pos.given); v.row = ((s / SIDE) | 0) + 1; v.col = (s % SIDE) + 1; v.give = g >= 0 ? hx.piece(g) : '';
    E.make(p, mv);
    if (p.win === pos.turn) {
      var line = E.winningLine(p), shared = E.sharedTraits(p, line)[0];
      v.trait = hx.trait(shared[0], shared[1]);
      key = 'win';
    } else if (g < 0) key = 'full';
    else key = E.empties(p).some(function (e) { return E.wins(p, e, g); }) ? 'forced' : 'safe';
    return { text: T('explain.fourfold.' + key, v), facts: { kind: key } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.fourfold = fourfoldExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = fourfoldExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
