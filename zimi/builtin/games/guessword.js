/* ZimiGames: Guess the Word. Find a hidden word one letter at a time. Each right letter builds the rocket; each wrong one burns a
   unit of fuel, and with the last of it the rocket stays on the pad (nothing worse). The words are the names of the shared pictures,
   with the picture as the clue, or a themed list, in the player's language. Languages written without an alphabet play with a tray
   of written signs instead of a keyboard. Our own code, GPL-3.0. No network, no fonts, no modules.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';
  var Kid = root.ZimiKid, U = root.ZimiUtil;

  // ── the rules ────────────────────────────────────────────────────────────
  var FUEL = 7, PARTS = 7, TRAY = 12;
  function distinct(units) { var seen = {}, out = []; units.forEach(function (u) { if (!seen[u]) { seen[u] = 1; out.push(u); } }); return out; }
  function create(units) { return { units: units, need: distinct(units), hits: [], misses: [], over: false, won: false }; }
  // Returns 'hit', 'miss' or 'ignored' (already tried, or the round is over).
  function guess(g, u) {
    if (g.over || g.hits.indexOf(u) >= 0 || g.misses.indexOf(u) >= 0) return 'ignored';
    if (g.need.indexOf(u) >= 0) {
      g.hits.push(u);
      if (g.hits.length === g.need.length) { g.over = true; g.won = true; }
      return 'hit';
    }
    g.misses.push(u);
    if (g.misses.length >= FUEL) g.over = true;
    return 'miss';
  }
  function fuel(g) { return FUEL - g.misses.length; }
  // How much of the rocket stands: all of it only when the word is whole.
  function built(g) { return g.won ? PARTS : Math.min(PARTS - 1, Math.floor(g.hits.length / g.need.length * PARTS)); }
  // The keys for a word in a language with no alphabet: its own signs and others' up to TRAY, mixed.
  function tray(units, others, rng) {
    var out = distinct(units), poolOf = U.shuffle(distinct(others).filter(function (u) { return out.indexOf(u) < 0; }), rng);
    while (out.length < TRAY && poolOf.length) out.push(poolOf.pop());
    return U.shuffle(out, rng);
  }

  var Engine = { FUEL: FUEL, PARTS: PARTS, TRAY: TRAY, create: create, guess: guess, fuel: fuel, built: built, tray: tray, distinct: distinct };
  root.GuessWordEngine = Engine;
  if (typeof module !== 'undefined' && module.exports) module.exports = Engine;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var SETTINGS_KEY = 'zimi.games.guessword.settings', BEST_KEY = 'zimi.games.guessword.best', END_AFTER_MS = 900, LAUNCH_END_AFTER_MS = 1600, OFF_SCREEN_PX = 40, PICTURES = 'pictures', KID_MAX = 7, MIN_WORDS = 4, RECENT = 12;
  // The rocket, 120 x 170, in the order it is built: pad, lower body, upper body, window, fins, nose, flame.
  var ROCKET = [
    '<path d="M22 150h76v8H22z" fill="#8a8f98"/><path d="M34 150l8-14h36l8 14z" fill="#6b7078"/>',
    '<path d="M42 92h36v44H42z" fill="#c9d3df" stroke="#4d5866" stroke-width="2"/>',
    '<path d="M42 50h36v44H42z" fill="#dbe3ec" stroke="#4d5866" stroke-width="2"/>',
    '<circle cx="60" cy="70" r="11" fill="#3fa7d6" stroke="#2b3550" stroke-width="3"/><path d="M54 66q4-5 9-3" stroke="#fff" stroke-width="2.5" fill="none" stroke-linecap="round"/>',
    '<path d="M42 104 22 136h20zM78 104l20 32H78z" fill="#d9483b" stroke="#8f2c23" stroke-width="2" stroke-linejoin="round"/>',
    '<path d="M42 51q0-30 18-43 18 13 18 43z" fill="#d9483b" stroke="#8f2c23" stroke-width="2" stroke-linejoin="round"/>',
    '<path class="gw-flame" d="M46 138q14 44 28 0z" fill="#f59e0b" stroke="#b45309" stroke-width="2" stroke-linejoin="round"/>'
  ];
  Play.applyTheme();

  var els = { rocket: $('gw-rocket'), fuel: $('gw-fuel'), streak: $('gw-streak'), best: $('gw-best'), clue: $('gw-clue'), word: $('gw-word'), keys: $('gw-keys'), msg: $('gw-msg') };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { list: PICTURES, recent: [] }), best = Play.load(BEST_KEY, { streak: 0, best: 0 });
  var g = null, entry = null, keys = [], keyButtons = {}, watch = null, parked = null;

  function themeNames() { return Object.keys(Kid.themes()); }
  function listNow() { return watch || settings.list === PICTURES || themeNames().indexOf(settings.list) < 0 ? PICTURES : settings.list; }
  function wordsOf(name) { return Kid.wordsFor(name, KID_MAX, MIN_WORDS); }
  function alphabet() { return Kid.ALPHABETS[Kid.lang()]; }

  ROCKET.forEach(function (inner, i) {
    var part = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    part.setAttribute('class', 'gw-part'); part.dataset.p = i + 1; part.innerHTML = inner;
    els.rocket.appendChild(part);
  });

  // The parts move in the drawing's own units, which are not screen pixels once the drawing is scaled to its box:
  // the rise is the screen distance to the top edge (and a little over), in those units.
  function riseToClear() {
    var box = els.rocket.getBoundingClientRect(), drawn = els.rocket.viewBox.baseVal.height;
    var unit = drawn && box.height ? box.height / drawn : 1;
    return (box.bottom + OFF_SCREEN_PX) / unit;
  }

  function paint() {
    var n = built(g), left = fuel(g);
    els.rocket.dataset.built = n;
    if (g.won) els.rocket.style.setProperty('--gw-rise', riseToClear() + 'px');   // far enough to clear the top of the screen
    els.rocket.dataset.won = String(g.won);
    Array.prototype.forEach.call(els.rocket.children, function (p) { p.dataset.on = String(+p.dataset.p <= n); });
    els.rocket.setAttribute('aria-label', T('guessword.rocket', { built: n, parts: PARTS }));
    els.fuel.textContent = '';
    for (var i = 0; i < FUEL; i++) els.fuel.appendChild(Kid.el('i', i < left ? 'on' : ''));
    els.fuel.setAttribute('aria-label', T('guessword.fuelLeft', { n: left }));
    els.streak.textContent = Play.num(best.streak); els.best.textContent = best.best ? Play.num(best.best) : '-';
    els.word.textContent = '';
    g.units.forEach(function (u) {
      var open = g.hits.indexOf(u) >= 0 || g.over, s = Kid.el('span', 'gw-slot', open ? u : '');
      s.dataset.open = String(open); s.dataset.late = String(g.over && !g.won && g.hits.indexOf(u) < 0);
      els.word.appendChild(s);
    });
    els.word.setAttribute('aria-label', T('guessword.wordNow', { word: g.units.map(function (u) { return g.hits.indexOf(u) >= 0 || g.over ? u : T('guessword.blank'); }).join(' ') }));
    keys.forEach(function (u) {
      var b = keyButtons[u], s = g.hits.indexOf(u) >= 0 ? 'hit' : g.misses.indexOf(u) >= 0 ? 'miss' : 'open';
      b.dataset.s = s;
      b.setAttribute('aria-disabled', String(s !== 'open' || g.over));
      b.setAttribute('aria-label', s === 'open' ? u : T(s === 'hit' ? 'guessword.keyHit' : 'guessword.keyMiss', { letter: u }));
    });
  }
  // The keys: the alphabet, or a tray of signs dealt for this word (given: a tray being put back).
  function buildKeys(given) {
    var abc = alphabet(), others = [];
    if (abc) keys = Array.from(abc);
    else if (given) keys = given;
    else { wordsOf(listNow()).forEach(function (w) { others = others.concat(w.units); }); keys = tray(g.units, others, Math.random); }
    els.keys.textContent = ''; keyButtons = {};
    els.keys.dataset.kind = abc ? 'abc' : 'tray';
    keys.forEach(function (u) {
      var b = Kid.el('button', 'gw-key', u);
      b.type = 'button';
      b.addEventListener('click', function () { press(u); });
      keyButtons[u] = b; els.keys.appendChild(b);
    });
  }
  function buildClue() {
    els.clue.textContent = '';
    if (entry.svg) { els.clue.appendChild(Kid.svg(entry.svg, 'gw-clue-pic')); els.clue.setAttribute('aria-label', T('guessword.clue.picture')); }
    else { els.clue.appendChild(Kid.el('span', 'gs-chip', T('words.theme.' + listNow()))); els.clue.removeAttribute('aria-label'); }
  }

  function press(u, own) {
    if (!g || (watch && own !== watch)) return;
    var r = guess(g, u);
    if (r === 'ignored') return;
    if (r === 'hit') { Kid.good(); status.say(T('guessword.hit', { letter: u })); }
    else { Kid.miss(); Shell.shake(els.fuel); status.say(T('guessword.miss', { letter: u })); }
    paint();
    if (g.over) finish();
  }
  root.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1 || document.querySelector('.ar-sheet')) return;
    var u = Kid.units(e.key);
    if (u && u.length === 1 && keyButtons[u[0]]) { e.preventDefault(); press(u[0]); }
  });

  function finish() {
    if (watch) return;
    if (g.won) { best.streak++; best.best = Math.max(best.best, best.streak); Kid.say(entry.word); } else best.streak = 0;
    Play.save(BEST_KEY, best);
    paint();
    status.say(T(g.won ? 'guessword.won' : 'guessword.lost', { word: entry.word }));
    Shell.endSheet({ result: g.won ? 'win' : 'lose', after: g.won ? LAUNCH_END_AFTER_MS : END_AFTER_MS, text: T('guessword.wordWas', { word: entry.word }), stats: [[T('guessword.streak'), Play.num(best.streak)], [T('play.best'), Play.num(best.best)]] });
  }

  // roundList: the list the word on the table came from (the menu's choice waits for the next round).
  var roundList = null;
  function start(w, list) { if (Shell.clearRest) Shell.clearRest(); entry = w; roundList = list; g = create(w.units); buildKeys(); buildClue(); paint(); }
  // The next word: any the last dozen rounds did not use.
  function begin() {
    var list = listNow(), words = wordsOf(list), fresh = words.filter(function (w) { return settings.recent.indexOf(w.word) < 0; });
    if (!fresh.length) { fresh = words; settings.recent = []; }
    var w = Kid.pick(fresh);
    if (!watch) { settings.recent = settings.recent.concat([w.word]).slice(-RECENT); Play.save(SETTINGS_KEY, settings); }
    start(w, list);
    status.say(T(alphabet() ? 'guessword.start' : 'guessword.startSigns'));
  }
  $('gw-new').addEventListener('click', begin);

  // Watch and learn: the demo knows the word and plays it the way a careful guesser would look: mostly right letters, a wrong one now and then.
  function watchStep(mine, n) {
    if (watch !== mine) return;
    if (g.over) { mine.finish(T('guessword.watch.done', { word: entry.word })); return; }
    var open = keys.filter(function (u) { return g.hits.indexOf(u) < 0 && g.misses.indexOf(u) < 0; });
    var right = open.filter(function (u) { return g.need.indexOf(u) >= 0; }), wrong = open.filter(function (u) { return g.need.indexOf(u) < 0; });
    var miss = n % 3 === 2 && wrong.length && fuel(g) > 2, u = miss ? wrong[0] : right[0];
    mine.offer(T(miss ? 'guessword.watch.miss' : 'guessword.watch.hit', { letter: u }), function () {
      if (watch !== mine) return;
      press(u, mine);
      watchStep(mine, n + 1);
    });
  }
  Shell.game({
    inProgress: function () { return !!g && !g.over && g.hits.length + g.misses.length > 0; },
    menu: function () {
      var lists = [[PICTURES, T('guessword.list.pictures')]].concat(themeNames().map(function (k) { return [k, T('words.theme.' + k)]; }));
      return { options: [Play.optionRow(T('guessword.words'), lists, listNow(), function (v) { settings.list = v; settings.recent = []; Play.save(SETTINGS_KEY, settings); })] };
    },
    stats: function () { return best.best ? [[T('guessword.streak'), Play.num(best.streak)], [T('guessword.bestStreak'), Play.num(best.best)]] : []; },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = { g: g, entry: entry, keys: keys, list: roundList }; watch = ctl;
        begin();
        ctl.say(T('guessword.watch.intro')); watchStep(ctl, 0);
      },
      stop: function (kind) {
        watch = null;
        if (kind === 'takeover') { parked = null; status.say(T('guessword.start')); return; }
        if (parked) { g = parked.g; entry = parked.entry; keys = parked.keys; roundList = parked.list; parked = null; buildKeys(keys); buildClue(); paint(); }
      }
    }
  });

  // Leaving and coming back keeps the round: the word, its list, and every letter tried.
  function kept() {
    if (watch || !g || g.over || !(g.hits.length + g.misses.length)) return null;
    return { word: entry.word, list: roundList || listNow(), lang: Kid.lang(), hits: g.hits, misses: g.misses, keys: keys };
  }
  function takeUp(d) {
    if (!d || d.lang !== Kid.lang() || !Array.isArray(d.hits) || !Array.isArray(d.misses)) return false;
    var w = wordsOf(d.list).filter(function (x) { return x.word === d.word; })[0];
    if (!w) return false;
    settings.list = d.list; Play.save(SETTINGS_KEY, settings);
    entry = w; roundList = d.list; g = create(w.units);
    d.hits.concat(d.misses).forEach(function (u) { guess(g, u); });
    buildKeys(Array.isArray(d.keys) ? d.keys : null); buildClue(); paint();
    status.say(T(alphabet() ? 'guessword.start' : 'guessword.startSigns'));
    return true;
  }
  begin();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__guessword = { get g() { return g; }, get entry() { return entry; } };
})(typeof globalThis !== 'undefined' ? globalThis : this);
