/* ZimiGames: Echo. Our own code, GPL-3.0. No network, no fonts, no modules.
   Repeat a growing sequence of pads. Tones come from WebAudio only when the player has turned Sound on.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  var PADS = 4, FREQ = [261.63, 329.63, 392.0, 523.25]; // C, E, G and the C above

  var mulberry = root.ZimiUtil.mulberry32;

  function createGame(seed) {
    var g = { seq: [], pos: 0, rng: mulberry(seed === undefined ? root.ZimiUtil.newSeed() : seed), done: 0 };
    extend(g);
    return g;
  }
  function extend(g) { g.seq.push(Math.floor(g.rng() * PADS)); g.pos = 0; return g.seq.length; }

  // The player taps a pad: 'ok' (right, more to go), 'done' (the whole sequence is right) or 'wrong'.
  function press(g, pad) {
    if (pad !== g.seq[g.pos]) { g.pos = 0; return 'wrong'; }
    g.pos++;
    if (g.pos === g.seq.length) { g.pos = 0; g.done = g.seq.length; return 'done'; }
    return 'ok';
  }
  // How long a pad is lit and how long the gap is, in ms: quicker as the sequence grows.
  function timing(length) {
    var gap = Math.max(240, 620 - 22 * length);
    return { on: Math.round(gap * 0.62), gap: gap };
  }

  var Engine = { PADS: PADS, FREQ: FREQ, createGame: createGame, extend: extend, press: press, timing: timing };
  root.EchoEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T;
  var SHARE_SQUARES = ['\uD83D\uDFE5', '\uD83D\uDFE6', '\uD83D\uDFE9', '\uD83D\uDFE8'], SHARE_ROW = 10;   // red, blue, green, gold: the pads' own order
  var SETTINGS_KEY = 'zimi.games.echo.settings', BEST_KEY = 'zimi.games.echo.best';
  var CLEAR_FLASH_MS = 260, MISS_BUZZ_HZ = 110, MISS_BUZZ_MS = 320, HAPTIC_TAP_MS = 12, HAPTIC_MISS = [40, 50, 40], START_DELAY_MS = 700, REPLAY_DELAY_MS = 900, TAP_LIGHT_MS = 240, READY_ARM_MS = 650, MISS_MS = 520;
  Play.applyTheme();

  var els = { board: $('ec-board'), len: $('ec-len'), best: $('ec-best'), msg: $('ec-msg'), pause: $('ec-pause'), nu: $('ec-new') };
  var line = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { strict: true }), best = Play.load(BEST_KEY, { length: 0 });
  // The kids room starts on Easy, which for Echo is a slip that shows the pattern again instead of ending the round.
  if (root.ZimiShell) root.ZimiShell.presetOnce('level', function () { settings.strict = false; Play.save(SETTINGS_KEY, settings); });
  var g = createGame(), status = 'idle', timer = null, missTimer = null, pads = [], armed = null, watch = null, parked = null;   // Watch and learn: the demo's control, the player's own game set aside

  // Sound is off unless asked for in Settings (Play.tone makes a note only then, and only after a tap).
  function tone(pad, ms) { Play.tone(FREQ[pad], ms); }

  function build() {
    els.board.textContent = '';
    pads = [];
    for (var i = 0; i < PADS; i++) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'ec-pad'; b.dataset.c = i; b.innerHTML = Play.symbolSVG(i, 40);
      b.setAttribute('aria-label', T('echo.pad.' + i));
      (function (n) { b.addEventListener('pointerdown', function (e) { if (e.button) return; e.preventDefault(); tap(n); }); b.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); tap(n); } }); })(i);
      els.board.appendChild(b); pads.push(b);
    }
  }
  function enable(on) { pads.forEach(function (b) { b.setAttribute('aria-disabled', String(!on)); }); }
  function light(pad, ms) {
    pads[pad].classList.add('on'); tone(pad, ms);
    Play.later(function () { pads[pad].classList.remove('on'); }, ms);
  }
  function hud() { els.len.textContent = Play.num(Math.max(0, g.seq.length - (status === 'idle' || status === 'over' ? 1 : 0))); els.best.textContent = Play.num(best.length); }

  function show() { // play the sequence for the player to watch
    status = 'show'; enable(false); g.pos = 0; line.say(T('echo.watch')); hud();
    var i = 0, t = timing(g.seq.length);
    function next() {
      if (i >= g.seq.length) { status = 'input'; enable(true); line.say(T('echo.yourTurn')); return; }
      light(g.seq[i], t.on);
      i++;
      timer = Play.later(next, t.gap);
    }
    timer = Play.later(next, START_DELAY_MS);
  }

  function tap(pad) {
    if (watch) return;
    if (status !== 'input') { if (status === 'show' || status === 'wait') ZimiShell.shake(els.board); return; }
    var want = g.seq[g.pos];
    light(pad, TAP_LIGHT_MS);
    var r = press(g, pad);
    if (r === 'ok') { Play.haptic(HAPTIC_TAP_MS); line.say(T('echo.progress', { n: g.pos, total: g.seq.length })); return; }
    if (r === 'done') {
      Play.haptic(HAPTIC_TAP_MS); pads.forEach(function (b) { b.classList.add('on'); }); Play.later(function () { pads.forEach(function (b) { b.classList.remove('on'); }); }, CLEAR_FLASH_MS);
      Play.keepBest(BEST_KEY, best, 'length', g.done);
      line.say(T('echo.good', { n: g.done })); status = 'wait'; enable(false);
      extend(g); hud();
      timer = Play.later(show, REPLAY_DELAY_MS);
      return;
    }
    // a slip: the pad you pressed rings red, the one it should have been lights, and the board jolts
    status = 'wait'; enable(false);
    pads[pad].classList.add('miss'); ZimiShell.shake(els.board); Play.haptic(HAPTIC_MISS); Play.tone(MISS_BUZZ_HZ, MISS_BUZZ_MS);
    Play.later(function () { pads[pad].classList.remove('miss'); }, MISS_MS);
    if (pad !== want) Play.later(function () { light(want, MISS_MS); }, TAP_LIGHT_MS);
    if (settings.strict) { line.say(T('echo.miss')); missTimer = Play.later(finish, MISS_MS + TAP_LIGHT_MS); return; }
    line.say(T('echo.slip'));
    timer = Play.later(show, REPLAY_DELAY_MS + 400);
  }

  function finish() {
    status = 'over'; els.pause.disabled = true; Play.pauseLabel(els.pause, false);
    // No pad is left lit, ringed or focused behind the end sheet.
    pads.forEach(function (b) { b.classList.remove('on', 'miss'); if (b === document.activeElement) b.blur(); });
    var n = Math.max(0, g.seq.length - 1);
    hud(); line.say('');
    ZimiShell.endSheet({ result: 'over', stats: [[T('echo.length'), Play.num(n)], [T('play.best'), Play.num(best.length)]] });
    setTimeout(function () { if (status === 'over') arm(); }, READY_ARM_MS);
  }

  function arm() {
    if (armed) armed.cancel();
    armed = Play.ready({ say: line.say, target: els.board, start: begin });
  }
  function begin() {
    if (armed) armed.cancel();
    if (timer) timer.cancel();
    if (missTimer) missTimer.cancel();   // a strict-mode ending still on its way belongs to the old round
    g = createGame(); Play.pauseLabel(els.pause, false); els.pause.disabled = false; hud(); show();
  }
  function pause() {
    if (watch || status === 'idle' || status === 'over' || status === 'paused') return;
    if (timer) timer.cancel();
    pads.forEach(function (b) { b.classList.remove('on'); });
    status = 'paused'; enable(false); Play.pauseLabel(els.pause, true); line.say(T('play.paused'));
  }
  function resume() { if (status !== 'paused') return; g.pos = 0; Play.pauseLabel(els.pause, false); show(); }
  // Watch and learn: a player who remembers: each round the pads light in order (worded first, explain-kids.js), the demo repeats
  // them pad by pad, and the sequence grows; on the fifth round a pad is missed, which is how a game ends.
  var DEMO_RIGHT = 4;
  function padName(i) { return T('echo.pad.' + i); }
  function watchRound(ctl) {
    if (watch !== ctl) return;
    var seq = g.seq, slip = null;
    if (seq.length > DEMO_RIGHT) {
      var want = seq[seq.length - 1];
      slip = { pad: (want + 1) % PADS, want: want };
    }
    ctl.offer(root.ZimiExplain.kids.echo(seq, padName, slip), function () {
      if (watch !== ctl) return;
      status = 'show'; line.say(T('echo.watch')); hud();
      var t = timing(seq.length), i = 0;
      (function showNext() {
        if (watch !== ctl) return;
        if (i >= seq.length) { status = 'input'; line.say(T('echo.yourTurn')); timer = Play.later(repeat, t.gap * 2); return; }
        light(seq[i], t.on); i++;
        timer = Play.later(showNext, t.gap);
      })();
      function repeat() {
        if (watch !== ctl) return;
        var j = 0;
        (function tapNext() {
          if (watch !== ctl) return;
          if (j >= seq.length) { done(); return; }
          if (slip && j === seq.length - 1) { pads[slip.pad].classList.add('miss'); light(slip.pad, TAP_LIGHT_MS); Play.later(function () { pads[slip.pad].classList.remove('miss'); light(slip.want, MISS_MS); }, TAP_LIGHT_MS); timer = Play.later(done, MISS_MS + TAP_LIGHT_MS); return; }
          light(seq[j], TAP_LIGHT_MS); j++; line.say(T('echo.progress', { n: j, total: seq.length }));
          timer = Play.later(tapNext, t.gap);
        })();
      }
      function done() {
        if (watch !== ctl) return;
        if (slip) { status = 'over'; hud(); ctl.finish(T('explain.ec.end', { n: seq.length - 1 })); return; }
        g.done = seq.length; status = 'wait'; extend(g); hud();
        timer = Play.later(function () { watchRound(ctl); }, REPLAY_DELAY_MS);
      }
    });
  }
  function leaveWatch() { watch = null; if (timer) timer.cancel(); timer = null; pads.forEach(function (b) { b.classList.remove('on', 'miss'); }); }
  ZimiShell.game({
    watch: {
      script: 'explain-kids.js', unit: 'step',
      start: function (ctl) {
        if (armed) armed.cancel();
        if (timer) timer.cancel();
        if (missTimer) missTimer.cancel();
        parked = { g: g, status: status }; watch = ctl; g = createGame(); enable(false); els.pause.disabled = true; hud();
        ctl.say(T('explain.ec.intro')); watchRound(ctl);
      },
      // takeover: a game of your own starts from the first pad; stop: your own game comes back; new: the New game pane follows
      stop: function (kind) {
        var back = parked; parked = null; leaveWatch(); els.pause.disabled = false;
        if (kind === 'takeover') { begin(); return; }
        g = back.g; status = back.status; hud();
        if (status === 'idle' || status === 'over') { enable(false); els.pause.disabled = status === 'over'; arm(); return; }
        status = 'wait'; pause();
      }
    }
  });
  els.nu.addEventListener('click', begin);
  els.pause.addEventListener('click', function () { if (status === 'paused') resume(); else pause(); });
  Play.onHidden(pause);
  ZimiShell.game({
    sound: true,
    inProgress: function () { return status === 'show' || status === 'input' || status === 'wait' || status === 'paused'; },
    stats: function () { return [[T('echo.longest'), Play.num(best.length)]]; },
    // The daily's line: one square per step reached, in the pads' four colours (not the sequence, so it gives nothing away), then the length.
    share: function () {
      var n = Math.max(0, g.seq.length - 1), rows = [], row = '';
      for (var i = 0; i < n; i++) { row += SHARE_SQUARES[i % PADS]; if ((i + 1) % SHARE_ROW === 0 || i === n - 1) { rows.push(row); row = ''; } }
      return rows.concat(T('echo.length') + ' ' + Play.num(n)).join('\n');
    },
    // What happens on a slip is a choice about the game, so it sits in the New game pane.
    menu: function () {
      return { options: [Play.optionRow(T('echo.onSlip'), [[false, T('echo.showAgain')], [true, T('shell.end.over')]], !!settings.strict, function (v) { settings.strict = v; Play.save(SETTINGS_KEY, settings); })] };
    }
  });

  var KEY = { 1: 0, 2: 1, 3: 2, 4: 3, q: 0, Q: 0, w: 1, W: 1, a: 2, A: 2, s: 3, S: 3 };
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.ar-sheet:not([hidden])')) return;
    if (e.key in KEY) { e.preventDefault(); tap(KEY[e.key]); }
    else if (e.key === 'p' || e.key === 'P' || e.key === 'Escape') { e.preventDefault(); if (status === 'paused') resume(); else pause(); }
  });

  // Leaving keeps the sequence; it comes back paused (a tap or Resume plays it again). A finished game comes back to its end sheet.
  function kept() {
    if (status === 'idle') return null;
    return { seq: g.seq.slice(), over: status === 'over', strict: !!settings.strict };
  }
  function takeUp(d) {
    if (!d || !Array.isArray(d.seq) || !d.seq.length || d.seq.some(function (p) { return !(p >= 0 && p < PADS); })) return false;
    if (armed) armed.cancel();
    if (timer) timer.cancel();
    if (missTimer) missTimer.cancel();
    g = createGame(); g.seq = d.seq.slice(); g.pos = 0;
    if (d.over) { status = 'over'; finish(); return true; }
    els.pause.disabled = false; status = 'wait'; hud(); pause();
    return true;
  }
  build(); hud();
  arm();
  ZimiShell.persist({ save: kept, load: takeUp });
  root.__echo = { get g() { return g; }, get status() { return status; } };
})(this);
