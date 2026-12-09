/* ZimiGames: Watch and learn for the children's games. Each function words a turn from the same facts the game plays it with, so the
   sentence and the play cannot disagree:

     ZimiExplain.kids.snakes(E, from, face, again, name) -> text      one roll of Snakes and Ladders: where it lands and what that does
     ZimiExplain.kids.trail(E, from, card, name, color) -> text       one card of Color Trail: the square it reaches and any bridge
     ZimiExplain.kids.who(E, g, who, move, featureName) -> text       one turn of Who Is It: the question and how it splits the faces, or the guess
     ZimiExplain.kids.echo(seq, padName, slip) -> text                one round of Echo: the pads in order, and whether the player repeats them

   E is the game's engine. Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function snakes(E, from, face, again, name) {
    var r = E.step(from, face, { again: again }), key, v = { name: name, n: face, from: from, land: r.landed, to: r.to, need: E.LAST - from };
    if (!r.moved) key = 'stay';
    else if (r.won) key = 'win';
    else if (r.jump) key = r.jump;
    else key = from ? 'plain' : 'enter';
    return T('explain.sl.' + key, v) + (r.again ? ' ' + T('explain.sl.again') : '');
  }

  // A card moves the token to the next square of its colour (a double card: the one after), and a bridge at that square carries it on.
  function trail(E, from, card, name, color) {
    var r = E.move(from, card), v = { name: name, color: color, landed: r.landed, to: r.to };
    if (r.landed >= E.LAST) return T('explain.ct.end', v);
    return T(card.count === 2 ? 'explain.ct.two' : 'explain.ct.one', v) + (r.bridge ? ' ' + T('explain.ct.bridge', v) : '');
  }

  // A question divides the faces still in play, and the answer keeps one side; a guess is made when few are left.
  function who(E, g, side, move, featureName) {
    var cands = g.cands[side], v = { who: T('explain.wi.side.' + side), left: cands.length };
    if (move.kind === 'guess') {
      v.n = move.index + 1;
      if (cands.length === 1) return T('explain.wi.last', v);
      return T(g.secret[side] === move.index ? 'explain.wi.right' : 'explain.wi.wrong', v);
    }
    var d = E.divide(g, cands, move.id), yes = E.has(g.faces[g.secret[side]], move.id);
    v.feature = featureName(move.id); v.yes = d.yes; v.no = d.no; v.rest = yes ? d.yes : d.no; v.out = yes ? d.no : d.yes;
    return T(yes ? 'explain.wi.askYes' : 'explain.wi.askNo', v);
  }

  // The pads of a round in the order they light; slip = { pad, want } when the player taps the wrong one.
  function echo(seq, padName, slip) {
    var v = { n: seq.length, pads: seq.map(padName).join(', ') };
    if (!slip) return T('explain.ec.round', v);
    v.wrong = padName(slip.pad); v.want = padName(slip.want);
    return T('explain.ec.slip', v);
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.kids = { snakes: snakes, trail: trail, who: who, echo: echo };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.kids;
})(typeof globalThis !== 'undefined' ? globalThis : this);
