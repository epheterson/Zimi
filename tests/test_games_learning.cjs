// The learning games (Word Search, Guess the Word, Number Games, Letters, Dot to Dot) and the kit they share: the rules, with no DOM.
// A grid holds every word it lists and a marked line finds it; letters fold the way each script needs; a level climbs and eases;
// every question's answer is among its choices; every stroke can be covered; every picture is a closed run of dots.
//
// Run: node tests/test_games_learning.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
function load(files) {
  const sandbox = {};
  vm.createContext(sandbox);
  ['util.js'].concat(files).forEach((f) => vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sandbox, { filename: f }));
  return sandbox;
}
let failures = 0;
const check = (ok, label) => {
  if (ok) console.log('ok: ' + label);
  else { console.error('FAIL: ' + label); failures++; }
};

const sb = load(['pictures.js', 'wordlists.js', 'kidkit.js', 'wordsearch.js', 'guessword.js', 'numbers.js', 'letters.js', 'dots.js']);
const Kid = sb.ZimiKid, LANGS = ['en', 'ar', 'de', 'es', 'fr', 'he', 'hi', 'pt', 'ru', 'zh'];

// ── the kit: letters ──
check(Kid.units('Élan', 'fr').join('') === 'ELAN' && Kid.units('cœur', 'fr').join('') === 'COEUR', 'French accents and ligatures fold to plain letters');
check(Kid.units('niño', 'es').join('') === 'NIÑO' && Kid.units('árbol', 'es').join('') === 'ARBOL', 'Spanish keeps its own letter and folds the accents');
check(Kid.units('Bär', 'de').join('') === 'BÄR' && Kid.units('Fuß', 'de').join('') === 'FUẞ', 'German keeps its umlauts and one sign for the sharp s');
check(Kid.units('ёж', 'ru').join('') === 'ЕЖ', 'Russian folds the dotted letter');
check(Kid.units('שמיים', 'he').join('') === 'שמיימ' && Kid.units('מֶלֶךְ', 'he').join('') === 'מלכ', 'Hebrew final forms and points fold');
check(Kid.units('مَدْرَسَة', 'ar').join('') === 'مدرسه' && Kid.units('أسد', 'ar').join('') === 'اسد', 'Arabic vowel signs go and the hamza seats fold');
check(Kid.units('घोड़ा', 'hi').length === 2 && Kid.units('老虎', 'zh').length === 2, 'languages without an alphabet play in written signs');
check(Kid.units('ice cream', 'en') === null && Kid.units('x-ray', 'en') === null && Kid.units('', 'en') === null, 'only single words are playable');
check(Kid.pictures().length >= 60 && Kid.pictures().every((p) => /^(memory|oddone)\.pic\.[a-z]+$/.test(p.key) && p.svg.length > 20), 'every shared picture has a name id and a drawing');
LANGS.forEach((l) => {
  const th = Kid.themes(l), names = Object.keys(th);
  check(names.join() === 'animals,food,nature,home' && names.every((t) => th[t].length >= 16), l + ': four themes, each with at least 16 playable words');
  const abc = Kid.ALPHABETS[l];
  if (abc) check(names.every((t) => th[t].every((w) => w.units.every((u) => abc.indexOf(u) >= 0))), l + ': every theme word is spelled from the keyboard');
});

// ── the kit: the level ──
{
  const st = {}, lad = Kid.ladder(st, 5);
  check(lad.level() === 1 && lad.answer(true) === 0 && lad.answer(true) === 0 && lad.answer(true) === 1 && lad.level() === 2, 'three right in a row climb a level');
  check(lad.answer(false) === 0 && lad.answer(false) === -1 && lad.level() === 1, 'two wrong in a row ease a level');
  check(lad.answer(false) === 0 && lad.answer(false) === 0 && lad.level() === 1, 'the level never goes under one');
  const near = Kid.near(7, 3, 1, sb.ZimiUtil.mulberry32(5));
  check(near.length === 4 && near.indexOf(7) >= 0 && new Set(near).size === 4 && near.every((v) => v >= 1), 'wrong answers are different, near and never below the floor');
}

// ── Word Search ──
{
  const E = sb.WordSearchEngine;
  LANGS.forEach((l) => {
    const th = Kid.themes(l), list = th.animals, pool = Kid.pool(l, list.map((w) => w.units));
    ['easy', 'medium', 'hard'].forEach((lv) => {
      for (let seed = 1; seed <= 12; seed++) {
        const g = E.generate(list, lv, seed, pool);
        const okSize = g.cells.length === E.LEVELS[lv].size * E.LEVELS[lv].size && g.cells.every((c) => typeof c === 'string' && c.length);
        const spelled = g.placed.every((p) => E.cellsOf(p).map((c) => g.cells[c[1] * g.size + c[0]]).join('|') === list[p.at].units.join('|'));
        const ways = g.placed.every((p) => E.LEVELS[lv].dirs.some((d) => d[0] === p.dx && d[1] === p.dy));
        if (!okSize || !spelled || !ways || g.placed.length < 3) { check(false, l + ' ' + lv + ' seed ' + seed + ': a full grid whose words are spelled where it says, in the level\'s ways'); return; }
      }
    });
    check(true, l + ': every level deals full grids with each word spelled where it says');
  });
  const list = Kid.themes('en').food, pool = Kid.pool('en');
  const a = E.generate(list, 'hard', 77, pool), b = E.generate(list, 'hard', 77, pool);
  check(a.cells.join('') === b.cells.join('') && E.generate(list, 'hard', 78, pool).cells.join('') !== a.cells.join(''), 'one seed, one grid');
  check(a.placed.some((p) => p.dx < 0 || p.dy < 0), 'Hard hides words backwards');
  check(E.generate(list, 'easy', 3, pool).placed.every((p) => (p.dx === 1 && p.dy === 0) || (p.dx === 0 && p.dy === 1)), 'Easy reads only across and down');
  const p0 = a.placed[0], c0 = E.cellsOf(p0);
  check(E.select(a, list, c0.slice(0, c0.length - 1)) === -1, 'part of a word finds nothing');
  check(E.select(a, list, c0.slice().reverse()) === 0 && a.found.join() === '0', 'a word marked from its last letter is found');
  check(E.select(a, list, c0) === -1, 'a found word is not found twice');
  a.placed.forEach((p, i) => { if (i) E.select(a, list, E.cellsOf(p)); });
  check(E.over(a), 'every word found ends the puzzle');
  check(E.line(8, 1, 1, 4, 5).join(' ') === '1,1 2,2 3,3 4,4 5,5' && E.line(8, 2, 6, 2, 1).length === 6 && E.line(8, 6, 6, 9, 6).length === 2, 'a drag snaps to the nearest of eight ways and stops at the edge');
}

// ── Guess the Word ──
{
  const E = sb.GuessWordEngine;
  let g = E.create(Kid.units('banana', 'en'));
  check(g.need.join('') === 'BAN' && E.built(g) === 0 && E.fuel(g) === E.FUEL, 'a word needs each of its letters once, and starts with a full tank and no rocket');
  check(E.guess(g, 'A') === 'hit' && E.guess(g, 'A') === 'ignored' && E.guess(g, 'Z') === 'miss' && E.fuel(g) === E.FUEL - 1, 'a right letter, a repeat, and a wrong one');
  check(E.built(g) > 0 && E.built(g) < E.PARTS, 'right letters build part of the rocket');
  E.guess(g, 'B'); E.guess(g, 'N');
  check(g.over && g.won && E.built(g) === E.PARTS && E.guess(g, 'Q') === 'ignored', 'the last letter finishes the rocket and the round');
  g = E.create(Kid.units('cat', 'en'));
  'ZXQWVUY'.split('').forEach((u) => E.guess(g, u));
  check(g.over && !g.won && E.fuel(g) === 0 && E.built(g) < E.PARTS, 'seven wrong letters empty the tank');
  const tray = E.tray(Kid.units('老虎', 'zh'), ['大', '象', '猴', '子', '熊', '猫', '兔', '狮', '鼠', '青', '蛙', '鸟', '虎'], sb.ZimiUtil.mulberry32(2));
  check(tray.length === E.TRAY && tray.indexOf('老') >= 0 && tray.indexOf('虎') >= 0 && new Set(tray).size === E.TRAY, 'a tray holds the word\'s signs among others, none twice');
}

// ── Number Games ──
{
  const E = sb.NumberGamesEngine, rng = sb.ZimiUtil.mulberry32(11);
  let bad = '';
  E.MODES.forEach((m) => {
    for (let lv = 1; lv <= E.TOP; lv++) for (let i = 0; i < 200; i++) {
      const q = E.question(m, lv, rng), n = q.choices.filter((c) => c === q.answer).length;
      let ok = n === 1 && new Set(q.choices).size === q.choices.length && q.choices.length >= 2;
      if (m === 'count') ok = ok && q.n >= 1 && q.n <= 20 && q.answer === q.n;
      if (m === 'make') ok = ok && q.have + q.answer === q.target && q.answer > 0;
      if (m === 'sums') ok = ok && q.answer === (q.minus ? q.a - q.b : q.a + q.b) && q.answer >= 1 && (lv > 2 || !q.minus);
      if (m === 'compare') ok = ok && q.a !== q.b && (q[q.answer] > q[q.answer === 'a' ? 'b' : 'a']) !== q.fewer;
      if (m === 'times') ok = ok && q.answer === q.a * q.b;
      if (m !== 'compare') ok = ok && q.choices.every((c) => c >= 0 && Number.isInteger(c));
      if (!ok) bad = m + ' level ' + lv + ': ' + JSON.stringify(q);
    }
  });
  check(!bad, 'every question of every game and level is right, with its answer once among different choices ' + bad);
  check(E.question('count', 1, rng).n <= 5 && E.question('sums', 1, rng).answer <= 5, 'level one stays within five');
  check(E.right({ answer: 4 }, 4) && !E.right({ answer: 4 }, 5), 'an answer is right or it is not');
}

// ── Letters ──
{
  const E = sb.LettersEngine;
  const latin = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');
  check(latin.every((c) => E.strokesOf(c) && E.strokesOf(c).length >= 1), 'every Latin capital has its strokes');
  check(latin.every((c) => E.strokesOf(c).every((s) => s.length >= 2 && s.every((p) => p[0] >= 5 && p[0] <= 95 && p[1] >= 5 && p[1] <= 95))), 'every stroke stays inside the box');
  check(E.strokesOf('А') === E.strokesOf('A') && E.strokesOf('Ш') && !E.strokesOf('Ж') && !E.strokesOf('ب'), 'Cyrillic letters shaped like Latin ones share their strokes; others are left to the font');
  const pts = E.along(E.strokesOf('A')[0], 4);
  check(E.covered(pts, pts, 9) === 1 && E.covered(pts, [], 9) === 0 && E.covered(pts, pts.slice(0, Math.floor(pts.length / 2)), 3) < 0.7, 'a stroke is covered by a finger that followed it, and not by half of one');
  LANGS.forEach((l) => check(E.traceList(l).length >= 15 && E.traceList(l).every((c) => Array.from(c).length === 1), l + ': there are letters to trace'));
  const words = [['apple', 'A'], ['ball', 'B'], ['cat', 'C'], ['dog', 'D'], ['egg', 'E'], ['ant', 'A']].map((w) => ({ word: w[0], units: Kid.units(w[0], 'en') }));
  const rng = sb.ZimiUtil.mulberry32(4);
  let ok = true;
  for (let i = 0; i < 100; i++) {
    const f = E.question('first', 1, words, rng), k = E.question('find', 3, words, rng);
    ok = ok && f.choices.filter((c) => c === f.answer).length === 1 && f.answer === words[f.word].units[0] && f.choices.length === 3;
    ok = ok && k.choices.filter((c) => words[c].units[0] === k.letter).length === 1 && k.choices.indexOf(k.answer) >= 0 && k.choices.length === 4;
  }
  check(ok, 'a first-letter question has one right letter, and a find question one picture that starts with the letter');
}

// ── Dot to Dot ──
{
  const E = sb.DotsEngine;
  check(E.PICTURES.length >= 8 && E.PICTURES.every((p) => p.pts.length >= 5 && p.pts.length <= 26 && p.pts.every((q) => q[0] >= 4 && q[0] <= 96 && q[1] >= 4 && q[1] <= 96)), 'every picture has 5 to 26 dots inside the pad');
  check(E.PICTURES.every((p) => p.pts.every((q, i) => p.pts.every((r, j) => i === j || Math.hypot(q[0] - r[0], q[1] - r[1]) >= 14))), 'no two dots of a picture are too close for a finger to tell apart');
  check(E.PICTURES.every((p, i) => !i || p.pts.length >= E.PICTURES[i - 1].pts.length), 'the pictures run from few dots to many');
  const names = new Set(Kid.pictures().map((p) => p.key));
  check(E.PICTURES.every((p) => names.has(p.key)), 'every picture is named by a string the shared pictures already carry');
  check(E.labels(5, 'numbers', 'en').join() === '1,2,3,4,5' && E.labels(4, 'twos', 'en').join() === '2,4,6,8' && E.labels(3, 'letters', 'ru').join('') === 'АБВ' && E.labels(3, 'letters', 'zh').join() === '1,2,3', 'dots are labelled by ones, by twos, or by the alphabet where there is one');
  const g = E.create(0);
  check(E.hinted(g) && E.touch(g, 2) === 'wrong' && E.touch(g, 0) === 'ok' && !E.hinted(g) && E.touch(g, 0) === 'ignored', 'the first dot is shown; a wrong dot is refused, a joined one ignored');
  E.touch(g, 3); E.touch(g, 4);
  check(E.hinted(g), 'two misses light the next dot');
  for (let i = 1; i < g.n - 1; i++) E.touch(g, i);
  check(E.touch(g, g.n - 1) === 'done' && g.over, 'the last dot finishes the picture');
}

if (failures) { console.error(failures + ' failed'); process.exit(1); }
console.log('all passed');
