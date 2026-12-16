/* ZimiGames: Watch and learn, Carrom. One sentence for the shot the computer is about to take, from what the shot does:
   the engine plays it out on a copy of the board (the physics is deterministic, so the real shot goes the same way) and the
   rules of the turn say what that means: a foul, the queen down or covered, coins pocketed, the other side's coin gifted,
   or nothing falling. Our own code, GPL-3.0.

     ZimiExplain.carrom(E, game, player, shot, name) -> { text, facts }

   E is ZimiCarromEngine(), game the board before the shot, shot { x, angle, speed } as chooseShot returns it. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  // What the turn's notes (the engine's own words: 'striker', 'queen down', 'own 2'...) come to.
  function digest(notes) {
    var d = { own: 0, theirs: 0 };
    notes.forEach(function (n) {
      var m = n.match(/^(own|theirs) (\d+)$/);
      if (m) d[m[1]] = +m[2]; else d[n.replace(/ /g, '_')] = true;
    });
    return d;
  }

  function carromExplain(E, game, p, shot, name) {
    var sim = E.cloneGame(game);
    E.placeStriker(sim, shot.x, p); E.shoot(sim, shot.angle, shot.speed);
    var d = digest(E.settle(sim, E.run(sim)).notes), key;
    if (d.striker) key = 'foul';
    else if (d.queen_covered) key = 'queencover';
    else if (d.queen_down) key = 'queen';
    else if (d.queen_back) key = 'queenback';
    else if (d.own > 1) key = 'double';
    else if (d.own) key = 'pocket';
    else if (d.theirs) key = 'gift';
    else key = 'quiet';
    return { text: T('explain.carrom.' + key, { name: name }), facts: { kind: key, own: d.own, theirs: d.theirs } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.carrom = carromExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = carromExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
