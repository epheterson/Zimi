/* ZimiGames: Coloring book. Our own code and our own pictures (colorpics.js), GPL-3.0. No network, no fonts, no modules.
   The page opens on the shelves. A picture is one svg: Fill colors the part under the tap, Draw adds a crayon line, and both
   go on one Undo stack. Leaving a picture keeps it in My pictures, so nothing a child made is ever lost. */
(function (root) {
  'use strict';

  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Pics = root.ZimiColorPics, Shell = root.ZimiShell, doc = root.document;
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var SETTINGS_KEY = 'zimi.games.coloring.settings';
  var MAX_STROKES = 300, MAX_POINTS = 500, MAX_UNDO = 400;
  var MIN_STEP = 0.7;                      // a crayon point is kept once the finger has moved this far, in the picture's 100 box
  var FILL_HZ = 330, FILL_HZ_STEP = 36, TONE_MS = 90, DONE_NOTES = [523, 659, 784], DONE_NOTE_MS = 130;
  var HOLLOW_FROM = 6;                     // the six marks come round twice: filled for the first six crayons, hollow for the rest
  var DARK_MARK_ABOVE = 150;               // a crayon lighter than this gets a dark mark, a darker one a white mark
  var DEMO = { pic: 'fish', fills: [[5, 1], [3, 0], [0, 5], [1, 2], [2, 3]], line: [7, 'M18 12L26 7L34 12L42 7L50 12'] };
  var ICONS = {
    fill: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M10 3 3.5 9.5a2 2 0 0 0 0 2.8l5.2 5.2a2 2 0 0 0 2.8 0L18 11Z"/><path d="M4 11h13"/><path d="M20 15s-1.8 2.4-1.8 3.6a1.8 1.8 0 0 0 3.6 0C21.8 17.4 20 15 20 15Z" fill="currentColor"/></svg>',
    draw: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M4 20l1.2-4.8L16 4.4a2 2 0 0 1 2.8 0l.8.8a2 2 0 0 1 0 2.8L8.8 18.8Z"/><path d="M14 6.4 17.6 10"/></svg>',
    book: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M12 6.5C10 5 7 4.5 3.5 5v13c3.5-.5 6.5 0 8.5 1.5 2-1.5 5-2 8.5-1.5V5C17 4.5 14 5 12 6.5Zm0 0v13"/></svg>',
    bin: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13M10 11v5M14 11v5"/></svg>',
    done: '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"><path d="M5 12.5 10 17.5 19 7"/></svg>',
    blank: '<svg class="cp-pic" viewBox="0 0 100 100" aria-hidden="true"><rect width="100" height="100" fill="#ffffff"/><path d="M14 78C24 52 34 84 44 62S58 52 62 50" fill="none" stroke="#ef8a17" stroke-width="6" stroke-linecap="round"/><g transform="rotate(40 70 40)"><rect x="63" y="12" width="14" height="40" rx="2" fill="#ef8a17" stroke="#26241f" stroke-width="1.6"/><path d="M63 52L70 66L77 52Z" fill="#ef8a17" stroke="#26241f" stroke-width="1.6" stroke-linejoin="round"/><rect x="63" y="22" width="14" height="16" fill="#ffffff" stroke="#26241f" stroke-width="1.6"/></g></svg>'
  };
  Play.applyTheme();

  var els = { msg: $('cb-msg'), book: $('cb-book'), page: $('cb-page'), paper: $('cb-paper'), tools: $('cb-tools'), palette: $('cb-palette'),
    undo: $('cb-undo'), nu: $('cb-new'), toBook: $('cb-book-btn'), del: $('cb-delete'), done: $('cb-done') };
  var status = Play.status(els.msg);
  var settings = Play.load(SETTINGS_KEY, { color: 0, tool: 'fill' });
  if (!Pics.PALETTE[settings.color]) settings.color = 0;
  // page: the picture on the paper { pic, fills, strokes, undo, from (its place in My pictures), dirty }; null on the shelves
  var page = null, svg = null, parts = [], strokesG = null, ringG = null, at = 0, pen = null;
  var watch = null, parked = null;         // Watch and learn: the demo's control, and the player's own picture set aside
  var toolBtns = {}, swatches = [];

  function picName(id) { return T(id === 'blank' ? 'colorpics.blank' : 'colorpics.pic.' + id); }
  function colorName(i) { return T('colorpics.color.' + Pics.PALETTE[i].key); }
  function saveSettings() { if (!watch) Play.save(SETTINGS_KEY, settings); }
  function sayTool() { status.say(T(settings.tool === 'fill' ? 'coloring.say.fill' : 'coloring.say.draw', { color: colorName(settings.color) })); }

  // ── the shelves ──
  function shelf(key) {
    var h2 = doc.createElement('h2'), host = doc.createElement('div');
    h2.className = 'cb-shelf'; h2.textContent = T(key);
    els.book.appendChild(h2); els.book.appendChild(host);
    return host;
  }
  function paintBook() {
    var mine = Pics.gallery.load();
    els.book.textContent = '';
    // My pictures is always there: its first page is the blank one, then everything the player has kept.
    Pics.grid(shelf('colorpics.mine'), [{ label: picName('blank'), html: ICONS.blank, value: null }].concat(mine.map(function (g, i) {
      return { label: T('coloring.mineN', { n: i + 1, name: picName(g.pic) }), html: Pics.svg(Pics.byId[g.pic], g.fills, g.strokes), value: g };
    })), function (g) { if (g) open(g.pic, g); else open('blank'); });
    Pics.SETS.forEach(function (set) {
      var items = Pics.PICS.filter(function (p) { return p.set === set; }).map(function (p) { return { label: picName(p.id), html: Pics.svg(p, Pics.empty(p)), value: p.id }; });
      Pics.grid(shelf('colorpics.set.' + set), items, function (id) { open(id); });
    });
  }
  function showBook() {
    page = null; pen = null;
    els.page.hidden = true; els.book.hidden = false; els.undo.disabled = true; els.undo.hidden = true;   // nothing to undo on the shelves
    paintBook();
    status.say(T('coloring.say.pick'));
  }

  // ── a picture on the paper ──
  function freshPage(id, kept) {
    var pic = Pics.byId[id];
    return { pic: id, fills: kept ? kept.fills.slice() : Pics.empty(pic), strokes: kept ? (kept.strokes || []).map(function (s) { return [s[0], s[1]]; }) : [],
      undo: [], from: kept ? kept.id : null, dirty: false };
  }
  function open(id, kept) {
    if (watch) return;
    Shell.clearRest();
    page = freshPage(id, kept);
    setTool(id === 'blank' ? 'draw' : 'fill');   // a line picture opens ready to fill, a blank page ready to draw
    showPage();
  }
  function showPage() {
    els.book.hidden = true; els.page.hidden = false; els.undo.hidden = false;
    build(); sayTool();
    root.scrollTo(0, 0);
  }
  function partLabel(i) {
    var c = page.fills[i];
    return T(c < 0 ? 'coloring.part.none' : 'coloring.part', { n: i + 1, total: parts.length, color: c < 0 ? '' : colorName(c) });
  }
  function build() {
    var pic = Pics.byId[page.pic];
    els.paper.innerHTML = '<svg class="cp-pic" viewBox="0 0 ' + Pics.BOX + ' ' + Pics.BOX + '" role="group">' + Pics.layers(pic, page.fills, page.strokes) + '<g class="cb-rings"></g></svg>';
    svg = els.paper.firstChild; strokesG = svg.querySelector('.cp-strokes'); ringG = svg.querySelector('.cb-rings');
    svg.setAttribute('aria-label', T('coloring.picture', { name: picName(page.pic) }));
    parts = Array.prototype.slice.call(svg.querySelectorAll('[data-part]'));
    at = 0;
    parts.forEach(function (p, i) {
      p.setAttribute('role', 'button'); p.setAttribute('aria-label', partLabel(i));
      p.addEventListener('focus', function () { at = i; ring(i, false); });
      p.addEventListener('blur', function () { if (!watch) ring(-1); });
    });
    svg.addEventListener('click', function (e) {
      var p = e.target.closest ? e.target.closest('[data-part]') : null;
      if (p && settings.tool === 'fill') fillPart(Number(p.getAttribute('data-part')));
    });
    root.ZimiUtil.gridRove(svg, parts, parts.length);
    svg.addEventListener('keydown', onKey);
    svg.addEventListener('pointerdown', penDown);
    svg.addEventListener('pointermove', penMove);
    svg.addEventListener('pointerup', penUp);
    svg.addEventListener('pointercancel', penUp);
    paint();
  }
  // A dashed ring round part i (none for -1): where the keys are, or, blinking, what a demo fills next.
  function ring(i, blink) {
    if (!ringG) return;
    ringG.textContent = '';
    if (i < 0 || !parts[i]) return;
    var copy = parts[i].cloneNode(false);
    ['data-part', 'role', 'tabindex', 'aria-label', 'fill'].forEach(function (a) { copy.removeAttribute(a); });
    copy.setAttribute('class', 'cb-ring' + (blink ? ' cb-blink' : ''));
    ringG.appendChild(copy);
  }
  function paint() {
    els.paper.dataset.tool = settings.tool;
    els.undo.disabled = !page || !page.undo.length || !!watch;
    els.done.disabled = !page || !!watch || (!page.dirty && !page.from);
    els.del.hidden = !page || !page.from || !!watch;
    Object.keys(toolBtns).forEach(function (k) { toolBtns[k].setAttribute('aria-pressed', String(k === settings.tool)); });
    swatches.forEach(function (b, i) { b.setAttribute('aria-pressed', String(i === settings.color)); });
  }
  function remember(step) { page.undo.push(step); if (page.undo.length > MAX_UNDO) page.undo.shift(); page.dirty = true; }

  function fillPart(i, own) {
    if (!page || (watch && own !== watch) || !parts[i]) return;
    var was = page.fills[i];
    if (was === settings.color) return;
    page.fills[i] = settings.color;
    parts[i].setAttribute('fill', Pics.hex(settings.color)); parts[i].setAttribute('aria-label', partLabel(i));
    remember({ part: i, was: was });
    Play.tone(FILL_HZ + settings.color * FILL_HZ_STEP, TONE_MS);
    paint();
  }
  function addStroke(color, d) {
    page.strokes.push([color, d]);
    remember({ stroke: true });
  }
  function undo() {
    if (!page || watch || !page.undo.length) return;
    var step = page.undo.pop();
    if (step.stroke) { page.strokes.pop(); if (strokesG.lastChild) strokesG.removeChild(strokesG.lastChild); }
    else { page.fills[step.part] = step.was; parts[step.part].setAttribute('fill', Pics.hex(step.was)); parts[step.part].setAttribute('aria-label', partLabel(step.part)); }
    paint();
  }

  // The keys: one tab stop on the picture, the left and right arrows walk its parts back to front (ZimiUtil.gridRove, the parts
  // as one row), Enter or Space fills the one they are on.
  function onKey(e) {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fillPart(at); }
  }

  // The crayon: a finger or a mouse held down draws one line, kept as points in the picture's own box.
  function penPoint(e) {
    var r = svg.getBoundingClientRect(), clamp = root.ZimiUtil.clamp;
    return [Math.round(clamp((e.clientX - r.left) / r.width * Pics.BOX, 0, Pics.BOX) * 10) / 10, Math.round(clamp((e.clientY - r.top) / r.height * Pics.BOX, 0, Pics.BOX) * 10) / 10];
  }
  function penPath(pts) { return pts.map(function (p, i) { return (i ? 'L' : 'M') + p[0] + ' ' + p[1]; }).join('') + (pts.length === 1 ? 'L' + pts[0][0] + ' ' + pts[0][1] : ''); }
  function penDown(e) {
    if (settings.tool !== 'draw' || watch || e.button || !page || page.strokes.length >= MAX_STROKES) return;
    e.preventDefault();
    var el = doc.createElementNS(SVG_NS, 'path');
    pen = { pts: [penPoint(e)], el: el, id: e.pointerId };
    el.setAttribute('stroke', Pics.hex(settings.color)); el.setAttribute('d', penPath(pen.pts));
    strokesG.appendChild(el);
    try { svg.setPointerCapture(e.pointerId); } catch (err) { /* the line still follows while the finger stays on the paper */ }
  }
  function penMove(e) {
    if (!pen || e.pointerId !== pen.id || pen.pts.length >= MAX_POINTS) return;
    var p = penPoint(e), last = pen.pts[pen.pts.length - 1];
    if (Math.abs(p[0] - last[0]) < MIN_STEP && Math.abs(p[1] - last[1]) < MIN_STEP) return;
    pen.pts.push(p); pen.el.setAttribute('d', penPath(pen.pts));
  }
  function penUp(e) {
    if (!pen || e.pointerId !== pen.id) return;
    addStroke(settings.color, penPath(pen.pts));
    pen = null; paint();
  }

  // ── keeping ──
  // Put the picture in My pictures (a new one first, an old one in its own place).
  function keep(pg) {
    var list = Pics.gallery.load(), entry = { id: pg.from || Date.now().toString(36), pic: pg.pic, fills: pg.fills, strokes: pg.strokes }, k = -1;
    list.forEach(function (g, i) { if (g.id === entry.id) k = i; });
    if (k >= 0) list[k] = entry; else list.unshift(entry);
    Pics.gallery.save(list);
    pg.from = entry.id; pg.dirty = false;
  }
  function leave() {
    if (watch) return;
    if (page && page.dirty) keep(page);
    showBook();
  }
  function done() {
    if (!page || watch) return;
    keep(page);
    Shell.notes(DONE_NOTES, DONE_NOTE_MS, undefined, DONE_NOTE_MS);
    showBook();
    status.say(T('coloring.say.saved'));
    Shell.endSheet({ title: T('coloring.saved'), result: 'over', onNew: Shell.clearRest });
  }
  function remove() {
    if (!page || !page.from || watch) return;
    var id = page.from;
    Shell.sheet({ title: T('coloring.delete.title'), text: T('coloring.delete.text'), actions: [{ label: T('shell.cancel') },
      { label: T('coloring.delete'), primary: true, onclick: function () { Pics.gallery.save(Pics.gallery.load().filter(function (g) { return g.id !== id; })); showBook(); } }] });
  }

  // ── the tools and the crayons ──
  function setTool(tool) { settings.tool = tool; saveSettings(); paint(); }
  function setColor(i) { settings.color = i; saveSettings(); paint(); }
  function markSvg(i) {
    var p = Pics.PALETTE[i].hex, lum = 0.299 * parseInt(p.substr(1, 2), 16) + 0.587 * parseInt(p.substr(3, 2), 16) + 0.114 * parseInt(p.substr(5, 2), 16);
    var ink = lum > DARK_MARK_ABOVE ? '#26241f' : '#ffffff', hollow = i >= HOLLOW_FROM;
    return '<svg viewBox="0 0 24 24" aria-hidden="true" fill="' + (hollow ? 'none' : ink) + '" stroke="' + ink + '" stroke-width="' + (hollow ? 2.4 : 1) + '" stroke-linejoin="round">' + Play.SYMBOL_PATHS[i % Play.SYMBOL_COUNT] + '</svg>';
  }
  ['fill', 'draw'].forEach(function (tool) {
    var b = doc.createElement('button');
    b.type = 'button'; b.innerHTML = ICONS[tool]; b.setAttribute('aria-label', T('coloring.tool.' + tool));
    b.addEventListener('click', function () { if (watch) return; setTool(tool); sayTool(); });
    els.tools.appendChild(b); toolBtns[tool] = b;
  });
  Pics.PALETTE.forEach(function (c, i) {
    var b = doc.createElement('button');
    b.type = 'button'; b.className = 'cb-swatch'; b.style.setProperty('--swatch', c.hex); b.innerHTML = markSvg(i);
    b.addEventListener('click', function () { if (watch) return; setColor(i); Play.tone(FILL_HZ + i * FILL_HZ_STEP, TONE_MS); sayTool(); });
    els.palette.appendChild(b); swatches.push(b);
  });
  els.toBook.innerHTML = ICONS.book; els.del.innerHTML = ICONS.bin; els.done.insertAdjacentHTML('afterbegin', ICONS.done);
  // The words can arrive after the first paint (a language other than English): everything this page wrote itself says them again.
  function words() {
    Object.keys(toolBtns).forEach(function (k) { toolBtns[k].setAttribute('aria-label', T('coloring.tool.' + k)); });
    swatches.forEach(function (b, i) { b.setAttribute('aria-label', colorName(i)); b.title = colorName(i); });
    if (!page) { paintBook(); status.say(T('coloring.say.pick')); return; }
    svg.setAttribute('aria-label', T('coloring.picture', { name: picName(page.pic) }));
    parts.forEach(function (p, i) { p.setAttribute('aria-label', partLabel(i)); });
    if (!watch) sayTool();
  }
  if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(function () { root.setTimeout(words, 0); });

  els.undo.addEventListener('click', undo);
  els.nu.addEventListener('click', leave);
  els.toBook.addEventListener('click', leave);
  els.done.addEventListener('click', done);
  els.del.addEventListener('click', remove);
  // The line a finished picture leaves at the foot of the screen goes as soon as the shelves are touched.
  els.book.addEventListener('pointerdown', function () { Shell.clearRest(); });

  // ── Watch and learn: a fish colored one part at a time (the part blinks first), then one crayon line ──
  function watchStep(mine, k) {
    if (watch !== mine) return;
    var f = DEMO.fills[k];
    if (f) {
      ring(f[0], true);
      mine.offer(T('coloring.watch.fill', { color: colorName(f[1]) }), function () {
        if (watch !== mine) return;
        settings.tool = 'fill'; settings.color = f[1]; fillPart(f[0], mine); ring(-1);
        watchStep(mine, k + 1);
      });
    } else if (k === DEMO.fills.length) {
      mine.offer(T('coloring.watch.draw', { color: colorName(DEMO.line[0]) }), function () {
        if (watch !== mine) return;
        settings.tool = 'draw'; settings.color = DEMO.line[0];
        addStroke(DEMO.line[0], DEMO.line[1]); strokesG.insertAdjacentHTML('beforeend', Pics.strokePath(DEMO.line[0], DEMO.line[1]));
        paint(); watchStep(mine, k + 1);
      });
    } else mine.finish(T('coloring.watch.done'));
  }
  Shell.game({
    // Leaving a picture keeps it, so a new game never loses anything and never needs to ask.
    inProgress: function () { return false; },
    stats: function () { return [[T('coloring.stat.kept'), Play.num(Pics.gallery.load().length)]]; },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) {
        parked = { page: page, settings: { color: settings.color, tool: settings.tool } };
        Shell.clearRest();
        watch = ctl; page = freshPage(DEMO.pic); settings.tool = 'fill';
        showPage(); status.say('');   // the demo's own sentences speak while it runs
        ctl.say(T('coloring.watch.intro')); watchStep(ctl, 0);
      },
      // takeover: the demo's fish goes on as the player's; anything else brings back what was on the page
      stop: function (kind) {
        var back = parked;
        watch = null; parked = null; ring(-1);
        if (kind === 'takeover') {
          if (back && back.page && back.page.dirty) keep(back.page);
          page.dirty = true; saveSettings(); paint(); sayTool();
          return;
        }
        if (back) { settings.color = back.settings.color; settings.tool = back.settings.tool; page = back.page; }
        if (page) showPage(); else showBook();
      }
    }
  });

  // Leaving and coming back keeps the picture on the paper, its Undo included.
  function kept() {
    if (watch || !page) return null;
    return { pic: page.pic, fills: page.fills, strokes: page.strokes, undo: page.undo, from: page.from, dirty: page.dirty };
  }
  function takeUp(d) {
    var pic = d && Pics.byId[d.pic];
    if (!pic || !Array.isArray(d.fills) || d.fills.length !== pic.shapes.length || !Array.isArray(d.strokes)) return false;
    page = freshPage(d.pic, { fills: d.fills, strokes: d.strokes, id: d.from || null });
    page.undo = Array.isArray(d.undo) ? d.undo : []; page.dirty = !!d.dirty;
    showPage();
    return true;
  }
  words();
  showBook();
  if (Shell.persist) Shell.persist({ save: kept, load: takeUp });
  root.__coloring = { get page() { return page; }, fillPart: fillPart, open: open };
})(this);
