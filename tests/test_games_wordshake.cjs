// Word Shake: the rules, with no DOM. The dice made from letter frequencies, shaking, adjacency, the typed word's path, the
// classic scale, the judge's four answers, the solver against a brute-force check, the deal's bar and the word list's shape.
//
// Run: node tests/test_games_wordshake.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const sandbox = {};
vm.createContext(sandbox);
['util.js', 'wordshake-words.js', 'wordshake.js'].forEach(f => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sandbox, { filename: f }));
const W = sandbox.WordShakeEngine;

let failures = 0, passes = 0;
const check = (ok, label) => {
  if (ok) { passes++; console.log('ok: ' + label); }
  else { console.error('FAIL: ' + label); failures++; }
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ── the word list ──
const t0 = Date.now();
const words = W.decode(sandbox.WORDSHAKE_WORDS);
const lex = W.makeLexicon(words);
const decodeMs = Date.now() - t0;
check(words.length > 100000, 'the list decodes to over 100,000 words (' + words.length + ')');
check(words.every((w, i) => i === 0 || words[i - 1] < w), 'the decoded words are sorted and distinct');
check(words.every(w => /^[a-z]{3,9}$/.test(w)), 'every word is 3 to 9 letters a to z');
check(words.every(w => !/q(?!u)/.test(w)), 'every q is followed by u (the grid\'s Qu tile)');
check(['cat', 'stone', 'quiet', 'rainbow', 'shake'].every(w => lex.has(w)), 'common words are in');
check(!lex.has('zzzx') && !lex.has('ca') && !lex.has('qat'), 'non-words, two-letter words and q without u are out');
check(!lex.has('shit') && lex.has('spice') && lex.has('title'), 'the offensive words are left out, innocent neighbours kept');
check(lex.look('ston') === 1 && lex.look('stone') === 2 && lex.look('xqz') === 0, 'look tells a prefix, a word and nothing apart');
check(decodeMs < 1500, 'decoding takes a moment, not seconds (' + decodeMs + ' ms)');
check(fs.statSync(path.join(dir, 'wordshake-words.js')).size < 500000, 'the shipped list is under 500 KB');

// ── scoring ──
check(same(['cat', 'cats', 'stone', 'stones', 'stonier', 'stoniest', 'abandoned'].map(W.points), [1, 1, 2, 3, 5, 11, 11]), 'the classic scale: 1 1 2 3 5 11 11');

// ── dice ──
[4, 5].forEach(size => {
  const dice = W.makeDice(size * size);
  check(dice.length === size * size && dice.every(d => d.length === 6), size + 'x' + size + ': one six-faced die per tile');
  check(dice.every(d => new Set(d).size === 6), size + 'x' + size + ': no die carries a letter twice');
  check(dice.every(d => /[aeiou]/.test(d)), size + 'x' + size + ': every die has a vowel');
  const all = dice.join(''), count = l => all.split(l).length - 1;
  check(Object.keys(W.LETTER_FREQ).every(l => count(l) >= 1), size + 'x' + size + ': every letter has a face');
  check(count('e') > count('t') && count('t') > count('g') && count('g') >= count('q'), size + 'x' + size + ': faces follow the letter frequencies');
});
check(same(W.makeDice(16), W.makeDice(16)), 'the dice are the same every time (made from the table)');

// ── shaking and adjacency ──
const rng = sandbox.ZimiUtil.mulberry32(7), grid = W.shake(4, rng);
check(grid.length === 16 && grid.every(t => /^([a-pr-z]|qu)$/.test(t)), 'a shake fills the grid with letters, Q as Qu');
check(same(W.neighbours(0, 4).slice().sort((a, b) => a - b), [1, 4, 5]), 'a corner touches three tiles');
check(W.neighbours(5, 4).length === 8 && W.neighbours(12, 5).length === 8, 'a middle tile touches eight');
check(W.adjacent(0, 5, 4) && !W.adjacent(0, 2, 4) && !W.adjacent(3, 4, 4) && !W.adjacent(5, 5, 4), 'diagonals touch; a row\'s end does not touch the next row\'s start');
check(W.canExtend([0, 1], 5, 4) && !W.canExtend([0, 1], 0, 4) && !W.canExtend([0, 1], 3, 4), 'a path takes a touching unused tile only');

// A grid laid out by hand:
//   s t o n
//   e a r e
//   qu i t d
//   x y z s
const G = ['s', 't', 'o', 'n', 'e', 'a', 'r', 'e', 'qu', 'i', 't', 'd', 'x', 'y', 'z', 's'];
check(W.pathWord(G, [0, 1, 2, 3, 7]) === 'stone', 'a path spells its tiles');
const sp = W.findPath(G, 4, 'stone');
check(sp && W.pathWord(G, sp) === 'stone' && sp.every((t, i) => i === 0 || W.adjacent(sp[i - 1], t, 4)), 'a typed word finds a path of touching tiles');
check(W.findPath(G, 4, 'snot') === null, 'no path when the letters do not touch');
check(W.findPath(G, 4, 'rer') === null, 'no tile is used twice');
const qp = W.findPath(G, 4, 'quit');
check(qp && same(qp, [8, 9, 10]), 'Qu is one tile: QUIT is three tiles');
check(W.findPath(G, 4, 'qit') === null, 'a Q alone is not on the grid');
check(same(W.findPath(G, 4, ''), []), 'an empty word is an empty path');

// ── the judge ──
check(W.judge('ta', lex, [], 3) === 'short', 'too short');
check(W.judge('rat', lex, [], 4) === 'short', 'four letters or more on the big grid');
check(W.judge('rat', lex, ['rat'], 3) === 'repeat', 'found already');
check(W.judge('sxtd', lex, [], 3) === 'notWord', 'not a word');
check(W.judge('stone', lex, ['rat'], 3) === 'ok', 'a good word');

// ── the solver: every word it lists is on the grid and in the list, and it misses none a brute force finds ──
const solved = W.solve(G, 4, lex, 3);
const listed = Object.keys(solved);
check(listed.indexOf('stone') >= 0 && listed.indexOf('quit') >= 0 && listed.indexOf('rate') >= 0, 'the solver finds STONE, QUIT, RATE');
check(listed.every(w => lex.has(w) && w.length >= 3 && W.pathWord(G, solved[w]) === w), 'each word it gives is a word, spelled by its path');
check(listed.every(w => solved[w].every((t, i) => i === 0 || W.adjacent(solved[w][i - 1], t, 4)) && new Set(solved[w]).size === solved[w].length), 'each path touches and never repeats');
const brute = words.filter(w => w.length >= 3 && W.findPath(G, 4, w)).sort();
check(same(listed.slice().sort(), brute), 'it finds exactly the words a check of the whole list finds (' + brute.length + ')');
check(same(W.wordsOf({ ab: 1, abcd: 1, abc: 1, abd: 1 }), ['abcd', 'abc', 'abd', 'ab']), 'missed words go longest first, then a to z');
check(W.totalPoints(['stone', 'cat', 'stoniest']) === 14, 'the possible points add up');
const big = W.solve(G, 4, lex, 4);
check(Object.keys(big).every(w => w.length >= 4), 'the big grid\'s solver keeps four letters and up');

// ── dealing ──
[4, 5].forEach(size => {
  const counts = [], times = [];
  for (let s = 1; s <= 12; s++) {
    const t = Date.now(), gr = W.deal(size, s * 7919, lex);
    times.push(Date.now() - t);
    counts.push(Object.keys(W.solve(gr, size, lex, W.MIN_LEN[size])).length);
    if (s === 1) check(same(gr, W.deal(size, 7919, lex)), size + 'x' + size + ': one seed is one grid (the daily)');
  }
  check(counts.every(n => n >= W.MIN_WORDS[size]), size + 'x' + size + ': every dealt grid holds ' + W.MIN_WORDS[size] + '+ words (' + counts.join(' ') + ')');
  const slow = Math.max.apply(null, times);
  check(slow < 2500, size + 'x' + size + ': a deal takes ' + slow + ' ms at most');
});
const one = (() => { const gr = W.deal(4, 99, lex), t = Date.now(); W.solve(gr, 4, lex, 3); return Date.now() - t; })();
check(one < 50, 'solving a grid for the missed words takes a few milliseconds (' + one + ' ms)');

console.log('\n' + passes + ' passed, ' + failures + ' failed');
process.exit(failures ? 1 : 0);
