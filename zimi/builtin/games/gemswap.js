/* ZimiGames: Gem Swap, the page. Our own code, GPL-3.0. No network, no fonts, no modules.
   The rules are gemswap-engine.js; this draws the board, takes the swaps and plays each result out: the swap, the pops, the
   powers going off, the falls and the new gems, one cascade after another. */
(function (root) {
  'use strict';
  if (typeof document === 'undefined') return;
  var E = root.GemSwapEngine, Play = root.ArcadePlay, U = root.ZimiUtil, $ = Play.$, T = Play.T;
  var SWAP_MS = 150, POP_MS = 200, FALL_MS = 120, FALL_ROW_MS = 45, SHUFFLE_MS = 360, BEAM_MS = 280, END_AFTER_MS = 600;
  var IDLE_HINT_MS = 5000, DRAG_PX = 16, TAP_PX = 10, MAX_CELL = 72, MIN_CELL = 36, CHROME_PX = 250, SIDE_PX = 26;
  var SPARKS = 3, SPARK_CAP = 42, SPARK_PX = 26, BIG_COMBO = 3, BIG_CLEAR = 12;
  var NOTE_HZ = 523.25, NOTE_STEP = 2, NOTE_MS = 130, SEMITONES = 12;
  var SETTINGS_KEY = 'zimi.games.gemswap.settings', PROGRESS_KEY = 'zimi.games.gemswap.progress', BEST_KEY = 'zimi.games.gemswap.best';
  var KIND_IDS = ['circle', 'square', 'triangle', 'diamond', 'hexagon', 'heart'];
  var DEMO_SEED = 7, DEMO_MOVES = 8;
  Play.applyTheme();

  var els = {
    main: $('gw-main'), board: $('gw-board'), gems: $('gw-gems'), fx: $('gw-fx'), msg: $('gw-msg'), hint: $('gw-hint'), fresh: $('gw-new'),
    level: $('gw-level'), lvCell: $('gw-lv-cell'), moves: $('gw-moves'), score: $('gw-score'), goal: $('gw-goal'), goalLabel: $('gw-goal-label'),
    goalCell: $('gw-goal-cell'), bar: $('gw-bar'), barFill: $('gw-bar-fill')
  };
  var note = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { mode: 'levels' });
  var progress = Play.load(PROGRESS_KEY, { level: 1, top: 0 });
  var best = Play.load(BEST_KEY, { endless: 0, combo: 0 });
  var g, cells = [], gemEls = {}, cs = 48, busy = false, sel = null, hinted = null, idle = 0, watch = null, endShown = false;

  function still() { return Play.reducedMotion(); }
  function ms(n) { return still() ? 0 : ZimiShell.ms(n); }
  function wait(n) { return new Promise(function (r) { setTimeout(r, ms(n)); }); }
  function hintsOn() { return ZimiShell.settings.get('hints') !== 'off'; }

  // ── words ──
  function kindName(k) { return k < 0 ? T('gemswap.prism') : T('gemswap.kind.' + KIND_IDS[k]); }
  function gemLabel(c) {
    if (!c) return '';
    if (c.s === 'p') return T('gemswap.prism');
    return c.s ? T('gemswap.power.' + c.s, { gem: kindName(c.k) }) : kindName(c.k);
  }
  function goalLine() {
    if (g.mode !== 'levels') return T('gemswap.endlessGoal', { n: Play.num(g.goal.moves) });
    var c = g.goal.collect, s = g.goal.score;
    if (c && s) return T('gemswap.goalBoth', { n: Play.num(c.n), gem: kindName(c.k), score: Play.num(s) });
    if (c) return T('gemswap.goalGems', { n: Play.num(c.n), gem: kindName(c.k) });
    return T('gemswap.goalScore', { score: Play.num(s) });
  }

  // ── drawing a gem ──
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var POWER_ART = {
    h: '<path class="gw-power-edge" d="M14 40H86M14 60H86"/><path class="gw-power" d="M14 40H86M14 60H86"/>',
    v: '<path class="gw-power-edge" d="M40 14V86M60 14V86"/><path class="gw-power" d="M40 14V86M60 14V86"/>',
    b: '<circle class="gw-ring" cx="50" cy="50" r="47"/>',
    p: '<path class="gw-star" d="M50 14 58 40 86 42 64 58 72 86 50 70 28 86 36 58 14 42 42 40z"/>'
  };
  function gemArt(c, size) {
    var k = c.s === 'p' ? 0 : c.k;
    var inner = c.s === 'p' ? '<use class="gw-body" href="#gw-s0"/>' :
      '<use class="gw-body" href="#gw-s' + k + '"/><use class="gw-facet" href="#gw-f' + k + '"/><circle class="gw-shine" cx="34" cy="30" r="5"/>';
    return '<svg viewBox="0 0 100 100"' + (size ? ' width="' + size + '" height="' + size + '"' : '') + ' aria-hidden="true" focusable="false">' + inner + (c.s ? POWER_ART[c.s] : '') + '</svg>';
  }
  function makeGem(c, i, fromRow) {
    var el = document.createElement('div');
    el.className = 'gw-gem'; el.dataset.k = c.s === 'p' ? -1 : c.k; el.dataset.s = c.s || '';
    el.innerHTML = gemArt(c);
    place(el, i, fromRow, 0);
    els.gems.appendChild(el); gemEls[c.id] = el;
    return el;
  }
  // A gem at cell i (or `row` rows above it, for one about to drop in), moving there over `dur` ms.
  function place(el, i, row, dur) {
    var p = E.xy(g, i), y = row === undefined || row === null ? p[1] : row;
    el.style.transitionDuration = (dur || 0) + 'ms';
    el.style.transform = 'translate(' + (p[0] * cs) + 'px,' + (y * cs) + 'px)';
  }
  function centre(i) { var p = E.xy(g, i); return [p[0] * cs + cs / 2, p[1] * cs + cs / 2]; }

  // The DOM made to agree with the game: one element per gem, each where the rules say.
  function sync() {
    var seen = {};
    g.cells.forEach(function (c, i) {
      seen[c.id] = true;
      var el = gemEls[c.id];
      if (!el || el.dataset.s !== (c.s || '')) { if (el) el.remove(); el = makeGem(c, i); }
      el.classList.remove('gw-pop', 'gw-born', 'gw-hint');
      place(el, i, null, 0);
    });
    Object.keys(gemEls).forEach(function (id) { if (!seen[id]) { gemEls[id].remove(); delete gemEls[id]; } });
    labels();
  }
  function labels() {
    if (!g) return;
    cells.forEach(function (b, i) {
      b.setAttribute('aria-label', gemLabel(g.cells[i]));
      b.classList.toggle('gw-sel', sel === i);
      b.setAttribute('aria-selected', sel === i ? 'true' : 'false');
    });
  }

  // ── layout ──
  function layout() {
    var vw = document.documentElement.clientWidth, vh = root.innerHeight;
    var byW = Math.floor((Math.min(vw, 760) - SIDE_PX - 14) / E.W), byH = Math.floor((vh - CHROME_PX) / E.H);
    cs = Math.max(MIN_CELL, Math.min(MAX_CELL, byW, byH));
    els.main.style.setProperty('--cs', cs + 'px');
    if (g) sync();
  }
  function makeCells() {
    for (var i = 0; i < E.W * E.H; i++) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'gw-cell'; b.dataset.at = i;
      els.board.appendChild(b); cells.push(b);
    }
    U.gridAria(els.board, cells, E.W);
    U.gridRove(els.board, cells, E.W, E.H);
    cells.forEach(function (b, i) { b.addEventListener('click', function (e) { if (e.detail === 0) pick(i); }); });
  }

  // ── the HUD ──
  function gemIcon(k) { return gemArt({ k: k, s: '' }); }
  function hud() {
    var levels = g.mode === 'levels';
    els.lvCell.hidden = !levels;
    els.level.textContent = Play.num(g.level);
    els.moves.textContent = Play.num(E.movesLeft(g));
    els.score.textContent = Play.num(g.score);
    var c = g.goal.collect;
    if (levels && c) {
      var left = Math.max(0, c.n - (g.collected[c.k] || 0));
      els.goalLabel.textContent = kindName(c.k);
      els.goal.innerHTML = gemIcon(c.k); els.goal.dataset.k = c.k;
      els.goal.appendChild(document.createTextNode(Play.num(left)));
      els.goal.setAttribute('aria-label', T('gemswap.goalLeft', { gem: kindName(c.k), n: Play.num(left) }));
    } else {
      els.goalLabel.textContent = levels ? T('gemswap.goal') : T('play.best');
      els.goal.textContent = Play.num(levels ? g.goal.score : Math.max(best.endless || 0, g.score));
      els.goal.removeAttribute('aria-label');
    }
    var target = levels && g.goal.score;
    els.bar.hidden = !target;
    if (target) els.barFill.style.width = Math.min(100, g.score / target * 100) + '%';
    els.hint.disabled = busy || g.over;
  }

  // ── juice ──
  function sparks(list) {
    if (still()) return;
    var n = 0;
    list.forEach(function (c) {
      var at = centre(c.at), k = c.s === 'p' ? -1 : c.k;
      for (var j = 0; j < SPARKS && n < SPARK_CAP; j++, n++) {
        var s = document.createElement('i'), ang = Math.random() * Math.PI * 2, r = SPARK_PX * (0.6 + Math.random() * 0.6);
        s.className = 'gw-spark'; s.style.setProperty('--c', k < 0 ? 'var(--gem-power)' : 'var(--gem' + k + ')');
        els.fx.appendChild(s);
        var a = s.animate([{ transform: 'translate(' + at[0] + 'px,' + at[1] + 'px) scale(1)', opacity: 1 },
          { transform: 'translate(' + (at[0] + Math.cos(ang) * r) + 'px,' + (at[1] + Math.sin(ang) * r) + 'px) scale(0.3)', opacity: 0 }],
        { duration: ms(360), easing: 'cubic-bezier(.2,.7,.4,1)' });
        a.onfinish = s.remove.bind(s);
      }
    });
  }
  function beam(f) {
    if (still()) return;
    var p = E.xy(g, f.at), kinds = String(f.s);
    function add(cls, x, y, w, h) {
      var b = document.createElement('i');
      b.className = cls; b.style.left = x + 'px'; b.style.top = y + 'px'; b.style.width = w + 'px'; b.style.height = h + 'px';
      els.fx.appendChild(b); setTimeout(function () { b.remove(); }, BEAM_MS + 60);
    }
    var thick = cs * 0.3, wide = /b/.test(kinds) && kinds.length > 1 ? 1 : 0;
    if (/[hv]/.test(kinds) && kinds.length > 1 || kinds === 'h') for (var d = -wide; d <= wide; d++) add('gw-beam', 0, (p[1] + d) * cs + (cs - thick) / 2, cs * g.w, thick);
    if (/[hv]/.test(kinds) && kinds.length > 1 || kinds === 'v') for (var e = -wide; e <= wide; e++) add('gw-beam', (p[0] + e) * cs + (cs - thick) / 2, 0, thick, cs * g.h);
    if (kinds === 'b' || kinds === 'bb') { var r = kinds === 'bb' ? 2.5 : 1.5; add('gw-blast', (p[0] + 0.5 - r) * cs, (p[1] + 0.5 - r) * cs, r * 2 * cs, r * 2 * cs); }
  }
  function callout(text, big) {
    var c = document.createElement('div');
    c.className = 'gw-callout' + (big ? ' gw-big' : ''); c.textContent = text; c.setAttribute('aria-hidden', 'true');
    els.board.appendChild(c);
    setTimeout(function () { c.remove(); }, 1000);
  }
  function chime(combo, power) {
    Play.tone(NOTE_HZ * Math.pow(2, (combo - 1) * NOTE_STEP / SEMITONES), NOTE_MS, power ? 0.2 : 0.14);
    Play.haptic(power ? [12, 30, 12] : 10);
  }

  // ── playing a result out ──
  function setBusy(on) { busy = on; els.hint.disabled = on || g.over; if (!on) armIdle(); }
  function swapGems(a, b, dur) {
    var ea = gemEls[g.cells[a] && g.cells[a].id], eb = gemEls[g.cells[b] && g.cells[b].id];
    return { a: ea, b: eb, go: function (to) { if (ea) place(ea, to ? b : a, null, dur); if (eb) place(eb, to ? a : b, null, dur); } };
  }
  // A swap that makes nothing: the two gems trade places, slide back and give a small shake.
  function refused(a, b, mine) {
    var s = swapGems(a, b, ms(SWAP_MS));
    s.go(true);
    Play.haptic(25);
    ZimiShell.cue('error');
    return wait(SWAP_MS).then(function () {
      if (mine !== board) return null;
      s.go(false);
      return wait(SWAP_MS);
    }).then(function () { if (mine !== board) return; [s.a, s.b].forEach(function (el) { if (el) ZimiShell.shake(el); }); note.reason(T('gemswap.noMatch')); });
  }
  // The board a replay belongs to: a new game, a kept one taken up or a demo starts another, and a replay of the old one stops
  // where it is (gem ids start again at 1 on a new board, so it would move the new board's gems).
  var board = 0;
  function playStep(step, mine) {
    if (mine !== board) return null;
    step.fired.forEach(beam);
    step.cleared.forEach(function (c) { var el = gemEls[c.id]; if (el) { el.classList.add('gw-pop'); } });
    sparks(step.cleared);
    chime(step.combo, step.fired.length > 0);
    var sum = [0, 0];
    step.cleared.forEach(function (c) { var p = centre(c.at); sum[0] += p[0]; sum[1] += p[1]; });
    if (step.cleared.length && !still()) Play.float(els.board, '+' + Play.num(step.gain), sum[0] / step.cleared.length + 7, sum[1] / step.cleared.length);
    if (step.combo >= 2) callout(T('gemswap.combo', { n: Play.num(step.combo) }), step.combo >= BIG_COMBO);
    if ((step.combo >= BIG_COMBO || step.cleared.length >= BIG_CLEAR) && !still()) { els.board.classList.remove('gw-pulse'); void els.board.offsetWidth; els.board.classList.add('gw-pulse'); }
    return wait(POP_MS).then(function () {
      if (mine !== board) return null;
      step.cleared.forEach(function (c) { var el = gemEls[c.id]; if (el) { el.remove(); delete gemEls[c.id]; } });
      step.made.forEach(function (c) { var el = makeGem(c, c.at); el.classList.add('gw-born'); });
      var longest = 0;
      step.falls.forEach(function (f) { var d = FALL_MS + FALL_ROW_MS * f.rows; longest = Math.max(longest, d); if (gemEls[f.id]) place(gemEls[f.id], f.to, null, ms(d)); });
      step.spawns.forEach(function (s) {
        var el = makeGem(s, s.at, E.xy(g, s.at)[1] + s.fromRow), d = FALL_MS + FALL_ROW_MS * -s.fromRow;
        longest = Math.max(longest, d);
        void el.offsetWidth;
        place(el, s.at, null, ms(d));
      });
      return wait(longest);
    });
  }
  // The rules have already moved on: the swap is drawn from the ids that stood at a and b before it.
  function playOut(res, a, b, before, mine) {
    var ea = gemEls[before[0]], eb = gemEls[before[1]];
    if (ea) place(ea, b, null, ms(SWAP_MS));
    if (eb) place(eb, a, null, ms(SWAP_MS));
    var chain = wait(SWAP_MS);
    res.steps.forEach(function (step) { chain = chain.then(function () { return playStep(step, mine); }); });
    return chain.then(function () {
      if (res.reshuffle && mine === board) {
        note.reason(T('gemswap.reshuffled'), 2500);
        res.reshuffle.forEach(function (c) { var el = gemEls[c.id]; if (el) place(el, c.at, null, ms(SHUFFLE_MS)); });
        return wait(SHUFFLE_MS);
      }
    });
  }

  // ── a move ──
  // What a move earned is kept the moment the rules accept it: a reload during its cascade finds the finished board saved, and
  // the level it unlocked already unlocked. A demo, and a game taken over from one, earn nothing.
  function record(top) {
    if (watch || !ZimiShell.mayRecord()) return;
    if (top > (best.combo || 0)) Play.keepBest(BEST_KEY, best, 'combo', top);
    if (!g.over) return;
    if (g.mode !== 'levels') { Play.keepBest(BEST_KEY, best, 'endless', g.score); return; }
    if (!g.won) return;
    Play.keepBest(PROGRESS_KEY, progress, 'top', g.level);
    if (g.level >= progress.level) { progress.level = Math.min(E.LEVELS, g.level + 1); Play.save(PROGRESS_KEY, progress); }
  }
  function trySwap(a, b, own) {
    if (busy || !g || g.over || (watch && own !== watch)) return Promise.resolve(false);
    if (b < 0 || b >= g.cells.length || !E.adjacent(g, a, b)) return Promise.resolve(false);
    clearHint(); select(null);
    var before = [g.cells[a].id, g.cells[b].id], res = E.swap(g, a, b), mine = board;
    setBusy(true);
    if (!res.ok) return refused(a, b, mine).then(function () { if (mine === board) setBusy(false); return false; });
    record(res.steps.reduce(function (m, s) { return Math.max(m, s.combo); }, 0));
    if (!watch) ZimiShell.saveNow();
    return playOut(res, a, b, before, mine).then(function () {
      if (mine !== board) return false;   // the board was replaced while this move played out
      sync(); hud();
      setBusy(false);
      if (g.over) finish(); else if (!res.reshuffle) note.say(goalLine());
      return true;
    });
  }
  function neighbour(i, dir) {
    var p = E.xy(g, i), d = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] }[dir];
    if (!d) return -1;
    var x = p[0] + d[0], y = p[1] + d[1];
    return x < 0 || y < 0 || x >= g.w || y >= g.h ? -1 : y * g.w + x;
  }

  // A tap or Enter: pick a gem, or swap it with the one picked before it when they touch.
  function select(i) { sel = i; labels(); }
  function pick(i) {
    if (busy || !g || g.over || watch) return;
    clearHint(); armIdle();
    if (sel === null) { select(i); ZimiShell.cue('move'); return; }
    if (sel === i) { select(null); return; }
    if (E.adjacent(g, sel, i)) { var from = sel; trySwap(from, i); return; }
    select(i);
  }

  // ── hints ──
  function clearHint() {
    if (!hinted) return;
    hinted.forEach(function (i) { var c = g.cells[i], el = c && gemEls[c.id]; if (el) el.classList.remove('gw-hint'); cells[i].classList.remove('gw-hinted'); });
    hinted = null;
  }
  function showHint(say) {
    if (!g || g.over || busy) return;
    clearHint();
    var m = E.findMoves(g)[0];
    if (!m) return;
    hinted = [m.a, m.b];
    hinted.forEach(function (i) { var el = gemEls[g.cells[i].id]; if (el) el.classList.add('gw-hint'); cells[i].classList.add('gw-hinted'); });
    if (say) note.reason(T('gemswap.hintLine', { a: gemLabel(g.cells[m.a]), b: gemLabel(g.cells[m.b]) }), 3000);
  }
  function armIdle() {
    clearTimeout(idle);
    if (!g || g.over || watch || !hintsOn()) return;
    idle = setTimeout(function () { if (!busy && !watch && !document.querySelector('.ar-sheet:not([hidden])')) showHint(false); }, IDLE_HINT_MS);
  }
  els.hint.addEventListener('click', function () { armIdle(); showHint(true); });

  // ── the end ──
  function levelStats() { return [[T('play.score'), Play.num(g.score)], [T('gemswap.movesLeft'), Play.num(E.movesLeft(g))]]; }
  function showEnd(after) {
    if (endShown) return;
    endShown = true;
    if (g.mode === 'levels') {
      if (g.won) {
        var next = Math.min(E.LEVELS, g.level + 1), last = g.level >= E.LEVELS;
        ZimiShell.endSheet({ result: 'win', after: after, stats: levelStats(), newLabel: last ? undefined : T('shell.nextLevel'), onNew: function () { newGame(last ? g.level : next); } });
      } else {
        ZimiShell.endSheet({ result: 'lose', after: after, stats: [[T('play.score'), Play.num(g.score)], [T('play.level'), Play.num(g.level)]] });
      }
    } else {
      ZimiShell.endSheet({ result: 'over', after: after, stats: [[T('play.score'), Play.num(g.score)], [T('play.best'), Play.num(Math.max(best.endless || 0, g.score))]] });
    }
  }
  function finish() {
    clearTimeout(idle); clearHint(); select(null);
    if (watch) return;   // a demo ends in its own sentence
    if (g.mode === 'levels') note.say(g.won ? T('gemswap.cleared', { n: Play.num(g.level) }) : T('gemswap.outOfMoves'));
    else note.say(T('gemswap.endlessOver', { score: Play.num(g.score) }));
    hud();
    showEnd(END_AFTER_MS);
  }

  // ── a new game ──
  function newGame(level) {
    clearTimeout(idle); clearHint(); select(null); endShown = false; board++;
    var mode = settings.mode === 'endless' ? 'endless' : 'levels';
    g = E.createGame(mode, mode === 'levels' ? (level || progress.level || 1) : 0);
    if (mode === 'levels' && level) { progress.level = Math.max(1, Math.min(E.LEVELS, level)); Play.save(PROGRESS_KEY, progress); }
    setBusy(false); sync(); hud(); note.say(goalLine());
    ZimiShell.saveNow();
  }
  els.fresh.addEventListener('click', function () { newGame(); });
  function modeRow() {
    return Play.optionRow(T('gemswap.mode'), [['levels', T('gemswap.mode.levels')], ['endless', T('gemswap.mode.endless')]], settings.mode === 'endless' ? 'endless' : 'levels', function (v) {
      settings.mode = v; Play.save(SETTINGS_KEY, settings);
      if (g && g.moves === 0 && !watch) newGame();
    });
  }

  // ── input ──
  var KEYS = U.DIR_KEYS;
  // A picked gem and an arrow swap it that way; with nothing picked, the arrows walk the grid (ZimiUtil.gridRove).
  els.board.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    var dir = KEYS[e.key], i = cells.indexOf(document.activeElement);
    if (e.key === 'Escape' && sel !== null) { e.preventDefault(); e.stopPropagation(); select(null); return; }
    if (!dir || sel === null || i < 0) return;
    e.preventDefault(); e.stopImmediatePropagation();
    var j = neighbour(sel, dir);
    if (j < 0) return;
    trySwap(sel, j).then(function (ok) { if (ok) cells[j].focus(); });
  }, true);
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.ar-sheet:not([hidden])')) return;
    if ((e.key === 'h' || e.key === 'H') && !watch) { e.preventDefault(); showHint(true); }
  });
  function cellAt(x, y) {
    var r = els.gems.getBoundingClientRect(), cx = Math.floor((x - r.left) / cs), cy = Math.floor((y - r.top) / cs);
    return cx < 0 || cy < 0 || cx >= E.W || cy >= E.H ? -1 : cy * E.W + cx;
  }
  // Drag a gem toward a neighbour (it goes the moment the drag is long enough), or tap one and then the other.
  var down = -1, dragged = false;
  Play.gesture(els.board, {
    down: function (x, y) { down = cellAt(x, y); dragged = false; armIdle(); },
    drag: function (dx, dy) {
      if (dragged || down < 0 || busy || watch || !g || g.over) return;
      var dir = Play.swipeDir(dx, dy, DRAG_PX);
      if (!dir) return;
      dragged = true;
      var j = neighbour(down, dir);
      if (j >= 0) trySwap(down, j);
    },
    up: function (u) { if (!dragged && down >= 0 && Math.hypot(u.dx, u.dy) < TAP_PX) pick(down); down = -1; },
    cancel: function () { down = -1; }
  });

  // ── Watch to learn ──
  // Zimi plays a short Endless game from a board chosen to show a swap, a cascade, a power being made and a power going off.
  // Each move is looked at a step ahead (the rules are deterministic from the seed) so the sentence can say what it will do.
  function demoText(p) {
    var ca = g.cells[p.m.a], cb = g.cells[p.m.b], first = p.res.steps[0], vars = { a: gemLabel(ca), b: gemLabel(cb), n: Play.num(p.res.steps.length) };
    if ((ca.s && cb.s) || ca.s === 'p' || cb.s === 'p') return T('gemswap.watch.combo', vars);
    if (p.fired && first.fired.length) return T('gemswap.watch.fire', vars);
    if (first.made.length) {
      var made = first.made[0];
      vars.power = gemLabel(made);
      return T(made.s === 'p' ? 'gemswap.watch.makePrism' : made.s === 'b' ? 'gemswap.watch.makeBurst' : 'gemswap.watch.makeLine', vars);
    }
    if (p.res.steps.length > 1) return T('gemswap.watch.cascade', vars);
    vars.gem = kindName(first.cleared[0].k); vars.n = Play.num(first.cleared.length);
    return T('gemswap.watch.three', vars);
  }
  function watchStep(mine) {
    if (watch !== mine) return;
    if (g.over || g.moves >= DEMO_MOVES) { mine.finish(T('gemswap.watch.over', { score: Play.num(g.score) })); return; }
    var p = E.demoMove(g);
    if (!p) { mine.finish(T('gemswap.watch.over', { score: Play.num(g.score) })); return; }
    clearHint();
    hinted = [p.m.a, p.m.b];
    hinted.forEach(function (i) { cells[i].classList.add('gw-hinted'); });
    mine.offer(demoText(p), function () {
      if (watch !== mine) return;
      trySwap(p.m.a, p.m.b, mine).then(function () { watchStep(mine); });
    });
  }
  ZimiShell.game({
    hints: true,
    sound: true,
    inProgress: function () { return !!g && !g.over && g.moves > 0; },
    stats: function () {
      return [[T('gemswap.levelsCleared'), Play.num(progress.top || 0)], [T('gemswap.bestEndless'), Play.num(best.endless || 0)], [T('gemswap.bestCombo'), Play.num(best.combo || 0)]];
    },
    settings: function () { return [modeRow()]; },
    menu: function () { return { options: [modeRow()] }; },
    watch: {
      script: null, unit: 'move',
      start: function (ctl) {
        clearTimeout(idle); clearHint(); select(null); endShown = false;
        watch = ctl; board++; g = E.createGame('endless', 0, DEMO_SEED); setBusy(false); sync(); hud(); note.say('');
        ctl.say(T('gemswap.watch.intro'));
        watchStep(ctl);
      },
      stop: function (kind) {
        watch = null; clearHint();
        // Stop: a fresh board at once (the demo's swap stops where it is), which the shell then trades for the player's kept game.
        if (kind === 'stop') { newGame(); return; }
        var at = board;
        (function whenIdle() {
          if (at !== board) return;   // another board came meanwhile (another demo, a New game): this one is gone
          if (busy) { setTimeout(whenIdle, 50); return; }
          sync(); hud();
          if (g.over) showEnd(0); else { note.say(goalLine()); armIdle(); }
        })();
      }
    }
  });

  // ── kept games ──
  function snapshot() {
    if (!g || watch || (!g.moves && !g.over)) return null;   // nothing played yet: the level and mode are kept on their own
    return { g: E.snapshot(g) };
  }
  function load(d) {
    if (!d || !d.g) return false;
    var kept = E.restore(d.g);
    clearTimeout(idle); clearHint(); select(null);
    g = kept; endShown = false; busy = false; board++;
    settings.mode = g.mode; Play.save(SETTINGS_KEY, settings);
    sync(); hud();
    if (g.over) { note.say(g.mode === 'levels' ? (g.won ? T('gemswap.cleared', { n: Play.num(g.level) }) : T('gemswap.outOfMoves')) : T('gemswap.endlessOver', { score: Play.num(g.score) })); showEnd(0); }
    else { note.say(goalLine()); armIdle(); }
    return true;
  }

  makeCells();
  window.addEventListener('resize', layout);
  newGame();
  layout();
  ZimiShell.persist({ save: snapshot, load: load });
  // A read-only window onto the live game, for the browser tests; win() and lose() bring a test to an end without playing it out.
  root.__gemswap = {
    get g() { return g; }, get busy() { return busy; }, get sel() { return sel; }, get progress() { return progress; },
    moves: function () { return E.findMoves(g).map(function (m) { return [m.a, m.b]; }); },
    nearEnd: function () { if (!g.over) { g.moves = g.goal.moves - 1; hud(); } },
    nearWin: function () {
      if (g.over || g.mode !== 'levels') return;
      if (g.goal.collect) g.collected[g.goal.collect.k] = g.goal.collect.n;
      if (g.goal.score) g.score = Math.max(g.score, g.goal.score - 1);
      hud();
    }
  };
})(this);
