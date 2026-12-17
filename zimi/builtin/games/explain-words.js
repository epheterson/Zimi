/* ZimiGames: Watch and learn for the word games. Each function works out the play from the same facts it then words, so the
   sentence and the play cannot disagree:

     ZimiExplain.words.fivePick(E, list, guesses)        -> word      the next guess: a fixed opener, then the word that fits every clue
     ZimiExplain.words.fiveAnswer(E, list)               -> word      a word the solver needs four to six guesses for
     ZimiExplain.words.fiveFilter(E, list, guess, answer) -> list     the words still possible after a guess
     ZimiExplain.words.fiveWhy(E, word, list, first)      -> text     why this word is the next guess
     ZimiExplain.words.fiveResult(E, guess, answer, left) -> text     what the colours say, and how many words still fit
     ZimiExplain.words.letterPick(E, words, game)         -> { key, n, of }   the letter that most of the still-possible words share
     ZimiExplain.words.letterAnswer(E, entries)           -> entry     a { word, clue } the solver needs several letters for
     ZimiExplain.words.letterResult(E, game, key, hit)    -> text     what the letter turned out to be
     ZimiExplain.words.beeOrder(E, entry, center)         -> [word]   the words to find, short ones first, then the pangram, then long ones
     ZimiExplain.words.beeWhy(E, word, letters, center, rank) -> text  what the word is worth

   E is the game's engine (FiveLettersEngine, LettersEngine, BeeEngine). Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var OPENER = 'crane';   // a first guess made of common letters
  var BEE_SHORT = 2, BEE_LONG = 3;

  // ── Five Letters ──
  function same(a, b) { return a.join() === b.join(); }
  function fiveFilter(E, list, guess, answer) {
    var seen = E.scoreGuess(guess, answer);
    return list.filter(function (c) { return same(E.scoreGuess(guess, c), seen); });
  }
  // How many of the words still possible contain each letter (once per word).
  function frequencies(list) {
    var f = {};
    list.forEach(function (w) { w.split('').filter(function (c, i, a) { return a.indexOf(c) === i; }).forEach(function (c) { f[c] = (f[c] || 0) + 1; }); });
    return f;
  }
  function fivePick(E, list, guesses) {
    if (!guesses.length && list.indexOf(OPENER) >= 0) return OPENER;
    var f = frequencies(list), best = list[0], top = -1;
    list.forEach(function (w) {
      var s = w.split('').filter(function (c, i, a) { return a.indexOf(c) === i; }).reduce(function (n, c) { return n + f[c]; }, 0);
      if (s > top) { top = s; best = w; }
    });
    return best;
  }
  // How many guesses the solver needs for an answer (the demo plays a word that takes long enough to show the colours working).
  function fiveSolve(E, list, answer) {
    var guesses = [], cands = list, w;
    do { w = fivePick(E, cands, guesses); guesses.push(w); cands = fiveFilter(E, cands, w, answer); } while (w !== answer && guesses.length < E.TRIES);
    return w === answer ? guesses.length : E.TRIES + 1;
  }
  var DEMO_MIN_GUESSES = 5, DEMO_TRIES = 25;
  function fiveAnswer(E, list) {
    var w;
    for (var i = 0; i < DEMO_TRIES; i++) { w = list[Math.floor(Math.random() * list.length)]; var n = fiveSolve(E, list, w); if (n >= DEMO_MIN_GUESSES && n <= E.TRIES) return w; }
    return w;
  }
  function fiveWhy(E, word, list, first) {
    var v = { word: word.toUpperCase(), n: list.length };
    return T(first ? 'explain.five.first' : list.length === 1 ? 'explain.five.only' : 'explain.five.fits', v);
  }
  function fiveResult(E, guess, answer, left) {
    var st = E.scoreGuess(guess, answer), parts = [], green = [], yellow = [], grey = [], more = [];
    guess.split('').forEach(function (c, i) {
      var up = c.toUpperCase();
      if (st[i] === 'correct') green.push(up);
      else if (st[i] === 'present') yellow.push(up);
      else (st.some(function (s, j) { return s !== 'absent' && guess[j] === c; }) ? more : grey).push(up);
    });
    [['green', green], ['yellow', yellow], ['grey', grey], ['greyMore', more]].forEach(function (p) {
      if (p[1].length) parts.push(T('explain.five.' + p[0], { letters: p[1].join(', ') }));
    });
    parts.push(T(left === 1 ? 'explain.five.one' : 'explain.five.left', { n: left }));
    return parts.join(' ');
  }

  // ── Letter by Letter ──
  function fits(E, w, game) {
    var pattern = E.shown(game), chars = Array.from(w);
    if (chars.length !== pattern.length) return false;
    return chars.every(function (c, i) { return pattern[i] ? E.keyOf(c) === E.keyOf(pattern[i]) : game.guessed.indexOf(E.keyOf(c)) < 0; });
  }
  function letterPick(E, words, game) {
    var cands = words.filter(function (w) { return fits(E, w, game); }), count = {}, best = null;
    cands.forEach(function (w) { Array.from(new Set(Array.from(w).map(E.keyOf))).forEach(function (k) { count[k] = (count[k] || 0) + 1; }); });
    Object.keys(count).filter(function (k) { return game.guessed.indexOf(k) < 0; }).sort().forEach(function (k) { if (!best || count[k] > count[best]) best = k; });
    if (!best) return null;
    return { key: best, n: count[best], of: cands.length };
  }
  // How many letters the solver plays for a word; the demo takes a word that needs enough of them to show the reasoning.
  function letterSteps(E, words, word) {
    var game = E.newGame(word, ''), n = 0, pick;
    while (E.status(game) === 'playing' && (pick = letterPick(E, words, game))) { E.guess(game, pick.key); n++; }
    return n;
  }
  var LETTER_DEMO_STEPS = 6;
  function letterAnswer(E, entries) {
    var words = entries.map(function (m) { return m.word; }), fit = entries.filter(function (m) { return letterSteps(E, words, m.word) >= LETTER_DEMO_STEPS; });
    return fit.length ? fit[Math.floor(Math.random() * fit.length)] : entries[Math.floor(Math.random() * entries.length)];
  }
  function letterResult(E, game, key, hit) {
    var up = key.toUpperCase(), slots = [];
    Array.from(game.word).forEach(function (c, i) { if (E.keyOf(c) === key) slots.push(i + 1); });
    return hit ? T('explain.letters.hit', { letter: up, slots: slots.join(', ') }) : T('explain.letters.miss', { letter: up, air: E.airLeft(game) });
  }

  // ── Spelling Bee ──
  function beeOrder(E, entry, center) {
    var letters = entry[0].split(''), words = E.withCenter(E.wordsOf(entry).common, center);
    var byLen = function (a, b) { return a.length - b.length || (a < b ? -1 : 1); };
    var pang = words.filter(function (w) { return E.isPangram(w, letters); }).sort(byLen);
    var rest = words.filter(function (w) { return pang.indexOf(w) < 0; }).sort(byLen);
    var short = rest.filter(function (w) { return w.length === 4; }).slice(0, BEE_SHORT);
    var mid = rest.filter(function (w) { return w.length > 4 && w.length < 7; }).slice(0, BEE_LONG);
    var long = rest.filter(function (w) { return w.length >= 7; }).slice(-BEE_LONG);
    return short.concat(mid, pang.slice(0, 1), long).filter(function (w, i, a) { return a.indexOf(w) === i; });
  }
  function beeWhy(E, word, letters, center, rank) {
    var pang = E.isPangram(word, letters), key = pang ? 'pangram' : word.length === 4 ? 'short' : 'long';
    return T('explain.bee.' + key, { word: word.toUpperCase(), center: center.toUpperCase(), n: E.points(word, letters), len: word.length, rank: rank });
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.words = { fivePick: fivePick, fiveAnswer: fiveAnswer, fiveFilter: fiveFilter, fiveWhy: fiveWhy, fiveResult: fiveResult, letterPick: letterPick, letterAnswer: letterAnswer, letterResult: letterResult, beeOrder: beeOrder, beeWhy: beeWhy };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.words;
})(typeof globalThis !== 'undefined' ? globalThis : this);
