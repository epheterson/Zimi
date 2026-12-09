/* ZimiGames: Watch and learn, Fleet. One sentence for the square the computer fires at, from what its aim can see: the
   grid of earlier shots and the ships still afloat. With nothing known it fires near the middle; with a hit standing it
   works beside it, or along the line two hits make; otherwise it fires where the most remaining ships could still lie.
   Our own code, GPL-3.0.

     ZimiExplain.fleet(E, shots, lens, pick, name) -> { text, facts }

   E is FleetEngine, shots the grid of what has been fired (unknown, miss, hit, sunk), lens the lengths still afloat, pick
   the [x, y] chosen by the engine's aim. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function fleetExplain(E, shots, lens, pick, name) {
    var hits = 0, fired = 0;
    shots.forEach(function (row) { row.forEach(function (v) { if (v !== E.UNKNOWN) fired++; if (v === E.HIT) hits++; }); });
    var key = !fired ? 'open' : hits > 1 ? 'line' : hits ? 'finish' : 'hunt';
    var cell = String.fromCharCode(65 + pick[0]) + (pick[1] + 1);
    return { text: T('explain.fleet.' + key, { name: name, cell: cell, n: lens.length, hits: hits }), facts: { kind: key, cell: cell } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.fleet = fleetExplain;
  if (typeof module !== 'undefined' && module.exports) module.exports = fleetExplain;
})(typeof globalThis !== 'undefined' ? globalThis : this);
