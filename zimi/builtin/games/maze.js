/* ZimiGames: Maze. Our own code and our own pictures, GPL-3.0. No network, no fonts, no modules.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  // A maze is n x n cells; open[cell] holds one bit per way out of it (a bit per direction below). Every maze is perfect:
  // one path, and only one, joins any two cells. The animal starts in the top left corner and its house is in the bottom right.
  var SIZES = { small: 5, medium: 7, large: 10 };
  var DIRS = [{ dx: 0, dy: -1 }, { dx: 1, dy: 0 }, { dx: 0, dy: 1 }, { dx: -1, dy: 0 }];   // up, right, down, left
  var UP = 0, RIGHT = 1, DOWN = 2, LEFT = 3;
  function back(dir) { return (dir + 2) % DIRS.length; }
  function cellOf(n, x, y) { return y * n + x; }
  function neighbour(n, cell, dir) {
    var x = cell % n + DIRS[dir].dx, y = Math.floor(cell / n) + DIRS[dir].dy;
    return x < 0 || y < 0 || x >= n || y >= n ? -1 : cellOf(n, x, y);
  }

  // The recursive backtracker, with its own stack: walk to a random cell not yet visited, knocking the wall down; step back when stuck.
  function carve(n, seed) {
    var rng = root.ZimiUtil.mulberry32(seed), open = [], seen = [], stack = [0], i, dir;
    for (i = 0; i < n * n; i++) { open.push(0); seen.push(false); }
    seen[0] = true;
    while (stack.length) {
      var at = stack[stack.length - 1], ways = [];
      for (dir = 0; dir < DIRS.length; dir++) { var to = neighbour(n, at, dir); if (to >= 0 && !seen[to]) ways.push(dir); }
      if (!ways.length) { stack.pop(); continue; }
      dir = ways[Math.floor(rng() * ways.length)];
      var next = neighbour(n, at, dir);
      open[at] |= 1 << dir; open[next] |= 1 << back(dir);
      seen[next] = true; stack.push(next);
    }
    return open;
  }
  // From every cell, the way that leads home and how many steps are left (a flood from the house).
  function routes(n, open, home) {
    var toHome = [], left = [], queue = [home], i, dir;
    for (i = 0; i < n * n; i++) { toHome.push(-1); left.push(-1); }
    left[home] = 0;
    for (i = 0; i < queue.length; i++) {
      for (dir = 0; dir < DIRS.length; dir++) {
        var to = neighbour(n, queue[i], dir);
        if (to < 0 || left[to] >= 0 || !(open[queue[i]] & (1 << dir))) continue;
        left[to] = left[queue[i]] + 1; toHome[to] = back(dir); queue.push(to);
      }
    }
    return { toHome: toHome, left: left };
  }

  function createGame(n, seed) {
    if (seed === undefined) seed = root.ZimiUtil.newSeed();
    var open = carve(n, seed), home = n * n - 1, r = routes(n, open, home);
    return { n: n, seed: seed, open: open, home: home, toHome: r.toHome, left: r.left, at: 0, trail: [0], steps: 0, over: false };
  }
  function canGo(g, dir) { return !g.over && !!(g.open[g.at] & (1 << dir)); }
  // One step. The trail is the way from the start to here: stepping back along it shortens it.
  function step(g, dir) {
    if (!canGo(g, dir)) return false;
    g.at = neighbour(g.n, g.at, dir); g.steps++;
    if (g.trail.length > 1 && g.trail[g.trail.length - 2] === g.at) g.trail.pop(); else g.trail.push(g.at);
    if (g.at === g.home) g.over = true;
    return true;
  }
  // Follow a finger: walk towards cell (x, y) for as long as an open way brings the animal closer. Returns the steps taken.
  function follow(g, x, y) {
    var taken = 0;
    while (!g.over) {
      var dx = x - g.at % g.n, dy = y - Math.floor(g.at / g.n);
      if (!dx && !dy) break;
      var across = dx > 0 ? RIGHT : LEFT, down = dy > 0 ? DOWN : UP, wide = Math.abs(dx) >= Math.abs(dy);
      var first = wide ? across : down, second = wide ? (dy ? down : -1) : (dx ? across : -1);
      if (!step(g, first) && !(second >= 0 && step(g, second))) break;
      taken++;
    }
    return taken;
  }
  // The cells on the way home from here, nearest first.
  function wayHome(g, most) {
    var cells = [], at = g.at;
    while (at !== g.home && cells.length < most) { at = neighbour(g.n, at, g.toHome[at]); cells.push(at); }
    return cells;
  }

  var Engine = { SIZES: SIZES, DIRS: DIRS, createGame: createGame, canGo: canGo, step: step, follow: follow, wayHome: wayHome, neighbour: neighbour };
  root.MazeEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T;
  var SETTINGS_KEY = 'zimi.games.maze.settings', SOLVED_KEY = 'zimi.games.maze.solved', END_AFTER_MS = 1100;
  var CELL = 10, EDGE = 1, PICTURE = 8.6, PICTURE_BOX = 64, WAY_R = 1.3;   // the drawing's units: a cell, the margin round the maze, a picture in its cell
  var HINT_CELLS = 5;
  var STEP_HZ = 392, STEP_MS = 70, STEP_GAIN = 0.12, BUMP_HZ = 150, BUMP_MS = 90;   // a step sounds higher the nearer the house is: one octave over the whole way
  var ANIMALS = root.ZimiPictures.sets.animals.pics;
  var HOUSE = '<path d="M4 31 32 7l28 24z" fill="#c8483c"/><rect x="11" y="31" width="42" height="26" fill="#f1dcc0"/><rect x="27" y="39" width="11" height="18" rx="2" fill="#7a5230"/><rect x="41" y="37" width="8" height="8" fill="#bfe3f5" stroke="#7a5230" stroke-width="1.5"/><rect x="15" y="37" width="8" height="8" fill="#bfe3f5" stroke="#7a5230" stroke-width="1.5"/><rect x="42" y="9" width="6" height="12" fill="#7a5230"/>';
  var KEYS = { ArrowUp: UP, ArrowRight: RIGHT, ArrowDown: DOWN, ArrowLeft: LEFT, w: UP, d: RIGHT, s: DOWN, a: LEFT, W: UP, D: RIGHT, S: DOWN, A: LEFT };
  var WAY_NAMES = ['play.up', 'play.right', 'play.down', 'play.left'];
  Play.applyTheme();
  document.documentElement.setAttribute('data-gs-cues', '');   // the steps are the sound: the shell adds no tick of its own

  var els = { board: $('mz-board'), steps: $('mz-steps'), solved: $('mz-solved'), msg: $('mz-msg'), nu: $('mz-new'), hint: $('mz-hint') };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { size: 'small' }), solved = Play.load(SOLVED_KEY, {});
  var g = null, hintLeft = 0, parts = null;
  var watch = null, parked = null;   // Watch and learn: the demo's control and the player's own maze set aside

  function isDaily() { return !!(root.ZimiShell && root.ZimiShell.daily); }
  // A daily is the middle size whatever the player keeps for their own mazes.
  function sizeNow() { return watch ? 'small' : isDaily() ? 'medium' : settings.size; }
  function sizeOf(n) { return Object.keys(SIZES).filter(function (k) { return SIZES[k] === n; })[0]; }
  function mid(cell) { return { x: EDGE + (cell % g.n + 0.5) * CELL, y: EDGE + (Math.floor(cell / g.n) + 0.5) * CELL }; }
  function picture(inner) { return '<g class="mz-pic"><svg x="' + (-PICTURE / 2) + '" y="' + (-PICTURE / 2) + '" width="' + PICTURE + '" height="' + PICTURE + '" viewBox="0 0 ' + PICTURE_BOX + ' ' + PICTURE_BOX + '">' + inner + '</svg></g>'; }
  function animal() { return ANIMALS[g.seed % ANIMALS.length]; }

  // The walls: the outer edge, then under and to the right of every cell that is closed that way.
  function wallPath() {
    var side = g.n * CELL, d = 'M' + EDGE + ' ' + EDGE + 'h' + side + 'v' + side + 'h' + (-side) + 'z', x, y;
    for (y = 0; y < g.n; y++) for (x = 0; x < g.n; x++) {
      var bits = g.open[cellOf(g.n, x, y)], left = EDGE + x * CELL, top = EDGE + y * CELL;
      if (y < g.n - 1 && !(bits & (1 << DOWN))) d += 'M' + left + ' ' + (top + CELL) + 'h' + CELL;
      if (x < g.n - 1 && !(bits & (1 << RIGHT))) d += 'M' + (left + CELL) + ' ' + top + 'v' + CELL;
    }
    return d;
  }
  function build() {
    var box = g.n * CELL + EDGE * 2, home = mid(g.home);
    els.board.setAttribute('viewBox', '0 0 ' + box + ' ' + box);
    els.board.classList.remove('won');
    els.board.innerHTML = '<rect class="mz-goal" x="' + (home.x - CELL / 2 + 0.8) + '" y="' + (home.y - CELL / 2 + 0.8) + '" width="' + (CELL - 1.6) + '" height="' + (CELL - 1.6) + '" rx="1.5"/>' +
      '<polyline class="mz-trail"/><g class="mz-ways"></g><path class="mz-wall" d="' + wallPath() + '"/>' +
      '<g class="mz-house" transform="translate(' + home.x + ' ' + home.y + ')">' + picture(HOUSE) + '</g><g class="mz-animal">' + picture(animal()[1]) + '</g>';
    parts = { trail: els.board.querySelector('.mz-trail'), ways: els.board.querySelector('.mz-ways'), animal: els.board.querySelector('.mz-animal') };
    paint();
  }
  function paint() {
    var at = mid(g.at);
    parts.animal.style.transform = 'translate(' + at.x + 'px,' + at.y + 'px)';
    parts.trail.setAttribute('points', g.trail.map(function (c) { var p = mid(c); return p.x + ',' + p.y; }).join(' '));
    parts.ways.innerHTML = wayHome(g, hintLeft).filter(function (c) { return c !== g.home; }).map(function (c) { var p = mid(c); return '<circle class="mz-way" cx="' + p.x + '" cy="' + p.y + '" r="' + WAY_R + '"/>'; }).join('');
    els.steps.textContent = Play.num(g.steps);
    els.solved.textContent = Play.num(solved[sizeOf(g.n)] || 0);
    els.hint.hidden = !!watch || root.ZimiShell.settings.get('hints') === 'off';
    els.hint.disabled = g.over;
  }
  function openWays() {
    var names = [];
    for (var dir = 0; dir < DIRS.length; dir++) if (canGo(g, dir)) names.push(T(WAY_NAMES[dir]));
    return T('maze.open', { ways: names.join(', ') });
  }
  function stepTone() { var far = g.left[0] || 1; Play.tone(STEP_HZ * Math.pow(2, 1 - g.left[g.at] / far), STEP_MS, STEP_GAIN); }
  // After any walk: draw it, sound it and, at the house, finish.
  function moved(taken, spoken) {
    if (!taken) return;
    hintLeft = Math.max(0, hintLeft - taken);
    paint(); stepTone();
    if (g.over) finish(); else status.say(spoken ? openWays() : T('maze.start'));
  }
  function go(dir) {
    if (watch || g.over) return;
    if (step(g, dir)) moved(1, true);
    else { Play.tone(BUMP_HZ, BUMP_MS, STEP_GAIN); status.say(T('maze.wall') + ' ' + openWays()); }
  }
  function pointAt(e) {
    if (watch || g.over) return;
    var r = els.board.getBoundingClientRect(), unit = r.width / (g.n * CELL + EDGE * 2);
    var x = Math.floor(((e.clientX - r.left) / unit - EDGE) / CELL), y = Math.floor(((e.clientY - r.top) / unit - EDGE) / CELL);
    moved(follow(g, Math.max(0, Math.min(g.n - 1, x)), Math.max(0, Math.min(g.n - 1, y))), false);
  }
  Play.gesture(els.board, { down: function (x, y, e) { pointAt(e); }, drag: function (dx, dy, e) { pointAt(e); } });
  // The rings show the way; the status line says the first turn of it, for a player who cannot see them.
  function showWay() { if (watch || g.over) return; hintLeft = HINT_CELLS; paint(); status.say(T('maze.hint') + ': ' + T(WAY_NAMES[g.toHome[g.at]])); }
  els.hint.addEventListener('click', showWay);
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.ar-sheet:not([hidden])')) return;
    if (KEYS[e.key] !== undefined) { e.preventDefault(); go(KEYS[e.key]); }
    else if (e.key === 'h' || e.key === 'H') showWay();
  });

  function finish() {
    if (watch) return;   // a demo ends in its own sentence, not the sheet
    var size = sizeOf(g.n);
    if (!g.counted) { g.counted = true; solved[size] = (solved[size] || 0) + 1; Play.save(SOLVED_KEY, solved); }
    paint();
    els.board.classList.add('won');
    status.say(T('maze.home'));
    root.ZimiShell.endSheet({ result: 'win', after: END_AFTER_MS, stats: [[T('maze.steps'), Play.num(g.steps)], [T('maze.solved'), Play.num(solved[size])]] });
  }
  function begin() {
    g = createGame(SIZES[sizeNow()]); hintLeft = 0; build();
    status.say(T('maze.start'));
  }
  els.nu.addEventListener('click', begin);
  function save() { Play.save(SETTINGS_KEY, settings); }
  root.ZimiShell.game({
    hints: true,
    inProgress: function () { return !!g && !g.over && g.steps > 0; },
    menu: function () {
      return { options: [Play.optionRow(T('maze.size'), Object.keys(SIZES).map(function (k) { return [k, T('maze.size.' + k)]; }), settings.size, function (v) { settings.size = v; save(); })] };
    },
    stats: function () {
      return Object.keys(SIZES).filter(function (k) { return solved[k]; }).map(function (k) { return [T('maze.solvedSize', { size: T('maze.size.' + k) }), Play.num(solved[k])]; });
    }
  });

  // Watch and learn: a small maze walked the right way, one stretch at a time: to the next place where the path splits, or home.
  function splits(cell) { var n = 0; for (var dir = 0; dir < DIRS.length; dir++) if (g.open[cell] & (1 << dir)) n++; return n > 2; }
  function watchStep(mine) {
    if (watch !== mine) return;
    if (g.over) { els.board.classList.add('won'); mine.finish(T('maze.watch.done', { n: g.steps })); return; }
    mine.offer(T(splits(g.at) ? 'maze.watch.split' : 'maze.watch.walk'), function () {
      if (watch !== mine) return;
      do { step(g, g.toHome[g.at]); } while (!g.over && !splits(g.at));
      paint(); stepTone();
      watchStep(mine);
    });
  }
  root.ZimiShell.game({
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = g; watch = ctl; hintLeft = 0;
        g = createGame(SIZES.small, Play.randomSeed()); build();
        ctl.say(T('maze.watch.intro')); watchStep(ctl);
      },
      // takeover: the demo's maze goes on as yours; stop: your own maze comes back
      stop: function (kind) {
        watch = null;
        if (kind === 'takeover') { parked = null; if (g.over) begin(); else { paint(); status.say(T('maze.start')); } return; }
        if (parked) { g = parked; parked = null; build(); }
      }
    }
  });

  // Leaving and coming back keeps the maze: its seed draws the same walls, and the way walked comes back with it.
  function kept() {
    if (watch || !g || !g.steps) return null;
    return { n: g.n, seed: g.seed, at: g.at, trail: g.trail, steps: g.steps, over: g.over, counted: !!g.counted };
  }
  function takeUp(d) {
    if (!d || !sizeOf(d.n) || !Array.isArray(d.trail) || !(d.at >= 0 && d.at < d.n * d.n)) return false;
    g = createGame(d.n, d.seed);
    g.at = d.at; g.trail = d.trail; g.steps = d.steps; g.over = !!d.over; g.counted = !!d.counted;
    hintLeft = 0; build();
    if (g.over) finish(); else status.say(T('maze.start'));
    return true;
  }
  begin();
  if (root.ZimiShell.persist) root.ZimiShell.persist({ save: kept, load: takeUp });
  root.__maze = { get g() { return g; } };
})(this);
