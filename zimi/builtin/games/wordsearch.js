/* ZimiGames: Word Search. A grid of letters made on the page from a list of words in the player's language: the names of the shared
   pictures (each word beside its picture) or a themed list. Our own code, GPL-3.0. No network, no fonts, no modules.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';
  var Kid = root.ZimiKid, U = root.ZimiUtil;

  // ── the rules ────────────────────────────────────────────────────────────
  var ACROSS = [1, 0], DOWN = [0, 1], SLANT = [1, 1], RISE = [1, -1];
  function back(d) { return [-d[0], -d[1]]; }
  // Easy reads only the way a book does; Medium adds the slant; Hard runs every way, backwards too.
  var LEVELS = {
    easy: { size: 6, words: 5, dirs: [ACROSS, DOWN] },
    medium: { size: 8, words: 8, dirs: [ACROSS, DOWN, SLANT] },
    hard: { size: 10, words: 10, dirs: [ACROSS, DOWN, SLANT, RISE, back(ACROSS), back(DOWN), back(SLANT), back(RISE)] }
  };
  var PLACE_TRIES = 300, MIN_LEN = 2;
  var DIR_NAME = { '1,0': 'across', '0,1': 'down', '1,1': 'slant', '1,-1': 'rise', '-1,0': 'back', '0,-1': 'up', '-1,-1': 'slantBack', '-1,1': 'riseBack' };

  function inside(a, b) { return a.join('|').indexOf(b.join('|')) >= 0; }
  function fits(cells, size, w, x, y, d) {
    var ex = x + d[0] * (w.length - 1), ey = y + d[1] * (w.length - 1), i, c;
    if (ex < 0 || ey < 0 || ex >= size || ey >= size) return false;
    for (i = 0; i < w.length; i++) { c = cells[(y + d[1] * i) * size + x + d[0] * i]; if (c !== null && c !== w[i]) return false; }
    return true;
  }
  // list: [{ units: [...] }, ...]. Returns { size, cells, placed: [{ at (index into list), x, y, dx, dy, len }], found: [] }.
  function generate(list, levelName, seed, filler) {
    var lv = LEVELS[levelName] || LEVELS.easy, size = lv.size, rng = U.mulberry32(seed >>> 0), cells = [], placed = [], i, t;
    for (i = 0; i < size * size; i++) cells.push(null);
    var order = list.map(function (w, k) { return k; }).filter(function (k) { var n = list[k].units.length; return n >= MIN_LEN && n <= size; });
    U.shuffle(order, rng);
    order.forEach(function (k) {
      var w = list[k].units, d, x, y, j;
      if (placed.length >= lv.words) return;
      if (placed.some(function (p) { var o = list[p.at].units; return inside(o, w) || inside(w, o); })) return;   // "cat" inside "cattle" could be found twice
      for (t = 0; t < PLACE_TRIES; t++) {
        d = lv.dirs[Math.floor(rng() * lv.dirs.length)]; x = Math.floor(rng() * size); y = Math.floor(rng() * size);
        if (!fits(cells, size, w, x, y, d)) continue;
        for (j = 0; j < w.length; j++) cells[(y + d[1] * j) * size + x + d[0] * j] = w[j];
        placed.push({ at: k, x: x, y: y, dx: d[0], dy: d[1], len: w.length });
        return;
      }
    });
    for (i = 0; i < cells.length; i++) if (cells[i] === null) cells[i] = filler[Math.floor(rng() * filler.length)];
    return { size: size, cells: cells, placed: placed, found: [], level: levelName };
  }
  // The straight line from one cell toward another: the nearest of the eight ways, as long as the longer side of the drag.
  function line(size, x0, y0, x1, y1) {
    var dx = x1 - x0, dy = y1 - y0, n = Math.max(Math.abs(dx), Math.abs(dy)), sx, sy, out = [], i, x, y;
    if (!n) return [[x0, y0]];
    sx = Math.abs(dx) * 2 < Math.abs(dy) ? 0 : Math.sign(dx); sy = Math.abs(dy) * 2 < Math.abs(dx) ? 0 : Math.sign(dy);
    for (i = 0; i <= n; i++) { x = x0 + sx * i; y = y0 + sy * i; if (x < 0 || y < 0 || x >= size || y >= size) break; out.push([x, y]); }
    return out;
  }
  // A marked line finds a word when its letters spell one still hidden, read either way. Returns the word's place in g.placed, or -1.
  function select(g, list, cellsXY) {
    var s = cellsXY.map(function (c) { return g.cells[c[1] * g.size + c[0]]; }), fwd = s.join('|'), rev = s.slice().reverse().join('|'), i, w;
    for (i = 0; i < g.placed.length; i++) {
      if (g.found.indexOf(i) >= 0) continue;
      w = list[g.placed[i].at].units.join('|');
      if (w === fwd || w === rev) { g.found.push(i); g.placed[i].line = [cellsXY[0], cellsXY[cellsXY.length - 1]]; return i; }
    }
    return -1;
  }
  function over(g) { return g.found.length === g.placed.length; }
  function cellsOf(p) { var out = []; for (var i = 0; i < p.len; i++) out.push([p.x + p.dx * i, p.y + p.dy * i]); return out; }

  var Engine = { LEVELS: LEVELS, generate: generate, line: line, select: select, over: over, cellsOf: cellsOf, DIR_NAME: DIR_NAME };
  root.WordSearchEngine = Engine;
  if (typeof module !== 'undefined' && module.exports) module.exports = Engine;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var SETTINGS_KEY = 'zimi.games.wordsearch.settings', BEST_KEY = 'zimi.games.wordsearch.best', END_AFTER_MS = 500, TICK_MS = 1000, PICTURES = 'pictures', WORD_MAX = 10, MIN_WORDS = 3;
  var SVG_NS = 'http://www.w3.org/2000/svg';
  Play.applyTheme();

  var els = { grid: $('ws-grid'), marks: $('ws-marks'), words: $('ws-words'), found: $('ws-found'), time: $('ws-time'), best: $('ws-best'), msg: $('ws-msg') };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { level: 'easy', list: PICTURES }), best = Play.load(BEST_KEY, {});
  var g = null, list = [], seed = 0, ms = 0, buttons = [], anchor = null, drag = null, watch = null, parked = null;

  function isDaily() { return !!root.ZimiShell.daily; }
  function levelNow() { return watch ? 'easy' : isDaily() ? 'medium' : settings.level; }
  function themeNames() { return Object.keys(Kid.themes()); }
  // The day's puzzle is a themed one, the theme picked by the day; a demo plays the pictures.
  function listNow() {
    var names = themeNames();
    if (watch) return PICTURES;
    if (isDaily() && names.length) return names[Shell.daily.seed % names.length];
    return settings.list === PICTURES || names.indexOf(settings.list) >= 0 ? settings.list : PICTURES;
  }
  function wordsOf(name) { return Kid.wordsFor(name, WORD_MAX, MIN_WORDS); }   // a picture's name is two or three signs, not letters
  // The round on the table keeps its own list and level: a choice made in New game and then cancelled is not this round's.
  var roundList = null;
  function bestKey() { return ((g ? roundList : listNow()) === PICTURES ? 'p' : 't') + '.' + (g ? g.level : levelNow()); }
  function shown(w) { return w.units.join(''); }

  function tick() { if (g && !over(g) && !document.hidden) { ms += TICK_MS; hud(); } }
  function hud() {
    els.found.textContent = T('wordsearch.foundOf', { found: Play.num(g.found.length), total: Play.num(g.placed.length) });
    els.time.textContent = Play.fmtClock(ms);
    els.best.textContent = best[bestKey()] ? Play.fmtClock(best[bestKey()]) : '-';
  }

  // A line over the grid from the middle of one cell to the middle of another, in cells. The places are read off the cells themselves,
  // so the marks follow the grid when it is laid out right to left.
  function mid(c) {
    var r = buttons[c[1] * g.size + c[0]].getBoundingClientRect(), box = els.marks.getBoundingClientRect();
    return [(r.left + r.width / 2 - box.left) / box.width * g.size, (r.top + r.height / 2 - box.top) / box.height * g.size];
  }
  function mark(a, b, cls) {
    var l = document.createElementNS(SVG_NS, 'line'), p = mid(a), q = mid(b);
    l.setAttribute('x1', p[0]); l.setAttribute('y1', p[1]); l.setAttribute('x2', q[0]); l.setAttribute('y2', q[1]);
    l.setAttribute('class', cls);
    els.marks.appendChild(l);
    return l;
  }
  function paintMarks() {
    els.marks.textContent = '';
    g.found.forEach(function (i) { var p = g.placed[i], c = p.line || [[p.x, p.y], [p.x + p.dx * (p.len - 1), p.y + p.dy * (p.len - 1)]]; mark(c[0], c[1], 'ws-mark ws-mark-band'); mark(c[0], c[1], 'ws-mark ws-mark-strike'); });
    if (drag && drag.cells.length) mark(drag.cells[0], drag.cells[drag.cells.length - 1], 'ws-mark ws-mark-live');
    var inFound = {};
    g.found.forEach(function (i) { cellsOf(g.placed[i]).forEach(function (c) { inFound[c[1] * g.size + c[0]] = 1; }); });
    buttons.forEach(function (b, k) {
      b.dataset.found = String(!!inFound[k]);
      b.dataset.anchor = String(!!anchor && anchor[1] * g.size + anchor[0] === k);
      b.setAttribute('aria-label', T(inFound[k] ? 'wordsearch.cellFound' : 'wordsearch.cell', { letter: g.cells[k], row: Math.floor(k / g.size) + 1, col: (k % g.size) + 1 }));
    });
  }
  function paintWords() {
    els.words.textContent = '';
    g.placed.forEach(function (p, i) {
      var w = list[p.at], li = Kid.el('li', 'ws-word'), done = g.found.indexOf(i) >= 0;
      li.dataset.found = String(done);
      if (w.svg) li.appendChild(Kid.svg(w.svg, 'ws-word-pic'));
      li.appendChild(Kid.el('span', 'ws-word-text', shown(w)));
      li.appendChild(Kid.el('i', 'ws-word-tick', done ? '✓' : ''));
      li.setAttribute('aria-label', T(done ? 'wordsearch.wordFound' : 'wordsearch.wordHidden', { word: w.word }));
      els.words.appendChild(li);
    });
  }
  function paint() { paintMarks(); paintWords(); hud(); }

  function build() {
    els.grid.textContent = '';
    els.grid.style.setProperty('--cols', g.size);
    els.marks.setAttribute('viewBox', '0 0 ' + g.size + ' ' + g.size);
    buttons = g.cells.map(function (ch, k) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'ws-cell'; b.textContent = ch; b.dataset.k = k;
      b.addEventListener('click', function (e) { if (e.detail === 0) tap(k % g.size, Math.floor(k / g.size)); });   // keyboard only: a pointer goes through the drag
      els.grid.appendChild(b);
      return b;
    });
    U.gridAria(els.grid, buttons, g.size);
    U.gridRove(els.grid, buttons, g.size);
    paint();
  }

  function tryLine(cells, own) {
    if (watch && own !== watch) return;
    var i = select(g, list, cells), w;
    anchor = null; drag = null;
    if (i < 0) { if (cells.length > 1) { status.say(T('wordsearch.miss')); Kid.miss(); } paint(); return; }
    w = list[g.placed[i].at];
    Kid.good(); Kid.say(w.word);
    status.say(T('wordsearch.found', { word: w.word }));
    paint();
    if (over(g)) finish();
  }
  // A tap (or Enter on a cell) marks the first letter, the next one the last.
  function tap(x, y) {
    if (!g || over(g) || watch) return;
    if (!anchor) { anchor = [x, y]; status.say(T('wordsearch.pickEnd')); paintMarks(); return; }
    if (anchor[0] === x && anchor[1] === y) { anchor = null; status.say(''); paintMarks(); return; }
    tryLine(line(g.size, anchor[0], anchor[1], x, y));
  }
  function cellAt(e) {
    var t = document.elementFromPoint(e.clientX, e.clientY);
    if (!t || !t.classList || !t.classList.contains('ws-cell')) return null;
    var k = +t.dataset.k;
    return [k % g.size, Math.floor(k / g.size)];
  }
  els.grid.addEventListener('pointerdown', function (e) {
    var c = cellAt(e);
    if (!c || !g || over(g) || watch) return;
    drag = { from: c, cells: [c], moved: false };
    try { els.grid.setPointerCapture(e.pointerId); } catch (err) { /* an old browser: the drag still ends on pointerup */ }
    paintMarks();
  });
  els.grid.addEventListener('pointermove', function (e) {
    if (!drag) return;
    var c = cellAt(e);
    if (!c) return;
    if (c[0] !== drag.from[0] || c[1] !== drag.from[1]) drag.moved = true;
    drag.cells = line(g.size, drag.from[0], drag.from[1], c[0], c[1]);
    paintMarks();
  });
  function endDrag() {
    if (!drag) return;
    var d = drag; drag = null;
    if (d.moved && d.cells.length > 1) tryLine(d.cells); else tap(d.from[0], d.from[1]);
  }
  els.grid.addEventListener('pointerup', endDrag);
  els.grid.addEventListener('pointercancel', function () { drag = null; if (g) paintMarks(); });

  function finish() {
    if (watch) return;
    var k = bestKey();
    Play.keepBest(BEST_KEY, best, k, ms, true);
    hud();
    status.say(T('wordsearch.done'));
    Shell.endSheet({ result: 'win', after: END_AFTER_MS, stats: [[T('play.time'), Play.fmtClock(ms)], [T('play.best'), Play.fmtClock(best[k] || ms)]] });
  }

  function deal(s) {
    seed = s >>> 0; roundList = listNow(); list = wordsOf(roundList);
    g = generate(list, levelNow(), seed, Kid.pool(null, list.map(function (w) { return w.units; })));
    ms = 0; anchor = null; drag = null;
    if (Shell.clearRest) Shell.clearRest();
    build();
  }
  function begin() { deal(Shell.seed()); status.say(T('wordsearch.start')); }
  function save() { Play.save(SETTINGS_KEY, settings); }
  function menuOptions() {
    var lists = [[PICTURES, T('wordsearch.list.pictures')]].concat(themeNames().map(function (k) { return [k, T('words.theme.' + k)]; }));
    return [
      Play.optionRow(T('wordsearch.words'), lists, listNow(), function (v) { settings.list = v; save(); }),
      Play.optionRow(T('wordsearch.size'), [['easy', T('wordsearch.level.easy')], ['medium', T('wordsearch.level.medium')], ['hard', T('wordsearch.level.hard')]], settings.level, function (v) { settings.level = v; save(); })
    ];
  }
  $('ws-new').addEventListener('click', begin);

  // Watch and learn: each word of a small picture puzzle is found in turn, with where it starts and which way it runs.
  function watchStep(mine) {
    if (watch !== mine) return;
    if (over(g)) { mine.finish(T('wordsearch.watch.done')); return; }
    var i = 0, p, w;
    while (g.found.indexOf(i) >= 0) i++;
    p = g.placed[i]; w = list[p.at];
    mine.offer(T('wordsearch.watch.find', { word: shown(w), row: p.y + 1, col: p.x + 1, way: T('wordsearch.way.' + DIR_NAME[p.dx + ',' + p.dy]) }), function () {
      if (watch !== mine) return;
      tryLine(cellsOf(p), mine);
      watchStep(mine);
    });
  }
  Shell.game({
    inProgress: function () { return !!g && !over(g) && g.found.length > 0; },
    menu: function () { return { options: isDaily() ? [] : menuOptions() }; },
    stats: function () {
      var rows = [];
      [['p', 'wordsearch.list.pictures'], ['t', 'wordsearch.list.themes']].forEach(function (kind) {
        Object.keys(LEVELS).forEach(function (lv) { var v = best[kind[0] + '.' + lv]; if (v) rows.push([T('wordsearch.bestRow', { list: T(kind[1]), level: T('wordsearch.level.' + lv) }), Play.fmtClock(v)]); });
      });
      return rows;
    },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = { g: g, list: list, seed: seed, ms: ms, roundList: roundList }; watch = ctl;
        deal(Play.randomSeed());
        ctl.say(T('wordsearch.watch.intro')); watchStep(ctl);
      },
      stop: function (kind) {
        watch = null;
        if (kind === 'takeover') { parked = null; status.say(T('wordsearch.start')); paint(); return; }
        if (parked) { g = parked.g; list = parked.list; seed = parked.seed; ms = parked.ms; roundList = parked.roundList; parked = null; build(); }
      }
    }
  });

  // Leaving and coming back keeps the puzzle: its seed makes the same grid again, in the same language, and what was found stays found.
  function kept() {
    if (watch || !g || (!g.found.length && ms < TICK_MS)) return null;
    return { seed: seed, level: g.level, list: roundList, lang: Kid.lang(), found: g.found, lines: g.found.map(function (i) { return g.placed[i].line || null; }), ms: ms };
  }
  function takeUp(d) {
    if (!d || !LEVELS[d.level] || d.lang !== Kid.lang() || !Array.isArray(d.found)) return false;
    if (!isDaily()) { settings.level = d.level; settings.list = d.list; save(); }
    else if (d.level !== levelNow() || d.list !== listNow()) return false;
    deal(d.seed);
    g.found = d.found.filter(function (i) { return i >= 0 && i < g.placed.length; });
    g.found.forEach(function (i, n) { if (d.lines && d.lines[n]) g.placed[i].line = d.lines[n]; });
    ms = d.ms || 0;
    paint();
    if (over(g)) finish(); else status.say(T('wordsearch.start'));
    return true;
  }
  begin();
  root.setInterval(tick, TICK_MS);
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__wordsearch = { get g() { return g; }, get list() { return list; }, cellsOf: cellsOf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
