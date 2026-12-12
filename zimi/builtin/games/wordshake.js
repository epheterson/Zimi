/* ZimiGames: Word Shake. A shaken grid of letter tiles and three minutes: find words by joining touching tiles. Our own code,
   GPL-3.0. No network, no fonts, no modules. The rules (pure functions, no DOM, so node can test them), then the page. The words
   are ENABLE's (wordshake-words.js), in English whatever the page's language. */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  var SIZES = [4, 5], FACES = 6, ROUND_MS = 180000;
  var MIN_LEN = { 4: 3, 5: 4 };                 // the shortest word that counts on each grid
  var MIN_WORDS = { 4: 80, 5: 180 };            // a shaken grid is kept only when it holds this many words
  var MIN_VOWELS = { 4: 4, 5: 6 };              // and this many vowel tiles
  var MAX_SHAKES = 60;                          // the best of this many is kept when none reaches the bar
  var VOWELS = 'aeiou';
  // How often each letter turns up in English dictionary words, in hundredths of a percent. The dice are made from this table
  // (makeDice), so a grid has letters in about the proportions words need: vowels on every die, a Q now and then.
  var LETTER_FREQ = {
    e: 1116, a: 850, r: 758, i: 754, o: 716, t: 695, n: 665, s: 574, l: 549, c: 454, u: 363, d: 338, p: 317,
    m: 301, h: 300, g: 247, b: 207, f: 181, y: 178, w: 129, k: 110, v: 101, x: 29, z: 27, j: 20, q: 20
  };
  // The classic scale: three and four letters 1, five 2, six 3, seven 5, eight or more 11.
  function points(word) { var n = word.length; return n < 3 ? 0 : n <= 4 ? 1 : n === 5 ? 2 : n === 6 ? 3 : n === 7 ? 5 : 11; }

  // n dice of six faces from the table: every letter gets its share of the n * 6 faces (at least one), the faces are laid out
  // most common letter first, and face i goes on die i mod n. A letter never has more faces than there are dice, so no die
  // carries the same letter twice, and each die takes one face from each band of the list: the common vowels on every die.
  function makeDice(n) {
    var total = n * FACES, letters = Object.keys(LETTER_FREQ), sum = 0, given = 0, counts = {};
    letters.forEach(function (l) { sum += LETTER_FREQ[l]; });
    var rest = letters.map(function (l) {
      var exact = LETTER_FREQ[l] * total / sum;
      counts[l] = Math.max(1, Math.floor(exact)); given += counts[l];
      return { l: l, r: exact - Math.floor(exact) };
    });
    rest.sort(function (a, b) { return b.r - a.r || (a.l < b.l ? -1 : 1); });
    for (var i = 0; given < total; i = (i + 1) % rest.length) { counts[rest[i].l]++; given++; }
    var byCount = letters.slice().sort(function (a, b) { return counts[b] - counts[a] || (a < b ? -1 : 1); });
    for (i = 0; given > total; i = (i + 1) % byCount.length) { counts[byCount[i]]--; given--; }
    var faces = [];
    byCount.forEach(function (l) { for (var k = 0; k < counts[l]; k++) faces.push(l); });
    var dice = [];
    for (i = 0; i < n; i++) dice.push('');
    faces.forEach(function (l, f) { dice[f % n] += l; });
    return dice;
  }
  var diceOf = {};
  function dice(size) { return diceOf[size] || (diceOf[size] = makeDice(size * size)); }

  // A tile is a letter, or "qu": the Q face always brings its U.
  function tileOf(face) { return face === 'q' ? 'qu' : face; }
  // One shake: the dice fall into the grid in a random order, each on a random face.
  function shake(size, rng) {
    var order = root.ZimiUtil.shuffle(dice(size).slice(), rng);
    return order.map(function (die) { return tileOf(die.charAt(Math.floor(rng() * FACES))); });
  }

  function neighbours(i, size) {
    var r = Math.floor(i / size), c = i % size, out = [];
    for (var dr = -1; dr <= 1; dr++) for (var dc = -1; dc <= 1; dc++) {
      var rr = r + dr, cc = c + dc;
      if ((dr || dc) && rr >= 0 && cc >= 0 && rr < size && cc < size) out.push(rr * size + cc);
    }
    return out;
  }
  function adjacent(a, b, size) {
    var dr = Math.abs(Math.floor(a / size) - Math.floor(b / size)), dc = Math.abs(a % size - b % size);
    return a !== b && dr <= 1 && dc <= 1;
  }
  // May tile i come next on this path? Touching the last tile (any of eight ways) and not used yet.
  function canExtend(path, i, size) { return path.indexOf(i) < 0 && (!path.length || adjacent(path[path.length - 1], i, size)); }
  function pathWord(grid, path) { return path.map(function (i) { return grid[i]; }).join(''); }

  // The words, decoded once from the front-coded list into a sorted array; lookups are binary searches.
  function decode(packed) {
    var words = [], prev = '', i = 0, n = packed.length;
    while (i < n) {
      var keep = packed.charCodeAt(i) - 48, j = ++i;
      while (j < n && packed.charCodeAt(j) > 57) j++;
      prev = prev.slice(0, keep) + packed.slice(i, j);
      words.push(prev); i = j;
    }
    return words;
  }
  function makeLexicon(words) {
    function lowerBound(s) {
      var lo = 0, hi = words.length;
      while (lo < hi) { var mid = (lo + hi) >> 1; if (words[mid] < s) lo = mid + 1; else hi = mid; }
      return lo;
    }
    return {
      words: words, size: words.length,
      has: function (w) { var k = lowerBound(w); return words[k] === w; },
      // 0: nothing starts with s; 1: something longer does; 2: s is a word (and maybe more)
      look: function (s) { var k = lowerBound(s), w = words[k]; return w === s ? 2 : w !== undefined && w.lastIndexOf(s, 0) === 0 ? 1 : 0; }
    };
  }

  // Every word the grid holds, each with one path that spells it: { word: [tiles] }.
  function solve(grid, size, lex, minLen) {
    var found = {}, used = [], path = [];
    function walk(i, s) {
      s += grid[i];
      var seen = lex.look(s);
      if (!seen) return;
      used[i] = true; path.push(i);
      if (seen === 2 && s.length >= minLen && !found[s]) found[s] = path.slice();
      var next = neighbours(i, size);
      for (var k = 0; k < next.length; k++) if (!used[next[k]]) walk(next[k], s);
      used[i] = false; path.pop();
    }
    for (var i = 0; i < grid.length; i++) walk(i, '');
    return found;
  }
  // Longest first, then a to z: the order the missed words are listed in.
  function byLength(a, b) { return b.length - a.length || (a < b ? -1 : a > b ? 1 : 0); }
  function wordsOf(solved) { return Object.keys(solved).sort(byLength); }
  function totalPoints(words) { return words.reduce(function (n, w) { return n + points(w); }, 0); }

  // A path for a typed word, if the grid has one: the tiles in order, each touching the last, none twice. A Q typed is the Qu tile.
  function findPath(grid, size, word) {
    var path = [], used = [];
    function walk(i, at) {
      var t = grid[i];
      if (used[i] || word.substr(at, t.length) !== t) return false;
      used[i] = true; path.push(i);
      if (at + t.length === word.length) return true;
      var next = neighbours(i, size);
      for (var k = 0; k < next.length; k++) if (walk(next[k], at + t.length)) return true;
      used[i] = false; path.pop();
      return false;
    }
    if (!word) return [];
    for (var i = 0; i < grid.length; i++) if (walk(i, 0)) return path;
    return null;
  }

  // What a word earns: 'ok', or why not ('short', 'repeat', 'notWord').
  function judge(word, lex, found, minLen) {
    if (word.length < minLen) return 'short';
    if (found.indexOf(word) >= 0) return 'repeat';
    return lex.has(word) ? 'ok' : 'notWord';
  }

  function vowelCount(grid) { return grid.filter(function (t) { return VOWELS.indexOf(t) >= 0; }).length; }
  // A grid worth three minutes: shaken until it holds MIN_WORDS words and MIN_VOWELS vowels (the best of MAX_SHAKES otherwise).
  // One random source from first shake to last, so a seed (the day's) is one grid.
  function deal(size, seed, lex) {
    var rng = root.ZimiUtil.mulberry32(seed), best = null, bestN = -1;
    for (var k = 0; k < MAX_SHAKES; k++) {
      var grid = shake(size, rng), n = Object.keys(solve(grid, size, lex, MIN_LEN[size])).length;
      if (n >= MIN_WORDS[size] && vowelCount(grid) >= MIN_VOWELS[size]) return grid;
      if (n > bestN) { best = grid; bestN = n; }
    }
    return best;
  }

  var Engine = {
    SIZES: SIZES, ROUND_MS: ROUND_MS, MIN_LEN: MIN_LEN, MIN_WORDS: MIN_WORDS, MIN_VOWELS: MIN_VOWELS, LETTER_FREQ: LETTER_FREQ,
    points: points, makeDice: makeDice, dice: dice, shake: shake, neighbours: neighbours, adjacent: adjacent, canExtend: canExtend,
    pathWord: pathWord, decode: decode, makeLexicon: makeLexicon, solve: solve, wordsOf: wordsOf, byLength: byLength,
    totalPoints: totalPoints, findPath: findPath, judge: judge, deal: deal, vowelCount: vowelCount
  };
  root.WordShakeEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Lib = root.GamesLib;
  var TICK_MS = 100, LOW_MS = 10000, FLASH_MS = 520, SHOW_MS = 900, ARM_MS = 650, END_AFTER_MS = 500, HIT = 0.42, TUMBLE_MS = 380;
  var BEST_KEY = 'zimi.games.wordshake.best', SETTINGS_KEY = 'zimi.games.wordshake.settings';
  var DEMO_SEED = 20240611;   // Watch and learn deals the same grid every time
  var NOTE = { ok: [523, 659, 784], repeat: [392], short: [330], notWord: [196] };   // what each answer sounds like, Sound on
  var ANSWER_NOTE_MS = 90, ANSWER_NOTE_GAIN = 0.07, ANSWER_NOTE_GAP_MS = 70;
  var PATH_HZ = 660, PATH_HZ_STEP = 40, PATH_TONE_MS = 30, PATH_TONE_GAIN = 0.03;   // one tick per tile the path takes, rising
  var LOW_TICK = [1175, 60, 0.05], TIME_UP_TONE = [392, 300, 0.08];
  var DEMO_STEP_MS = 140, DEMO_DONE_MS = 220;
  function pathTone(n) { Play.tone(PATH_HZ + PATH_HZ_STEP * n, PATH_TONE_MS, PATH_TONE_GAIN); }
  Play.applyTheme();
  document.documentElement.setAttribute('data-gs-cues', '');   // every sound here is the game's own

  var lex = makeLexicon(decode(root.WORDSHAKE_WORDS));
  var els = {
    main: $('ws-main'), board: $('ws-board'), wrap: $('ws-wrap'), trail: $('ws-trail'), cover: $('ws-cover'), word: $('ws-word'), msg: $('ws-msg'),
    time: $('ws-time'), timeStat: $('ws-time-stat'), score: $('ws-score'), count: $('ws-count'), submit: $('ws-submit'), clear: $('ws-clear'),
    found: $('ws-found'), foundHead: $('ws-found-head'), missedBox: $('ws-missed'), missed: $('ws-missed-list'), share: $('ws-share'),
    pause: $('ws-pause'), newBtn: $('ws-new')
  };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { size: 4, mode: 'practice' }), best = Play.load(BEST_KEY, {});
  if (SIZES.indexOf(settings.size) < 0) settings.size = 4;
  if (ZimiShell.daily) settings.mode = 'daily';   // opened as the day's edition
  var pending = {};            // the New game pane's choices, taken when the next game starts
  var g = null, tiles = [], path = [], solved = null, armed = null, timer = 0, lastTick = 0, flashTimer = 0, showTimer = 0;
  var watch = null, parked = null, traced = null;

  // ── the game ──
  function seedFor(size, mode) { return mode === 'daily' ? ZimiShell.hash('wordshake|' + ZimiShell.day() + '|' + size) : ZimiUtil.newSeed(); }
  function fresh(size, mode, seed) {
    seed = seed === undefined ? seedFor(size, mode) : seed;
    return { size: size, mode: mode, date: mode === 'daily' ? ZimiShell.day() : '', seed: seed, grid: deal(size, seed, lex), found: [], score: 0, left: ROUND_MS, status: 'ready' };
  }
  function minLen() { return MIN_LEN[g.size]; }
  function allWords() { if (!solved) solved = solve(g.grid, g.size, lex, minLen()); return solved; }

  // ── drawing ──
  function build() {
    els.board.innerHTML = ''; tiles = [];
    els.board.style.setProperty('--n', g.size);
    g.grid.forEach(function (t, i) {
      var el = document.createElement('div'); el.className = 'ws-tile'; el.dataset.i = i;
      var s = document.createElement('span'); s.className = 'ws-face'; el.appendChild(s);
      els.board.appendChild(el); tiles.push(el);
    });
    ZimiUtil.gridAria(els.board, tiles, g.size);
    ZimiUtil.gridRove(els.board, tiles, g.size);
    paintTiles();
  }
  function shown(t) { return t === 'qu' ? 'Qu' : t.toUpperCase(); }
  function hidden() { return g.status === 'ready' || g.status === 'paused'; }
  function paintTiles() {
    var hide = hidden();
    els.wrap.classList.toggle('ws-hidden', hide);
    els.cover.hidden = g.status !== 'paused';
    tiles.forEach(function (el, i) {
      el.firstChild.textContent = hide ? '' : shown(g.grid[i]);
      el.classList.toggle('qu', g.grid[i] === 'qu');
      var on = path.indexOf(i) >= 0;
      el.classList.toggle('on', on);
      el.classList.toggle('last', on && path[path.length - 1] === i);
      el.setAttribute('aria-selected', String(on));
      el.setAttribute('aria-label', hide ? T('wordshake.hiddenTile') : shown(g.grid[i]));
    });
    drawTrail(path);
  }
  // The path as one line through the middles of its tiles, under the letters.
  function drawTrail(p) {
    if (p.length < 2) { els.trail.setAttribute('points', ''); return; }
    var n = g.size, step = 100 / n;
    els.trail.setAttribute('points', p.map(function (i) { return ((i % n) * step + step / 2).toFixed(2) + ',' + (Math.floor(i / n) * step + step / 2).toFixed(2); }).join(' '));
  }
  function paintWord(text, kind) {
    els.word.className = 'ws-word' + (kind ? ' ' + kind : '') + (text ? '' : ' empty');
    els.word.firstChild.textContent = text ? text.toUpperCase() : (g && g.status === 'playing' ? T('wordshake.trace') : '');
    els.word.lastChild.textContent = kind ? ({ ok: '✓', repeat: '↻', short: '…', notWord: '✕' })[kind] : '';
  }
  function paintCurrent() { clearTimeout(showTimer); paintWord(pathWord(g.grid, path), path.length && pathWord(g.grid, path).length >= minLen() ? 'long' : ''); }
  function hud() {
    els.time.textContent = Play.fmtClock(Math.ceil(g.left / 1000) * 1000);
    els.timeStat.classList.toggle('ws-low', g.status === 'playing' && g.left <= LOW_MS);
    els.score.textContent = Play.num(g.score);
    els.count.textContent = Play.num(g.found.length);
    var live = g.status === 'playing' && !watch;
    els.submit.setAttribute('aria-disabled', String(!live || !path.length));
    els.clear.setAttribute('aria-disabled', String(!live || !path.length));
  }
  function chip(word, extra) {
    var li = document.createElement('li'), b = document.createElement('span');
    li.className = 'ws-chip' + (extra ? ' ' + extra : ''); li.dataset.w = word;
    li.textContent = word;
    b.className = 'ws-pts'; b.textContent = Play.num(points(word)); b.setAttribute('aria-hidden', 'true'); li.appendChild(b);
    return li;
  }
  function paintFound() {
    els.found.innerHTML = '';
    g.found.forEach(function (w) { els.found.appendChild(chip(w)); });
    els.foundHead.textContent = T('wordshake.foundHead', { n: g.found.length });
  }
  // The end: the words the grid held that were not found, longest first; a tap traces one on the grid.
  function paintMissed() {
    var over = g.status === 'over' && !watch;
    els.missedBox.hidden = !over;
    els.main.classList.toggle('ws-over', over);
    els.missed.innerHTML = '';
    if (!over) return;
    var all = wordsOf(allWords()), missed = all.filter(function (w) { return g.found.indexOf(w) < 0; }), max = totalPoints(all);
    els.share.textContent = T('wordshake.share', { pct: Play.num(max ? Math.round(100 * g.score / max) : 0), n: max });
    missed.forEach(function (w) {
      var li = document.createElement('li'), b = document.createElement('button');
      b.type = 'button'; b.className = 'ws-chip ws-miss'; b.dataset.w = w; b.textContent = w;
      b.setAttribute('aria-label', T('wordshake.missAria', { word: w, n: points(w) }));
      var p = document.createElement('span'); p.className = 'ws-pts'; p.textContent = Play.num(points(w)); p.setAttribute('aria-hidden', 'true'); b.appendChild(p);
      li.appendChild(b); els.missed.appendChild(li);
    });
    if (!missed.length) { var none = document.createElement('li'); none.className = 'ws-none'; none.textContent = T('wordshake.allFound'); els.missed.appendChild(none); }
  }
  function paintAll() { paintTiles(); paintCurrent(); hud(); paintFound(); paintMissed(); Lib.englishNote(T, 'lang.enWords', true); }

  // ── the clock ──
  function tick() {
    if (g.status !== 'playing' || watch) return;
    var now = performance.now(), before = g.left;
    g.left = Math.max(0, g.left - (now - lastTick)); lastTick = now;
    // The last ten seconds tick, one note a second.
    if (g.left <= LOW_MS && Math.ceil(g.left / 1000) < Math.ceil(before / 1000) && g.left > 0) { Play.tone.apply(null, LOW_TICK); if (!Play.reducedMotion()) bump(els.timeStat); }
    hud();
    if (g.left <= 0) timeUp();
  }
  function runClock() { clearInterval(timer); lastTick = performance.now(); timer = setInterval(tick, TICK_MS); }
  function stopClock() { if (g.status === 'playing') tick(); clearInterval(timer); timer = 0; }

  function bump(el) { el.classList.remove('ws-bump'); void el.offsetWidth; el.classList.add('ws-bump'); }

  // ── starting, pausing, the end ──
  function arm() {
    if (armed) armed.cancel();
    armed = Play.ready({ say: status.say, target: els.wrap, start: function () { armed = null; begin(); } });
  }
  function begin() {
    if (armed) { armed.cancel(); armed = null; }
    path = []; traced = null; g.status = 'playing'; g.left = g.left || ROUND_MS;
    els.pause.disabled = false; Play.pauseLabel(els.pause, false);
    status.say(T(g.mode === 'daily' ? 'wordshake.goDaily' : 'wordshake.go', { n: minLen() }));
    paintAll(); tumble(); runClock();
  }
  // A new grid: the dice tumble into place.
  function tumble() {
    if (Play.reducedMotion()) return;
    tiles.forEach(function (el, i) { el.style.animationDelay = (i * 18) + 'ms'; el.classList.remove('tumble'); void el.offsetWidth; el.classList.add('tumble'); });
    setTimeout(function () { tiles.forEach(function (el) { el.classList.remove('tumble'); el.style.animationDelay = ''; }); }, TUMBLE_MS + tiles.length * 18);
  }
  function newGame() {
    if (pending.size) settings.size = pending.size;
    if (pending.mode) settings.mode = pending.mode;
    pending = {}; Play.save(SETTINGS_KEY, settings);
    clearInterval(timer);
    g = fresh(settings.size, settings.mode); solved = null; build();
    begin();
  }
  function pause() {
    if (!g || g.status !== 'playing' || watch) return;
    stopClock(); g.status = 'paused'; path = [];
    Play.pauseLabel(els.pause, true); status.say(T('play.paused')); paintAll();
  }
  function resume() {
    if (!g || g.status !== 'paused' || watch) return;
    g.status = 'playing'; Play.pauseLabel(els.pause, false); status.say(T('wordshake.go', { n: minLen() })); paintAll(); runClock();
  }
  function timeUp() {
    clearInterval(timer); timer = 0;
    g.left = 0; g.status = 'over'; path = [];
    els.pause.disabled = true; Play.pauseLabel(els.pause, false);
    Play.keepBest(BEST_KEY, best, String(g.size), g.score);
    Play.tone.apply(null, TIME_UP_TONE);
    status.say(T('wordshake.timeUp'));
    paintAll();
    showEnd(Play.reducedMotion() ? 0 : END_AFTER_MS);
  }
  function showEnd(after) {
    var all = totalPoints(wordsOf(allWords()));
    ZimiShell.endSheet({
      result: 'over', after: after,
      text: T('wordshake.share', { pct: Play.num(all ? Math.round(100 * g.score / all) : 0), n: all }),
      stats: [[T('play.score'), Play.num(g.score)], [T('wordshake.words'), Play.num(g.found.length)]]
    });
  }

  // ── answers ──
  function flash(p, kind) {
    clearTimeout(flashTimer);
    tiles.forEach(function (el) { el.classList.remove('ok', 'repeat', 'short', 'notWord'); });
    p.forEach(function (i) { tiles[i].classList.add(kind); });
    flashTimer = setTimeout(function () { p.forEach(function (i) { tiles[i].classList.remove(kind); }); }, FLASH_MS);
  }
  function sound(kind) { ZimiShell.notes(NOTE[kind], ANSWER_NOTE_MS, ANSWER_NOTE_GAIN, ANSWER_NOTE_GAP_MS); }
  // A word is judged at once and felt at once: a good one lights its path, floats its points and joins the list; a repeat,
  // a word too short and one that is not a word each say so in their own words and mark, with a small shake.
  function submit(demo) {
    if (!g || (g.status !== 'playing' && !demo) || !path.length) return;
    var p = path.slice(), word = pathWord(g.grid, p), kind = judge(word, lex, g.found, minLen());
    path = []; paintTiles(); flash(p, kind); sound(kind);
    paintWord(word, kind);
    showTimer = setTimeout(function () { if (!path.length) paintWord('', ''); }, SHOW_MS);
    if (kind === 'ok') {
      var pts = points(word);
      g.found.unshift(word); g.score += pts;
      hud(); paintFound();
      var first = els.found.firstChild; if (first && !Play.reducedMotion()) first.classList.add('ws-new');
      var t = tiles[p[p.length - 1]], wr = els.wrap.getBoundingClientRect(), tr = t.getBoundingClientRect();
      Play.float(els.wrap, '+' + Play.num(pts), tr.left - wr.left + tr.width / 2 - 14, tr.top - wr.top - 10);
      if (!Play.reducedMotion()) bump(els.score.parentNode);
      Play.haptic(12);
      status.reason(T('wordshake.ok', { word: word.toUpperCase(), n: pts }));
      if (!watch) ZimiShell.saveNow();
      return word;
    }
    ZimiShell.shake(els.word);
    Play.haptic([8, 40, 8]);
    if (kind === 'repeat') {
      var had = els.found.querySelector('[data-w="' + word + '"]');
      if (had) bump(had);
      status.reason(T('wordshake.repeat', { word: word.toUpperCase() }));
    } else if (kind === 'short') status.reason(T('wordshake.short', { n: minLen() }));
    else status.reason(T('wordshake.notWord', { word: word.toUpperCase() }));
    return null;
  }
  function setPath(p) { path = p; clearTimeout(showTimer); paintTiles(); paintCurrent(); hud(); }
  function clearPath() { if (path.length) setPath([]); }

  // ── touch and mouse: drag through tiles (lifting submits), or tap them one by one ──
  // A drag takes a tile when the finger comes near its middle (HIT of the tile pitch), so a diagonal passes the corner between two
  // others without taking them. Back onto the tile before the last takes the last one off.
  var drag = null;
  function tileAt(x, y, strict) {
    var r = els.board.getBoundingClientRect(), n = g.size, pitch = r.width / n;
    var c = Math.floor((x - r.left) / pitch), row = Math.floor((y - r.top) / pitch);
    if (c < 0 || row < 0 || c >= n || row >= n) return -1;
    if (strict) {
      var dx = x - r.left - (c + 0.5) * pitch, dy = y - r.top - (row + 0.5) * pitch;
      if (dx * dx + dy * dy > HIT * HIT * pitch * pitch) return -1;
    }
    return row * n + c;
  }
  function playing() { return g && g.status === 'playing' && !watch; }
  // The tap rules, for a finger, a mouse or Space on a tile: the last tile again submits, a touching tile extends the word,
  // the tile before the last takes the last one off, any other tile starts a new word there.
  function press(i) {
    if (!playing() || i < 0) return 'none';
    if (path.length && path[path.length - 1] === i) return 'last';
    if (path.length > 1 && path[path.length - 2] === i) { setPath(path.slice(0, -1)); return 'back'; }
    if (path.length && canExtend(path, i, g.size)) { setPath(path.concat([i])); pathTone(path.length); return 'add'; }
    setPath([i]); pathTone(0);
    return 'start';
  }
  els.board.addEventListener('pointerdown', function (e) {
    if (e.button || !playing()) return;
    var i = tileAt(e.clientX, e.clientY, false);
    if (i < 0) return;
    e.preventDefault();
    try { els.board.setPointerCapture(e.pointerId); } catch (x) { /* a synthetic pointer */ }
    drag = { id: e.pointerId, moved: false, did: press(i) };
  });
  els.board.addEventListener('pointermove', function (e) {
    if (!drag || e.pointerId !== drag.id || !playing()) return;
    var i = tileAt(e.clientX, e.clientY, true);
    if (i < 0 || i === path[path.length - 1]) return;
    if (path.length > 1 && path[path.length - 2] === i) { setPath(path.slice(0, -1)); drag.moved = true; return; }
    if (canExtend(path, i, g.size)) { setPath(path.concat([i])); drag.moved = true; pathTone(path.length); }
  });
  function lift(e) {
    if (!drag || e.pointerId !== drag.id) return;
    var d = drag; drag = null;
    if (!playing()) return;
    if (e.type === 'pointercancel') return;
    if (d.moved || d.did === 'last') submit();
  }
  els.board.addEventListener('pointerup', lift);
  els.board.addEventListener('pointercancel', lift);
  els.board.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  els.cover.addEventListener('click', resume);
  els.wrap.addEventListener('pointerdown', function (e) { if (g && g.status === 'paused' && !e.button) { e.preventDefault(); resume(); } });
  els.submit.addEventListener('click', function () { if (els.submit.getAttribute('aria-disabled') !== 'true') submit(); });
  els.clear.addEventListener('click', function () { if (els.clear.getAttribute('aria-disabled') !== 'true') { clearPath(); status.say(T('wordshake.go', { n: minLen() })); } });
  els.newBtn.addEventListener('click', newGame);
  els.pause.addEventListener('click', function () { if (g.status === 'playing') pause(); else resume(); });
  Play.onHidden(pause);
  // A missed word, tapped: its path is traced on the grid and the word shows above it.
  els.missed.addEventListener('click', function (e) {
    var b = e.target.closest('.ws-miss'); if (!b) return;
    var w = b.dataset.w, p = allWords()[w];
    if (!p) return;
    Array.prototype.forEach.call(els.missed.querySelectorAll('.ws-miss'), function (x) { x.setAttribute('aria-pressed', String(x === b)); });
    traced = w; path = p; paintTiles(); paintWord(w, ''); path = [];
    status.say(T('wordshake.traced', { word: w.toUpperCase(), n: points(w) }));
    if (!Play.reducedMotion()) tiles[p[0]].scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });

  // ── keys: letters trace a path if the grid has one, Enter submits, Backspace takes a tile off, Escape clears ──
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.ar-sheet:not([hidden])')) return;
    if (!playing()) return;
    var k = e.key, onTile = e.target && e.target.classList && e.target.classList.contains('ws-tile');
    if (e.target.closest && e.target.closest('button, a') && (k === 'Enter' || k === ' ')) return;   // a focused button does its own thing
    if (k === 'Enter') { e.preventDefault(); if (path.length) submit(); else if (onTile) press(+e.target.dataset.i); }
    else if (k === ' ' && onTile) { e.preventDefault(); if (press(+e.target.dataset.i) === 'last') submit(); }
    else if (k === 'Backspace') { e.preventDefault(); setPath(path.slice(0, -1)); }
    else if (k === 'Escape' && path.length) { e.preventDefault(); e.stopPropagation(); clearPath(); }
    else if (/^[a-zA-Z]$/.test(k)) {
      var letter = k.toLowerCase(), word = pathWord(g.grid, path);
      if (letter === 'u' && word.slice(-2) === 'qu' && g.grid[path[path.length - 1]] === 'qu' && !typedU) { typedU = true; return; }   // the U a Qu tile already brought
      typedU = false;
      var p = findPath(g.grid, g.size, word + (letter === 'q' ? 'qu' : letter));
      if (p) { setPath(p); pathTone(p.length); }
      else { ZimiShell.shake(els.word); status.reason(T('wordshake.noPath', { letter: letter.toUpperCase() })); }
    }
  });
  var typedU = false;

  // ── the Menu, Stats, saving ──
  function sizeRow() {
    return Play.optionRow(T('wordshake.size'), SIZES.map(function (s) { return [s, T('wordshake.sizeN', { n: s })]; }), pending.size || settings.size, function (v) { pending.size = v; });
  }
  function modeRow() {
    return Play.optionRow(T('wordshake.grid'), [['practice', T('play.practice')], ['daily', T('play.daily')]], pending.mode || settings.mode, function (v) { pending.mode = v; });
  }
  function examples() {
    var p = document.createElement('p'); p.className = 'ws-how';
    p.textContent = T('wordshake.howPoints');
    return [p];
  }
  ZimiShell.game({
    sound: true,
    help: function () { return { examples: examples() }; },
    inProgress: function () { return !!g && (g.status === 'playing' || g.status === 'paused') && !watch; },
    daily: function () { return !!g && g.mode === 'daily'; },
    menu: function () { return { options: [modeRow(), sizeRow()] }; },
    settings: function () { return [sizeRow()]; },
    stats: function () { return SIZES.map(function (s) { return [T('wordshake.bestN', { n: s }), Play.num(best[String(s)] || 0)]; }); }
  });
  g = fresh(settings.size, settings.mode);
  build(); paintAll();
  ZimiShell.persist({
    save: function () { return watch || !g || g.status === 'ready' ? null : { g: g }; },
    load: function (d) {
      var s = d && d.g;
      if (!s || SIZES.indexOf(s.size) < 0 || !Array.isArray(s.grid) || s.grid.length !== s.size * s.size || !Array.isArray(s.found)) return false;
      if (s.mode === 'daily' && s.date !== ZimiShell.day() && s.status !== 'over') return false;
      if (armed) { armed.cancel(); armed = null; }
      g = s; solved = null; path = [];
      if (g.status === 'playing') g.status = 'paused';
      build();
      if (g.status === 'paused') { els.pause.disabled = false; Play.pauseLabel(els.pause, true); status.say(T('play.paused')); }
      else { els.pause.disabled = true; status.say(T('wordshake.timeUp')); }
      paintAll();
      if (g.status === 'over') setTimeout(function () { showEnd(0); }, 0);
      return true;
    }
  });

  // ── Watch and learn: a grid dealt the same every time, three words of different lengths traced one by one ──
  function demoWords() {
    var all = wordsOf(allWords()), pick = [];
    function first(test) { for (var k = all.length - 1; k >= 0; k--) if (test(all[k]) && pick.indexOf(all[k]) < 0) return all[k]; return null; }
    [function (w) { return w.length <= 4; }, function (w) { return w.length === 5; }, function (w) { return w.length >= 6; }].forEach(function (t) { var w = first(t); if (w) pick.push(w); });
    return pick;
  }
  function traceSlowly(p, done) {
    if (Play.reducedMotion()) { setPath(p); done(); return; }
    var k = 0;
    (function next() {
      if (!watch) return;
      setPath(p.slice(0, ++k));
      if (k < p.length) setTimeout(next, DEMO_STEP_MS); else setTimeout(done, DEMO_DONE_MS);
    })();
  }
  function watchStep(ctl, words, at) {
    if (watch !== ctl) return;
    if (at >= words.length) { ctl.finish(T('wordshake.watch.done', { n: g.score, words: words.length })); return; }
    var w = words[at], p = allWords()[w];
    ctl.offer(T('wordshake.watch.trace', { word: w.toUpperCase(), len: w.length, n: points(w), route: p.map(function (i) { return shown(g.grid[i]); }).join('–') }), function () {
      if (watch !== ctl) return;
      traceSlowly(p, function () {
        if (watch !== ctl) return;
        submit(true);
        watchStep(ctl, words, at + 1);
      });
    });
  }
  ZimiShell.game({
    watch: {
      start: function (ctl) {
        if (armed) { armed.cancel(); armed = null; }
        if (g && g.status === 'playing') stopClock();
        parked = { g: g }; watch = ctl;
        g = fresh(4, 'practice', DEMO_SEED); g.status = 'demo'; solved = null; path = [];
        els.pause.disabled = true; build(); paintAll();
        ctl.say(T('wordshake.watch.intro'));
        watchStep(ctl, demoWords(), 0);
      },
      // takeover: the demo's grid goes on as yours, clock running; stop and new: your own game comes back as it was
      stop: function (kind) {
        watch = null; path = [];
        if (kind === 'takeover') { g.status = 'ready'; g.left = ROUND_MS; build(); begin(); return; }
        g = parked.g; parked = null; solved = null;
        if (g.status === 'playing') g.status = 'paused';
        build(); paintAll();
        if (g.status === 'ready') arm();
        else if (g.status === 'paused') { els.pause.disabled = false; Play.pauseLabel(els.pause, true); status.say(T('play.paused')); }
      }
    }
  });

  if (g.status === 'ready') arm();
  // A read-only window onto the live game, for the browser tests, and one hook: setting the clock (to run it out).
  root.__wordshake = {
    get g() { return g; }, get path() { return path.slice(); }, get traced() { return traced; },
    words: function () { return allWords(); },
    clock: function (ms) { if (g.status === 'playing') { g.left = ms; lastTick = performance.now(); tick(); } }
  };
})(this);
