/* ZimiGames: Number Games. Five small games of early arithmetic, ten questions a go: count the pictures, make ten, add and take
   away, more or fewer, and times tables. Each keeps its own level, which climbs after three right in a row and eases after two
   wrong, so a five-year-old and a ten-year-old both get questions that fit. Every question is drawn (pictures, a ten frame, an
   array of dots) as well as written, and spoken where the device has a voice and Sound is on. Our own code, GPL-3.0.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';
  var Kid = root.ZimiKid;

  // ── the rules ────────────────────────────────────────────────────────────
  var MODES = ['count', 'make', 'sums', 'compare', 'times'], TOP = 5, ROUNDS = 10, DRAWN_MAX = 20, ARRAY_MAX = 60;
  var COUNT_TO = [5, 8, 10, 15, 20];                     // the most pictures to count, by level
  var MAKE = [10, 10, 10, 20, 100];                      // the number to make
  var SUMS = [[5, false], [10, false], [10, true], [20, true], [50, true]];   // the largest number in a sum, and whether taking away is asked
  var COMPARE_TO = [5, 10, 20, 100, 1000];
  var TABLES = [[2, 10], [2, 5, 10], [3, 4], [6, 7, 8, 9], [6, 7, 8, 9, 11, 12]], TIMES_BY = [5, 10, 10, 10, 12];
  function int(rng, lo, hi) { return lo + Math.floor(rng() * (hi - lo + 1)); }

  // One question: { mode, level, answer, choices, ... what to draw }. `answer` is a number, or 'a' / 'b' for compare.
  function question(mode, level, rng) {
    rng = rng || Math.random;
    var L = Math.max(1, Math.min(TOP, level)) - 1, q = { mode: mode, level: L + 1 }, top, a, b;
    if (mode === 'count') {
      q.n = int(rng, L < 2 ? 1 : Math.ceil(COUNT_TO[L] / 3), COUNT_TO[L]); q.answer = q.n;
    } else if (mode === 'make') {
      q.target = MAKE[L]; q.step = q.target === 100 ? 10 : 1;
      q.have = int(rng, 1, q.target / q.step - 1) * q.step; q.answer = q.target - q.have;
    } else if (mode === 'sums') {
      top = SUMS[L][0]; q.minus = SUMS[L][1] && rng() < 0.5;
      if (q.minus) { a = int(rng, 2, top); b = int(rng, 1, a - 1); q.answer = a - b; }
      else { a = int(rng, 1, top - 1); b = int(rng, 1, top - a); q.answer = a + b; }
      q.a = a; q.b = b; q.drawn = Math.max(a, q.answer) <= DRAWN_MAX && L < 4;
    } else if (mode === 'compare') {
      top = COMPARE_TO[L]; a = int(rng, 1, top); do { b = int(rng, 1, top); } while (b === a);
      q.a = a; q.b = b; q.fewer = L >= 2 && rng() < 0.5; q.drawn = top <= 10;
      q.answer = (a > b) !== q.fewer ? 'a' : 'b'; q.choices = ['a', 'b'];
    } else {
      a = Kid.pick(TABLES[L], rng); b = int(rng, 1, TIMES_BY[L]);
      q.a = a; q.b = b; q.answer = a * b; q.drawn = a * b <= ARRAY_MAX;
    }
    if (!q.choices) q.choices = Kid.near(q.answer, mode === 'times' ? 3 : 2, mode === 'make' || mode === 'count' ? 1 : 0, rng);
    if (q.step === 10) q.choices = Kid.near(q.answer / 10, 2, 1, rng).map(function (v) { return v * 10; });
    return q;
  }
  function right(q, value) { return value === q.answer; }

  var Engine = { MODES: MODES, TOP: TOP, ROUNDS: ROUNDS, question: question, right: right };
  root.NumberGamesEngine = Engine;
  if (typeof module !== 'undefined' && module.exports) module.exports = Engine;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var STATE_KEY = 'zimi.games.numbers.state', NEXT_MS = 1100, END_AFTER_MS = 500, PASS = 6, COUNTABLE = { animals: 1, food: 1 };
  var TEXT = 'font-family="system-ui,sans-serif" font-weight="800" text-anchor="middle" fill="currentColor"';
  var ICONS = {
    count: '<circle cx="12" cy="14" r="6" fill="currentColor"/><circle cx="30" cy="14" r="6" fill="currentColor"/><circle cx="12" cy="32" r="6" fill="currentColor"/><text x="33" y="42" font-size="22" ' + TEXT + '>3</text>',
    make: '<g fill="none" stroke="currentColor" stroke-width="2.5"><rect x="4" y="12" width="40" height="24" rx="3"/><path d="M4 24h40M12 12v24M20 12v24M28 12v24M36 12v24"/></g><g fill="currentColor"><circle cx="8" cy="18" r="2.6"/><circle cx="16" cy="18" r="2.6"/><circle cx="24" cy="18" r="2.6"/><circle cx="32" cy="18" r="2.6"/><circle cx="40" cy="18" r="2.6"/><circle cx="8" cy="30" r="2.6"/><circle cx="16" cy="30" r="2.6"/></g>',
    sums: '<path d="M6 16h16M14 8v16M28 34h14" stroke="currentColor" stroke-width="5" stroke-linecap="round"/>',
    compare: '<g fill="currentColor"><circle cx="8" cy="14" r="4"/><circle cx="18" cy="14" r="4"/><circle cx="8" cy="24" r="4"/><circle cx="18" cy="24" r="4"/><circle cx="8" cy="34" r="4"/><circle cx="18" cy="34" r="4"/><circle cx="42" cy="24" r="4"/></g><path d="M27 17l8 7-8 7" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
    // Two numbers with a small times sign between them: a bare cross alone read as a Close button.
    times: '<text x="9" y="32" font-size="22" ' + TEXT + '>2</text><path d="M20.5 21.5l7 7M27.5 21.5l-7 7" stroke="currentColor" stroke-width="3" stroke-linecap="round"/><text x="39" y="32" font-size="22" ' + TEXT + '>3</text>'
  };
  Play.applyTheme();

  var els = { modes: $('nm-modes'), dots: $('nm-dots'), show: $('nm-show'), ask: $('nm-ask'), say: $('nm-say'), choices: $('nm-choices'), msg: $('nm-msg'), level: $('nm-level') };
  var status = Play.status(els.msg);
  var state = Play.load(STATE_KEY, { mode: 'count', levels: {} });
  var q = null, results = [], tried = false, buttons = [], timer = null, pic = null, watch = null, parked = null;

  function mode() { return watch ? watch.mode : MODES.indexOf(state.mode) >= 0 ? state.mode : 'count'; }
  function steps() { return Kid.ladder(watch ? { level: 1 } : (state.levels[mode()] = state.levels[mode()] || {}), TOP); }
  function save() { if (!watch) Play.save(STATE_KEY, state); }
  function num(n) { return Play.num(n); }
  function over() { return results.length >= ROUNDS; }

  function frame(have, cells, by) {
    var f = Kid.el('div', 'nm-frame'), i;
    for (i = 0; i < cells; i++) f.appendChild(Kid.el('i', i < have / by ? 'on' : '', by > 1 && i < have / by ? num(by) : ''));
    return f;
  }
  function array(rows, cols) {
    var a = Kid.el('div', 'nm-array'), i;
    a.style.setProperty('--cols', cols);
    for (i = 0; i < rows * cols; i++) a.appendChild(Kid.el('i'));
    return a;
  }
  function sign(s) { return Kid.el('span', 'nm-sign', s); }
  // What the question shows, and the sentence that asks it (also what is spoken).
  function draw() {
    var m = q.mode, words;
    els.show.textContent = ''; els.show.dataset.mode = m;
    if (m === 'count') { els.show.appendChild(Kid.group(pic.svg, q.n)); words = T('numbers.ask.count'); els.ask.textContent = words; }
    else if (m === 'make') {
      if (q.target === 20) { els.show.appendChild(frame(Math.min(q.have, 10), 10, 1)); els.show.appendChild(frame(Math.max(0, q.have - 10), 10, 1)); }
      else els.show.appendChild(frame(q.have, 10, q.step));
      els.ask.textContent = T('numbers.sum.make', { a: num(q.have), c: num(q.target) }); words = T('numbers.ask.make', { a: num(q.have), c: num(q.target) });
    } else if (m === 'sums') {
      if (q.drawn && q.minus) els.show.appendChild(Kid.group(pic.svg, q.a, q.b));
      else if (q.drawn) { els.show.appendChild(Kid.group(pic.svg, q.a)); els.show.appendChild(sign('+')); els.show.appendChild(Kid.group(pic.svg, q.b)); }
      els.ask.textContent = T(q.minus ? 'numbers.sum.minus' : 'numbers.sum.plus', { a: num(q.a), b: num(q.b) }); words = T(q.minus ? 'numbers.ask.minus' : 'numbers.ask.plus', { a: num(q.a), b: num(q.b) });
    } else if (m === 'compare') { words = T(q.fewer ? 'numbers.ask.fewer' : 'numbers.ask.more'); els.ask.textContent = words; }
    else {
      if (q.drawn) els.show.appendChild(array(q.b, q.a));
      els.ask.textContent = T('numbers.sum.times', { a: num(q.a), b: num(q.b) }); words = T('numbers.ask.times', { a: num(q.a), b: num(q.b) });
    }
    els.ask.dataset.words = words;
    els.show.hidden = !els.show.firstChild;
  }
  function choiceItems() {
    if (q.mode !== 'compare') return q.choices.map(function (v) { return { value: v, label: num(v), name: num(v) }; });
    return q.choices.map(function (side) {
      var n = q[side], node = q.drawn ? Kid.group(pic.svg, n) : Kid.el('span', 'kid-choice-text', num(n));
      return { value: side, node: node, name: num(n) };
    });
  }
  function paint() {
    Kid.dots(els.dots, results, ROUNDS);
    els.dots.setAttribute('aria-label', T('numbers.round', { n: Math.min(results.length + 1, ROUNDS), total: ROUNDS }));
    els.level.textContent = T('numbers.level', { n: num(steps().level()) });
    els.say.hidden = !Kid.voice() || !Shell.sound();
  }
  function ask(fresh) {
    if (fresh) { q = question(mode(), steps().level()); pic = Kid.pick(Kid.pictures().filter(function (p) { return COUNTABLE[p.set]; })); q.pic = pic.id; tried = false; }
    else pic = Kid.pictures().filter(function (p) { return p.id === q.pic; })[0] || Kid.pictures()[0];
    draw();
    buttons = Kid.choices(els.choices, choiceItems(), answer);
    paint();
    status.say('');
    Kid.say(els.ask.dataset.words);
  }
  function answer(value, button, own) {
    if (watch && own !== watch.ctl) return;
    if (!q || over() || timer) return;
    if (!right(q, value)) {
      if (!tried) { tried = true; steps().answer(false); save(); }
      Kid.mark(button, false); Kid.miss();
      status.say(T('numbers.tryAgain'));
      return;
    }
    Kid.mark(button, true); Kid.lock(buttons); Kid.good();
    if (q.mode !== 'compare') Kid.say(Play.num(q.answer));
    results.push(!tried);
    if (!tried) steps().answer(true);
    save();
    status.say(T(tried ? 'numbers.gotIt' : 'numbers.right'));
    Kid.dots(els.dots, results, ROUNDS);
    if (watch) return;   // the demo's own step asks the next question, with its sentence
    timer = Play.later(function () { timer = null; if (over()) finish(); else ask(true); }, NEXT_MS);
  }
  els.say.addEventListener('click', function () { Kid.say(els.ask.dataset.words); });

  function finish() {
    if (watch) return;
    var n = results.filter(Boolean).length, good = n >= PASS;
    paint();
    status.say(T('numbers.done', { n: num(n), total: num(ROUNDS) }));
    Shell.endSheet({ result: good ? 'win' : 'over', title: good ? T('numbers.wellDone') : T('numbers.niceTry'), after: END_AFTER_MS,
      stats: [[T('numbers.rightCount'), T('numbers.of', { n: num(n), total: num(ROUNDS) })], [T('numbers.levelLabel'), num(steps().level())]] });
  }
  function begin() {
    if (timer) { timer.cancel(); timer = null; }
    Shell.clearRest();
    results = [];
    ask(true);
  }
  function paintModes() {
    Kid.modes(els.modes, MODES.map(function (m) { return [m, ICONS[m], T('numbers.mode.' + m)]; }), mode(), function (m) {
      if (watch) return;
      state.mode = m; save(); begin();
    });
  }
  $('nm-new').addEventListener('click', begin);
  if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(function () { paintModes(); if (q) { draw(); paint(); } });

  // Watch and learn: one question of each game, with how to work it out said before the answer is tapped.
  function explain() {
    var v = { a: num(q.a), b: num(q.b), n: num(q.n), c: num(q.target), have: num(q.have), answer: q.mode === 'compare' ? num(q[q.answer]) : num(q.answer) };
    return T('numbers.watch.' + q.mode + (q.mode === 'sums' && q.minus ? 'Minus' : q.mode === 'compare' && q.fewer ? 'Fewer' : ''), v);
  }
  function watchStep(w, i) {
    if (!watch || watch !== w) return;
    if (i >= MODES.length) { w.ctl.finish(T('numbers.watch.done')); return; }
    w.mode = MODES[i]; paintModes(); ask(true);
    w.ctl.offer(explain(), function () {
      if (watch !== w) return;
      answer(q.answer, buttons[q.choices.indexOf(q.answer)], w.ctl);
      watchStep(w, i + 1);
    });
  }
  Shell.game({
    inProgress: function () { return results.length > 0 && !over(); },
    stats: function () {
      return MODES.filter(function (m) { return state.levels[m] && state.levels[m].level; }).map(function (m) { return [T('numbers.mode.' + m), T('numbers.level', { n: num(state.levels[m].level) })]; });
    },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        if (timer) { timer.cancel(); timer = null; }
        parked = { q: q, results: results, tried: tried, answered: !!timer }; watch = { ctl: ctl, mode: 'count' }; results = [];
        ctl.say(T('numbers.watch.intro')); watchStep(watch, 0);
      },
      stop: function (kind) {
        var was = watch; watch = null;
        if (timer) { timer.cancel(); timer = null; }
        if (kind === 'takeover') { parked = null; state.mode = was.mode; save(); paintModes(); begin(); return; }
        paintModes();
        if (parked) { q = parked.q; results = parked.results; tried = parked.tried; var on = parked.answered; parked = null; if (over()) begin(); else ask(on); }
      }
    }
  });

  // Leaving and coming back keeps the go: which game, the answers so far and the question on the table.
  // answered: the question on the table is already answered and counted (the pause before the next one), so it is never asked again.
  function kept() { return watch || !results.length || over() ? null : { mode: mode(), results: results, q: q, tried: tried, answered: !!timer }; }
  function takeUp(d) {
    if (!d || MODES.indexOf(d.mode) < 0 || !Array.isArray(d.results) || !d.q || d.q.mode !== d.mode || !Array.isArray(d.q.choices)) return false;
    state.mode = d.mode; results = d.results.slice(0, ROUNDS - 1).map(Boolean); q = d.q; tried = !!d.tried;
    paintModes(); ask(!!d.answered);
    return true;
  }
  paintModes();
  begin();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__numbers = { get q() { return q; }, get results() { return results; }, get state() { return state; } };
})(typeof globalThis !== 'undefined' ? globalThis : this);
