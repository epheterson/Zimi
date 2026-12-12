/* ZimiGames: Bubble Pop. Our own code, GPL-3.0. No network, no fonts, no modules.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  // The field is measured in bubble radii: eight bubbles across, rows packed as hexagons (an odd row sits half a bubble to the
  // right and holds one fewer), each row a bubble's height times the square root of three apart. Row r of the grid hangs from the
  // ceiling, which comes down a row at a time: row r's centre is at R + (r + drop) * ROW_H, so a row's index never changes.
  var R = 1, COLS = 8, W = COLS * 2 * R, ROW_H = Math.sqrt(3) * R;
  var LOSE_ROW = 11, NROWS = LOSE_ROW + 1;          // a bubble in grid row r loses once r + drop reaches LOSE_ROW
  var LINE_Y = R + (LOSE_ROW - 1) * ROW_H + R;       // the line: the foot of the last row a bubble may hang in
  var SHOOT_X = W / 2, SHOOT_Y = LINE_Y + 2.9 * R, H = SHOOT_Y + 2.3 * R;
  var MAX_AIM = 1.35;                                // radians either side of straight up (about 77 degrees)
  var TRACE_STEP = 0.2 * R;                          // the shot moves this far per sub-step: far below a bubble's width, so it never tunnels
  var HIT_DIST = 1.8 * R;                            // centres closer than this touch (a shade under two radii, so a shot slips a tight gap)
  var MAX_TRACE_STEPS = 4000;
  var KINDS_MAX = 6, POP_MIN = 3, CHAIN_MAX = 5;
  var POP_POINTS = 10, DROP_POINTS = 20, DROP_DOUBLE_AT = 6, CLEAR_POINTS = 200;
  var CLUSTER = 0.45;                                // the chance a new stage's bubble copies a neighbour's kind, so groups form
  var READY_ARM_MS = 650;                            // the end sheet shows, then the next game arms
  // Sound (Sound on): the shot, a pop's notes (rising with the chain), the drop, a thud, a swap, and the stage-cleared run
  var SHOT_TONE = [520, 40, 0.06], POP_HZ = 620, POP_CHAIN_HZ = 90, POP_STEP_HZ = 120, POP_MS = 60, POP_GAIN = 0.07, POP_GAP_MS = 45, POP_NOTES_MAX = 4;
  var DROP_TONE = [330, 160, 0.07, 120], THUD_TONE = [98, 180, 0.12], SWAP_TONE = [440, 50, 0.05];
  var CLEARED_NOTES = [523, 659, 784], CLEARED_MS = 160, CLEARED_GAIN = 0.08, CLEARED_GAP_MS = 110;

  var counted = root.ZimiUtil.counted;

  // A stage: how many kinds, how many rows hang at the start, how many misses before the ceiling drops.
  function stageRule(stage) {
    var s = Math.max(1, stage | 0);
    return { kinds: Math.min(KINDS_MAX, 4 + Math.floor((s - 1) / 2)), rows: Math.min(8, 4 + s), misses: Math.max(3, 6 - Math.floor((s - 1) / 2)) };
  }

  function rowLen(r) { return r % 2 ? COLS - 1 : COLS; }
  function inGrid(r, c) { return r >= 0 && r < NROWS && c >= 0 && c < rowLen(r); }
  function cellX(r, c) { return R + 2 * R * c + (r % 2 ? R : 0); }
  function cellY(r, drop) { return R + (r + drop) * ROW_H; }

  // The six cells around a cell, those inside the grid.
  function neighbours(r, c) {
    var odd = r % 2, out = [[r, c - 1], [r, c + 1]];
    [-1, 1].forEach(function (dr) {
      if (odd) { out.push([r + dr, c]); out.push([r + dr, c + 1]); } else { out.push([r + dr, c - 1]); out.push([r + dr, c]); }
    });
    return out.filter(function (p) { return inGrid(p[0], p[1]); });
  }

  function emptyCells() {
    var cells = [];
    for (var r = 0; r < NROWS; r++) { var row = []; for (var c = 0; c < rowLen(r); c++) row.push(null); cells.push(row); }
    return cells;
  }
  function copyCells(cells) { return cells.map(function (row) { return row.slice(); }); }
  function has(cells, r, c) { return inGrid(r, c) && cells[r] && cells[r][c] !== null && cells[r][c] !== undefined; }
  function eachBubble(cells, fn) {
    for (var r = 0; r < cells.length; r++) for (var c = 0; c < cells[r].length; c++) if (cells[r][c] !== null) fn(r, c, cells[r][c]);
  }

  // The bubbles of one kind joined to (r, c), that cell included.
  function groupAt(cells, r, c) {
    if (!has(cells, r, c)) return [];
    var kind = cells[r][c], seen = {}, out = [], stack = [[r, c]];
    seen[r + ',' + c] = true;
    while (stack.length) {
      var p = stack.pop();
      out.push(p);
      neighbours(p[0], p[1]).forEach(function (q) {
        var k = q[0] + ',' + q[1];
        if (!seen[k] && has(cells, q[0], q[1]) && cells[q[0]][q[1]] === kind) { seen[k] = true; stack.push(q); }
      });
    }
    return out;
  }

  // The bubbles no longer joined to the ceiling (row 0) through other bubbles: they fall.
  function orphans(cells) {
    var seen = {}, stack = [];
    for (var c = 0; c < rowLen(0); c++) if (has(cells, 0, c)) { seen['0,' + c] = true; stack.push([0, c]); }
    while (stack.length) {
      var p = stack.pop();
      neighbours(p[0], p[1]).forEach(function (q) {
        var k = q[0] + ',' + q[1];
        if (!seen[k] && has(cells, q[0], q[1])) { seen[k] = true; stack.push(q); }
      });
    }
    var out = [];
    eachBubble(cells, function (r, c) { if (!seen[r + ',' + c]) out.push([r, c]); });
    return out;
  }

  // The kinds still on the field, in order: only these are dealt.
  function liveKinds(cells) {
    var seen = [];
    eachBubble(cells, function (r, c, k) { seen[k] = true; });
    var out = [];
    for (var k = 0; k < seen.length; k++) if (seen[k]) out.push(k);
    return out;
  }
  function count(cells) { var n = 0; eachBubble(cells, function () { n++; }); return n; }

  // The next bubble: a kind still on the field, else (an empty field) any of the stage's kinds.
  function deal(g) {
    var live = liveKinds(g.cells), pool = live.length ? live : [];
    if (!pool.length) for (var k = 0; k < g.kinds; k++) pool.push(k);
    return pool[Math.floor(g.rng() * pool.length)];
  }

  // Lost: a bubble hangs over the line.
  function lost(g) {
    for (var r = Math.max(0, LOSE_ROW - g.drop); r < g.cells.length; r++) for (var c = 0; c < g.cells[r].length; c++) if (g.cells[r][c] !== null) return true;
    return false;
  }

  function buildStage(g) {
    var rule = stageRule(g.stage), cells = emptyCells();
    for (var r = 0; r < rule.rows; r++) {
      for (var c = 0; c < rowLen(r); c++) {
        var near = neighbours(r, c).filter(function (p) { return p[0] < r || (p[0] === r && p[1] < c); }), k;
        if (near.length && g.rng() < CLUSTER) { var p = near[Math.floor(g.rng() * near.length)]; k = cells[p[0]][p[1]]; }
        else k = Math.floor(g.rng() * rule.kinds);
        cells[r][c] = k;
      }
    }
    g.cells = cells; g.kinds = rule.kinds; g.missMax = rule.misses; g.misses = 0; g.drop = 0; g.chain = 0; g.swapped = false; g.status = 'aim';
    g.cur = deal(g); g.next = deal(g);
  }

  function createGame(seed, stage) {
    var g = { stage: stage || 1, score: 0, shots: 0, aim: 0, rng: counted(seed === undefined ? root.ZimiUtil.newSeed() : seed >>> 0) };
    buildStage(g);
    return g;
  }
  function nextStage(g) { g.stage++; buildStage(g); }

  function clampAim(a) { return Math.max(-MAX_AIM, Math.min(MAX_AIM, +a || 0)); }

  // The nearest free cell to a point where a shot stopped, among the cells a bubble can hang in (row 0, or beside a bubble).
  function snapCell(g, x, y) {
    var r0 = Math.round((y - R) / ROW_H - g.drop), best = null, bd = Infinity;
    function look(loose) {
      for (var r = Math.max(0, r0 - 1); r <= Math.min(NROWS - 1, r0 + 1); r++) {
        for (var c = 0; c < rowLen(r); c++) {
          if (has(g.cells, r, c)) continue;
          if (!loose && r !== 0 && !neighbours(r, c).some(function (q) { return has(g.cells, q[0], q[1]); })) continue;
          var d = Math.hypot(cellX(r, c) - x, cellY(r, g.drop) - y);
          if (d < bd) { bd = d; best = [r, c]; }
        }
      }
    }
    look(false);
    if (!best) look(true);
    return best;
  }

  // The shot's path at this aim: straight, off the side walls, until it touches a bubble or the ceiling, in sub-steps.
  // Returns the corners of the path (start, each bounce, the stop) and the cell it sticks in. The aim line draws this very path.
  function trace(g, angle) {
    var a = clampAim(angle), dx = Math.sin(a), dy = -Math.cos(a), x = SHOOT_X, y = SHOOT_Y, top = g.drop * ROW_H;
    var path = [[x, y]];
    for (var i = 0; i < MAX_TRACE_STEPS; i++) {
      x += dx * TRACE_STEP; y += dy * TRACE_STEP;
      if (x < R || x > W - R) {
        var wall = x < R ? R : W - R, over = Math.abs(x - wall), back = over / Math.abs(dx);
        path.push([wall, y - dy * back]);
        x = 2 * wall - x; dx = -dx;
      }
      var hit = y - R <= top;
      if (hit) y = top + R;
      else {
        var rr = Math.round((y - R) / ROW_H - g.drop);
        for (var r = Math.max(0, rr - 1); r <= Math.min(NROWS - 1, rr + 1) && !hit; r++) {
          for (var c = 0; c < rowLen(r); c++) {
            if (g.cells[r][c] !== null && Math.hypot(cellX(r, c) - x, cellY(r, g.drop) - y) < HIT_DIST) { hit = true; break; }
          }
        }
      }
      if (hit) { path.push([x, y]); return { path: path, cell: snapCell(g, x, y), x: x, y: y }; }
    }
    path.push([x, y]);
    return { path: path, cell: snapCell(g, x, y), x: x, y: y };
  }

  // A bubble of `kind` put in (r, c) on a copy of the field: what pops (its group, when three or more) and what falls with it.
  function resolve(cells, r, c, kind) {
    var next = copyCells(cells), popped = [], dropped = [];
    next[r][c] = kind;
    var group = groupAt(next, r, c);
    if (group.length >= POP_MIN) {
      group.forEach(function (p) { popped.push([p[0], p[1], kind]); next[p[0]][p[1]] = null; });
      orphans(next).forEach(function (p) { dropped.push([p[0], p[1], next[p[0]][p[1]]]); next[p[0]][p[1]] = null; });
    }
    return { cells: next, popped: popped, dropped: dropped };
  }

  function popScore(n, chain) { return POP_POINTS * n * Math.max(1, Math.min(CHAIN_MAX, chain)); }
  function dropScore(n) { return DROP_POINTS * n * (n >= DROP_DOUBLE_AT ? 2 : 1); }
  function clearScore(stage) { return CLEAR_POINTS * stage; }

  // Swap the bubble in the launcher with the next one: once per shot.
  function swap(g) {
    if (g.swapped || g.status !== 'aim') return false;
    var t = g.cur; g.cur = g.next; g.next = t; g.swapped = true;
    return true;
  }

  // One shot at this aim, start to end: where it sticks, what pops and falls, the score, the misses and the ceiling, the next
  // bubbles (only kinds still on the field), and whether the stage is cleared or lost. The page plays back what it returns.
  function shoot(g, angle) {
    if (g.status !== 'aim') return null;
    var a = clampAim(angle), t = trace(g, a), kind = g.cur, drop0 = g.drop;
    var res = resolve(g.cells, t.cell[0], t.cell[1], kind), miss = !res.popped.length, gained = 0, ceiling = false, bonus = 0;
    g.cells = res.cells; g.shots++; g.aim = a;
    if (miss) {
      g.chain = 0; g.misses++;
      if (g.misses >= g.missMax) { g.misses = 0; g.drop++; ceiling = true; }
    } else {
      g.chain = Math.min(CHAIN_MAX, g.chain + 1);
      gained = popScore(res.popped.length, g.chain) + dropScore(res.dropped.length);
    }
    g.score += gained;
    var cleared = count(g.cells) === 0;
    if (cleared) { bonus = clearScore(g.stage); g.score += bonus; g.status = 'cleared'; }
    else if (lost(g)) g.status = 'over';
    g.cur = g.next; g.next = deal(g); g.swapped = false;
    if (!cleared) {
      var live = liveKinds(g.cells);
      if (live.indexOf(g.cur) < 0) g.cur = deal(g);
      if (live.indexOf(g.next) < 0) g.next = deal(g);
    }
    return { path: t.path, cell: t.cell, kind: kind, popped: res.popped, dropped: res.dropped, gained: gained, bonus: bonus, miss: miss,
      ceiling: ceiling, chain: g.chain, drop0: drop0, status: g.status };
  }

  // The best shot in reach (Watch to learn): every aim is traced, aims that stick in the same cell are one choice (aimed at the
  // middle of the widest run of them, so a small error still lands there), and each is tried with the bubble in hand and, when a
  // swap is free, the next one. Most falling, then most popping; with no pop in reach, the cell beside the most of its own kind,
  // highest up. Never a cell over the line.
  var PLAN_AIMS = 240;
  function bestShot(g) {
    var runs = {}, prevKey = null, run = null;
    for (var i = 0; i <= PLAN_AIMS; i++) {
      var a = -MAX_AIM + 2 * MAX_AIM * i / PLAN_AIMS, t = trace(g, a), key = t.cell ? t.cell[0] + ',' + t.cell[1] : null;
      if (!key) { prevKey = null; continue; }
      if (key !== prevKey) { run = { from: a, to: a }; (runs[key] = runs[key] || { cell: t.cell, runs: [] }).runs.push(run); }
      run.to = a; prevKey = key;
    }
    var kinds = [{ kind: g.cur, swap: false }];
    if (!g.swapped && g.next !== g.cur) kinds.push({ kind: g.next, swap: true });
    var best = null;
    Object.keys(runs).forEach(function (key) {
      var cand = runs[key], r = cand.cell[0], c = cand.cell[1];
      var wide = cand.runs.reduce(function (m, x) { return x.to - x.from > m.to - m.from ? x : m; }), angle = (wide.from + wide.to) / 2;
      kinds.forEach(function (o) {
        var res = resolve(g.cells, r, c, o.kind), popped = res.popped.length, dropped = res.dropped.length, value, same = 0;
        neighbours(r, c).forEach(function (q) { if (has(g.cells, q[0], q[1]) && g.cells[q[0]][q[1]] === o.kind) same++; });
        if (popped) value = 1000 + dropped * 30 + popped * 10;
        else value = same * 10 - (r + g.drop) - (r + g.drop >= LOSE_ROW ? 10000 : 0);
        if (o.swap) value -= 0.5;
        if (!best || value > best.value) best = { value: value, angle: angle, swap: o.swap, kind: o.kind, cell: cand.cell, popped: popped, dropped: dropped, same: same };
      });
    });
    return best;
  }

  var Engine = {
    R: R, COLS: COLS, W: W, H: H, ROW_H: ROW_H, LOSE_ROW: LOSE_ROW, NROWS: NROWS, LINE_Y: LINE_Y, SHOOT_X: SHOOT_X, SHOOT_Y: SHOOT_Y,
    MAX_AIM: MAX_AIM, TRACE_STEP: TRACE_STEP, HIT_DIST: HIT_DIST, KINDS_MAX: KINDS_MAX, POP_MIN: POP_MIN,
    stageRule: stageRule, rowLen: rowLen, inGrid: inGrid, cellX: cellX, cellY: cellY, neighbours: neighbours, emptyCells: emptyCells,
    groupAt: groupAt, orphans: orphans, liveKinds: liveKinds, count: count, deal: deal, lost: lost, createGame: createGame,
    nextStage: nextStage, buildStage: buildStage, clampAim: clampAim, snapCell: snapCell, trace: trace, resolve: resolve, swap: swap,
    shoot: shoot, bestShot: bestShot, popScore: popScore, dropScore: dropScore, clearScore: clearScore
  };
  root.BubblesEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Util = root.ZimiUtil;
  var CHROME_PX = 200, MAX_SCALE = 34;
  var AIM_STEP = 0.04, AIM_FINE = 0.008;               // radians a key press turns the aim (with Shift, the fine step)
  var FLIGHT_SPEED = 44, FLIGHT_EASE = 1.35;          // radii a second; the flight slows a little as it lands
  var POP_S = 0.16, POP_STAGGER = 0.03, POP_GROW = 0.35, SPARKS = 6, SPARK_S = 0.42, SPARK_SPEED = 9;
  var FALL_DELAY = 0.1, GRAVITY = 70, FALL_SPIN = 6;
  var CEIL_S = 0.22, THUD_S = 0.3, THUD_PX = 0.35, SETTLE_S = 0.7, BETWEEN_S = 1.3;
  var DOT_GAP = 0.9, DOT_R = 0.14, NEXT_SCALE = 0.78, NEXT_DX = 3.4, TAP_SWAP = 1.4, AIM_FLOOR = 0.6;
  var KIND_VARS = ['--p-z', '--p-o', '--p-s', '--p-j', '--p-t', '--p-i'];   // each kind also carries its own glyph (ZimiUtil.SYMBOLS)
  var BEST_KEY = 'zimi.games.bubbles.best';
  Play.applyTheme();
  document.documentElement.setAttribute('data-gs-cues', '');   // the page plays its own sounds

  var els = { wrap: $('bb-wrap'), cv: $('bb-board'), score: $('bb-score'), stage: $('bb-stage'), misses: $('bb-misses'), best: $('bb-best'), msg: $('bb-msg'), pause: $('bb-pause'), newBtn: $('bb-new') };
  var ctx = els.cv.getContext('2d'), status = Play.status(els.msg), scale = 20;
  var best = Play.load(BEST_KEY, { score: 0, stage: 0 });
  var g = createGame(), mode = 'ready', phase = 'aim', armed = null, loop, clock = 0, held = false;
  var flight = null, pops = [], sparks = [], falls = [], ceil = null, thudAt = -1, settleAt = 0, viewDrop = 0, lastShot = null, plan = null;
  var pal = {}, sprites = [];

  // ── drawing ──
  var GLYPHS = Util.SYMBOLS.map(function (s) {   // the six shapes as canvas paths in their 24 by 24 box
    var p = new Path2D(), m;
    if ((m = /<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/.exec(s))) p.arc(+m[1], +m[2], +m[3], 0, Math.PI * 2);
    else if ((m = /<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"/.exec(s))) p.rect(+m[1], +m[2], +m[3], +m[4]);
    else if ((m = / d="([^"]+)"/.exec(s))) p.addPath(new Path2D(m[1]));
    return p;
  });
  function readPalette() {
    var s = getComputedStyle(document.documentElement);
    function v(n) { return s.getPropertyValue(n).trim(); }
    pal = { bg: v('--cell'), line: v('--cell-line'), ink: v('--ink'), ink2: v('--ink2'), accent: v('--accent'), bad: v('--bad'), surface: v('--surface2'), kinds: KIND_VARS.map(v), aimA: 0.8 };
    // Red turns the canvas into shades of red by its lightness (games.css): the aim goes white there, so it is as bright as the glyphs.
    if (document.documentElement.classList.contains('night-red')) { pal.ink = '#ffffff'; pal.aimA = 1; }
    makeSprites();
  }
  // Each kind drawn once at the size on screen: a lit ball and its glyph (white with a dark edge, so the shape reads on every colour
  // and in Red, where every colour is a shade of one).
  function makeSprites() {
    var px = Math.max(8, Math.ceil(2 * R * scale * (window.devicePixelRatio || 1)));
    sprites = pal.kinds.map(function (col, k) {
      var c = document.createElement('canvas'); c.width = c.height = px;
      var x = c.getContext('2d'), h = px / 2;
      x.fillStyle = col; x.beginPath(); x.arc(h, h, h * 0.96, 0, Math.PI * 2); x.fill();
      var grad = x.createRadialGradient(h * 0.7, h * 0.6, h * 0.05, h, h, h);
      grad.addColorStop(0, 'rgba(255,255,255,0.45)'); grad.addColorStop(0.5, 'rgba(255,255,255,0.05)'); grad.addColorStop(1, 'rgba(0,0,0,0.28)');
      x.fillStyle = grad; x.beginPath(); x.arc(h, h, h * 0.96, 0, Math.PI * 2); x.fill();
      x.strokeStyle = 'rgba(0,0,0,0.35)'; x.lineWidth = Math.max(1, px * 0.03); x.stroke();
      x.save(); x.translate(h - px * 0.3, h - px * 0.3); x.scale(px * 0.6 / 24, px * 0.6 / 24);
      x.fillStyle = 'rgba(255,255,255,0.95)'; x.strokeStyle = 'rgba(0,0,0,0.6)'; x.lineWidth = 2.2; x.lineJoin = 'round';
      x.stroke(GLYPHS[k]); x.fill(GLYPHS[k]); x.restore();
      return c;
    });
  }
  function bubble(kind, x, y, size, alpha, rot) {
    var sp = sprites[kind];
    if (!sp) return;
    var s = (size || 1) * R;
    if (alpha !== undefined) ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
    if (rot) { ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.drawImage(sp, -s, -s, 2 * s, 2 * s); ctx.restore(); }
    else ctx.drawImage(sp, x - s, y - s, 2 * s, 2 * s);
    ctx.globalAlpha = 1;
  }
  function layout() {
    var fit = Play.fitCanvas(els.cv, W, H, CHROME_PX, W * MAX_SCALE);
    ctx = fit.ctx; scale = fit.scale;
    makeSprites(); draw();
  }

  function hidden() {   // cells drawn by the flight, the pops and the falls rather than the grid
    var h = {};
    if (flight) h[flight.cell[0] + ',' + flight.cell[1]] = true;
    return h;
  }
  function draw() {
    if (!g || !sprites.length) return;
    var thud = thudAt >= 0 && !Play.reducedMotion() ? Math.max(0, 1 - (clock - thudAt) / THUD_S) : 0;
    ctx.save();
    ctx.fillStyle = pal.bg; ctx.fillRect(0, 0, W, H);
    if (thud) ctx.translate(0, Math.sin(thud * Math.PI * 3) * THUD_PX * thud);
    // The ceiling: a block that comes down a row at a time.
    var top = viewDrop * ROW_H;
    if (top > 0) {
      ctx.fillStyle = pal.ink2; ctx.globalAlpha = 0.35; ctx.fillRect(0, -1, W, top + 1); ctx.globalAlpha = 1;
      ctx.strokeStyle = pal.ink2; ctx.lineWidth = 0.08; ctx.beginPath(); ctx.moveTo(0, top); ctx.lineTo(W, top); ctx.stroke();
    }
    var hide = hidden(), lowest = -1;
    eachBubble(g.cells, function (r, c, k) {
      if (hide[r + ',' + c]) return;
      lowest = Math.max(lowest, r + g.drop);
      bubble(k, cellX(r, c), cellY(r, viewDrop));
    });
    // Bubbles about to pop or fall still hang where they were until their moment.
    pops.forEach(function (p) {
      var u = (clock - p.t0) / POP_S;
      if (u < 0) bubble(p.kind, p.x, p.y);
      else if (u < 1) bubble(p.kind, p.x, p.y, 1 + POP_GROW * u, 1 - u);
    });
    falls.forEach(function (f) { bubble(f.kind, f.x, f.y, 1, 1, f.rot); });
    sparks.forEach(function (s) {
      var u = (clock - s.t0) / SPARK_S;
      if (u < 0 || u >= 1) return;
      ctx.globalAlpha = 1 - u; ctx.fillStyle = s.col; ctx.beginPath(); ctx.arc(s.x + s.vx * (clock - s.t0), s.y + s.vy * (clock - s.t0), 0.22 * (1 - u * 0.6), 0, 7); ctx.fill();
    });
    ctx.globalAlpha = 1;
    // The line: red and solid once the lowest row is one away from it.
    var near = lowest >= LOSE_ROW - 2;
    ctx.strokeStyle = near ? pal.bad : pal.ink2; ctx.globalAlpha = near ? 0.95 : 0.5; ctx.lineWidth = near ? 0.12 : 0.07;
    ctx.setLineDash(near ? [] : [0.5, 0.35]); ctx.beginPath(); ctx.moveTo(0, LINE_Y); ctx.lineTo(W, LINE_Y); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    drawAim();
    drawLauncher();
    if (flight) bubble(flight.kind, flight.x, flight.y);
    ctx.restore();
  }
  function canFire() { return mode === 'play' && phase === 'aim' && !ceil && g.status === 'aim'; }
  // The aim line: the dotted path the shot will take, bounces included, and a ring on the cell it will stick in.
  function drawAim() {
    if (!(mode === 'play' || mode === 'paused' || mode === 'ready') || phase !== 'aim' || ceil || g.status !== 'aim') return;
    var t = trace(g, g.aim), pts = t.path, carry = DOT_GAP * 0.6;
    ctx.fillStyle = pal.ink; ctx.globalAlpha = pal.aimA;
    for (var i = 1; i < pts.length; i++) {
      var ax = pts[i - 1][0], ay = pts[i - 1][1], len = Math.hypot(pts[i][0] - ax, pts[i][1] - ay), ux = (pts[i][0] - ax) / (len || 1), uy = (pts[i][1] - ay) / (len || 1), d = carry;
      for (; d < len; d += DOT_GAP) { ctx.beginPath(); ctx.arc(ax + ux * d, ay + uy * d, DOT_R, 0, 7); ctx.fill(); }
      carry = d - len;
    }
    ctx.globalAlpha = 1;
    if (t.cell) {
      var x = cellX(t.cell[0], t.cell[1]), y = cellY(t.cell[0], g.drop);
      ctx.strokeStyle = pal.kinds[g.cur]; ctx.lineWidth = 0.18; ctx.setLineDash([0.32, 0.22]);
      ctx.beginPath(); ctx.arc(x, y, R * 0.9, 0, 7); ctx.stroke(); ctx.setLineDash([]);
      ctx.strokeStyle = pal.ink; ctx.globalAlpha = pal.aimA; ctx.lineWidth = 0.1; ctx.beginPath(); ctx.arc(x, y, R * 0.98, 0, 7); ctx.stroke(); ctx.globalAlpha = 1;
    }
  }
  var NEXT_X = SHOOT_X - NEXT_DX, NEXT_Y = SHOOT_Y + 0.55;
  function drawLauncher() {
    // the barrel along the aim, the base under it
    var a = g.aim, bx = Math.sin(a), by = -Math.cos(a);
    ctx.strokeStyle = pal.ink2; ctx.lineCap = 'round'; ctx.lineWidth = 0.5;
    ctx.beginPath(); ctx.moveTo(SHOOT_X, SHOOT_Y); ctx.lineTo(SHOOT_X + bx * 1.9, SHOOT_Y + by * 1.9); ctx.stroke(); ctx.lineCap = 'butt';
    ctx.fillStyle = pal.line; ctx.strokeStyle = pal.ink2; ctx.lineWidth = 0.06;
    ctx.beginPath(); ctx.arc(SHOOT_X, SHOOT_Y + 0.3, 1.45, Math.PI, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
    bubble(g.cur, SHOOT_X, SHOOT_Y);
    // the next bubble, smaller, and the swap arrows above it (dimmed once the swap is spent)
    bubble(g.next, NEXT_X, NEXT_Y, NEXT_SCALE, g.swapped ? 0.55 : 1);
    ctx.strokeStyle = pal.ink2; ctx.globalAlpha = g.swapped ? 0.3 : 0.8; ctx.lineWidth = 0.09;
    ctx.beginPath(); ctx.arc(SHOOT_X - NEXT_DX / 2, SHOOT_Y - 0.1, NEXT_DX / 2 - 0.4, Math.PI * 1.15, Math.PI * 1.85); ctx.stroke();
    var tip = [SHOOT_X - 0.75, SHOOT_Y - 1.05];
    ctx.beginPath(); ctx.moveTo(tip[0] - 0.32, tip[1] - 0.2); ctx.lineTo(tip[0] + 0.08, tip[1] + 0.02); ctx.lineTo(tip[0] - 0.25, tip[1] + 0.34); ctx.stroke();
    ctx.globalAlpha = 1;
    // the misses: one dot for each the ceiling allows, filled as they are used
    for (var i = 0; i < g.missMax; i++) {
      var x = SHOOT_X + 2.4 + i * 0.72, y = NEXT_Y, used = i < g.misses;
      ctx.beginPath(); ctx.arc(x, y, 0.24, 0, 7);
      if (used) { ctx.fillStyle = g.missMax - g.misses <= 1 ? pal.bad : pal.ink2; ctx.fill(); }
      else { ctx.strokeStyle = pal.ink2; ctx.lineWidth = 0.08; ctx.stroke(); }
    }
  }

  // ── the HUD and the status line ──
  function missesLeft() { return Math.max(0, g.missMax - g.misses); }
  function hud() {
    els.score.textContent = Play.num(g.score); els.stage.textContent = Play.num(g.stage);
    els.misses.textContent = Play.num(missesLeft()); els.best.textContent = Play.num(Math.max(best.score || 0, g.score));
  }
  function tell() {
    if (mode !== 'play') return;
    status.say(g.status === 'aim' && missesLeft() === 1 ? T('bubbles.lastMiss') : '');
  }

  // ── a shot: the flight, then what it did ──
  function fire() {
    if (!canFire()) return false;
    var res = shoot(g, g.aim);
    if (!res) return false;
    lastShot = res; plan = null;
    var len = 0;
    for (var i = 1; i < res.path.length; i++) len += Math.hypot(res.path[i][0] - res.path[i - 1][0], res.path[i][1] - res.path[i - 1][1]);
    var rx = res.cell[0], rc = res.cell[1];
    // the bubbles it pops and drops stay drawn until it lands
    pops = res.popped.map(function (p) { return { kind: p[2], x: cellX(p[0], p[1]), y: cellY(p[0], res.drop0), t0: Infinity }; });
    falls = res.dropped.map(function (p) { return { kind: p[2], x: cellX(p[0], p[1]), y: cellY(p[0], res.drop0), vx: 0, vy: 0, rot: 0, vr: 0, t0: Infinity }; });
    flight = { kind: res.kind, path: res.path, len: len, cell: [rx, rc], t0: clock, dur: Play.reducedMotion() ? 0 : len / FLIGHT_SPEED, x: res.path[0][0], y: res.path[0][1], res: res };
    // the popped cell is no longer in the grid: the landing bubble shows as part of the pop
    if (res.popped.length) pops.unshift({ kind: res.kind, x: cellX(rx, rc), y: cellY(rx, res.drop0), t0: Infinity, landed: true });
    phase = 'flying';
    Play.tone.apply(null, SHOT_TONE);
    if (!flight.dur) land();
    return true;
  }
  function flightAt(f, d) {   // the point d along the path
    for (var i = 1; i < f.path.length; i++) {
      var a = f.path[i - 1], b = f.path[i], seg = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (d <= seg || i === f.path.length - 1) { var u = seg ? Math.min(1, d / seg) : 1; return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u]; }
      d -= seg;
    }
    return f.path[f.path.length - 1];
  }
  function toCss(x, y) { return [x * scale, y * scale]; }
  // A figure rising off the field, centred on its spot and kept inside the field's edges.
  var CALLOUT_GAP = 40, CALLOUT_EDGE = 4;
  function callout(text, x, y) {
    var el = Play.float(els.wrap, text, x, Math.max(0, y)), w = el.offsetWidth, room = els.cv.offsetWidth;
    el.style.left = Math.max(CALLOUT_EDGE, Math.min(room - w - CALLOUT_EDGE, x - w / 2)) + 'px';
  }
  function land() {
    var res = flight.res, still = Play.reducedMotion(), now = clock;
    flight = null;
    if (res.popped.length) {
      var hx = cellX(res.cell[0], res.cell[1]), hy = cellY(res.cell[0], res.drop0);
      pops.forEach(function (p) {
        p.t0 = still ? now - POP_S : now + Math.hypot(p.x - hx, p.y - hy) / (2 * R) * POP_STAGGER;
        if (!still) for (var i = 0; i < SPARKS; i++) {
          var a = (i / SPARKS) * Math.PI * 2 + Math.random() * 0.6, sp = SPARK_SPEED * (0.6 + Math.random() * 0.5);
          sparks.push({ x: p.x, y: p.y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, t0: p.t0, col: pal.kinds[p.kind] });
        }
      });
      falls.forEach(function (f, i) {
        f.t0 = now + FALL_DELAY + (i % 5) * 0.02; f.vx = (Math.random() - 0.5) * 4; f.vy = -2 - Math.random() * 3; f.vr = (Math.random() - 0.5) * FALL_SPIN;
      });
      if (still) falls = [];
      var css = toCss(hx, hy);
      callout('+' + Play.num(res.gained), css[0], css[1]);
      if (res.chain >= 2) callout(T('bubbles.combo', { n: res.chain }), css[0], css[1] - CALLOUT_GAP);
      if (res.dropped.length >= 4) callout(T('bubbles.avalanche', { n: res.dropped.length }), css[0], css[1] + CALLOUT_GAP);
      for (var k = 0; k < Math.min(POP_NOTES_MAX, res.chain + 1); k++) Play.tone(POP_HZ + POP_CHAIN_HZ * res.chain + POP_STEP_HZ * k, POP_MS, POP_GAIN, k * POP_GAP_MS);
      if (res.dropped.length) Play.tone.apply(null, DROP_TONE);
      Play.haptic(res.dropped.length ? [12, 40, 22] : 12);
    } else {
      pops = [];
      ZimiShell.cue('place');
    }
    if (res.ceiling) {
      if (still) { viewDrop = g.drop; thud(); }
      else ceil = { from: res.drop0, to: g.drop, t0: now };
      status.reason(T('bubbles.ceiling'));
    } else viewDrop = g.drop;
    hud();
    if (res.status === 'over') { phase = 'settle'; settleAt = now + (still ? 0 : SETTLE_S); }
    else if (res.status === 'cleared') {
      phase = 'between'; settleAt = now + BETWEEN_S;
      var c2 = toCss(W / 2, LINE_Y / 2);
      callout(T('bubbles.cleared', { n: g.stage }), c2[0], c2[1]);
      status.say(T('bubbles.cleared', { n: g.stage }));
      ZimiShell.notes(CLEARED_NOTES, CLEARED_MS, CLEARED_GAIN, CLEARED_GAP_MS);
    } else { phase = 'aim'; tell(); }
    if (mode === 'play' && !loop.running && !held) loop.start();
    draw();
  }
  function thud() { thudAt = clock; Play.tone.apply(null, THUD_TONE); Play.haptic(30); }

  function update(dt) {
    clock += dt;
    if (flight) {
      var u = Math.min(1, (clock - flight.t0) / (flight.dur || 1e-9)), eased = 1 - Math.pow(1 - u, FLIGHT_EASE), p = flightAt(flight, eased * flight.len);
      flight.x = p[0]; flight.y = p[1];
      if (u >= 1) land();
    }
    if (ceil) {
      var k = Math.min(1, (clock - ceil.t0) / CEIL_S);
      viewDrop = ceil.from + (ceil.to - ceil.from) * k * k;
      if (k >= 1) { viewDrop = ceil.to; ceil = null; thud(); }
    }
    falls.forEach(function (f) {
      if (clock < f.t0) return;
      f.vy += GRAVITY * dt; f.x += f.vx * dt; f.y += f.vy * dt; f.rot += f.vr * dt;
    });
    falls = falls.filter(function (f) { return f.y < H + 2 * R; });
    pops = pops.filter(function (p) { return clock - p.t0 < POP_S; });
    sparks = sparks.filter(function (s) { return clock - s.t0 < SPARK_S; });
    if (phase === 'settle' && clock >= settleAt && !falls.length) { phase = 'done'; finish(); }
    else if (phase === 'between' && clock >= settleAt) toNextStage();
  }
  function render() { draw(); }

  function toNextStage() {
    nextStage(g); viewDrop = 0; phase = 'aim'; g.aim = 0; pops = []; falls = []; sparks = [];
    status.say(T('bubbles.stageGo', { n: g.stage }));
    hud(); draw();
  }

  // ── the run ──
  function begin() {
    if (armed) { armed.cancel(); armed = null; }
    g = createGame(); mode = 'play'; phase = 'aim'; viewDrop = 0; flight = null; pops = []; falls = []; sparks = []; ceil = null; thudAt = -1; plan = null;
    status.say(''); Play.pauseLabel(els.pause, false); els.pause.disabled = false; hud(); draw();
    if (!held) loop.start();
  }
  function arm() {
    if (armed) armed.cancel();
    armed = Play.ready({ say: status.say, target: els.wrap, start: begin, touch: T('bubbles.readyTouch'), keys: T('bubbles.readyKeys'), best: best.score });
  }
  function pause() { if (mode !== 'play') return; mode = 'paused'; loop.stop(); Play.pauseLabel(els.pause, true); status.say(T('play.paused')); draw(); }
  function resume() { if (mode !== 'paused') return; mode = 'play'; Play.pauseLabel(els.pause, false); status.say(''); tell(); if (!held) loop.start(); }
  function toggle() { if (mode === 'play') pause(); else resume(); }
  function endStats() { return [[T('bubbles.stage'), Play.num(g.stage)], [T('play.score'), Play.num(g.score)]]; }
  function showEnd(after) {
    ZimiShell.endSheet({ result: 'over', after: after, stats: endStats() });
    setTimeout(function () { if (mode === 'over') arm(); }, READY_ARM_MS);
  }
  function finish() {
    mode = 'over'; loop.stop(); els.pause.disabled = true; Play.pauseLabel(els.pause, false); draw();
    if (Play.demo) return;   // a demo ends in its own sentence: no best, no end sheet
    Play.keepBest(BEST_KEY, best, 'score', g.score);
    Play.keepBest(BEST_KEY, best, 'stage', g.stage);
    hud(); showEnd();
  }

  // ── input ──
  function aimAt(x, y) {   // field units; false when the point is level with the launcher or below it
    if (y > SHOOT_Y - AIM_FLOOR) return false;
    g.aim = clampAim(Math.atan2(x - SHOOT_X, SHOOT_Y - y)); return true;
  }
  function toField(e) { var b = els.cv.getBoundingClientRect(); return [(e.clientX - b.left) / scale, (e.clientY - b.top) / scale]; }
  function onSwapSpot(p) { return Math.hypot(p[0] - NEXT_X, p[1] - NEXT_Y) < TAP_SWAP || Math.hypot(p[0] - SHOOT_X, p[1] - SHOOT_Y) < TAP_SWAP; }
  function trySwap() {
    if (mode !== 'play' || phase !== 'aim' || g.status !== 'aim') return;
    if (swap(g)) { Play.tone.apply(null, SWAP_TONE); Play.haptic(8); draw(); }
    else { status.reason(T('bubbles.swapOnce')); ZimiShell.shake(els.cv); }
  }
  var press = null;
  Play.gesture(els.cv, {
    down: function (x, y, e) {
      if (mode === 'paused') { resume(); press = null; return; }
      if (mode !== 'play' || Play.demo) { press = null; return; }
      var p = toField(e);
      press = { p: p, swap: onSwapSpot(p) };
      if (!press.swap && aimAt(p[0], p[1])) draw();
    },
    drag: function (dx, dy, e) {
      if (!press) return;
      var p = toField(e); press.p = p;
      if (Math.hypot(dx, dy) > 8) press.swap = false;
      if (aimAt(p[0], p[1])) draw();
    },
    up: function (s) {
      var pr = press; press = null;
      if (!pr || mode !== 'play') return;
      if (pr.swap && s.tap) { trySwap(); return; }
      if (aimAt(pr.p[0], pr.p[1])) fire();
      else draw();
    },
    cancel: function () { press = null; }
  });
  els.newBtn.addEventListener('click', begin);
  els.pause.addEventListener('click', toggle);
  Play.onHidden(pause);

  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (document.querySelector('.ar-sheet:not([hidden])')) return;
    var k = e.key, step = e.shiftKey ? AIM_FINE : AIM_STEP;
    if (k === 'Escape' || k === 'p' || k === 'P') { if (mode === 'play' || mode === 'paused') toggle(); }
    else if (mode === 'paused' && (k === ' ' || k === 'Enter')) resume();
    else if (mode !== 'play' || Play.demo) return;
    else if (k === 'ArrowLeft') { g.aim = clampAim(g.aim - step); draw(); }
    else if (k === 'ArrowRight') { g.aim = clampAim(g.aim + step); draw(); }
    else if (k === ' ' || k === 'ArrowUp') { if (!e.repeat) fire(); }
    else if (k === 's' || k === 'S' || k === 'ArrowDown') { if (!e.repeat) trySwap(); }
    else return;
    e.preventDefault();
  });

  // ── Watch and learn: the autopilot ──
  // It traces every aim, keeps the shot that drops the most (then pops the most), swaps when the next bubble does better, and says
  // why before it shoots; with nothing in reach it builds a group, as high as it can.
  function shapeName(k) { return T('bubbles.shape.' + k); }
  function demoThink() {
    if (mode !== 'play') return null;
    if (phase === 'between') { toNextStage(); return { key: 'stage' + g.stage, text: T('bubbles.watch.stage', { n: g.stage, kinds: g.kinds, misses: g.missMax }), now: true }; }
    if (!canFire()) return null;
    if (plan && plan.shot === g.shots) { plan = null; fire(); return null; }
    var b = bestShot(g);
    if (!b) return null;
    if (b.swap) swap(g);
    g.aim = b.angle; plan = { shot: g.shots }; draw();
    var shape = shapeName(b.kind), text;
    if (b.dropped) text = T('bubbles.watch.drop', { pop: b.popped, drop: b.dropped, shape: shape });
    else if (b.popped) text = T('bubbles.watch.pop', { pop: b.popped, shape: shape });
    else text = T('bubbles.watch.build', { shape: shape, n: b.same });
    if (b.swap) text = T('bubbles.watch.swap', { shape: shape }) + ' ' + text;
    return { key: 'shot' + g.shots, text: text, now: true };
  }
  function freezeRun(on) {
    if (on) { if (!held) { held = true; loop.stop(); } }
    else if (held) { held = false; if (mode === 'play') loop.start(); }
  }
  function leaveDemo() {
    held = false; loop.stop(); mode = 'ready'; g = createGame(); phase = 'aim'; viewDrop = 0; flight = null; pops = []; falls = []; sparks = []; ceil = null; plan = null;
    els.pause.disabled = true; Play.pauseLabel(els.pause, false); status.say(''); hud(); draw(); arm();
  }

  loop = Play.loop(update, render, 60);
  ZimiShell.game({
    watch: Play.autopilot({ begin: begin, freeze: freezeRun, think: demoThink, idle: leaveDemo, revive: function () { if (mode === 'paused') resume(); },
      over: function () { return mode === 'over' ? T('bubbles.watch.over', { score: Play.num(g.score), n: g.stage }) : ''; } }),
    inProgress: function () { return mode === 'play' || mode === 'paused'; },
    stats: function () { return best.score ? [[T('play.best'), Play.num(best.score)], [T('bubbles.bestStage'), Play.num(best.stage || 1)]] : []; }
  });

  // A game in progress or over is kept; it comes back paused, or on its end sheet.
  function snapshot() {
    if (mode === 'ready' || Play.demo) return null;
    return { over: mode === 'over', g: Util.snapshot(g) };
  }
  function restore(d) {
    if (!d || !d.g || !Array.isArray(d.g.cells) || d.g.cells.length !== NROWS) return false;
    var saved = Util.restore(d.g);
    if (!saved.cells.every(function (row, r) { return Array.isArray(row) && row.length === rowLen(r); })) return false;
    g = saved; viewDrop = g.drop; flight = null; pops = []; falls = []; sparks = []; ceil = null;
    if (armed) { armed.cancel(); armed = null; }
    if (g.status === 'cleared') nextStage(g);
    viewDrop = g.drop; hud();
    if (d.over || g.status === 'over') { mode = 'over'; phase = 'done'; els.pause.disabled = true; draw(); setTimeout(function () { showEnd(0); }, 0); return true; }
    mode = 'paused'; phase = 'aim'; els.pause.disabled = false; Play.pauseLabel(els.pause, true); status.say(T('play.paused')); draw();
    return true;
  }

  readPalette();
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { readPalette(); draw(); });
  // Red, a room or a pinned theme changes the tokens on <html>: the bubbles are drawn again in them.
  new MutationObserver(function () { readPalette(); draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme', 'data-room'] });
  window.addEventListener('resize', layout);
  hud();
  layout();
  arm();
  ZimiShell.persist({ save: snapshot, load: restore });

  // A read-only window onto the live game for the browser tests, and one way to lay out a field (the same rules play it out).
  root.__bubbles = {
    get g() { return g; }, get mode() { return mode; }, get phase() { return phase; }, get busy() { return !!flight || !!ceil || falls.length > 0; },
    screen: function (r, c) { var b = els.cv.getBoundingClientRect(); return { x: b.left + cellX(r, c) * scale, y: b.top + cellY(r, g.drop) * scale }; },
    launcher: function () { var b = els.cv.getBoundingClientRect(); return { x: b.left + SHOOT_X * scale, y: b.top + SHOOT_Y * scale, nx: b.left + NEXT_X * scale, ny: b.top + NEXT_Y * scale }; },
    lay: function (o) { Object.keys(o).forEach(function (k) { g[k] = Play.plain(o[k]); }); viewDrop = g.drop; hud(); draw(); }
  };
})(this);
