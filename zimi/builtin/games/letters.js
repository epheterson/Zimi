/* ZimiGames: Letters. Three small games for someone learning to read, in the page's own script: pick the letter a picture's name
   starts with, pick the picture a letter starts, and trace a letter with a finger. The words are the names of the shared pictures.
   A traced letter is coloured in by the finger. Letters we hold strokes for (the Latin capitals and the Cyrillic ones shaped like
   them) show where each stroke starts and which comes next; any other letter is drawn by the device's own font, with one start dot.
   Our own code, GPL-3.0. The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';
  var Kid = root.ZimiKid;

  // ── the rules ────────────────────────────────────────────────────────────
  var MODES = ['first', 'find', 'trace'], TOP = 4, ROUNDS = 10, TRACE_ROUNDS = 5, BOX = 100, ARC_STEP = 15;
  // What to trace where there is no alphabet: the Hindi vowels and first consonants, and Chinese characters of a few strokes.
  var TRACE = { hi: 'अ आ इ ई उ ऊ ए ओ क ख ग घ च छ ज ट ड त द न प ब म य र ल व स ह', zh: '一 二 三 十 人 大 小 口 日 月 山 水 火 木 上 下 中 天' };

  // A curve as points: an ellipse's arc from a0 to a1 degrees (0 is east, 90 is down the page).
  function arc(cx, cy, rx, ry, a0, a1) {
    var out = [], n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / ARC_STEP)), i, t;
    for (i = 0; i <= n; i++) { t = (a0 + (a1 - a0) * i / n) * Math.PI / 180; out.push([Math.round((cx + rx * Math.cos(t)) * 10) / 10, Math.round((cy + ry * Math.sin(t)) * 10) / 10]); }
    return out;
  }
  var BOWL = [[28, 12]].concat(arc(52, 32, 22, 20, -90, 90), [[28, 52]]), STEM = [[28, 12], [28, 88]], RING = arc(50, 50, 30, 38, -90, -450);
  // Each letter as its strokes in the order and direction a hand writes them, in a 100 x 100 box.
  var STROKES = {
    A: [[[50, 12], [24, 88]], [[50, 12], [76, 88]], [[34, 60], [66, 60]]],
    B: [STEM, [[28, 12]].concat(arc(52, 31, 22, 19, -90, 90), [[28, 50]]), [[28, 50]].concat(arc(54, 69, 24, 19, -90, 90), [[28, 88]])],
    C: [arc(50, 50, 28, 38, -40, -320)],
    D: [STEM, [[28, 12]].concat(arc(46, 50, 30, 38, -90, 90), [[28, 88]])],
    E: [STEM, [[28, 12], [72, 12]], [[28, 50], [64, 50]], [[28, 88], [72, 88]]],
    F: [STEM, [[28, 12], [72, 12]], [[28, 50], [64, 50]]],
    G: [arc(50, 50, 28, 38, -40, -360).concat([[54, 50]])],
    H: [[[26, 12], [26, 88]], [[74, 12], [74, 88]], [[26, 50], [74, 50]]],
    I: [[[50, 12], [50, 88]], [[34, 12], [66, 12]], [[34, 88], [66, 88]]],
    J: [[[66, 12], [66, 66]].concat(arc(46, 66, 20, 22, 0, 180))],
    K: [STEM, [[72, 12], [28, 54]], [[40, 43], [74, 88]]],
    L: [[[28, 12], [28, 88], [72, 88]]],
    M: [[[22, 88], [22, 12], [50, 62], [78, 12], [78, 88]]],
    N: [[[26, 88], [26, 12], [74, 88], [74, 12]]],
    O: [RING],
    P: [STEM, BOWL],
    Q: [RING, [[58, 66], [80, 90]]],
    R: [STEM, BOWL, [[46, 52], [74, 88]]],
    S: [arc(50, 31, 22, 19, -30, -270).concat(arc(50, 69, 24, 19, -90, 150).slice(1))],
    T: [[[50, 12], [50, 88]], [[24, 12], [76, 12]]],
    U: [[[26, 12], [26, 60]].concat(arc(50, 60, 24, 28, 180, 0), [[74, 12]])],
    V: [[[24, 12], [50, 88], [76, 12]]],
    W: [[[18, 12], [34, 88], [50, 30], [66, 88], [82, 12]]],
    X: [[[26, 12], [74, 88]], [[74, 12], [26, 88]]],
    Y: [[[24, 12], [50, 50]], [[76, 12], [50, 50], [50, 88]]],
    Z: [[[26, 12], [74, 12], [26, 88], [74, 88]]],
    'Г': [[[28, 88], [28, 12], [70, 12]]],
    'П': [[[26, 88], [26, 12], [74, 12], [74, 88]]],
    'И': [[[26, 12], [26, 88], [74, 12], [74, 88]]],
    'Ш': [[[22, 12], [22, 88], [78, 88], [78, 12]], [[50, 12], [50, 88]]]
  };
  var SAME = { 'А': 'A', 'В': 'B', 'Е': 'E', 'К': 'K', 'М': 'M', 'Н': 'H', 'О': 'O', 'Р': 'P', 'С': 'C', 'Т': 'T', 'Х': 'X' };
  function strokesOf(letter) { return STROKES[SAME[letter] || letter] || null; }
  // Points along a stroke, one every `step`.
  function along(stroke, step) {
    var out = [stroke[0]], i, a, b, d, n, k;
    for (i = 1; i < stroke.length; i++) {
      a = stroke[i - 1]; b = stroke[i]; d = Math.hypot(b[0] - a[0], b[1] - a[1]); n = Math.max(1, Math.round(d / step));
      for (k = 1; k <= n; k++) out.push([a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]);
    }
    return out;
  }
  // How much of `points` lies within `reach` of anything in `painted`, 0 to 1.
  function covered(points, painted, reach) {
    var n = 0, r2 = reach * reach, i, j, p, q;
    for (i = 0; i < points.length; i++) {
      p = points[i];
      for (j = 0; j < painted.length; j++) { q = painted[j]; if ((p[0] - q[0]) * (p[0] - q[0]) + (p[1] - q[1]) * (p[1] - q[1]) <= r2) { n++; break; } }
    }
    return points.length ? n / points.length : 1;
  }
  function traceList(lang) {
    lang = Kid.lang(lang);
    return Kid.ALPHABETS[lang] ? Array.from(Kid.ALPHABETS[lang]).filter(function (c) { return c !== 'ء'; }) : (TRACE[lang] || TRACE.zh).split(' ');
  }
  // A first-letter question from the picture words: { mode, word (index), letter, choices }.
  // 'first' asks the letter (choices are letters); 'find' asks the picture (choices are word indexes).
  function question(mode, level, words, rng) {
    rng = rng || Math.random;
    var n = level >= 3 ? 4 : 3, at = Math.floor(rng() * words.length), letter = words[at].units[0], out = [], seen = {}, tries = 0, k, c;
    if (mode === 'first') {
      seen[letter] = 1; out.push(letter);
      while (out.length < n && tries++ < 400) { c = words[Math.floor(rng() * words.length)].units[0]; if (!seen[c]) { seen[c] = 1; out.push(c); } }
      return { mode: mode, word: at, letter: letter, answer: letter, choices: root.ZimiUtil.shuffle(out, rng) };
    }
    out.push(at);
    while (out.length < n && tries++ < 400) { k = Math.floor(rng() * words.length); if (words[k].units[0] !== letter && out.indexOf(k) < 0) out.push(k); }
    return { mode: mode, word: at, letter: letter, answer: at, choices: root.ZimiUtil.shuffle(out, rng) };
  }

  var Engine = { MODES: MODES, STROKES: STROKES, strokesOf: strokesOf, along: along, covered: covered, traceList: traceList, question: question, arc: arc, ROUNDS: ROUNDS, TRACE_ROUNDS: TRACE_ROUNDS };
  root.LettersEngine = Engine;
  if (typeof module !== 'undefined' && module.exports) module.exports = Engine;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var STATE_KEY = 'zimi.games.letters.state', NEXT_MS = 1200, END_AFTER_MS = 500, PASS = 6;
  var PX = 6, SIZE = BOX * PX, PEN = 15, REACH = 9, SAMPLE = 4, DONE_AT = 0.86, GLYPH_DONE_AT = 0.8, GLYPH_GRID = 5;   // canvas pixels per box unit; pen width, how near counts, and how much is enough
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var TEXT = 'font-family="system-ui,sans-serif" font-weight="800" text-anchor="middle" fill="currentColor"';
  var ICONS = {
    first: '<circle cx="15" cy="24" r="11" fill="none" stroke="currentColor" stroke-width="3"/><path d="M10 27q5 5 10 0" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/><circle cx="11.500" cy="21" r="1.6" fill="currentColor"/><circle cx="18.500" cy="21" r="1.6" fill="currentColor"/><path d="M29 24h5m-2-3 3 3-3 3" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><rect x="36" y="15" width="10" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="2.5"/>',
    find: '<rect x="3" y="15" width="10" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="2.5"/><path d="M15 24h5m-2-3 3 3-3 3" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="34" cy="24" r="11" fill="none" stroke="currentColor" stroke-width="3"/><path d="M29 27q5 5 10 0" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/><circle cx="30.500" cy="21" r="1.6" fill="currentColor"/><circle cx="37.500" cy="21" r="1.6" fill="currentColor"/>',
    trace: '<path d="M8 40 20 10l12 30M13 30h14" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="1 7"/><path d="M33 34l9-18 4 2-9 18-5 2z" fill="currentColor"/>'
  };
  Play.applyTheme();

  var els = { modes: $('lt-modes'), dots: $('lt-dots'), quiz: $('lt-quiz'), pic: $('lt-pic'), ask: $('lt-ask'), say: $('lt-say'), choices: $('lt-choices'), pad: $('lt-pad'), ink: $('lt-ink'), hints: $('lt-hints'), again: $('lt-again'), msg: $('lt-msg') };
  var status = Play.status(els.msg), ctx = els.ink.getContext('2d');
  var state = Play.load(STATE_KEY, { mode: 'first', levels: {}, at: 0, traced: 0 });
  var words = [], q = null, results = [], tried = false, buttons = [], timer = null, watch = null, parked = null;
  var tr = null;   // the letter being traced: { letter, strokes | null, parts: [[points]], done: [bool], painted: [], finished }

  function mode() { return watch ? watch.mode : MODES.indexOf(state.mode) >= 0 ? state.mode : 'first'; }
  function rounds() { return mode() === 'trace' ? TRACE_ROUNDS : ROUNDS; }
  function steps() { return Kid.ladder(watch ? { level: 1 } : (state.levels[mode()] = state.levels[mode()] || {}), TOP); }
  function save() { if (!watch) Play.save(STATE_KEY, state); }
  function over() { return results.length >= rounds(); }
  function inkOf(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888'; }

  // ── the two picture games ──
  function drawQuiz() {
    var w = words[q.word], shownWord;
    els.pic.textContent = ''; els.ask.textContent = '';
    if (q.mode === 'first') {
      els.pic.appendChild(Kid.svg(w.svg, 'lt-pic-art'));
      shownWord = Kid.el('span', 'lt-word');
      shownWord.appendChild(Kid.el('b', 'lt-gap', tried || results.length > q.round ? w.units[0] : ''));
      shownWord.appendChild(Kid.el('span', '', w.units.slice(1).join('')));
      els.ask.appendChild(shownWord);
      els.ask.dataset.words = w.word;
      els.pic.setAttribute('aria-label', w.word);
    } else {
      els.pic.appendChild(Kid.el('span', 'lt-big', q.letter));
      els.ask.dataset.words = q.letter;
      els.pic.setAttribute('aria-label', T('letters.letter', { letter: q.letter }));
    }
  }
  function choiceItems() {
    if (q.mode === 'first') return q.choices.map(function (c) { return { value: c, label: c, name: c }; });
    return q.choices.map(function (k) { return { value: k, node: Kid.svg(words[k].svg), name: words[k].word }; });
  }
  function paint() {
    Kid.dots(els.dots, results, rounds());
    els.dots.setAttribute('aria-label', T('letters.round', { n: Math.min(results.length + 1, rounds()), total: rounds() }));
    els.say.hidden = !Kid.voice() || !Shell.sound();
    els.quiz.hidden = mode() === 'trace'; els.choices.hidden = mode() === 'trace'; els.pad.hidden = mode() !== 'trace';
  }
  function ask(fresh) {
    if (mode() === 'trace') { if (fresh || !tr) startTrace(traceList()[state.at % traceList().length]); else drawTrace(); paint(); return; }
    if (fresh) { q = question(mode(), steps().level(), words); q.round = results.length; tried = false; }
    drawQuiz();
    buttons = Kid.choices(els.choices, choiceItems(), answer);
    paint();
    status.say(T(q.mode === 'first' ? 'letters.ask.first' : 'letters.ask.find', { letter: q.letter }));
    Kid.say(els.ask.dataset.words);
  }
  function answer(value, button, own) {
    if (watch && own !== watch.ctl) return;
    if (!q || over() || timer) return;
    var w = words[q.word];
    if (value !== q.answer) {
      if (!tried) { tried = true; steps().answer(false); save(); }
      Kid.mark(button, false); Kid.miss();
      status.say(T('letters.tryAgain'));
      return;
    }
    Kid.mark(button, true); Kid.lock(buttons); Kid.good();
    results.push(!tried);
    if (!tried) steps().answer(true);
    save();
    if (q.mode === 'first') drawQuiz();
    status.say(T('letters.starts', { word: w.word, letter: q.letter }));
    Kid.say(w.word);
    Kid.dots(els.dots, results, rounds());
    next();
  }
  function next() { timer = Play.later(function () { timer = null; if (over()) finish(); else ask(true); }, watch ? 0 : NEXT_MS); }
  els.say.addEventListener('click', function () { Kid.say(els.ask.dataset.words); });

  // ── tracing ──
  function path(c, stroke) { c.beginPath(); stroke.forEach(function (p, i) { c[i ? 'lineTo' : 'moveTo'](p[0] * PX, p[1] * PX); }); }
  function glyph(c, letter, color) {
    c.fillStyle = color; c.strokeStyle = color; c.lineCap = 'round'; c.lineJoin = 'round';
    var s = strokesOf(letter);
    if (s) { c.lineWidth = PEN * PX; s.forEach(function (st) { path(c, st); c.stroke(); }); return; }
    c.font = '800 ' + Math.round(SIZE * 0.74) + 'px system-ui, -apple-system, "Segoe UI", sans-serif';
    c.textAlign = 'center'; c.textBaseline = 'middle';
    c.fillText(letter, SIZE / 2, SIZE * 0.54);
  }
  // A font-drawn letter has no strokes: the points to cover are read off its own picture, and it starts at its top (the right top, right to left).
  function glyphPoints(letter) {
    var off = document.createElement('canvas'), c, data, out = [], x, y;
    off.width = off.height = BOX; c = off.getContext('2d'); c.scale(1 / PX, 1 / PX);
    glyph(c, letter, '#000');
    data = c.getImageData(0, 0, BOX, BOX).data;
    for (y = GLYPH_GRID; y < BOX; y += GLYPH_GRID) for (x = GLYPH_GRID; x < BOX; x += GLYPH_GRID) if (data[(y * BOX + x) * 4 + 3] > 128) out.push([x, y]);
    return out;
  }
  function startTrace(letter) {
    var s = strokesOf(letter), pts;
    tr = { letter: letter, strokes: s, painted: [], finished: false };
    if (s) tr.parts = s.map(function (st) { return along(st, SAMPLE); });
    else {
      pts = glyphPoints(letter);
      tr.parts = [pts];
      tr.start = pts.length ? pts.reduce(function (a, p) { var rtl = document.documentElement.dir === 'rtl'; return p[1] < a[1] || (p[1] === a[1] && (rtl ? p[0] > a[0] : p[0] < a[0])) ? p : a; }) : [50, 20];
    }
    tr.done = tr.parts.map(function () { return false; });
    drawTrace();
    status.say(T('letters.ask.trace', { letter: letter }));
    Kid.say(letter);
  }
  function current() { var i = tr.done.indexOf(false); return i < 0 ? tr.done.length : i; }
  function drawTrace() {
    var i, dot, cur = current();
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.globalCompositeOperation = 'source-over';
    glyph(ctx, tr.letter, inkOf('--line-strong'));
    ctx.globalCompositeOperation = 'source-atop';   // the finger colours the letter and nothing else
    ctx.strokeStyle = inkOf(tr.finished ? '--ok' : '--accent'); ctx.lineWidth = (PEN + 6) * PX; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    if (tr.finished) { ctx.fillStyle = ctx.strokeStyle; ctx.fillRect(0, 0, SIZE, SIZE); }
    else tr.painted.forEach(function (p) { ctx.beginPath(); ctx.arc(p[0] * PX, p[1] * PX, (PEN + 6) * PX / 2, 0, Math.PI * 2); ctx.fillStyle = ctx.strokeStyle; ctx.fill(); });
    ctx.globalCompositeOperation = 'source-over';
    els.hints.textContent = '';
    if (tr.finished) return;
    function add(tag, attrs, text) { var e = document.createElementNS(SVG_NS, tag); Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); }); if (text) e.textContent = text; els.hints.appendChild(e); return e; }
    if (tr.strokes) {
      if (cur < tr.strokes.length) add('polyline', { points: tr.strokes[cur].map(function (p) { return p.join(','); }).join(' '), class: 'lt-guide' });
      tr.strokes.forEach(function (st, k) {
        if (tr.done[k]) return;
        add('circle', { cx: st[0][0], cy: st[0][1], r: 6.5, class: 'lt-start' + (k === cur ? ' lt-now' : '') });
        add('text', { x: st[0][0], y: st[0][1] + 3.2, class: 'lt-num' }, Play.num(k + 1));
      });
    } else { dot = tr.start; add('circle', { cx: dot[0], cy: dot[1], r: 6.5, class: 'lt-start lt-now' }); }
    els.pad.setAttribute('aria-label', T('letters.pad', { letter: tr.letter }));
    for (i = 0; i < tr.done.length; i++) if (!tr.done[i]) return;
  }
  function check() {
    var cur = current(), need = tr.strokes ? DONE_AT : GLYPH_DONE_AT;
    while (cur < tr.parts.length && covered(tr.parts[cur], tr.painted, REACH) >= need) { tr.done[cur] = true; cur++; Kid.good(); }
    if (cur >= tr.parts.length) traced();
  }
  function traced() {
    if (tr.finished) return;
    tr.finished = true;
    drawTrace();
    var w = words.filter(function (x) { return x.units[0] === tr.letter; })[0];
    status.say(w ? T('letters.starts', { word: w.word, letter: tr.letter }) : T('letters.traced', { letter: tr.letter }));
    Kid.say(w ? tr.letter + '. ' + w.word : tr.letter);
    if (watch) return;
    results.push(true);
    state.at = (state.at + 1) % traceList().length; state.traced = (state.traced || 0) + 1; save();
    Kid.dots(els.dots, results, rounds());
    next();
  }
  function padPoint(e) { var r = els.ink.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * BOX, (e.clientY - r.top) / r.height * BOX]; }
  function paintTo(p) {
    var last = tr.painted[tr.painted.length - 1], pts = tr.down && last ? along([last, p], 2).slice(1) : [p];
    tr.painted = tr.painted.concat(pts); tr.down = true;
    drawTrace();
  }
  els.ink.addEventListener('pointerdown', function (e) {
    if (!tr || tr.finished || watch || timer) return;
    try { els.ink.setPointerCapture(e.pointerId); } catch (err) { /* the drag still ends on pointerup */ }
    tr.down = false; tr.drawing = true; paintTo(padPoint(e)); e.preventDefault();
  });
  els.ink.addEventListener('pointermove', function (e) { if (tr && tr.drawing && !tr.finished) { paintTo(padPoint(e)); } });
  function lift() { if (tr && tr.drawing) { tr.drawing = false; tr.down = false; check(); } }
  els.ink.addEventListener('pointerup', lift);
  els.ink.addEventListener('pointercancel', lift);
  // Without a finger or a mouse: Enter or Space on the letter draws its next stroke.
  function drawNext(own) {
    if (!tr || tr.finished || (watch && own !== watch.ctl)) return;
    var cur = current();
    tr.painted = tr.painted.concat(tr.parts[cur]); tr.down = false;
    drawTrace(); check();
  }
  els.pad.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); drawNext(); } });
  els.again.addEventListener('click', function () { if (tr && !tr.finished && !watch) { tr.painted = []; tr.done = tr.done.map(function () { return false; }); drawTrace(); } });

  function finish() {
    if (watch) return;
    var n = results.filter(Boolean).length, good = mode() === 'trace' || n >= PASS;
    paint();
    Shell.endSheet({ result: good ? 'win' : 'over', title: good ? T('letters.wellDone') : T('letters.niceTry'), after: END_AFTER_MS,
      stats: mode() === 'trace' ? [[T('letters.tracedCount'), Play.num(state.traced || 0)]] : [[T('letters.rightCount'), T('letters.rightOf', { n: Play.num(n), total: Play.num(rounds()) })]] });
  }
  function begin() {
    if (timer) { timer.cancel(); timer = null; }
    Shell.clearRest();
    words = Kid.pictureWords(null, 1, 14);
    results = []; tr = null;
    ask(true);
  }
  function paintModes() {
    Kid.modes(els.modes, MODES.map(function (m) { return [m, ICONS[m], T('letters.mode.' + m)]; }), mode(), function (m) {
      if (watch) return;
      state.mode = m; save(); begin();
    });
  }
  $('lt-new').addEventListener('click', begin);
  if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(function () { paintModes(); begin(); });

  // Watch and learn: one go of each game, said before it is done.
  function watchStep(w, i) {
    if (!watch || watch !== w) return;
    if (i >= MODES.length) { w.ctl.finish(T('letters.watch.done')); return; }
    w.mode = MODES[i]; paintModes(); tr = null; ask(true);
    var word = q && words[q.word], text = w.mode === 'trace' ? T('letters.watch.trace', { letter: tr.letter }) : T('letters.watch.' + w.mode, { word: word.word, letter: q.letter });
    w.ctl.offer(text, function () {
      if (watch !== w) return;
      if (w.mode === 'trace') { while (tr && !tr.finished) drawNext(w.ctl); }
      else answer(q.answer, buttons[q.choices.indexOf(q.answer)], w.ctl);
      watchStep(w, i + 1);
    });
  }
  Shell.game({
    inProgress: function () { return results.length > 0 && !over(); },
    stats: function () { return state.traced ? [[T('letters.tracedCount'), Play.num(state.traced)]] : []; },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        if (timer) { timer.cancel(); timer = null; }
        parked = { q: q, results: results, tried: tried, tr: tr }; watch = { ctl: ctl, mode: 'first' }; results = [];
        ctl.say(T('letters.watch.intro')); watchStep(watch, 0);
      },
      stop: function (kind) {
        var was = watch; watch = null;
        if (timer) { timer.cancel(); timer = null; }
        if (kind === 'takeover') { parked = null; state.mode = was.mode; save(); paintModes(); begin(); return; }
        paintModes();
        if (parked) { q = parked.q; results = parked.results; tried = parked.tried; tr = parked.tr; parked = null; if (over() || (mode() !== 'trace' && !q)) begin(); else ask(false); }
      }
    }
  });

  // Leaving and coming back keeps the go: which game and how far (the question itself is asked afresh).
  function kept() { return watch || !results.length || over() ? null : { mode: mode(), results: results, lang: Kid.lang() }; }
  function takeUp(d) {
    if (!d || MODES.indexOf(d.mode) < 0 || !Array.isArray(d.results) || d.lang !== Kid.lang()) return false;
    state.mode = d.mode; paintModes();
    begin();
    results = d.results.slice(0, rounds() - 1).map(Boolean);
    if (q) q.round = results.length;
    paint();
    return true;
  }
  paintModes();
  begin();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__letters = { get q() { return q; }, get tr() { return tr; }, get results() { return results; }, get words() { return words; } };
})(typeof globalThis !== 'undefined' ? globalThis : this);
