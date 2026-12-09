/* ZimiGames: Watch and learn for the dice games. Each function picks the play with the game's own computer player and words it
   from the same facts, so the sentence and the play cannot disagree:

     ZimiExplain.dice.yachtHold(E, g)           -> { hold, all, text }   which dice to keep and why (all: nothing left to roll)
     ZimiExplain.dice.yachtScore(E, g, label)   -> { cat, text }         which row the roll goes in and why
     ZimiExplain.dice.pig(E, g, name)           -> { act, text }         'roll' or 'hold', and why
     ZimiExplain.dice.boxRoll(E, g) / boxShut(E, g) -> text / { tiles, text }
     ZimiExplain.dice.tenkRoll(E, g, name) / tenkPlan(E, g, name) -> text / { idx, bank, text }
     ZimiExplain.dice.liars(E, g, move, name, bidText) -> text            a bid or a call, with the odds behind it

   E is the game's engine (YachtEngine, PigEngine, ShutTheBoxEngine, TenThousandEngine); label turns a row id into its name.
   Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var HARD = 'hard', PERCENT = 100;
  var PIG_FINISH_RANGE = 25;   // inside this many points of the goal Pig's computer holds only once the total reaches it (mirrors pig.js)

  function sorted(a) { return a.slice().sort(function (x, y) { return x - y; }); }
  function run(v) { for (var i = 1; i < v.length; i++) if (v[i] !== v[i - 1] + 1) return false; return v.length >= 3; }

  function yachtHold(E, g) {
    var open = E.openCats(g.players[g.turn].card), hold = E.bestHold(g.dice, open), kept = [], i;
    for (i = 0; i < E.DICE; i++) if (hold[i]) kept.push(g.dice[i]);
    var all = kept.length === E.DICE, v = sorted(kept), key;
    var distinct = v.filter(function (x, k) { return v.indexOf(x) === k; });
    var counts = distinct.map(function (x) { return v.filter(function (y) { return y === x; }).length; });
    if (!kept.length) key = 'again';
    else if (all) key = 'stay';
    else if (distinct.length === 2 && counts.every(function (n) { return n >= 2; })) key = 'house';
    else if (run(v) && distinct.length === v.length) key = 'run';
    else key = counts.some(function (n) { return n >= 2; }) ? 'same' : 'high';
    return { hold: hold, all: all, text: T('explain.yacht.' + key, { kept: v.join(', '), m: E.DICE - kept.length }) };
  }

  function yachtScore(E, g, label) {
    var cat = E.bestRow(g.dice, E.openCats(g.players[g.turn].card)), n = E.score(cat, g.dice), key;
    var upper = E.CATS.some(function (k) { return k.id === cat && k.face; });
    if (cat === 'yacht' && n) key = 'yacht';
    else if (!n) key = 'zero';
    else if (cat === 'little' || cat === 'big') key = 'straight';
    else key = upper ? 'upper' : 'lower';
    return { cat: cat, text: T('explain.yacht.' + key, { n: n, row: label(cat), at: E.BONUS_AT, bonus: E.BONUS }) };
  }

  // Pig: the engine's own decide() picks; the sentence names the rule that fired.
  function pig(E, g, name) {
    var act = E.decide(g, HARD), me = g.scores[g.turn], them = g.scores[E.other(g.turn)], need = g.goal - me, key;
    if (g.pot <= 0) key = 'first';
    else if (act === 'roll') key = 'roll';
    else if (need <= PIG_FINISH_RANGE) key = 'near';
    else key = them >= me && them >= 75 ? 'danger' : 'bank';
    return { act: act, text: T('explain.pig.' + key, { name: name, pot: g.pot, need: need, goal: g.goal }) };
  }

  function boxRoll(E, g) { return T('explain.box.roll', { n: E.diceFor(g.open), open: E.tilesOf(g.open).join(' ') }); }
  function boxShut(E, g) {
    var tiles = E.aiMove(g, HARD), total = E.total(g);
    return { tiles: tiles, text: T('explain.box.' + (tiles.length === 1 ? 'one' : 'many'), { total: total, nums: tiles.join(' + ') }) };
  }

  // Ten Thousand: how many of the dice still to roll would score nothing, as a whole percent.
  function deadPct(E, k) { return Math.round(PERCENT * E.oddsTable()[k].dead); }
  function freeCount(E, g) { var n = E.free(g).length; return n || E.DICE; }
  function tenkRoll(E, g, name) {
    var hot = !E.free(g).length;
    return T(hot ? 'explain.tenk.hot' : 'explain.tenk.roll', { name: name, n: freeCount(E, g), pot: g.pot });
  }
  function tenkPlan(E, g, name) {
    var p = E.plan(g, HARD), got = E.pickScore(g, p.idx), pot = g.pot + got, left = E.free(g).length - p.idx.length, key;
    var dice = sorted(p.idx.map(function (i) { return g.dice[i]; })).join(', ');
    if (p.bank) key = 'bank';
    else key = left === 0 ? 'all' : 'take';
    return { idx: p.idx, bank: p.bank, text: T('explain.tenk.' + key, { name: name, dice: dice, n: got, pot: pot, k: left, pct: deadPct(E, left || E.DICE) }) };
  }

  // Liar's Dice: m is the computer's move ({type:'bid', q, f} or {type:'challenge'}); the odds are the engine's own chance(), from the dice
  // the player holds and the count on the table. A bid under 40% is a bluff, the same line the engine draws.
  var BLUFF_BELOW = 40;
  function liars(E, g, m, name, bidText) {
    var mine = g.players[g.turn].dice, total = E.totalDice(g), unknown = total - mine.length, b = m.type === 'challenge' ? g.bid : m, key;
    var own = E.countFace(mine, b.f), pct = Math.round(PERCENT * E.chance(mine, total, b.q, b.f));
    if (m.type === 'challenge') key = 'call';
    else if (pct < BLUFF_BELOW) key = 'bluff';
    else key = g.bid ? 'raise' : 'open';
    return T('explain.liars.' + key, { name: name, bid: bidText(b), own: own, need: Math.max(0, b.q - own), unknown: unknown, pct: pct, total: total });
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.dice = { yachtHold: yachtHold, yachtScore: yachtScore, pig: pig, boxRoll: boxRoll, boxShut: boxShut, tenkRoll: tenkRoll, tenkPlan: tenkPlan, liars: liars };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.dice;
})(typeof globalThis !== 'undefined' ? globalThis : this);
