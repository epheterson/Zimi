/* ZimiGames: Light Trails, the trail duel. Our own code, GPL-3.0. No network, no fonts, no modules.
   Two to four riders on one grid, each leaving a wall behind it; turn left or right, never back; the last rider moving takes the
   round, and the first to the target wins the match. Each rider has a few boosts a round.
   The rules (pure functions, no DOM, so node can test them; every draw of chance comes from a seed kept in the state) and the page
   (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  // Time runs in ticks. A rider moves one cell every MOVE_EVERY ticks, and every tick while it boosts.
  var TICK_MS = 40, MOVE_EVERY = 2, BOOST_TICKS = 25, CHARGES = 3, QUEUE_MAX = 2;
  var COUNT_STEP_TICKS = 18, COUNTDOWN_TICKS = COUNT_STEP_TICKS * 3, REST_TICKS = 50;
  var DIRS = { up: [0, -1], right: [1, 0], down: [0, 1], left: [-1, 0] }, ORDER = ['up', 'right', 'down', 'left'];
  // Each seat's mark in ZimiUtil.SYMBOLS (circle, triangle, square, diamond): its head, its trail's stamps and its chip carry it.
  var SEAT_SHAPES = [0, 2, 1, 3];
  var LEVELS = ['easy', 'medium', 'hard'];
  // Where the riders start, as shares of the board: one from each side, offset so no two meet head on by riding straight.
  var START_NEAR = 0.3, START_EDGE = 5;
  // The bots: how far they look and when they boost.
  var EASY_WANDER = 0.03, EASY_BOOST = 0.01, EASY_BOOST_RUN = 12, MEDIUM_CAP = 1500, MEDIUM_BOOST = 0.03, MEDIUM_BOOST_RUN = 20;
  var HARD_CLOSE = 12, HARD_TRAP = 30, HARD_HEAD_RISK = 500, HARD_BOOST_RUN = 6, HARD_RACE = 10, FLOOD_CAP = 4000;

  // The state's own random source (mulberry32 on a number kept in the state), so a saved match goes on exactly as it would have.
  function rand(st) { return root.ZimiUtil.mulberryDraw(st, 'rs'); }

  function starts(cols, rows, n) {
    var nx = Math.round(cols * START_NEAR), ny = Math.round(rows * START_NEAR);
    var all = [
      { x: nx, y: rows - 1 - START_EDGE, dir: 'up' },
      { x: cols - 1 - nx, y: START_EDGE, dir: 'down' },
      { x: START_EDGE, y: ny, dir: 'right' },
      { x: cols - 1 - START_EDGE, y: rows - 1 - ny, dir: 'left' }
    ];
    return all.slice(0, n);
  }

  function opposite(a, b) { return DIRS[a][0] + DIRS[b][0] === 0 && DIRS[a][1] + DIRS[b][1] === 0; }
  function sideOf(dir, side) { var i = ORDER.indexOf(dir); return ORDER[(i + (side === 'left' ? 3 : side === 'right' ? 1 : 0)) % 4]; }
  function inside(st, x, y) { return x >= 0 && y >= 0 && x < st.cols && y < st.rows; }
  function open(st, x, y) { return inside(st, x, y) && !st.grid[y * st.cols + x]; }
  function event(st, name, data) { st.events.push({ name: name, data: data }); }

  // A match: o = { cols, rows, kinds: ['person' | 'cpu', ...] (2 to 4), level, levels (one per seat, optional), target, clear, seed }.
  function createMatch(o) {
    var n = Math.max(2, Math.min(4, o.kinds.length));
    var st = {
      cols: o.cols, rows: o.rows, kinds: o.kinds.slice(0, n), levels: (o.levels || o.kinds.map(function () { return o.level || 'medium'; })).slice(0, n),
      target: o.target || 3, clear: !!o.clear, rs: (o.seed === undefined ? root.ZimiUtil.newSeed() : o.seed) >>> 0,
      round: 1, wins: [], status: 'countdown', wait: COUNTDOWN_TICKS, tick: 0, grid: [], riders: [],
      roundWinner: -1, champion: -1, events: []
    };
    for (var i = 0; i < n; i++) st.wins.push(0);
    newRound(st);
    return st;
  }

  // A fresh grid, every rider at its start with full boosts, and the count down.
  function newRound(st) {
    st.grid = new Array(st.cols * st.rows).fill(0);
    st.riders = starts(st.cols, st.rows, st.kinds.length).map(function (s, i) {
      st.grid[s.y * st.cols + s.x] = i + 1;
      return { x: s.x, y: s.y, dir: s.dir, queue: [], alive: true, boost: 0, charges: CHARGES, ticks: 0, moved: false, crash: null, why: '' };
    });
    st.status = 'countdown'; st.wait = COUNTDOWN_TICKS; st.tick = 0; st.roundWinner = -1;
  }

  // Queue a turn to an absolute direction. A reversal or a repeat of the last queued way is ignored, so two quick presses both
  // count and a fast U-turn can never fold a rider into its own trail.
  function turn(st, i, dir) {
    var r = st.riders[i];
    if (!r || !r.alive || !DIRS[dir] || (st.status !== 'running' && st.status !== 'countdown')) return false;
    var from = r.queue.length ? r.queue[r.queue.length - 1] : r.dir;
    if (dir === from || opposite(dir, from) || r.queue.length >= QUEUE_MAX) return false;
    r.queue.push(dir);
    return true;
  }
  // Turn left or right of where the rider will be heading (after the turns it has queued).
  function turnRel(st, i, side) {
    var r = st.riders[i];
    if (!r) return false;
    return turn(st, i, sideOf(r.queue.length ? r.queue[r.queue.length - 1] : r.dir, side));
  }
  // A burst: a charge spent, a move every tick for BOOST_TICKS. One at a time.
  function boost(st, i) {
    var r = st.riders[i];
    if (!r || !r.alive || st.status !== 'running' || r.charges <= 0 || r.boost > 0) return false;
    r.charges--; r.boost = BOOST_TICKS;
    event(st, 'boost', i);
    return true;
  }

  // ── the bots ──
  // The cells reachable from (x, y) through open cells, itself counted, at most cap.
  function flood(st, x, y, cap) {
    var cols = st.cols, seen = new Uint8Array(cols * st.rows), q = [y * cols + x], n = 0;
    seen[q[0]] = 1;
    for (var h = 0; h < q.length && n < cap; h++) {
      n++;
      var c = q[h], cx = c % cols, cy = (c - cx) / cols;
      for (var k = 0; k < 4; k++) {
        var d = DIRS[ORDER[k]], nx = cx + d[0], ny = cy + d[1], ni = ny * cols + nx;
        if (open(st, nx, ny) && !seen[ni]) { seen[ni] = 1; q.push(ni); }
      }
    }
    return n;
  }
  // Steps from the start cells to every open cell (-1: out of reach). blocked: one more cell to treat as taken.
  function distances(st, from, startD, blocked) {
    var cols = st.cols, dist = new Int32Array(cols * st.rows).fill(-1), q = [];
    from.forEach(function (c) { dist[c] = startD; q.push(c); });
    for (var h = 0; h < q.length; h++) {
      var c = q[h], cx = c % cols, cy = (c - cx) / cols;
      for (var k = 0; k < 4; k++) {
        var d = DIRS[ORDER[k]], nx = cx + d[0], ny = cy + d[1], ni = ny * cols + nx;
        if (ni !== blocked && open(st, nx, ny) && dist[ni] < 0) { dist[ni] = dist[c] + 1; q.push(ni); }
      }
    }
    return dist;
  }
  function run(st, x, y, dir) { var d = DIRS[dir], n = 0; while (open(st, x + d[0] * (n + 1), y + d[1] * (n + 1))) n++; return n; }
  function rivals(st, i) { return st.riders.map(function (r, j) { return j; }).filter(function (j) { return j !== i && st.riders[j].alive; }); }
  function nextToHead(st, i, x, y) {
    return rivals(st, i).some(function (j) { var o = st.riders[j]; return Math.abs(o.x - x) + Math.abs(o.y - y) === 1; });
  }
  // The ways a rider can go (straight first), each with the cell it would enter.
  function choices(st, r) {
    return ['straight', 'left', 'right'].map(function (side) {
      var dir = sideOf(r.dir, side), d = DIRS[dir];
      return { side: side, dir: dir, x: r.x + d[0], y: r.y + d[1] };
    }).filter(function (c) { return open(st, c.x, c.y); });
  }
  function pickBest(cands) {
    var best = null;
    cands.forEach(function (c) { if (!best || c.score > best.score) best = c; });   // straight is first, so it wins a tie
    return best;
  }

  // Easy: looks one cell ahead and swerves from what is there; now and then it wanders.
  function decideEasy(st, i, r, cands) {
    var straight = cands[0] && cands[0].side === 'straight' ? cands[0] : null, sides = cands.filter(function (c) { return c.side !== 'straight'; });
    var pick = straight, why = 'room';
    if (straight && sides.length && rand(st) < EASY_WANDER) pick = sides[Math.floor(rand(st) * sides.length)];
    if (!straight) pick = sides.length ? sides[Math.floor(rand(st) * sides.length)] : null;
    var go = pick && pick.side === 'straight' && r.charges > 0 && run(st, r.x, r.y, r.dir) >= EASY_BOOST_RUN && rand(st) < EASY_BOOST;
    return { dir: pick ? pick.dir : r.dir, boost: go, why: pick ? (go ? 'boost' : why) : 'doomed' };
  }
  // Medium: takes the way with the most room behind it (a flood fill), wary of a rival's head beside the cell.
  function decideMedium(st, i, r, cands) {
    cands.forEach(function (c) { c.score = flood(st, c.x, c.y, MEDIUM_CAP) * (nextToHead(st, i, c.x, c.y) ? 0.5 : 1); });
    var pick = pickBest(cands);
    if (!pick) return { dir: r.dir, boost: false, why: 'doomed' };
    var go = pick.side === 'straight' && r.charges > 0 && run(st, r.x, r.y, r.dir) >= MEDIUM_BOOST_RUN && rand(st) < MEDIUM_BOOST;
    return { dir: pick.dir, boost: go, why: go ? 'boost' : 'room' };
  }
  // Hard: claims territory. Each cell belongs to whoever reaches it first (a Voronoi split by steps); it takes the way that leaves
  // it the most cells and its rivals the fewest, never a pocket, and boosts to win a race for contested ground. Once it is walled
  // off from everyone it fills its own space, hugging its trail.
  function decideHard(st, i, r, cands) {
    var cols = st.cols, them = rivals(st, i), heads = them.map(function (j) { return st.riders[j].y * cols + st.riders[j].x; });
    var together = false, close = false;
    cands.forEach(function (c) {
      var cell = c.y * cols + c.x, mine = distances(st, [cell], 1, -1), theirs = distances(st, heads, 0, cell), m = 0, t = 0, race = 0, shared = false;
      for (var k = 0; k < mine.length; k++) {
        var a = mine[k], b = theirs[k];
        if (a >= 0 && b >= 0) { shared = true; if (Math.abs(a - b) <= 1) race++; }
        if (a >= 0 && (b < 0 || a < b)) m++; else if (b >= 0 && (a < 0 || b < a)) t++;
      }
      c.area = flood(st, c.x, c.y, FLOOD_CAP); c.race = race; c.vor = m - t;
      if (shared) together = true;
    });
    // The nearest rival, by steps from where the rider is now.
    var here = distances(st, [r.y * cols + r.x], 0, -1);
    them.forEach(function (j) {
      var o = st.riders[j];
      for (var k = 0; k < 4; k++) { var d = DIRS[ORDER[k]], nx = o.x + d[0], ny = o.y + d[1]; if (inside(st, nx, ny) && here[ny * cols + nx] >= 0 && here[ny * cols + nx] <= HARD_CLOSE) close = true; }
    });
    var why;
    if (!together) {
      // Alone in its space: the most room, and of equal rooms the cell with the most walls around it (no holes left behind).
      cands.forEach(function (c) {
        var walls = 0;
        for (var k = 0; k < 4; k++) { var d = DIRS[ORDER[k]]; if (!open(st, c.x + d[0], c.y + d[1])) walls++; }
        c.score = c.area * 8 + walls;
      });
      why = 'fill';
    } else {
      cands.forEach(function (c) {
        c.score = c.vor + (c.area < HARD_TRAP ? -10000 + c.area * 100 : 0) - (nextToHead(st, i, c.x, c.y) ? HARD_HEAD_RISK : 0);
      });
      why = close ? 'cut' : 'room';
    }
    var pick = pickBest(cands);
    if (!pick) return { dir: r.dir, boost: false, why: 'doomed' };
    var go = together && close && pick.side === 'straight' && r.charges > 0 && pick.race >= HARD_RACE && run(st, r.x, r.y, r.dir) >= HARD_BOOST_RUN;
    return { dir: pick.dir, boost: go, why: go ? 'boost' : why };
  }
  var DECIDE = { easy: decideEasy, medium: decideMedium, hard: decideHard };
  // A bot's move at a level: { dir, boost, why } (why says what it is doing, for Watch to learn).
  function decide(st, i, level) {
    var r = st.riders[i];
    return (DECIDE[level] || decideMedium)(st, i, r, choices(st, r));
  }

  // One tick. Every rider due to move moves at once: a wall, a trail (its own or another's, heads included) or two riders entering
  // one cell crash them all. When one rider is left it takes the round; when none is, the round is a draw. Then a rest, and the
  // next round or the end of the match.
  function step(st) {
    if (st.status === 'over') return;
    if (st.status === 'countdown') {
      if (--st.wait <= 0) { st.status = 'running'; event(st, 'go'); }
      return;
    }
    if (st.status === 'rest') {
      if (--st.wait > 0) return;
      if (st.champion >= 0) { st.status = 'over'; event(st, 'match', st.champion); return; }
      st.round++; newRound(st); event(st, 'round', st.round);
      return;
    }
    st.tick++;
    var movers = [];
    st.riders.forEach(function (r, i) {
      r.moved = false;
      if (!r.alive) return;
      r.ticks++;
      var moves = r.boost > 0 || st.tick % MOVE_EVERY === 0;
      if (r.boost > 0) r.boost--;
      if (!moves) return;
      if (st.kinds[i] === 'cpu') {
        var d = decide(st, i, st.levels[i]);
        r.why = d.why;
        if (d.dir !== r.dir) r.queue = [d.dir];
        if (d.boost && r.charges > 0 && r.boost === 0) { r.charges--; r.boost = BOOST_TICKS; event(st, 'boost', i); }
      }
      if (r.queue.length) r.dir = r.queue.shift();
      var v = DIRS[r.dir];
      movers.push({ i: i, x: r.x + v[0], y: r.y + v[1] });
    });
    var crashed = {};
    movers.forEach(function (m) {
      if (!open(st, m.x, m.y)) crashed[m.i] = true;
      movers.forEach(function (o) { if (o !== m && o.x === m.x && o.y === m.y) crashed[m.i] = true; });
    });
    movers.forEach(function (m) {
      var r = st.riders[m.i];
      if (crashed[m.i]) {
        r.alive = false; r.boost = 0; r.queue = []; r.crash = { x: m.x, y: m.y };
        event(st, 'crash', { i: m.i, x: m.x, y: m.y });
      } else {
        r.x = m.x; r.y = m.y; r.moved = true; st.grid[m.y * st.cols + m.x] = m.i + 1;
      }
    });
    if (!Object.keys(crashed).length) return;
    if (st.clear) {
      Object.keys(crashed).forEach(function (k) {
        var mark = +k + 1;
        for (var c = 0; c < st.grid.length; c++) if (st.grid[c] === mark) st.grid[c] = 0;
      });
    }
    var alive = [];
    st.riders.forEach(function (r, i) { if (r.alive) alive.push(i); });
    if (alive.length > 1) return;
    st.roundWinner = alive.length ? alive[0] : -1;
    if (st.roundWinner >= 0) st.wins[st.roundWinner]++;
    st.champion = -1;
    st.wins.forEach(function (w, i) { if (w >= st.target) st.champion = i; });
    st.status = 'rest'; st.wait = REST_TICKS;
    event(st, 'roundEnd', { winner: st.roundWinner, last: st.champion >= 0 });
  }

  var Engine = {
    TICK_MS: TICK_MS, MOVE_EVERY: MOVE_EVERY, BOOST_TICKS: BOOST_TICKS, CHARGES: CHARGES, COUNTDOWN_TICKS: COUNTDOWN_TICKS, COUNT_STEP_TICKS: COUNT_STEP_TICKS,
    REST_TICKS: REST_TICKS, DIRS: DIRS, ORDER: ORDER, SEAT_SHAPES: SEAT_SHAPES, LEVELS: LEVELS,
    starts: starts, createMatch: createMatch, newRound: newRound, turn: turn, turnRel: turnRel, boost: boost, step: step, decide: decide,
    flood: flood, sideOf: sideOf, rand: rand
  };
  root.LightTrailsEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T;
  var SETTINGS_KEY = 'zimi.games.lighttrails.settings', STATS_KEY = 'zimi.games.lighttrails.stats', BEST_KEY = 'zimi.games.lighttrails.best';
  var SHORT_SIDE = 48, LONG_MIN = 56, LONG_MAX = 80, MAX_W = 960, MIN_CELL = 3, SWIPE_PX = 22, TAP_PX = 12, TAP_MS = 350;
  var READY_ARM_MS = 650, END_AFTER_MS = 700, SLOW_MS = 900, SLOW_SCALE = 0.25, FAST_FORWARD = 3, SHAKE_MS = 260, SHAKE_PX = 5;
  var PARTICLES = 26, PARTICLE_MS = 700, STAMP_EVERY = 6, STAMP_SIZE = 2.1, HEAD_SIZE = 2.8, GLOW_SIZE = 3.4;
  var TURN_HZ = 660, BOOST_HZ = [440, 880], CRASH_HZ = 120, ROUND_HZ = [659, 988];
  var ZIMI = (window.ZimiText && window.ZimiText.ZIMI) || 'Zimi';
  Play.applyTheme();

  var els = { main: $('lt-main'), cv: $('lt-board'), hud: $('lt-hud'), msg: $('lt-msg'), top: $('lt-top'), bottom: $('lt-bottom'), pause: $('lt-pause'), newBtn: $('lt-new') };
  var ctx = els.cv.getContext('2d'), status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, {}), stats = Play.load(STATS_KEY, {}), best = Play.load(BEST_KEY, { ride: 0 });
  settings = { riders: [2, 3, 4].indexOf(settings.riders) >= 0 ? settings.riders : 2, kinds: Array.isArray(settings.kinds) ? settings.kinds : ['person', 'cpu', 'cpu', 'cpu'], level: LEVELS.indexOf(settings.level) >= 0 ? settings.level : 'medium', target: settings.target === 5 ? 5 : 3, clear: !!settings.clear };
  var st, mode = 'ready', cs = 8, pal = {}, armed = null, raf = 0, last = 0, acc = 0, clock = 0, slowUntil = 0, lastEnd = null, speed = 1;
  var anim = [], parts = [], shakeAt = 0, demoSaved = null, hudKey = '';

  function kindsNow() {
    var k = settings.kinds.slice(0, settings.riders);
    k[0] = 'person';
    for (var i = 1; i < settings.riders; i++) k[i] = k[i] === 'person' ? 'person' : 'cpu';
    return k;
  }
  function humans(s) { return (s || st).kinds.filter(function (k) { return k === 'person'; }).length; }
  // Names: one person is You; several are Player 1 to 4 by seat (the keys they use say the same). The one computer across a
  // two-rider match is Zimi; several computers take names from the shared list.
  function nameOf(i) {
    var kinds = st.kinds;
    if (kinds[i] === 'cpu') {
      var cpus = kinds.filter(function (k) { return k === 'cpu'; }).length;
      if (cpus === 1 && kinds.length === 2) return ZIMI;
      var n = 0;
      for (var j = 0; j < i; j++) if (kinds[j] === 'cpu') n++;
      return T('seats.cpu.' + (n + 1));
    }
    return humans() === 1 ? T('lighttrails.you') : T('lighttrails.player', { n: Play.num(i + 1) });
  }
  function seatColor(i) { return pal['c' + i]; }

  function readPalette() {
    var s = getComputedStyle(document.documentElement);
    function v(n) { return s.getPropertyValue(n).trim(); }
    pal = { c0: v('--lt-c0'), c1: v('--lt-c1'), c2: v('--lt-c2'), c3: v('--lt-c3'), ground: v('--lt-ground'), grid: v('--lt-grid'), edge: v('--lt-edge'), ink: v('--lt-ink'), outline: v('--lt-outline'), trail: parseFloat(v('--lt-trail')) || 1 };
  }

  // ── layout: the field takes what the HUD, the status line and the zones leave ──
  function freeHeight() {
    var bar = document.querySelector('.ar-bar'), top = bar && bar.getClientRects().length ? bar.getBoundingClientRect().bottom : 0;
    var used = [els.hud, els.msg, els.top, els.bottom].reduce(function (a, e) { return a + (e.getClientRects().length ? e.getBoundingClientRect().height : 0); }, 0);
    var cs = getComputedStyle(els.main), gap = parseFloat(cs.rowGap) || 8, shown = [els.hud, els.cv, els.msg, els.top, els.bottom].filter(function (e) { return e.getClientRects().length; }).length;
    return window.innerHeight - top - used - gap * (shown - 1) - (parseFloat(cs.paddingTop) || 0) - (parseFloat(cs.paddingBottom) || 0) - 4;
  }
  // The short side is always SHORT_SIDE cells; the long side grows with the screen (between LONG_MIN and LONG_MAX), so the field
  // fills a tall phone or a wide desktop instead of leaving a band empty. A match keeps the grid it started on.
  function dims() {
    var w = Math.min(document.documentElement.clientWidth - 24, MAX_W), h = Math.max(1, freeHeight());
    function long(ratio) { return Math.max(LONG_MIN, Math.min(LONG_MAX, Math.floor(SHORT_SIDE * ratio))); }
    return h > w ? [SHORT_SIDE, long(h / w)] : [long(w / h), SHORT_SIDE];
  }
  function layout() {
    var w = Math.min(document.documentElement.clientWidth - 24, MAX_W), h = freeHeight();
    cs = Math.max(MIN_CELL, Math.min(w / st.cols, h / st.rows));
    var dpr = window.devicePixelRatio || 1, pw = Math.floor(cs * st.cols), ph = Math.floor(cs * st.rows);
    els.cv.width = Math.round(pw * dpr); els.cv.height = Math.round(ph * dpr); els.cv.style.width = pw + 'px'; els.cv.style.height = ph + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  // ── drawing ──
  // The four marks drawn on the canvas, the same shapes as ZimiUtil.SYMBOLS draws for the chips: centred on x, y, size across.
  function shapePath(k, x, y, size, dir) {
    var r = size / 2;
    ctx.beginPath();
    if (k === 0) ctx.arc(x, y, r * 0.9, 0, Math.PI * 2);
    else if (k === 1) ctx.rect(x - r * 0.8, y - r * 0.8, r * 1.6, r * 1.6);
    else if (k === 3) { ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath(); }
    else {
      // the triangle points the way its rider rides
      var a = { up: -Math.PI / 2, right: 0, down: Math.PI / 2, left: Math.PI }[dir || 'up'];
      for (var p = 0; p < 3; p++) { var t = a + p * Math.PI * 2 / 3, px = x + Math.cos(t) * r, py = y + Math.sin(t) * r; if (p) ctx.lineTo(px, py); else ctx.moveTo(px, py); }
      ctx.closePath();
    }
  }
  function headAt(i) {
    var r = st.riders[i], a = anim[i];
    if (!a || Play.reducedMotion() || mode !== 'playing' && mode !== 'paused') return { x: r.x, y: r.y };
    var k = Math.max(0, Math.min(1, (clock - a.at) / a.dur));
    return { x: a.fx + (r.x - a.fx) * k, y: a.fy + (r.y - a.fy) * k };
  }
  function draw() {
    if (!st) return;
    var W = st.cols * cs, H = st.rows * cs, cols = st.cols, i, c;
    ctx.save();
    if (shakeAt && !Play.reducedMotion()) {
      var k = (performance.now() - shakeAt) / SHAKE_MS;
      if (k < 1) ctx.translate((Math.random() - 0.5) * SHAKE_PX * 2 * (1 - k), (Math.random() - 0.5) * SHAKE_PX * 2 * (1 - k)); else shakeAt = 0;
    }
    ctx.fillStyle = pal.ground; ctx.fillRect(-SHAKE_PX, -SHAKE_PX, W + SHAKE_PX * 2, H + SHAKE_PX * 2);
    // a faint floor grid every four cells
    ctx.strokeStyle = pal.grid; ctx.lineWidth = 1; ctx.beginPath();
    for (i = 4; i < cols; i += 4) { ctx.moveTo(Math.round(i * cs) + 0.5, 0); ctx.lineTo(Math.round(i * cs) + 0.5, H); }
    for (i = 4; i < st.rows; i += 4) { ctx.moveTo(0, Math.round(i * cs) + 0.5); ctx.lineTo(W, Math.round(i * cs) + 0.5); }
    ctx.stroke();
    ctx.strokeStyle = pal.edge; ctx.lineWidth = 2; ctx.strokeRect(1, 1, W - 2, H - 2);
    var heads = {};
    st.riders.forEach(function (r, j) { if (r.alive) heads[r.y * cols + r.x] = true; });
    // trails, one colour at a time; a live rider's own head cell is drawn by its moving head
    for (var s = 0; s < st.kinds.length; s++) {
      ctx.fillStyle = seatColor(s); ctx.globalAlpha = pal.trail;
      for (c = 0; c < st.grid.length; c++) {
        if (st.grid[c] !== s + 1 || heads[c]) continue;
        var x = c % cols, y = (c - x) / cols;
        ctx.fillRect(x * cs - 0.25, y * cs - 0.25, cs + 0.5, cs + 0.5);
      }
      ctx.globalAlpha = 1;
    }
    // each trail carries its rider's mark, stamped along it, so a trail reads without its colour
    ctx.lineWidth = Math.max(1, cs * 0.18); ctx.strokeStyle = pal.ground;
    for (c = 0; c < st.grid.length; c++) {
      var who = st.grid[c];
      if (!who || heads[c]) continue;
      var sx = c % cols, sy = (c - sx) / cols;
      if ((sx + sy) % STAMP_EVERY || !straightRun(sx, sy, who)) continue;
      ctx.fillStyle = seatColor(who - 1);
      shapePath(SEAT_SHAPES[who - 1], sx * cs + cs / 2, sy * cs + cs / 2, cs * STAMP_SIZE, 'up');
      ctx.fill(); ctx.stroke();
    }
    // the heads: the trail runs on to the moving head, which glows and wears its mark
    st.riders.forEach(function (r, j) {
      if (!r.alive) return;
      var h = headAt(j), a = anim[j], col = seatColor(j), hx = h.x * cs + cs / 2, hy = h.y * cs + cs / 2;
      ctx.fillStyle = col;
      if (a) {
        var ax = a.fx * cs + cs / 2, ay = a.fy * cs + cs / 2;
        ctx.fillRect(Math.min(ax, hx) - cs / 2 - 0.25, Math.min(ay, hy) - cs / 2 - 0.25, Math.abs(hx - ax) + cs + 0.5, Math.abs(hy - ay) + cs + 0.5);
      }
      var g = ctx.createRadialGradient(hx, hy, 0, hx, hy, cs * GLOW_SIZE);
      g.addColorStop(0, col); g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.globalAlpha = r.boost > 0 ? 0.75 : 0.45; ctx.fillStyle = g; ctx.beginPath(); ctx.arc(hx, hy, cs * GLOW_SIZE, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1;
      ctx.fillStyle = col; ctx.strokeStyle = pal.outline; ctx.lineWidth = Math.max(2, cs * 0.3);
      shapePath(SEAT_SHAPES[j], hx, hy, Math.max(14, cs * HEAD_SIZE), r.queue[0] || r.dir);
      ctx.fill(); ctx.stroke();
    });
    drawParts();
    if (st.status === 'countdown') drawCountdown();
    ctx.restore();
  }
  // A stamp sits only in the middle of a straight stretch of its own trail, never on a corner or where trails meet.
  function straightRun(x, y, who) {
    var g = st.grid, cols = st.cols;
    function own(a, b) { return a >= 0 && b >= 0 && a < cols && b < st.rows && g[b * cols + a] === who; }
    return (own(x - 1, y) && own(x + 1, y) && !own(x, y - 1) && !own(x, y + 1)) || (own(x, y - 1) && own(x, y + 1) && !own(x - 1, y) && !own(x + 1, y));
  }
  // 3, 2, 1 over the board, every rider's start ringed with its mark and an arrow the way it will go, and its name.
  function drawCountdown() {
    var W = st.cols * cs, H = st.rows * cs, n = Math.ceil(st.wait / COUNT_STEP_TICKS), big = Math.min(W, H) * 0.28;
    ctx.fillStyle = 'rgba(0,0,0,0.35)'; ctx.fillRect(0, 0, W, H);
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    st.riders.forEach(function (r, j) {
      var x = r.x * cs + cs / 2, y = r.y * cs + cs / 2, d = DIRS[r.queue[0] || r.dir], size = Math.max(22, cs * 4);
      ctx.strokeStyle = seatColor(j); ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y, size * 0.8, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + d[0] * size * 0.9, y + d[1] * size * 0.9); ctx.lineTo(x + d[0] * size * 1.6, y + d[1] * size * 1.6); ctx.stroke();
      ctx.font = '600 13px ' + getComputedStyle(document.body).fontFamily;
      // the name sits beside the ring (above it for a rider riding across), clear of the arrow and inside the arena
      var label = nameOf(j), half = ctx.measureText(label).width / 2 + 4;
      var lx = d[0] ? x : x + (x + size + half * 2 < W ? 1 : -1) * (size * 0.9 + half), ly = d[0] ? y + (y - size * 1.3 > 12 ? -1 : 1) * size * 1.3 : y;
      lx = Math.max(half, Math.min(W - half, lx)); ly = Math.max(12, Math.min(H - 12, ly));
      ctx.fillStyle = pal.ink; ctx.fillText(label, lx, ly);
    });
    ctx.fillStyle = pal.ink; ctx.font = '700 ' + Math.round(big) + 'px ' + getComputedStyle(document.body).fontFamily;
    ctx.fillText(Play.num(Math.max(1, n)), W / 2, H / 2);
    ctx.font = '600 15px ' + getComputedStyle(document.body).fontFamily;
    ctx.fillText(T('lighttrails.round', { n: Play.num(st.round) }), W / 2, H / 2 - big * 0.75);
  }

  // ── the crash: a burst of sparks in the rider's colour, a shake, and slow motion when it decides the round ──
  function burst(i, x, y) {
    if (Play.reducedMotion()) return;
    for (var k = 0; k < PARTICLES; k++) {
      var a = Math.random() * Math.PI * 2, v = (0.5 + Math.random()) * Math.max(4, cs) * 0.035;
      parts.push({ x: x * cs + cs / 2, y: y * cs + cs / 2, vx: Math.cos(a) * v, vy: Math.sin(a) * v, t: 0, col: seatColor(i) });
    }
    shakeAt = performance.now();
  }
  function stepParts(ms) {
    parts = parts.filter(function (p) { p.t += ms; p.x += p.vx * ms; p.y += p.vy * ms; p.vx *= 0.97; p.vy *= 0.97; return p.t < PARTICLE_MS; });
  }
  function drawParts() {
    parts.forEach(function (p) {
      ctx.globalAlpha = 1 - p.t / PARTICLE_MS; ctx.fillStyle = p.col;
      var s = Math.max(3, cs * 0.8) * (1 - p.t / PARTICLE_MS * 0.5);
      ctx.fillRect(p.x - s / 2, p.y - s / 2, s, s);
    });
    ctx.globalAlpha = 1;
  }

  // ── the HUD: one chip a rider, its mark and name over the rounds it has won, its boosts as pips ──
  function hud() {
    var key = JSON.stringify([st.kinds, st.wins, st.riders.map(function (r) { return [r.alive, r.charges]; }), window.ZimiText && window.ZimiText.lang]);
    if (key === hudKey) return;
    hudKey = key;
    els.hud.textContent = '';
    st.riders.forEach(function (r, i) {
      var box = document.createElement('div'), small = document.createElement('small'), b = document.createElement('b'), pips = document.createElement('span');
      box.className = 'pl-stat lt-stat'; box.style.setProperty('--seat', 'var(--lt-c' + i + ')');
      if (!r.alive) box.setAttribute('data-out', '');
      box.setAttribute('role', 'img');
      box.setAttribute('aria-label', T('lighttrails.chip', { name: nameOf(i), shape: T('lighttrails.shape.' + SEAT_SHAPES[i]), wins: Play.num(st.wins[i]), boosts: Play.num(r.charges) }));
      small.innerHTML = Play.symbolSVG(SEAT_SHAPES[i], 14);
      var nm = document.createElement('span'); nm.textContent = nameOf(i); small.appendChild(nm);
      b.textContent = Play.num(st.wins[i]);
      pips.className = 'lt-pips';
      for (var k = 0; k < CHARGES; k++) { var p = document.createElement('i'); if (k >= r.charges) p.className = 'off'; pips.appendChild(p); }
      box.appendChild(small); box.appendChild(b); box.appendChild(pips);
      els.hud.appendChild(box);
    });
  }

  // ── sound and touch of the hand ──
  function soundTurn() { Play.tone(TURN_HZ, 30, 0.04); }
  function soundBoost() { Play.tone(BOOST_HZ[0], 70, 0.06); Play.tone(BOOST_HZ[1], 90, 0.06, 60); Play.haptic(12); }
  function soundCrash() { Play.tone(CRASH_HZ, 220, 0.12); Play.haptic([30, 30, 40]); }
  function soundRound() { Play.tone(ROUND_HZ[0], 120, 0.08); Play.tone(ROUND_HZ[1], 160, 0.08, 110); }

  // ── the loop ──
  function frame(t) {
    raf = 0;
    if (mode !== 'playing') return;
    var dt = Math.min(100, t - last); last = t;
    var scale = (slowUntil > t && !Play.reducedMotion() ? SLOW_SCALE : 1) * speed * (peopleOut() ? FAST_FORWARD : 1);
    acc += dt * scale; clock += dt * scale;
    while (acc >= TICK_MS && mode === 'playing') { acc -= TICK_MS; tick(); }
    stepParts(dt * (slowUntil > t ? SLOW_SCALE : 1));
    draw(); hud();
    if (mode === 'playing') raf = requestAnimationFrame(frame);
  }
  // Every person is out and computers still ride: the rest of the round runs faster, so nobody waits on the computers.
  function peopleOut() {
    return !Play.demo && st.status === 'running' && st.riders.every(function (r, i) { return st.kinds[i] !== 'person' || !r.alive; });
  }
  function startLoop() { if (raf) cancelAnimationFrame(raf); last = performance.now(); raf = requestAnimationFrame(frame); }
  function stopLoop() { if (raf) cancelAnimationFrame(raf); raf = 0; }

  function tick() {
    var before = st.riders.map(function (r) { return { x: r.x, y: r.y }; }), boosting = st.riders.map(function (r) { return r.boost > 0; });
    var at = clock - acc;
    step(st);
    st.riders.forEach(function (r, i) {
      if (r.moved && before[i]) anim[i] = { fx: before[i].x, fy: before[i].y, at: at, dur: boosting[i] || r.boost > 0 ? TICK_MS : TICK_MS * MOVE_EVERY };
    });
    var evs = st.events; st.events = [];
    evs.forEach(function (e) {
      if (e.name === 'go') status.say('');
      else if (e.name === 'boost') { if (st.kinds[e.data] === 'person' || Play.demo) soundBoost(); }
      else if (e.name === 'crash') {
        burst(e.data.i, e.data.x, e.data.y); soundCrash(); anim[e.data.i] = null;
        if (st.status === 'running') status.reason(T('lighttrails.crashed', { name: nameOf(e.data.i) }));
      } else if (e.name === 'roundEnd') roundEnd(e.data);
      else if (e.name === 'round') { anim = []; parts = []; status.say(T('lighttrails.round', { n: Play.num(st.round) })); ZimiShell.saveSoon(); }
      else if (e.name === 'match') finish();
    });
  }
  function roundEnd(d) {
    var w = d.winner;
    if (d.last && !Play.reducedMotion()) slowUntil = performance.now() + SLOW_MS;
    soundRound();
    status.say(w < 0 ? T('lighttrails.roundDraw') : st.kinds[w] === 'person' && humans() === 1 ? T('lighttrails.roundYou') : T('lighttrails.roundWon', { name: nameOf(w) }));
    // the longest a lone person has ridden in a round against the computer
    if (humans() === 1 && !Play.demo) {
      var me = st.kinds.indexOf('person');
      Play.keepBest(BEST_KEY, best, 'ride', st.riders[me].ticks * TICK_MS);
    }
  }

  // ── a match ──
  function makeMatch(kinds, levels) {
    var d = dims();
    return createMatch({ cols: d[0], rows: d[1], kinds: kinds, level: settings.level, levels: levels, target: settings.target, clear: settings.clear });
  }
  function begin() {
    if (armed) armed.cancel(); armed = null;
    st = Play.demo ? makeMatch(['cpu', 'cpu'], ['hard', 'medium']) : makeMatch(kindsNow());
    hudKey = ''; buildZones(); hud(); layout();
    mode = 'playing'; acc = 0; clock = 0; anim = []; parts = []; slowUntil = 0; lastEnd = null; hudKey = '';
    status.say(T('lighttrails.round', { n: Play.num(1) }));
    Play.pauseLabel(els.pause, false); els.pause.disabled = false; hud(); draw(); startLoop();
  }
  function pause() { if (mode !== 'playing') return; mode = 'paused'; stopLoop(); Play.pauseLabel(els.pause, true); status.say(T('play.paused')); draw(); }
  function resume() { if (mode !== 'paused') return; mode = 'playing'; Play.pauseLabel(els.pause, false); status.say(''); startLoop(); }
  function toggle() { if (mode === 'playing') pause(); else resume(); }
  function scoreLine(w) {
    var others = st.wins.filter(function (x, i) { return i !== w; });
    return T('lighttrails.score', { a: Play.num(st.wins[w]), b: Play.num(Math.max.apply(null, others)) });
  }
  function endOpts() {
    var w = st.champion, solo = humans() === 1, person = st.kinds[w] === 'person', chips = [[T('lighttrails.rounds'), scoreLine(w)]];
    if (solo) { var rec = stats[st.levels[st.kinds.indexOf('cpu')]] || { won: 0, played: 0 }; chips.push([T('lighttrails.' + st.levels[st.kinds.indexOf('cpu')]), T('lighttrails.record', { won: Play.num(rec.won), played: Play.num(rec.played) })]); }
    if (solo) return person ? { result: 'win', stats: chips } : { result: 'lose', title: T('shell.end.wins', { name: nameOf(w) }), stats: chips };
    return person ? { result: 'win', name: nameOf(w), stats: chips } : { result: 'lose', title: T('shell.end.wins', { name: nameOf(w) }), stats: chips };
  }
  function finish() {
    mode = 'over'; stopLoop(); els.pause.disabled = true; Play.pauseLabel(els.pause, false); draw(); hud();
    if (Play.demo) return;   // a demo ends in its own sentence: no record, no end sheet
    if (humans() === 1 && window.ZimiShell.mayRecord()) {
      var lv = st.levels[st.kinds.indexOf('cpu')], rec = stats[lv] || { won: 0, played: 0 };
      rec.played++; if (st.kinds[st.champion] === 'person') rec.won++;
      stats[lv] = rec; Play.save(STATS_KEY, stats);
    }
    lastEnd = endOpts();
    showEnd(END_AFTER_MS);
  }
  function showEnd(after) {
    ZimiShell.endSheet(Object.assign({ after: after }, lastEnd || endOpts()));
    setTimeout(function () { if (mode === 'over') arm(); }, READY_ARM_MS);
  }
  function arm() {
    if (armed) armed.cancel();
    var one = humans(settingsState()) <= 1;
    armed = Play.ready({ say: status.say, target: els.main, start: begin, touch: T(one ? 'lighttrails.readyTouch' : 'lighttrails.readyZones'), keys: T('lighttrails.readyKeys') });
  }
  function settingsState() { return { kinds: kindsNow() }; }
  // Before a match: the riders the New game pane has chosen, on a fresh board, at their starts.
  function idle() {
    st = makeMatch(kindsNow()); st.status = 'countdown'; st.wait = COUNTDOWN_TICKS; hudKey = '';
    buildZones(); hud(); layout();
  }

  // ── the New game pane: riders, who rides each seat, the computer's level, the target, and whether trails stay ──
  function saveSettings() { Play.save(SETTINGS_KEY, settings); }
  function refreshIdle() { if (mode === 'ready') { idle(); arm(); } }
  function setupRows() {
    var box = document.createElement('div');
    function paint() {
      box.textContent = '';
      box.appendChild(Play.optionRow(T('lighttrails.riders'), [2, 3, 4].map(function (n) { return [n, Play.num(n)]; }), settings.riders, function (v) { settings.riders = v; saveSettings(); paint(); refreshIdle(); }));
      for (var i = 1; i < settings.riders; i++) (function (i) {
        var kinds = kindsNow();
        box.appendChild(Play.optionRow(T('lighttrails.riderN', { n: Play.num(i + 1) }), [['cpu', T('lighttrails.computer')], ['person', T('lighttrails.person')]], kinds[i], function (v) {
          var k = kindsNow(); k[i] = v; settings.kinds = k.concat(settings.kinds.slice(k.length)); saveSettings(); paint(); refreshIdle();
        }));
      })(i);
      if (kindsNow().indexOf('cpu') >= 0) box.appendChild(levelRow());
      box.appendChild(targetRow());
      box.appendChild(trailsRow());
    }
    paint();
    return box;
  }
  function levelRow() {
    return Play.optionRow(T('lighttrails.level'), LEVELS.map(function (l) { return [l, T('lighttrails.' + l)]; }), settings.level, function (v) { settings.level = v; saveSettings(); refreshIdle(); });
  }
  function targetRow() {
    return Play.optionRow(T('lighttrails.firstTo'), [[3, Play.num(3)], [5, Play.num(5)]], settings.target, function (v) { settings.target = v; saveSettings(); refreshIdle(); });
  }
  function trailsRow() {
    return Play.optionRow(T('lighttrails.trails'), [[false, T('lighttrails.trails.stay')], [true, T('lighttrails.trails.clear')]], settings.clear, function (v) { settings.clear = v; saveSettings(); refreshIdle(); });
  }

  // ── touch ──
  // One person: swipe anywhere the way to go, or tap the left or right half of the field to turn that way; a Boost key under the
  // field. Two to four people: each gets a zone at the edge nearest them (bottom, top; then the corners), facing them, with turn
  // left, boost and turn right for their own rider. Every key answers on its own pointer, so several hands can play at once.
  function zoneKey(seat, act, glyph, label) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'pl-key lt-' + act; b.setAttribute('data-seat', String(seat)); b.setAttribute('data-act', act);
    b.setAttribute('aria-label', label);
    if (act === 'boost') { b.innerHTML = Play.symbolSVG(SEAT_SHAPES[seat], 18); var w = document.createElement('span'); w.textContent = T('lighttrails.boost'); b.appendChild(w); }
    else b.textContent = glyph;
    function go(e) {
      if (e) e.preventDefault();
      if (mode === 'paused') { resume(); return; }
      if (mode !== 'playing') return;
      if (act === 'boost') boost(st, seat);
      else if (turnRel(st, seat, act)) soundTurn();
    }
    b.addEventListener('pointerdown', function (e) { if (!e.button) go(e); });
    b.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.stopPropagation(); go(e); } });
    b.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    return b;
  }
  function zone(seat, full) {
    var z = document.createElement('div'), name = nameOf(seat);
    z.className = 'lt-zone'; z.setAttribute('role', 'group'); z.setAttribute('aria-label', name); z.style.setProperty('--seat', 'var(--lt-c' + seat + ')');
    if (full) {
      z.appendChild(zoneKey(seat, 'left', '↰', T('lighttrails.turnLeft', { name: name })));
      z.appendChild(zoneKey(seat, 'boost', '', T('lighttrails.boostFor', { name: name })));
      z.appendChild(zoneKey(seat, 'right', '↱', T('lighttrails.turnRight', { name: name })));
    } else z.appendChild(zoneKey(seat, 'boost', '', T('lighttrails.boostFor', { name: name })));
    return z;
  }
  function buildZones() {
    els.top.textContent = ''; els.bottom.textContent = '';
    var people = [];
    st.kinds.forEach(function (k, i) { if (k === 'person') people.push(i); });
    if (Play.demo) return;
    if (people.length === 1) { els.bottom.appendChild(zone(people[0], false)); return; }
    // the first two face each other across the board; a third and a fourth share those ends, at the right of each
    people.forEach(function (seat, n) { (n % 2 ? els.top : els.bottom).appendChild(zone(seat, true)); });
  }
  var swipe = {};
  function onlyPerson() { return st && humans() === 1 ? st.kinds.indexOf('person') : -1; }
  els.main.addEventListener('pointerdown', function (e) {
    if (e.button || (e.target.closest && e.target.closest('button, a'))) return;
    if (mode === 'paused' && e.target === els.cv) { resume(); return; }
    swipe[e.pointerId] = { x: e.clientX, y: e.clientY, t: performance.now(), used: false };
  });
  els.main.addEventListener('pointermove', function (e) {
    var s = swipe[e.pointerId], seat = onlyPerson();
    if (!s || mode !== 'playing' || seat < 0) return;
    var dir = Play.swipeDir(e.clientX - s.x, e.clientY - s.y, SWIPE_PX);
    if (dir) { s.used = true; s.x = e.clientX; s.y = e.clientY; if (turn(st, seat, dir)) soundTurn(); }
  });
  function lift(e) {
    var s = swipe[e.pointerId], seat = onlyPerson();
    delete swipe[e.pointerId];
    if (!s || s.used || e.type === 'pointercancel' || mode !== 'playing' || seat < 0) return;
    if (Math.hypot(e.clientX - s.x, e.clientY - s.y) > TAP_PX || performance.now() - s.t > TAP_MS) return;
    var r = els.cv.getBoundingClientRect();
    if (turnRel(st, seat, e.clientX < r.left + r.width / 2 ? 'left' : 'right')) soundTurn();
  }
  els.main.addEventListener('pointerup', lift);
  els.main.addEventListener('pointercancel', lift);

  // ── keys: four riders on one keyboard. Directions are absolute (the key's own way). ──
  var KEYSETS = [
    { ArrowUp: 'up', ArrowLeft: 'left', ArrowDown: 'down', ArrowRight: 'right', ShiftRight: 'boost', Enter: 'boost', NumpadEnter: 'boost', Space: 'boost' },
    { KeyW: 'up', KeyA: 'left', KeyS: 'down', KeyD: 'right', ShiftLeft: 'boost', KeyQ: 'boost' },
    { KeyI: 'up', KeyJ: 'left', KeyK: 'down', KeyL: 'right', KeyU: 'boost' },
    { Numpad8: 'up', Numpad4: 'left', Numpad5: 'down', Numpad6: 'right', Numpad0: 'boost' }
  ];
  // Which rider a key set steers: its own seat when that seat is a person; with one person, the first two sets are theirs.
  function seatForSet(k) {
    if (!st) return -1;
    if (st.kinds[k] === 'person') return k;
    return k === 1 && humans() === 1 ? st.kinds.indexOf('person') : -1;
  }
  var CODE_OF_KEY = { ' ': 'Space' };
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (document.querySelector('.ar-sheet:not([hidden])')) return;
    var code = e.code || CODE_OF_KEY[e.key] || e.key;
    if (code === 'Escape' || code === 'KeyP' || e.key === 'Escape' || e.key === 'p' || e.key === 'P') {
      e.preventDefault();
      if (mode === 'playing' || mode === 'paused') toggle();
      return;
    }
    for (var k = 0; k < KEYSETS.length; k++) {
      var act = KEYSETS[k][code];
      if (!act) continue;
      var seat = seatForSet(k);
      if (seat < 0 || (mode !== 'playing' && mode !== 'paused')) return;
      if (e.target && e.target.closest && e.target.closest('button') && (code === 'Enter' || code === 'Space') && mode !== 'playing') return;
      e.preventDefault();
      if (mode === 'paused') return;
      if (act === 'boost') boost(st, seat); else if (turn(st, seat, act)) soundTurn();
      return;
    }
  });

  els.newBtn.addEventListener('click', begin);
  els.pause.addEventListener('click', toggle);
  Play.onHidden(pause);

  // ── Watch and learn: the circle rider is played by the hard computer's own brain, against Zimi's medium one ──
  var held = false;
  function demoThink() {
    if (mode !== 'playing' || !st) return null;
    var r = st.riders[0];
    if (st.status === 'countdown') return { key: 'round' + st.round, text: T('lighttrails.watch.round', { n: Play.num(st.round) }), now: true };
    if (st.status === 'rest') return null;
    if (!r.alive) return { key: 'out' + st.round, text: T('lighttrails.watch.out'), now: true };
    var why = r.boost > 0 ? 'boost' : r.why || 'room';
    return { key: why + st.round, text: T('lighttrails.watch.' + why), now: why === 'boost' };
  }
  function freezeRun(on) {
    if (on) { if (mode === 'playing' && !held) { held = true; stopLoop(); } } else if (held) { held = false; if (mode === 'playing') startLoop(); }
  }
  function leaveDemo() {
    held = false; stopLoop(); mode = 'ready'; els.pause.disabled = true; Play.pauseLabel(els.pause, false); status.say('');
    idle(); arm();
  }
  function demoOver() {
    if (mode !== 'over') return '';
    var w = st.champion;
    return T(w === 0 ? 'lighttrails.watch.won' : 'lighttrails.watch.lost', { name: nameOf(w), score: scoreLine(w) });
  }

  ZimiShell.game({
    sound: true,
    watch: Play.autopilot({ begin: begin, freeze: freezeRun, think: demoThink, idle: leaveDemo, revive: function () { if (mode === 'paused') resume(); }, over: demoOver }),
    inProgress: function () { return mode === 'playing' || mode === 'paused'; },
    stats: function () {
      var rows = LEVELS.filter(function (l) { return stats[l] && stats[l].played; }).map(function (l) { return [T('lighttrails.' + l), T('lighttrails.record', { won: Play.num(stats[l].won), played: Play.num(stats[l].played) })]; });
      if (best.ride) rows.push([T('lighttrails.longest'), T('lighttrails.seconds', { n: Play.num(Math.round(best.ride / 1000)) })]);
      return rows;
    },
    settings: function () { return [levelRow(), targetRow(), trailsRow()]; },
    menu: function () { return { options: [setupRows()] }; }
  });

  // A match in progress comes back paused where it was, its board and boosts as they were; a finished one on its end sheet.
  function snapshot() {
    if (mode === 'ready' || !st || Play.demo) return null;
    return { over: mode === 'over', st: Play.plain(st), end: lastEnd };
  }
  function restore(d) {
    if (!d || !d.st || !Array.isArray(d.st.grid) || !Array.isArray(d.st.riders) || d.st.grid.length !== d.st.cols * d.st.rows) return false;
    st = d.st; st.events = []; lastEnd = d.end || null; anim = []; parts = []; hudKey = '';
    if (armed) { armed.cancel(); armed = null; }
    buildZones(); hud(); layout();
    if (d.over) { mode = 'over'; els.pause.disabled = true; setTimeout(function () { showEnd(0); }, 0); return true; }
    mode = 'paused'; els.pause.disabled = false; Play.pauseLabel(els.pause, true); status.say(T('play.paused'));
    return true;
  }

  readPalette();
  function repaint() { readPalette(); hudKey = ''; draw(); hud(); }
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', repaint);
  new MutationObserver(repaint).observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme', 'data-room'] });
  window.addEventListener('resize', function () { if (st) layout(); });
  if (window.ZimiText && window.ZimiText.onChange) window.ZimiText.onChange(function () { hudKey = ''; if (st) { buildZones(); hud(); draw(); } });
  idle();
  var restored = false;
  ZimiShell.persist({ save: snapshot, load: function (d) { restored = restore(d); return restored; } });
  if (!restored) arm();
  // A read-only window onto the live game for the browser tests, and one dial: speed runs the match's clock faster.
  root.__lighttrails = {
    get st() { return st; }, get mode() { return mode; }, get cell() { return cs; },
    set speed(v) { speed = Math.max(0.1, Math.min(20, +v || 1)); }, get speed() { return speed; },
    get pos() { return JSON.stringify([st.round, st.wins, st.riders.map(function (r) { return [r.x, r.y, r.dir, r.alive, r.charges]; }), st.grid.reduce(function (a, v) { return a + (v ? 1 : 0); }, 0)]); }
  };
})(this);
