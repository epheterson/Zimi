/* ZimiGames: Kakuro, the page. Our own code, GPL-3.0. No network, no modules. The rules are kakuro-engine.js.

   It plays the way Sudoku does (sudoku.js), with Sudoku's pad, tools, strings and classes: pick a white square, then a
   digit; Pencil writes notes; the selection walks the white squares with the arrow keys and passes over the clues. A run
   with a digit twice, or full and adding up wrong, is marked on its squares and on its clue. Hint names a reason first
   and fills the square on a second press. The line under the grid lists the digit sets the selected square's runs allow
   (on by default on Easy). Puzzles are made a step at a time between frames, and the next one is made ahead while you play. */
(function (root) {
  'use strict';
  var E = root.KakuroEngine, Play = root.ArcadePlay, $ = Play.$, T = Play.T;
  var BEST_KEY = 'zimi.games.kakuro.best', SETTINGS_KEY = 'zimi.games.kakuro.settings';
  var SIZE_KEYS = E.SIZE_KEYS, DIFFICULTIES = E.DIFFICULTIES;
  var TICK_MS = 500, UNDO_MAX = 300, UNDO_KEPT = 100, END_AFTER_MS = 600, SET_MS = 120, WAVE_STEP_MS = 40, WAVE_END_AFTER_MS = 1100;
  var RUN_STEP_MS = 40, SPARE_GAP_MS = 60, MIN_CELL = 34, MAX_CELL = 60, FRAME_PX = 26, GUTTER_PX = 32, SETS_SHOWN = 4;
  var CHROME_PX = 460, WIDE_CHROME_PX = 150, COLUMN_PX = 960, SIDE_PX = 300, SIDE_GAP_PX = 24, WIDE = '(min-width: 760px) and (min-aspect-ratio: 1/1)';
  var DAILY_SIZE = 'medium', DAILY_DIFF = 'medium';
  Play.applyTheme();

  var els = {
    board: $('kk-board'), clock: $('kk-clock'), msg: $('kk-msg'), sets: $('kk-sets'), setsA: $('kk-sets-a'), setsD: $('kk-sets-d'), pencil: $('kk-pencil'), undo: $('kk-undo'),
    hint: $('kk-hint'), erase: $('kk-erase'), pad: $('kk-pad'), fresh: $('kk-new')
  };
  var line = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { size: 'small', diff: 'easy', sets: null }), best = Play.load(BEST_KEY, {});
  if (SIZE_KEYS.indexOf(settings.size) < 0) settings.size = 'small';
  if (DIFFICULTIES.indexOf(settings.diff) < 0) settings.diff = 'easy';
  var s = null, P = null, cellEls = [], padEls = [], ticker = 0, lastTick = 0, making = 0, spare = null, watch = null, parked = null;
  function levelName(d) { return T('sudoku.level.' + d); }
  function sizeName(z) { return T('kakuro.size.' + z); }
  function modeName(st) { return T('kakuro.mode', { size: sizeName(st.size), level: levelName(st.diff) }); }
  function bestKey(st) { return st.size + '.' + st.diff; }
  function bit(d) { return 1 << d; }
  function lang() { return document.documentElement.lang || 'en'; }
  // "1, 2 and 4" (or "1, 2 or 4") in the player's language, the digits in its numerals.
  function list(mask, type) {
    var ds = E.digitsOf(mask).map(function (d) { return Play.num(d); });
    try { return new Intl.ListFormat(lang(), { type: type || 'conjunction' }).format(ds); } catch (e) { return ds.join(', '); }
  }
  function showSets() { return settings.sets === true || settings.sets === false ? settings.sets : !!s && s.diff === 'easy'; }

  // ── the board ──
  function build() {
    els.board.textContent = '';
    cellEls = [];
    var frag = document.createDocumentFragment();
    for (var i = 0; i < s.w * s.h; i++) {
      var d = document.createElement('div');
      d.dataset.i = i;
      var clue = P.clue[i];
      if (s.sol[i]) { d.className = 'kk-c kk-w'; d.tabIndex = -1; }
      else if (clue) {
        d.className = 'kk-c kk-k';
        d.innerHTML = '<span class="kk-a"></span><span class="kk-d"></span>';
        if (clue.a) d.firstChild.textContent = Play.num(clue.a);
        if (clue.d) d.lastChild.textContent = Play.num(clue.d);
        d.setAttribute('aria-label', clue.a && clue.d ? T('kakuro.clueBoth', { a: clue.a, d: clue.d }) : clue.a ? T('kakuro.clueA', { a: clue.a }) : T('kakuro.clueD', { d: clue.d }));
      } else { d.className = 'kk-c kk-x'; d.setAttribute('aria-label', T('kakuro.blank')); }
      cellEls.push(d); frag.appendChild(d);
    }
    els.board.appendChild(frag);
    els.board.style.setProperty('--w', s.w);
    root.ZimiUtil.gridAria(els.board, cellEls, s.w);
    layout();
  }
  function buildPad() {
    for (var k = 1; k <= 9; k++) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'ar-btn su-num'; b.dataset.d = k; b.textContent = Play.num(k);
      b.setAttribute('aria-label', T('sudoku.digit', { n: k }));
      els.pad.appendChild(b); padEls.push(b);
    }
  }
  // The cell is as large as the room allows, never below MIN_CELL. On a phone the sets line, tools and pad sit under the grid
  // (CHROME_PX of height); on a wide screen they stand beside it (SIDE_PX of width, kakuro.css), so the grid gets the height.
  function sideBySide() { try { return matchMedia(WIDE).matches; } catch (e) { return false; } }
  function layout() {
    if (!s) return;
    var wide = sideBySide(), room = Play.room(wide ? WIDE_CHROME_PX : CHROME_PX);
    var across = Math.min(document.documentElement.clientWidth, COLUMN_PX) - GUTTER_PX - FRAME_PX - (wide ? SIDE_PX + SIDE_GAP_PX : 0);
    var cell = Math.floor(Math.min((across - (s.w + 1)) / s.w, (room.h - FRAME_PX - (s.h + 1)) / s.h, MAX_CELL));
    cell = Math.max(MIN_CELL, cell);
    var main = els.board.closest('.pl-main');
    main.style.setProperty('--cell', cell + 'px');
    main.style.setProperty('--side', wide ? SIDE_PX + 'px' : (cell * s.w + s.w + 1 + FRAME_PX) + 'px');
  }

  function noteHtml(mask) {
    var h = '';
    for (var d = 1; d <= 9; d++) h += '<i>' + (mask & bit(d) ? Play.num(d) : '') + '</i>';
    return h;
  }
  function runClause(k) {
    var run = P.runs[k];
    return T(run.dir === 'a' ? 'kakuro.runA' : 'kakuro.runD', { sum: run.sum, n: run.cells.length });
  }
  function cellLabel(i, bad) {
    var val = s.grid[i], what = val ? T('sudoku.value', { n: val }) : s.notes[i] ? T('sudoku.notes', { list: E.digitsOf(s.notes[i]).join(' ') }) : T('sudoku.empty');
    return T(bad ? 'kakuro.cellBad' : 'kakuro.cell', { row: Math.floor(i / s.w) + 1, col: i % s.w + 1, what: what, across: runClause(P.runOf[i][0]), down: runClause(P.runOf[i][1]) });
  }
  function render() {
    var wrong = E.mistakes(P, s.grid), badRun = {}, sel = s.sel, selRuns = sel >= 0 ? P.runOf[sel] : null, onClue = {};
    wrong.runs.forEach(function (k) { badRun[k] = true; });
    if (selRuns) { onClue[P.runs[selRuns[0]].clue + 'a'] = true; onClue[P.runs[selRuns[1]].clue + 'd'] = true; }
    for (var i = 0; i < cellEls.length; i++) {
      var el = cellEls[i];
      if (!s.sol[i]) {
        var c = P.clue[i];
        if (!c) continue;
        var ka = c.a ? P.runOf[i + 1][0] : -1, kd = c.d ? P.runOf[i + s.w][1] : -1;
        el.firstChild.className = 'kk-a' + (ka >= 0 && badRun[ka] ? ' bad' : '') + (onClue[i + 'a'] ? ' on' : '');
        el.lastChild.className = 'kk-d' + (kd >= 0 && badRun[kd] ? ' bad' : '') + (onClue[i + 'd'] ? ' on' : '');
        continue;
      }
      var val = s.grid[i], inRun = selRuns && (P.runOf[i][0] === selRuns[0] || P.runOf[i][1] === selRuns[1]);
      var cls = 'kk-c kk-w' + (val ? ' user' : '') + (wrong.cells[i] ? ' bad' : '') + (i === sel ? ' sel' : inRun ? ' peer' : '') + (el.classList.contains('flash') ? ' flash' : '');
      el.className = cls;
      var key = val ? String(val) : 'n' + s.notes[i];
      if (el.dataset.k !== key) {
        el.dataset.k = key;
        if (val) el.textContent = Play.num(val); else el.innerHTML = s.notes[i] ? '<span class="su-notes">' + noteHtml(s.notes[i]) + '</span>' : '';
      }
      el.setAttribute('aria-label', cellLabel(i, !!wrong.cells[i]));
      el.tabIndex = i === (sel >= 0 ? sel : firstWhite()) ? 0 : -1;
    }
    els.pencil.setAttribute('aria-pressed', String(s.pencil));
    els.undo.disabled = !s.hist.length || !!watch;
    paintSets();
  }
  function firstWhite() { for (var i = 0; i < s.sol.length; i++) if (s.sol[i]) return i; return 0; }
  // "Across 17 in 2: 8+9 · Down 6 in 3: 1+2+3": what the selected square's two runs can still be.
  // One line a run, each kept to one line (kakuro.css), so the layout never jumps as the selection moves.
  function paintSets() {
    var on = showSets() && s.sel >= 0 && !s.done;
    els.sets.hidden = !showSets();
    [els.setsA, els.setsD].forEach(function (el, ri) {
      if (!on) { el.textContent = ''; return; }
      var run = P.runs[P.runOf[s.sel][ri]], sets = E.runSets(run, s.grid);
      var shown = sets.slice(0, SETS_SHOWN).map(function (m) { return E.digitsOf(m).map(function (d) { return Play.num(d); }).join('+'); });
      if (sets.length > SETS_SHOWN) shown.push('…');
      el.textContent = T(ri ? 'kakuro.setsD' : 'kakuro.setsA', { sum: Play.num(run.sum), n: Play.num(run.cells.length), sets: shown.length ? shown.join('  ') : T('kakuro.setsNone') });
    });
  }

  // ── the clock ──
  function elapsed() { return s.elapsed + (ticker ? performance.now() - lastTick : 0); }
  function paintClock() { els.clock.textContent = Play.fmtClock(elapsed()); }
  function startClock() { if (ticker || !s || s.done || watch) return; lastTick = performance.now(); ticker = setInterval(paintClock, TICK_MS); }
  function stopClock() { if (!ticker) return; s.elapsed += performance.now() - lastTick; clearInterval(ticker); ticker = 0; paintClock(); }

  // ── playing ──
  function snap() {
    s.hist.push({ grid: s.grid.slice(), notes: s.notes.slice() });
    if (s.hist.length > UNDO_MAX) s.hist.shift();
  }
  function selectCell(i) { if (s.sol[i]) { s.sel = i; s.hintAt = -1; render(); } }
  // The arrow keys walk the white squares: the next one along the line, past any clue squares; the edge stops it.
  function moveSel(dr, dc) {
    var i = s.sel < 0 ? firstWhite() : s.sel, r = Math.floor(i / s.w), c = i % s.w;
    if (s.sel >= 0) {
      for (;;) {
        r += dr; c += dc;
        if (r < 0 || c < 0 || r >= s.h || c >= s.w) return;
        if (s.sol[r * s.w + c]) break;
      }
    }
    selectCell(r * s.w + c); cellEls[r * s.w + c].focus();
  }
  function refuse(text) { ZimiShell.shake(els.board); line.reason(text); }
  function baseLine() { return s && s.pencil ? T('sudoku.pencilOn') : s ? modeName(s) : ''; }
  function flash(el, delay) {
    if (ZimiShell.reducedMotion()) return;
    el.style.animationDelay = delay + 'ms'; el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
    setTimeout(function () { el.classList.remove('flash'); el.style.animationDelay = ''; }, delay + 700);
  }
  function runRight(run, grid) {
    var seen = 0, sum = 0;
    return run.cells.every(function (x) { var d = grid[x]; if (!d || (seen & bit(d))) return false; seen |= bit(d); sum += d; return true; }) && sum === run.sum;
  }
  // A run that comes right ripples along its squares; one that goes wrong says why.
  function afterPlace(i, d, before) {
    var said = false;
    P.runOf[i].forEach(function (k) {
      var run = P.runs[k];
      if (runRight(run, s.grid) && !runRight(run, before)) run.cells.forEach(function (x, n) { flash(cellEls[x], n * RUN_STEP_MS); });
      if (said) return;
      if (run.cells.some(function (x) { return x !== i && s.grid[x] === d; })) { line.reason(T('kakuro.repeat', { n: Play.num(d) })); said = true; }
      else if (E.mistakes({ runs: [run] }, s.grid).runs.length) { line.reason(T('kakuro.badSum', { sum: Play.num(run.sum) })); said = true; }
    });
  }
  function enter(d, forceNote) {
    if (!s || s.done || watch) return;
    if (s.sel < 0) { refuse(T('sudoku.pickCell')); return; }
    var i = s.sel, note = s.pencil !== !!forceNote, before = s.grid.slice();
    if (note) {
      if (s.grid[i]) { refuse(T('sudoku.noteOnNumber')); return; }
      snap(); s.notes[i] ^= bit(d);
    } else if (s.grid[i] === d) { erase(); return; }   // the same digit again takes it back
    else {
      snap(); s.grid[i] = d; s.notes[i] = 0;
      P.runOf[i].forEach(function (k) { P.runs[k].cells.forEach(function (x) { s.notes[x] &= ~bit(d); }); });
    }
    afterChange();
    if (note || s.done) return;
    if (!ZimiShell.reducedMotion() && cellEls[i].animate) cellEls[i].animate([{ scale: 0.7 }, { scale: 1 }], { duration: SET_MS, easing: 'ease-out' });
    afterPlace(i, d, before);
  }
  function erase() {
    if (!s || s.done || watch || s.sel < 0 || (!s.grid[s.sel] && !s.notes[s.sel])) return;
    snap(); s.grid[s.sel] = 0; s.notes[s.sel] = 0; afterChange();
  }
  function undo() {
    if (!s || s.done || watch) return;
    var h = s.hist.pop();
    if (!h) return;
    s.grid = h.grid; s.notes = h.notes; afterChange(true);
  }
  // Hint: a run with a mistake first; else the next deduction's reason, with its square selected. Pressed again on the
  // same square with nothing changed, it fills the square.
  function hint() {
    if (!s || s.done || watch) return;
    var wrong = E.mistakes(P, s.grid), badCells = Object.keys(wrong.cells).map(Number);
    if (badCells.length) { s.sel = badCells[0]; s.hintAt = -1; render(); cellEls[s.sel].focus(); line.say(T('kakuro.hint.mistake')); return; }
    var step = E.nextStep(P, s.grid);
    if (!step) return;
    var r = Math.floor(step.cell / s.w) + 1, c = step.cell % s.w + 1;
    if (s.hintAt === step.cell && s.sel === step.cell) {
      snap(); s.grid[step.cell] = step.digit; s.notes[step.cell] = 0; s.hintAt = -1;
      afterChange();
      if (!s.done) line.say(T('sudoku.hintOnly', { row: r, col: c, n: Play.num(step.digit) }));
      return;
    }
    s.sel = step.cell; render(); cellEls[step.cell].focus();
    s.hintAt = step.cell;
    line.say(reasonText(step, 'kakuro.hint.'));
  }
  // One sentence for a step, for the hint (no digit: the player concludes it) or for Watch to learn (with the square and its digit).
  function reasonText(step, prefix) {
    var vars = { row: Play.num(Math.floor(step.cell / s.w) + 1), col: Play.num(step.cell % s.w + 1), d: Play.num(step.digit) }, run;
    if (step.why === 'last') {
      run = P.runs[step.run];
      vars.sum = Play.num(run.sum); vars.rest = Play.num(step.rest.reduce(function (a, b) { return a + b; }, 0));
      return T(prefix + (run.dir === 'a' ? 'lastA' : 'lastD'), vars);
    }
    if (step.why === 'one') {
      run = P.runs[step.run];
      vars.sum = Play.num(run.sum); vars.n = run.cells.length; vars.set = list(step.set);
      return T(prefix + (run.dir === 'a' ? 'oneA' : 'oneD'), vars);
    }
    if (step.why === 'cross') { vars.a = list(step.aDigits, 'disjunction'); vars.b = list(step.dDigits, 'disjunction'); return T(prefix + 'cross', vars); }
    return T(prefix + 'reason', vars);
  }
  function afterChange(noCheck) {
    s.hintAt = -1;
    render();
    line.say(baseLine());
    if (noCheck || !s.grid.every(function (v, i) { return v || !s.sol[i]; })) return;
    if (E.solved(P, s.grid)) win(); else line.reason(T('kakuro.notYet'));
  }
  function win() {
    stopClock(); s.done = true; s.sel = -1;
    var ms = s.elapsed, key = bestKey(s), record = Play.keepBest(BEST_KEY, best, key, ms, true);   // a puzzle the demo played is no best time
    render();
    var wave = !ZimiShell.reducedMotion();
    if (wave) cellEls.forEach(function (el, i) { if (s.sol[i]) flash(el, (Math.floor(i / s.w) + i % s.w) * WAVE_STEP_MS); });
    ZimiShell.endSheet({ result: 'win', after: wave ? WAVE_END_AFTER_MS : END_AFTER_MS, stats: [[T('play.time'), Play.fmtClock(ms)], [T('play.best'), Play.fmtClock(best[key] || ms)]] });
  }

  // ── new games ──
  function fresh(p) {
    return { w: p.w, h: p.h, sol: p.sol, size: p.size, diff: p.diff, grid: p.sol.map(function () { return 0; }), notes: p.sol.map(function () { return 0; }),
      elapsed: 0, hist: [], sel: -1, hintAt: -1, pencil: false, done: false };
  }
  function begin(next) {
    s = next; P = E.build(s.w, s.h, s.sol);
    build(); render(); line.say(baseLine()); paintClock(); startClock();
  }
  // Made one attempt per frame, so the page never stalls; done(puzzle) when it has one. A newer request cancels an older one.
  function make(size, diff, done, gap) {
    var mine = ++making, m = E.maker(size, diff);
    (function step() {
      if (mine !== making) return;
      var got = m.step();
      if (got) done(got); else setTimeout(step, gap || 0);
    })();
  }
  // The next puzzle at the chosen size and level is made while this one is played, so New game is instant.
  function makeSpare() {
    if (ZimiShell.daily || watch || (spare && spare.size === settings.size && spare.diff === settings.diff)) return;
    var size = settings.size, diff = settings.diff, m = E.maker(size, diff);
    spare = null;
    (function step() {
      if (settings.size !== size || settings.diff !== diff || watch) return;
      var got = m.step();
      if (got) spare = got; else setTimeout(step, SPARE_GAP_MS);
    })();
  }
  function newGame(size, diff) {
    stopClock();
    if (spare && spare.size === size && spare.diff === diff && !ZimiShell.daily) { var p = spare; spare = null; begin(fresh(p)); makeSpare(); return; }
    line.say(T('sudoku.making'));
    make(size, diff, function (got) { begin(fresh(got)); makeSpare(); });
  }
  // Size and level are the real choices, so they sit in the New game pane; Start makes the puzzle.
  function menuOptions() {
    return [
      Play.optionRow(T('kakuro.size'), SIZE_KEYS.map(function (z) { return [z, sizeName(z)]; }), settings.size, function (v) { settings.size = v; Play.save(SETTINGS_KEY, settings); }),
      Play.optionRow(T('sudoku.level'), DIFFICULTIES.map(function (d) { return [d, levelName(d)]; }), settings.diff, function (v) { settings.diff = v; Play.save(SETTINGS_KEY, settings); })
    ];
  }
  function setsRow() {
    return Play.optionRow(T('kakuro.sets'), [[true, T('shell.on')], [false, T('shell.off')]], showSets(), function (v) { settings.sets = v; Play.save(SETTINGS_KEY, settings); if (s) paintSets(); });
  }
  els.fresh.addEventListener('click', function () { newGame(settings.size, settings.diff); });

  // Watch to learn: a fresh small easy puzzle solved one square at a time, each with its reason (the hint's steps, in order).
  function watchStep(mine) {
    if (watch !== mine) return;
    var step = E.nextStep(P, s.grid);
    if (!step) { mine.finish(T('kakuro.watch.done')); return; }
    s.sel = step.cell; render();
    mine.offer(reasonText(step, 'kakuro.watch.'), function () {
      if (watch !== mine) return;
      s.grid[step.cell] = step.digit;
      render(); watchStep(mine);
    });
  }
  ZimiShell.game({
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        stopClock(); parked = s; watch = ctl; making++;   // a puzzle still being made for New game is dropped: it would land on the demo
        s = fresh(E.generate('small', 'easy')); P = E.build(s.w, s.h, s.sol);
        build(); render(); ctl.say(T('kakuro.watch.intro')); watchStep(ctl);
      },
      // takeover: the demo's puzzle goes on as yours; stop: your own game comes back
      stop: function (kind) {
        watch = null;
        if (kind === 'takeover') { parked = null; s.sel = -1; if (E.solved(P, s.grid)) { s.done = true; render(); } else { render(); startClock(); } return; }
        if (parked) { s = parked; parked = null; P = E.build(s.w, s.h, s.sol); build(); render(); line.say(baseLine()); if (kind === 'stop') startClock(); }
        else if (kind === 'stop') newGame(settings.size, settings.diff);   // nothing of the player's yet (the first puzzle was still being made)
      }
    }
  });
  ZimiShell.game({
    hints: true,
    inProgress: function () { return !!s && !s.done && s.grid.some(Boolean); },
    menu: function () { return { options: menuOptions() }; },
    settings: function () { return [setsRow()]; },
    stats: function () {
      var rows = [];
      SIZE_KEYS.forEach(function (z) { DIFFICULTIES.forEach(function (d) { var b = best[z + '.' + d]; if (b) rows.push([T('kakuro.bestRow', { size: sizeName(z), level: levelName(d) }), Play.fmtClock(b)]); }); });
      return rows;
    }
  });

  els.board.addEventListener('pointerdown', function (e) {
    if (!s || watch) return;
    var t = e.target.closest && e.target.closest('.kk-c');
    if (!t) return;
    var i = Number(t.dataset.i);
    if (s.sol[i]) { selectCell(i); t.focus(); } else if (!s.done) line.reason(T('kakuro.clueCell'));
  });
  els.pad.addEventListener('click', function (e) { var b = e.target.closest('.su-num'); if (b) enter(Number(b.dataset.d)); });
  function togglePencil() { if (!s || watch) return; s.pencil = !s.pencil; render(); line.say(baseLine()); }
  els.pencil.addEventListener('click', togglePencil);
  els.erase.addEventListener('click', erase);
  els.undo.addEventListener('click', undo);
  els.hint.addEventListener('click', hint);
  Play.onHidden(function () { if (s) stopClock(); });
  // The clock waits while the Menu or any sheet is up, and starts again only if it was running.
  var clockHeld = false;
  ZimiShell.onHold(function (on) {
    if (!s) return;
    if (on) { clockHeld = !!ticker; stopClock(); } else if (clockHeld) { clockHeld = false; startClock(); }
  });
  document.addEventListener('visibilitychange', function () { if (!document.hidden && s && !document.querySelector('.ar-sheet:not([hidden])')) startClock(); });

  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || !s || watch) return;
    if (document.querySelector('.ar-sheet:not([hidden])')) return;
    var k = e.key, handled = true;
    if (k === 'ArrowUp') moveSel(-1, 0); else if (k === 'ArrowDown') moveSel(1, 0);
    else if (k === 'ArrowLeft') moveSel(0, -1); else if (k === 'ArrowRight') moveSel(0, 1);
    else if (/^Digit[1-9]$/.test(e.code) && e.shiftKey) enter(Number(e.code.slice(5)), true); // Shift+digit: a note without switching
    else if (k >= '1' && k <= '9') enter(Number(k));
    else if (k === 'Backspace' || k === 'Delete' || k === '0') erase();
    else if (k === 'n' || k === 'N' || k === 'p' || k === 'P') togglePencil();
    else if (k === 'z' || k === 'Z' || k === 'u' || k === 'U') undo();
    else if (k === 'h' || k === 'H') hint();
    else handled = false;
    if (handled) e.preventDefault();
  });

  function okArray(a, n) { return Array.isArray(a) && a.length === n && a.every(function (v) { return typeof v === 'number' && v >= 0 && v <= 0x3FE; }); }
  function restore() {
    var saved = ZimiShell.saved(), dim = saved && E.SIZES[saved.size];
    if (!saved || !dim || saved.w !== dim.w || saved.h !== dim.h || DIFFICULTIES.indexOf(saved.diff) < 0) return null;
    var n = dim.w * dim.h;
    if (!okArray(saved.sol, n) || !okArray(saved.grid, n) || saved.sol.some(function (v) { return v > 9; }) || saved.grid.some(function (v) { return v > 9; })) return null;
    var st = fresh(saved);
    st.grid = saved.grid; st.notes = okArray(saved.notes, n) ? saved.notes : st.notes; st.elapsed = +saved.elapsed || 0; st.done = !!saved.done;
    st.hist = Array.isArray(saved.hist) ? saved.hist.filter(function (h) { return h && okArray(h.grid, n) && okArray(h.notes, n); }).slice(-UNDO_KEPT) : [];
    return st;
  }

  buildPad();
  window.addEventListener('resize', layout);
  var kept = restore();
  if (kept) {
    begin(kept);
    // A solved puzzle comes back to its end sheet, not to a fresh one.
    if (s.done) { stopClock(); ZimiShell.endSheet({ result: 'win', after: 0, stats: [[T('play.time'), Play.fmtClock(s.elapsed)], [T('play.best'), Play.fmtClock(best[bestKey(s)] || s.elapsed)]] }); }
    makeSpare();
  } else if (ZimiShell.daily) newGame(DAILY_SIZE, DAILY_DIFF);   // a daily is a medium grid at medium
  else newGame(settings.size, settings.diff);
  // While Watch to learn plays, your own game (parked) is what is kept.
  ZimiShell.persist({ save: function () {
    var st = watch ? parked : s;
    return !st ? null : { w: st.w, h: st.h, sol: st.sol, size: st.size, diff: st.diff, grid: st.grid, notes: st.notes, elapsed: st === s ? elapsed() : st.elapsed, done: st.done, hist: st.hist.slice(-UNDO_KEPT) };
  } });
  // A read-only window onto the live game, for the browser tests.
  root.__kakuro = { get s() { return s; }, get P() { return P; }, get spare() { return spare; } };
})(this);
