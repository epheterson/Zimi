/* ZimiGames: Picture slide. Our own code and our own pictures (colorpics.js), GPL-3.0. No network, no fonts, no modules.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  // tiles[position] = the tile's home position; the gap is the tile whose home is the last square.
  var SIZES = [3, 4];
  var MIX = { light: 1, full: 12 };        // how many slides mix the board, as a multiple of its squares
  var MIX_TRIES = 20;

  function gapOf(g) { return g.tiles.indexOf(g.n * g.n - 1); }
  function solved(g) { return g.tiles.every(function (t, i) { return t === i; }); }
  // The squares next to the gap (up, down, left, right), as positions.
  function neighbors(g) {
    var gap = gapOf(g), n = g.n, r = Math.floor(gap / n), c = gap % n, out = [];
    if (r > 0) out.push(gap - n); if (r < n - 1) out.push(gap + n);
    if (c > 0) out.push(gap - 1); if (c < n - 1) out.push(gap + 1);
    return out;
  }
  // Slide the tile at `pos` toward the gap, pushing the tiles between. Returns the moves made as [from, to] pairs (the tile
  // nearest the gap first), or null when pos is not in line with the gap. One push is one move, however many tiles it carries.
  function slide(g, pos) {
    var gap = gapOf(g), n = g.n, step, moved = [], p;
    if (g.over || pos === gap || pos < 0 || pos >= n * n) return null;
    if (Math.floor(pos / n) === Math.floor(gap / n)) step = pos < gap ? -1 : 1;
    else if (pos % n === gap % n) step = pos < gap ? -n : n;
    else return null;
    for (p = gap; p !== pos; p += step) { g.tiles[p] = g.tiles[p + step]; moved.push([p + step, p]); }
    g.tiles[pos] = n * n - 1;
    g.moves++;
    if (solved(g)) g.over = true;
    return moved;
  }
  // A solved board walked `count` single slides away, never straight back: every board made this way can be solved. `trail`
  // is the tile slid at each step, as the position it left.
  function walk(n, count, rng) {
    var g = { n: n, tiles: [], moves: 0, over: false }, last = -1, trail = [], i, opts, pos, gap;
    for (i = 0; i < n * n; i++) g.tiles.push(i);
    for (i = 0; i < count; i++) {
      opts = neighbors(g).filter(function (p) { return p !== last; });
      pos = opts[Math.floor(rng() * opts.length)]; gap = gapOf(g);
      slide(g, pos); trail.push(pos); last = gap;
    }
    g.moves = 0; g.over = false; g.trail = trail;
    return g;
  }
  function createGame(n, mix, rng) {
    var g, tries = 0;
    do { g = walk(n, Math.round(n * n * (MIX[mix] || MIX.full)), rng || Math.random); } while (solved(g) && ++tries < MIX_TRIES);
    delete g.trail;
    return g;
  }

  root.PictureSlideEngine = { SIZES: SIZES, MIX: MIX, gapOf: gapOf, solved: solved, neighbors: neighbors, slide: slide, walk: walk, createGame: createGame };
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Pics = root.ZimiColorPics, Shell = root.ZimiShell, doc = root.document;
  var SETTINGS_KEY = 'zimi.games.pictureslide.settings', BEST_KEY = 'zimi.games.pictureslide.best';
  var SURPRISE = 'surprise', SLIDE_MS = 140, END_AFTER_MS = 700, SLIDE_HZ = 392, SLIDE_TONE_MS = 60, DEMO_SIZE = 3, DEMO_SLIDES = 6, PICK_COLS = 4;
  var SURPRISE_ART = '<svg class="cp-pic" viewBox="0 0 100 100" aria-hidden="true"><rect width="100" height="100" fill="#7d4cc2"/><path d="M36 38c0-20 28-20 28-2c0 12-14 12-14 26" fill="none" stroke="#ffffff" stroke-width="9" stroke-linecap="round"/><circle cx="50" cy="78" r="6" fill="#ffffff"/></svg>';
  Play.applyTheme();

  var els = { board: $('ps-board'), peek: $('ps-peek'), peekBtn: $('ps-peek-btn'), moves: $('ps-moves'), best: $('ps-best'), msg: $('ps-msg'), nu: $('ps-new') };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { size: 3, mix: 'light', pick: SURPRISE }), best = Play.load(BEST_KEY, {});
  if (SIZES.indexOf(settings.size) < 0) settings.size = SIZES[0];
  if (!MIX[settings.mix]) settings.mix = 'light';
  // The kids room starts on Easy: the small board, mixed a little.
  Shell.presetOnce('level', function () { settings.size = SIZES[0]; settings.mix = 'light'; save(); });
  var g = null, art = null, cells = [];    // art: the picture on the tiles { id, fills, strokes }
  var watch = null, parked = null;

  function save() { Play.save(SETTINGS_KEY, settings); }
  function bestKey() { return g.n + '.' + g.mix; }
  function picName(id) { return T(id === 'blank' ? 'colorpics.blank' : 'colorpics.pic.' + id); }
  function artSvg(a, view) { return Pics.svg(Pics.byId[a.id], a.fills, a.strokes, view); }

  // The picture for a new game: the one chosen (a drawing of ours, or one from My pictures), else a different one each time.
  function chooseArt() {
    var pick = String(settings.pick), mine;
    if (pick.indexOf('mine:') === 0) {
      mine = Pics.gallery.load().filter(function (m) { return 'mine:' + m.id === pick; })[0];
      if (mine) return { id: mine.pic, fills: mine.fills, strokes: mine.strokes || [] };
    }
    if (pick.indexOf('pic:') === 0 && Pics.byId[pick.slice(4)]) return { id: pick.slice(4), fills: null, strokes: [] };
    var pool = Pics.PICS.filter(function (p) { return !art || p.id !== art.id; });
    return { id: pool[Math.floor(Math.random() * pool.length)].id, fills: null, strokes: [] };
  }

  function cellLabel(pos) {
    var t = g.tiles[pos], where = { row: Math.floor(pos / g.n) + 1, col: pos % g.n + 1 };
    if (t === g.n * g.n - 1 && !g.over) return T('pictureslide.gap', where);
    where.n = t + 1;
    return T('pictureslide.tile', where);
  }
  // One square: the piece of the picture that lives there now and its number, or nothing for the gap.
  function paintCell(pos) {
    var b = cells[pos], t = g.tiles[pos], n = g.n, side = Pics.BOX / n, gap = t === n * n - 1 && !g.over;
    b.dataset.gap = String(gap);
    b.setAttribute('aria-label', cellLabel(pos));
    b.innerHTML = gap ? '' : '<span class="ps-tile">' + artSvg(art, (t % n) * side + ' ' + Math.floor(t / n) * side + ' ' + side + ' ' + side) + '<span class="ps-num" aria-hidden="true">' + Play.num(t + 1) + '</span></span>';
  }
  function paintHud() {
    els.moves.textContent = Play.num(g.moves);
    els.best.textContent = best[bestKey()] ? Play.num(best[bestKey()]) : '-';
    els.board.classList.toggle('won', !!g.over);
  }
  function build() {
    var n = g.n, i, b;
    showPeek(false);
    els.board.textContent = ''; els.board.style.setProperty('--n', n);
    cells = [];
    for (i = 0; i < n * n; i++) {
      b = doc.createElement('button'); b.type = 'button'; b.className = 'ps-cell';
      b.addEventListener('click', tap.bind(null, i, undefined));
      els.board.appendChild(b); cells.push(b);
    }
    root.ZimiUtil.gridAria(els.board, cells, n);
    root.ZimiUtil.gridRove(els.board, cells, n);
    cells.forEach(function (c, pos) { paintCell(pos); });
    els.peek.innerHTML = artSvg(art);
    els.peek.setAttribute('aria-label', T('shell.close') + ', ' + picName(art.id));   // the overlay is a button: its name says what a tap does
    paintHud();
  }
  // A tile that moved arrives from where it was (skipped when motion is reduced).
  function glide(moved, rects) {
    if (Shell.reducedMotion && Shell.reducedMotion()) return;
    moved.forEach(function (m) {
      var tile = cells[m[1]].firstChild, from = rects[m[0]], to = rects[m[1]];
      if (tile && tile.animate) tile.animate([{ transform: 'translate(' + (from.left - to.left) + 'px,' + (from.top - to.top) + 'px)' }, { transform: 'none' }], { duration: SLIDE_MS, easing: 'ease-out' });
    });
  }
  function tap(pos, own) {
    if ((watch && own !== watch) || !g || g.over) return;
    showPeek(false);
    var rects = cells.map(function (c) { return c.getBoundingClientRect(); }), gap = gapOf(g), moved = slide(g, pos);
    if (!moved) { if (pos !== gap) { status.reason(T('pictureslide.blocked')); if (Shell.shake) Shell.shake(cells[pos]); } return; }
    moved.forEach(function (m) { paintCell(m[1]); }); paintCell(pos);
    glide(moved, rects);
    Play.tone(SLIDE_HZ, SLIDE_TONE_MS);
    // The keys stay with the tile that was slid: it now sits one square nearer the gap.
    if (doc.activeElement === cells[pos] && moved.length) { cells[moved[moved.length - 1][1]].focus(); }
    paintHud();
    if (g.over) finish(false);
  }
  function finish(again) {
    cells.forEach(function (c, pos) { paintCell(pos); });
    paintHud();
    if (watch) return;                     // a demo ends in its own sentence, not the sheet
    var k = bestKey();
    if (!again) Play.keepBest(BEST_KEY, best, k, g.moves, true);
    paintHud();
    status.say(T('pictureslide.done', { n: Play.num(g.moves) }));
    Shell.endSheet({ result: 'win', after: again ? 0 : END_AFTER_MS, stats: [[T('pictureslide.moves'), Play.num(g.moves)]].concat(best[k] ? [[T('play.best'), Play.num(best[k])]] : []) });
  }

  function showPeek(on) {
    els.peek.hidden = !on;
    els.peekBtn.setAttribute('aria-pressed', String(!!on));
    if (on) status.say(T('pictureslide.peeking')); else if (g && !g.over && !watch && els.msg.textContent === T('pictureslide.peeking')) status.say(T('pictureslide.start'));
  }
  els.peekBtn.addEventListener('click', function () { if (g && !g.over) showPeek(els.peek.hidden); });
  // Closed from the overlay itself (Enter on it): focus goes back to Peek rather than into the hidden overlay.
  els.peek.addEventListener('click', function () { var had = document.activeElement === els.peek; showPeek(false); if (had) els.peekBtn.focus(); });

  function begin() {
    if (watch) return;
    art = chooseArt();
    g = createGame(settings.size, settings.mix); g.mix = settings.mix;
    build();
    status.say(T('pictureslide.start'));
  }
  els.nu.addEventListener('click', begin);

  // What the game asks for is a real choice (size, how mixed, which picture), so it lives in the New game pane.
  function pictureChoice() {
    var host = doc.createElement('div'), label = doc.createElement('p'), grid = doc.createElement('div'), tiles;
    host.className = 'ps-pick'; label.className = 'ps-pick-label'; label.textContent = T('pictureslide.picture');
    grid.style.setProperty('--cp-cols', PICK_COLS); grid.setAttribute('role', 'group'); grid.setAttribute('aria-label', T('pictureslide.picture'));
    var items = [{ label: T('pictureslide.surprise'), html: SURPRISE_ART, value: SURPRISE }]
      .concat(Pics.gallery.load().map(function (m, i) { return { label: T('coloring.mineN', { n: i + 1, name: picName(m.pic) }), html: Pics.svg(Pics.byId[m.pic], m.fills, m.strokes), value: 'mine:' + m.id }; }))
      .concat(Pics.PICS.map(function (p) { return { label: picName(p.id), html: Pics.svg(p), value: 'pic:' + p.id }; }));
    items.forEach(function (it) { it.pressed = it.value === settings.pick; });
    tiles = Pics.grid(grid, items, function (value, btn) {
      settings.pick = value; save();
      tiles.forEach(function (t) { t.setAttribute('aria-pressed', String(t === btn)); });
    });
    host.appendChild(label); host.appendChild(grid);
    return host;
  }
  function menuOptions() {
    return [
      Play.optionRow(T('pictureslide.size'), SIZES.map(function (n) { return [n, T('pictureslide.grid', { n: Play.num(n) })]; }), settings.size, function (v) { settings.size = v; save(); }),
      Play.optionRow(T('pictureslide.mix'), Object.keys(MIX).map(function (k) { return [k, T('pictureslide.mix.' + k)]; }), settings.mix, function (v) { settings.mix = v; save(); }),
      pictureChoice()
    ];
  }
  Shell.game({
    inProgress: function () { return !!g && !g.over && g.moves > 0; },
    menu: function () { return { options: menuOptions() }; },
    stats: function () {
      var rows = [];
      SIZES.forEach(function (n) { Object.keys(MIX).forEach(function (k) { var v = best[n + '.' + k]; if (v) rows.push([T('pictureslide.bestRow', { n: Play.num(n), mix: T('pictureslide.mix.' + k) }), Play.num(v)]); }); });
      return rows;
    }
  });

  // Watch and learn: a small board mixed a few slides, then put back the way it came, one tile at a time.
  var DIRS = {};                           // the gap's position minus the tile's, as a direction word: filled per board size
  function dirWord(n, from, to) { DIRS = {}; DIRS[-n] = 'up'; DIRS[n] = 'down'; DIRS[-1] = 'left'; DIRS[1] = 'right'; return DIRS[to - from]; }
  function watchStep(mine, path) {
    if (watch !== mine) return;
    if (!path.length || g.over) { mine.finish(T('pictureslide.watch.done')); return; }
    var pos = path[path.length - 1], gap = gapOf(g);
    mine.offer(T('pictureslide.watch.' + dirWord(g.n, pos, gap), { n: Play.num(g.tiles[pos] + 1) }), function () {
      if (watch !== mine) return;
      tap(pos, mine);
      watchStep(mine, path.slice(0, -1));
    });
  }
  Shell.game({
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = { g: g, art: art };
        watch = ctl;
        var mixed = walk(DEMO_SIZE, DEMO_SLIDES, Math.random), path = [], gaps = [], probe = { n: DEMO_SIZE, tiles: [], moves: 0, over: false }, i;
        // Each slide of the mixing left the gap where its tile had been: undoing them in turn slides the tile now on the old gap.
        for (i = 0; i < DEMO_SIZE * DEMO_SIZE; i++) probe.tiles.push(i);
        mixed.trail.forEach(function (pos) { gaps.push(gapOf(probe)); slide(probe, pos); });
        path = gaps;
        art = art || chooseArt(); g = mixed; g.mix = 'light'; delete g.trail;
        build();
        ctl.say(T('pictureslide.watch.intro')); watchStep(ctl, path);
      },
      // takeover: the demo's board goes on as the player's; anything else brings their own game back
      stop: function (kind) {
        watch = null;
        if (kind === 'takeover') { parked = null; if (g.over) begin(); else status.say(T('pictureslide.start')); return; }
        if (parked) { g = parked.g; art = parked.art; parked = null; build(); }
      }
    }
  });

  // Leaving and coming back keeps the board, the count and the picture (a picture of the player's own is kept whole, so
  // deleting it from My pictures does not take it off the tiles).
  function kept() {
    if (watch || !g) return null;
    return { n: g.n, mix: g.mix, tiles: g.tiles, moves: g.moves, over: g.over, art: art };
  }
  function takeUp(d) {
    var a = d && d.art, pic = a && Pics.byId[a.id], n = d && d.n, seen = {};
    if (!pic || SIZES.indexOf(n) < 0 || !Array.isArray(d.tiles) || d.tiles.length !== n * n) return false;
    if (!d.tiles.every(function (t) { var ok = t >= 0 && t < n * n && Math.floor(t) === t && !seen[t]; seen[t] = true; return ok; })) return false;
    if (a.fills && (!Array.isArray(a.fills) || a.fills.length !== pic.shapes.length)) return false;
    art = { id: a.id, fills: a.fills || null, strokes: Array.isArray(a.strokes) ? a.strokes : [] };
    g = { n: n, mix: MIX[d.mix] ? d.mix : 'light', tiles: d.tiles.slice(), moves: d.moves || 0, over: !!d.over };
    build();
    if (g.over) finish(true); else status.say(T('pictureslide.start'));
    return true;
  }
  begin();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__pictureslide = { get g() { return g; }, get art() { return art; }, tap: tap };
})(this);
