/* ZimiGames: Dot to Dot. Join the dots in order, by tapping each or dragging through them, and a picture appears. The dots are
   labelled with numbers, with the letters of the page's alphabet, or with the even numbers for counting in twos. The pictures are
   our own outlines, drawn here. Our own code and art, GPL-3.0.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';
  var Kid = root.ZimiKid;

  // ── the rules ────────────────────────────────────────────────────────────
  var KINDS = ['numbers', 'letters', 'twos'], HINT_AFTER = 2;
  // Each picture: its outline as dots in joining order (100 x 100; the last dot joins the first), its colour, what is drawn inside
  // once it is whole, and the string id of its name. Ordered from few dots to many.
  var PICTURES = [
    { id: 'diamond', key: 'memory.pic.diamond', fill: '#7cc4e8', pts: [[30, 14], [70, 14], [90, 38], [50, 90], [10, 38]], extra: '<path d="M10 38h80M30 14l20 24 20-24M50 38v52" fill="none" stroke="#2f86b5" stroke-width="1.5"/>' },
    { id: 'boat', key: 'oddone.pic.boat', fill: '#f0a04b', pts: [[48, 8], [80, 64], [94, 64], [78, 88], [22, 88], [6, 64], [48, 64]], extra: '<path d="M48 8 80 64H48z" fill="#fbf8ef" stroke="#8a5a2e" stroke-width="1.5"/><path d="M6 64h88" stroke="#8a5a2e" stroke-width="2"/><circle cx="34" cy="76" r="3" fill="#fff"/><circle cx="50" cy="76" r="3" fill="#fff"/><circle cx="66" cy="76" r="3" fill="#fff"/>' },
    { id: 'house', key: 'oddone.pic.house', fill: '#e8923a', pts: [[50, 8], [92, 44], [78, 42], [78, 90], [22, 90], [22, 42], [8, 44]], extra: '<path d="M22 42h56" stroke="#8a5a2e" stroke-width="2"/><rect x="43" y="64" width="14" height="26" fill="#8a5a2e"/><rect x="44" y="26" width="12" height="11" fill="#fff" stroke="#8a5a2e" stroke-width="1.5"/>' },
    { id: 'star', key: 'memory.pic.star', fill: '#f6c445', pts: [[50, 6], [61, 36], [93, 37], [68, 56], [77, 88], [50, 69], [23, 88], [32, 56], [7, 37], [39, 36]], extra: '<circle cx="43" cy="46" r="2.5" fill="#333"/><circle cx="57" cy="46" r="2.5" fill="#333"/><path d="M43 55q7 6 14 0" fill="none" stroke="#333" stroke-width="1.8" stroke-linecap="round"/>' },
    { id: 'mushroom', key: 'oddone.pic.mushroom', fill: '#d9483b', pts: [[12, 50], [16, 32], [30, 16], [50, 10], [70, 16], [84, 32], [88, 50], [62, 50], [64, 88], [36, 88], [38, 50]], extra: '<path d="M38 50h24l2 38H36z" fill="#f1dcc0"/><circle cx="34" cy="32" r="6" fill="#fff"/><circle cx="58" cy="24" r="5" fill="#fff"/><circle cx="70" cy="40" r="4" fill="#fff"/>' },
    { id: 'fish', key: 'memory.pic.fish', fill: '#3fa7d6', pts: [[8, 50], [22, 34], [42, 26], [60, 30], [74, 42], [92, 28], [88, 50], [92, 72], [74, 58], [60, 70], [42, 74], [22, 66]], extra: '<circle cx="24" cy="46" r="3.5" fill="#fff"/><circle cx="24" cy="46" r="1.7" fill="#222"/><path d="M44 36q8 14 0 28" fill="none" stroke="#2f86b5" stroke-width="1.8"/>' },
    { id: 'rocket', key: 'oddone.pic.rocket', fill: '#dbe3ec', pts: [[50, 6], [62, 22], [66, 44], [66, 62], [82, 82], [66, 77], [58, 91], [42, 91], [34, 77], [18, 82], [34, 62], [34, 44], [38, 22]], extra: '<circle cx="50" cy="40" r="8" fill="#3fa7d6" stroke="#2b3550" stroke-width="2"/><path d="M38 22q12-8 24 0L50 6z" fill="#d9483b"/>' },
    { id: 'heart', key: 'memory.pic.heart', fill: '#e5707e', pts: [[50, 30], [60, 16], [76, 12], [90, 22], [92, 40], [84, 56], [68, 74], [50, 90], [32, 74], [16, 56], [8, 40], [10, 22], [24, 12], [40, 16]], extra: '<path d="M22 26q4-8 12-6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>' },
    { id: 'tree', key: 'oddone.pic.tree', fill: '#4fa35a', pts: [[50, 6], [76, 30], [58, 36], [80, 56], [60, 62], [88, 82], [57, 82], [57, 96], [43, 96], [43, 82], [12, 82], [40, 62], [20, 56], [42, 36], [24, 30]], extra: '<path d="M43 82h14v14H43z" fill="#8a5a2e"/>' }
  ];
  // What is written by each of n dots. Letters need an alphabet long enough; without one the dots are numbered.
  function labels(n, kind, lang, num) {
    var abc = Kid.ALPHABETS[Kid.lang(lang)], out = [], i;
    num = num || String;
    if (kind === 'letters' && abc && Array.from(abc).length >= n) return Array.from(abc).slice(0, n);
    for (i = 1; i <= n; i++) out.push(num(kind === 'twos' ? i * 2 : i));
    return out;
  }
  function create(pic) { return { pic: pic, n: PICTURES[pic].pts.length, at: 0, misses: 0, over: false }; }
  // Dot i is touched. Returns 'ok', 'done' (the picture is whole), 'wrong' or 'ignored' (a dot already joined).
  function touch(g, i) {
    if (g.over || i < g.at) return 'ignored';
    if (i !== g.at) { g.misses++; return 'wrong'; }
    g.at++; g.misses = 0;
    if (g.at === g.n) { g.over = true; return 'done'; }
    return 'ok';
  }
  function hinted(g) { return g.at === 0 || g.misses >= HINT_AFTER; }

  var Engine = { PICTURES: PICTURES, KINDS: KINDS, labels: labels, create: create, touch: touch, hinted: hinted };
  root.DotsEngine = Engine;
  if (typeof module !== 'undefined' && module.exports) module.exports = Engine;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var STATE_KEY = 'zimi.games.dots.state', END_AFTER_MS = 1200, DOT_R = 2.6, HIT_R = 6, LABEL_OUT = 9, LABEL_DROP = 2.2, INSET = 0.82, CENTER = 50, WATCH_RUN = 3;
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var TEXT = 'font-family="system-ui,sans-serif" font-weight="800" text-anchor="middle" fill="currentColor"';
  var ICONS = {
    numbers: '<text x="24" y="33" font-size="24" ' + TEXT + '>123</text>',
    letters: '<text x="24" y="33" font-size="24" ' + TEXT + '>{abc}</text>',
    twos: '<text x="24" y="33" font-size="24" ' + TEXT + '>246</text>'
  };
  Play.applyTheme();

  var els = { modes: $('dt-modes'), pad: $('dt-pad'), count: $('dt-count'), msg: $('dt-msg') };
  var status = Play.status(els.msg);
  var state = Play.load(STATE_KEY, { kind: 'numbers', next: 0, done: 0 });
  var g = null, names = [], hits = [], dragging = false, watch = null, parked = null;

  function kind() { return KINDS.indexOf(state.kind) >= 0 ? state.kind : 'numbers'; }
  function canLetter() { return !!Kid.ALPHABETS[Kid.lang()]; }
  function pic() { return PICTURES[g.pic]; }
  function add(parent, tag, attrs, text) {
    var e = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    parent.appendChild(e);
    return e;
  }
  // The pad draws a picture a little inside its 100 x 100, so a label beside an outer dot still has room.
  function place(q) { return [CENTER + (q[0] - CENTER) * INSET, CENTER + (q[1] - CENTER) * INSET]; }
  // Whether a point lies inside the outline (a ray to the right crosses its edges an odd number of times).
  function within(pts, at) {
    var inside = false, i, j, a, b;
    for (i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      a = pts[i]; b = pts[j];
      if ((a[1] > at[1]) !== (b[1] > at[1]) && at[0] < (b[0] - a[0]) * (at[1] - a[1]) / (b[1] - a[1]) + a[0]) inside = !inside;
    }
    return inside;
  }
  // Where a dot's label goes: on the line that halves the corner at the dot, on the outside of the outline.
  function labelAt(pts, i) {
    var p = pts[i], a = pts[(i + pts.length - 1) % pts.length], b = pts[(i + 1) % pts.length];
    var ua = Math.hypot(p[0] - a[0], p[1] - a[1]) || 1, ub = Math.hypot(p[0] - b[0], p[1] - b[1]) || 1;
    var x = (p[0] - a[0]) / ua + (p[0] - b[0]) / ub, y = (p[1] - a[1]) / ua + (p[1] - b[1]) / ub, d = Math.hypot(x, y);
    if (d < 0.05) { x = -(b[1] - a[1]); y = b[0] - a[0]; d = Math.hypot(x, y) || 1; }   // a dot on a straight run: beside the line
    if (within(pts, [p[0] + x / d, p[1] + y / d])) { x = -x; y = -y; }   // always outside the outline, where no line will run
    return [p[0] + x / d * LABEL_OUT, p[1] + y / d * LABEL_OUT + LABEL_DROP];
  }
  function build() {
    var p = pic(), pts = p.pts.map(place);
    names = labels(g.n, kind(), null, Play.num);
    els.pad.textContent = '';
    var whole = add(els.pad, 'g', { transform: 'translate(' + CENTER * (1 - INSET) + ' ' + CENTER * (1 - INSET) + ') scale(' + INSET + ')' });
    add(whole, 'polygon', { points: p.pts.map(function (q) { return q.join(','); }).join(' '), class: 'dt-shape', fill: p.fill });
    add(whole, 'g', { class: 'dt-extra' }).innerHTML = p.extra;
    add(els.pad, 'polyline', { class: 'dt-line', points: '' });
    hits = pts;
    pts.forEach(function (q, i) {
      var at = labelAt(pts, i);
      add(els.pad, 'circle', { cx: q[0], cy: q[1], r: DOT_R, class: 'dt-dot', 'data-i': i });
      add(els.pad, 'text', { x: at[0], y: at[1], class: 'dt-label', 'data-i': i }, names[i]);
    });
    pts.forEach(function (q, i) {
      var h = add(els.pad, 'circle', { cx: q[0], cy: q[1], r: HIT_R, class: 'dt-hit', 'data-i': i, tabindex: '0', role: 'button' });
      h.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); press(i); } });
    });
    paint();
  }
  function paint() {
    var p = pic(), joined = hits.slice(0, g.at);
    if (g.over) joined = joined.concat([hits[0]]);
    els.pad.querySelector('.dt-line').setAttribute('points', joined.map(function (q) { return q.join(','); }).join(' '));
    els.pad.dataset.done = String(g.over);
    Array.prototype.forEach.call(els.pad.querySelectorAll('[data-i]'), function (e) {
      var i = +e.dataset.i;
      e.dataset.s = i < g.at ? 'joined' : i === g.at && hinted(g) ? 'next' : 'open';
      if (e.classList.contains('dt-hit')) e.setAttribute('aria-label', T(i < g.at ? 'dots.dotJoined' : 'dots.dot', { label: names[i] }));
    });
    els.count.textContent = T('dots.count', { n: Play.num(g.at), total: Play.num(g.n) });
    els.pad.setAttribute('aria-label', g.over ? T(p.key) : T('dots.pad'));
  }
  function press(i, own) {
    if (!g || (watch && own !== watch)) return;
    var r = touch(g, i);
    if (r === 'ignored') return;
    if (r === 'wrong') {
      Kid.miss(); if (!dragging) Shell.shake(els.pad);
      status.say(T('dots.find', { label: names[g.at] }));
      paint();
      return;
    }
    Kid.good(); Kid.say(names[i]);
    status.say(r === 'done' ? T(pic().key) : T('dots.next', { label: names[g.at] }));
    paint();
    if (r === 'done') finish();
  }
  function dotAt(e) {
    var t = document.elementFromPoint(e.clientX, e.clientY);
    return t && t.classList && t.classList.contains('dt-hit') ? +t.dataset.i : -1;
  }
  els.pad.addEventListener('pointerdown', function (e) { var i = dotAt(e); dragging = false; if (i >= 0) { press(i); dragging = true; e.preventDefault(); } });
  // A finger dragged on through the dots joins each as it reaches it; passing over a wrong one on the way says nothing.
  els.pad.addEventListener('pointermove', function (e) { if (dragging && g && !g.over && dotAt(e) === g.at) press(g.at); });
  root.addEventListener('pointerup', function () { dragging = false; });
  root.addEventListener('pointercancel', function () { dragging = false; });

  function finish() {
    if (watch) return;
    state.next = (g.pic + 1) % PICTURES.length; state.done = (state.done || 0) + 1; Play.save(STATE_KEY, state);
    Kid.say(T(pic().key));
    Shell.endSheet({ result: 'win', title: T('dots.itIs', { name: T(pic().key) }), after: END_AFTER_MS, stats: [[T('dots.dots'), Play.num(g.n)], [T('dots.pictures'), Play.num(state.done)]] });
  }
  function start(i) {
    if (Shell.clearRest) Shell.clearRest();
    g = create(i % PICTURES.length); dragging = false;
    build();
    status.say(T('dots.start', { label: names[0] }));
  }
  function begin() { start(state.next || 0); }
  function paintModes() {
    var abc = Kid.ALPHABETS[Kid.lang()], list = KINDS.filter(function (k) { return k !== 'letters' || canLetter(); });
    Kid.modes(els.modes, list.map(function (k) { return [k, ICONS[k].replace('{abc}', abc ? Array.from(abc).slice(0, 3).join('') : ''), T('dots.kind.' + k)]; }), kind(), function (k) {
      if (watch) return;
      state.kind = k; Play.save(STATE_KEY, state); start(g.pic);
    });
  }
  $('dt-new').addEventListener('click', begin);
  if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(function () { paintModes(); if (g) build(); });

  // Watch and learn: the dots are joined a few at a time, each run named by where it starts and ends.
  function watchStep(mine) {
    if (watch !== mine) return;
    if (g.over) { mine.finish(T('dots.watch.done', { name: T(pic().key) })); return; }
    var from = g.at, to = Math.min(g.n, from + WATCH_RUN);
    mine.offer(T(from === 0 ? 'dots.watch.first' : to === g.n ? 'dots.watch.last' : 'dots.watch.join', { from: names[from], to: names[to - 1], prev: names[Math.max(0, from - 1)] }), function () {
      if (watch !== mine) return;
      for (var i = from; i < to; i++) press(i, mine);
      watchStep(mine);
    });
  }
  Shell.game({
    inProgress: function () { return !!g && !g.over && g.at > 0; },
    stats: function () { return state.done ? [[T('dots.pictures'), Play.num(state.done)]] : []; },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = g; watch = ctl;
        g = create(2); build();
        ctl.say(T('dots.watch.intro')); watchStep(ctl);
      },
      stop: function (kindOf) {
        watch = null;
        if (kindOf === 'takeover') { parked = null; if (g.over) begin(); else status.say(T('dots.next', { label: names[g.at] })); return; }
        if (parked) { g = parked; parked = null; build(); }
      }
    }
  });

  // Leaving and coming back keeps the picture and how far it is joined.
  function kept() { return watch || !g || g.over || !g.at ? null : { pic: g.pic, at: g.at, kind: kind() }; }
  function takeUp(d) {
    if (!d || !PICTURES[d.pic] || KINDS.indexOf(d.kind) < 0 || !(d.at > 0) || d.at >= PICTURES[d.pic].pts.length) return false;
    state.kind = d.kind; paintModes();
    start(d.pic); g.at = d.at;
    paint(); status.say(T('dots.next', { label: names[g.at] }));
    return true;
  }
  paintModes();
  begin();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__dots = { get g() { return g; }, PICTURES: PICTURES };
})(typeof globalThis !== 'undefined' ? globalThis : this);
