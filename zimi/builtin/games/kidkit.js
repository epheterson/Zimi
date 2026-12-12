/* ZimiGames: what the learning games share (Word Search, Guess the Word, Number Games, Letters, Dot to Dot). Our own code, GPL-3.0.
   No network, no modules. The top half is pure (node tests load it); the bottom half needs a page.

     ZimiKid.ALPHABETS                       the letters a keyboard shows, per language (none for hi and zh: they play in whole signs)
     ZimiKid.units(word, lang) -> [..]|null  a word as the pieces a game plays with: folded letters, or written signs where there is no alphabet
     ZimiKid.pool(lang, words) -> [..]       what fills the empty cells of a letter grid
     ZimiKid.pictures()                      every shared picture: { id, key (its name's string id), svg }
     ZimiKid.pictureWords(lang, min, max)    the pictures whose name is one playable word in this language
     ZimiKid.themes(lang) -> { theme: [words] }   the grown-up lists (wordlists.js)
     ZimiKid.ladder(store, key)              a level that climbs after three right in a row and eases after two wrong
     ZimiKid.say(text) -> bool               speaks with the device's own voice when Sound is on and a voice for the language exists
     ZimiKid.choices / modes / dots / svg    the big answer buttons, the picture mode row, the round dots, a picture as an element */
(function (root) {
  'use strict';
  var T = function (k, v) { return root.ZimiText ? root.ZimiText.T(k, v) : k; };

  var LATIN = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  var ALPHABETS = {
    en: LATIN, fr: LATIN, pt: LATIN, es: 'ABCDEFGHIJKLMNÑOPQRSTUVWXYZ', de: LATIN + 'ÄÖÜẞ',
    ru: 'АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ',
    ar: 'ابتثجحخدذرزسشصضطظعغفقكلمنهويء',
    he: 'אבגדהוזחטיכלמנסעפצקרשת'
  };
  // Letters that are written differently but guessed as one: accents, the Arabic hamza seats, the Hebrew final forms.
  var FOLD = {
    ar: { 'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ى': 'ي', 'ة': 'ه', 'ؤ': 'و', 'ئ': 'ي' },
    he: { 'ך': 'כ', 'ם': 'מ', 'ן': 'נ', 'ף': 'פ', 'ץ': 'צ' },
    ru: { 'Ё': 'Е' }, de: { 'ß': 'ẞ' }
  };
  var MARKS = /[̀-֑ͯ-ׇً-ْـ]/g;   // combining accents, Hebrew points, Arabic vowel signs and the stretch
  var KEEP = { es: /Ñ/g, de: /([AOU])̈/g };              // letters of their own that an accent strip would lose
  var KEPT = { es: function () { return 'Ñ'; }, de: function (m, a) { return { A: 'Ä', O: 'Ö', U: 'Ü' }[a]; } };

  function langOf(l) { l = String(l || (root.ZimiText && root.ZimiText.lang) || 'en').slice(0, 2).toLowerCase(); return l; }
  function graphemes(s) {
    if (typeof Intl !== 'undefined' && Intl.Segmenter) return Array.from(new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(s), function (x) { return x.segment; });
    return Array.from(s);
  }
  function units(word, lang) {
    lang = langOf(lang);
    var abc = ALPHABETS[lang], s = String(word || '').trim(), out, i;
    if (!s || /[\s\-‐-―'’.]/.test(s)) return null;   // one word only
    if (!abc) return graphemes(s.normalize('NFC'));
    s = s.replace(/ß/g, 'ẞ').toLocaleUpperCase(lang).replace(/Œ/g, 'OE').replace(/Æ/g, 'AE').normalize('NFD');
    if (KEEP[lang]) s = s.replace(KEEP[lang], KEPT[lang]);
    s = s.replace(MARKS, '').normalize('NFC');
    out = Array.from(s);
    for (i = 0; i < out.length; i++) {
      if (FOLD[lang] && FOLD[lang][out[i]]) out[i] = FOLD[lang][out[i]];
      if (abc.indexOf(out[i]) < 0) return null;
    }
    return out;
  }
  function pool(lang, words) {
    var abc = ALPHABETS[langOf(lang)], seen = {}, out = [];
    if (abc) return Array.from(abc);
    (words || []).forEach(function (w) { (w || []).forEach(function (u) { if (!seen[u]) { seen[u] = 1; out.push(u); } }); });
    return out;
  }

  // The pictures are pictures.js's; their names are the strings Memory and Odd One Out already carry in every language.
  var MEMORY_SETS = { animals: 1, shapes: 1 };
  function pictures() {
    var sets = (root.ZimiPictures && root.ZimiPictures.sets) || {}, out = [];
    Object.keys(sets).forEach(function (k) {
      sets[k].pics.forEach(function (p) {
        var id = p[0].toLowerCase().replace(/\s+/g, '');
        out.push({ id: id, set: k, key: (MEMORY_SETS[k] ? 'memory.pic.' : 'oddone.pic.') + id, svg: p[1] });
      });
    });
    return out;
  }
  function pictureWords(lang, min, max) {
    var seen = {}, out = [];
    pictures().forEach(function (p) {
      var word = T(p.key), u = units(word, lang), k = u && u.join('');
      if (!u || u.length < (min || 2) || u.length > (max || 9) || seen[k]) return;
      seen[k] = 1;
      out.push({ id: p.id, key: p.key, svg: p.svg, word: word, units: u });
    });
    return out;
  }
  function themes(lang) {
    var all = root.ZimiWords || {}, mine = all[langOf(lang)] || all.en || {}, out = {};
    Object.keys(mine).forEach(function (k) {
      out[k] = mine[k].split(' ').map(function (w) { return { word: w, units: units(w, lang) }; }).filter(function (w) { return w.units && w.units.length > 1; });
    });
    return out;
  }

  // An adaptive level, 1 to `top`: three right answers in a row climb one, two wrong in a row ease one. Kept per key.
  var UP_AFTER = 3, DOWN_AFTER = 2;
  function ladder(state, top) {
    state = state || {};
    state.level = Math.max(1, Math.min(top, state.level || 1)); state.run = state.run || 0;
    return {
      state: state,
      level: function () { return state.level; },
      answer: function (right) {
        if (right) state.run = state.run > 0 ? state.run + 1 : 1; else state.run = state.run < 0 ? state.run - 1 : -1;
        if (state.run >= UP_AFTER && state.level < top) { state.level++; state.run = 0; return 1; }
        if (state.run <= -DOWN_AFTER && state.level > 1) { state.level--; state.run = 0; return -1; }
        return 0;
      }
    };
  }
  // A game's word list by name: the pictures' names, or a theme's; under `minCount` words (a language with few) it falls back to the
  // pictures' shorter names. `max` is the longest word, in units.
  var PICTURES_LIST = 'pictures', PICTURE_MIN_UNITS = 3, FALLBACK_MIN_UNITS = 2;
  function wordsFor(name, max, minCount) {
    var words = name === PICTURES_LIST ? pictureWords(null, PICTURE_MIN_UNITS, max) : (themes()[name] || []);
    return words.length < minCount ? pictureWords(null, FALLBACK_MIN_UNITS, max) : words;
  }
  function pick(arr, rng) { return arr[Math.floor((rng || Math.random)() * arr.length)]; }
  // `n` different wrong answers near `right` (never below `low`), then the right one, shuffled.
  function near(right, n, low, rng) {
    var out = [right], span = Math.max(3, Math.ceil(right * 0.3)), tries = 0, v;
    while (out.length < n + 1 && tries++ < 200) {
      v = right + Math.floor(((rng || Math.random)() * 2 - 1) * span + 0.5);
      if (v >= (low || 0) && out.indexOf(v) < 0) out.push(v);
    }
    for (v = right + 1; out.length < n + 1; v++) if (out.indexOf(v) < 0) out.push(v);
    return root.ZimiUtil ? root.ZimiUtil.shuffle(out, rng || Math.random) : out.sort(function () { return (rng || Math.random)() - 0.5; });
  }

  var Kid = { ALPHABETS: ALPHABETS, lang: langOf, graphemes: graphemes, units: units, pool: pool, pictures: pictures, pictureWords: pictureWords, themes: themes, wordsFor: wordsFor, ladder: ladder, pick: pick, near: near };
  root.ZimiKid = Kid;
  if (typeof module !== 'undefined' && module.exports) module.exports = Kid;
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var SVG_NS = 'http://www.w3.org/2000/svg', SPEAK_RATE = 0.85;

  var el = root.ZimiUtil.el;
  // A 64 x 64 picture as an element; `inner` is the svg's inside.
  Kid.svg = function (inner, cls, box) {
    var s = document.createElementNS(SVG_NS, 'svg');
    s.setAttribute('viewBox', box || '0 0 64 64'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', cls ? 'kid-pic ' + cls : 'kid-pic');
    s.innerHTML = inner;
    return s;
  };
  Kid.el = el;

  // The device's own voice, offline: only when Sound is on and a voice speaks the page's language. Returns whether it spoke.
  Kid.voice = function () {
    var synth = root.speechSynthesis, l = langOf(), list, i;
    if (!synth || typeof root.SpeechSynthesisUtterance !== 'function') return null;
    list = synth.getVoices() || [];
    for (i = 0; i < list.length; i++) if (String(list[i].lang).toLowerCase().indexOf(l) === 0 && list[i].localService !== false) return list[i];
    return null;
  };
  Kid.say = function (text) {
    var v = text && root.ZimiShell && root.ZimiShell.sound() && Kid.voice(), u;
    if (!v) return false;
    try {
      root.ZimiShell.wantPlayback();
      u = new root.SpeechSynthesisUtterance(String(text)); u.voice = v; u.lang = v.lang; u.rate = SPEAK_RATE;
      root.speechSynthesis.cancel(); root.speechSynthesis.speak(u);
    } catch (e) { return false; }
    return true;
  };
  Kid.good = function () { root.ZimiShell.cue('right'); };
  Kid.miss = function () { root.ZimiShell.cue('wrong'); };

  // The big answer buttons. items: [{ value, label (text) | node, name (spoken label) }]. onPick(value, button). Number keys press them.
  // mark(button, right) shows the answer's fate with a sign as well as a colour.
  Kid.choices = function (host, items, onPick) {
    host.textContent = '';
    host.style.setProperty('--n', items.length);
    var buttons = items.map(function (it, i) {
      var b = el('button', 'kid-choice');
      b.type = 'button'; b.dataset.i = i;
      if (it.node) b.appendChild(it.node); else b.appendChild(el('span', 'kid-choice-text', it.label));
      if (it.name) b.setAttribute('aria-label', it.name);
      b.appendChild(el('i', 'kid-sign'));
      b.addEventListener('click', function () { if (b.getAttribute('aria-disabled') !== 'true') onPick(it.value, b); });
      host.appendChild(b);
      return b;
    });
    return buttons;
  };
  Kid.mark = function (button, right) {
    button.dataset.fate = right ? 'right' : 'wrong';
    button.setAttribute('aria-disabled', 'true');
    button.querySelector('.kid-sign').textContent = right ? '✓' : '✕';
  };
  Kid.lock = function (buttons) { buttons.forEach(function (b) { b.setAttribute('aria-disabled', 'true'); }); };
  root.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || !/^[1-9]$/.test(e.key) || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target && e.target.tagName) || '')) return;
    if (document.querySelector('.ar-sheet')) return;
    var b = document.querySelectorAll('.kid-choices .kid-choice')[+e.key - 1];
    if (b) { e.preventDefault(); b.click(); }
  });

  // The row of picture buttons that picks what to play: [[id, svg inner, name]]. One is pressed.
  Kid.modes = function (host, list, current, onPick) {
    host.textContent = '';
    host.setAttribute('role', 'group');
    list.forEach(function (m) {
      var b = el('button', 'kid-mode');
      b.type = 'button'; b.setAttribute('aria-label', m[2]); b.title = m[2]; b.setAttribute('aria-pressed', String(m[0] === current));
      b.appendChild(Kid.svg(m[1], 'kid-mode-art', '0 0 48 48'));
      b.addEventListener('click', function () {
        if (b.getAttribute('aria-pressed') === 'true') return;
        Array.prototype.forEach.call(host.children, function (c) { c.setAttribute('aria-pressed', String(c === b)); });
        onPick(m[0]);
      });
      host.appendChild(b);
    });
  };

  // One dot per round: done right (a tick), done wrong (a ring), now, to come.
  Kid.dots = function (host, results, total) {
    host.textContent = '';
    for (var i = 0; i < total; i++) {
      var d = el('i', 'kid-dot');
      d.dataset.s = i < results.length ? (results[i] ? 'right' : 'wrong') : i === results.length ? 'now' : 'todo';
      host.appendChild(d);
    }
  };
  // A row of the same picture n times, in fives so a count can be seen; crossed > 0 strikes the last few out.
  Kid.group = function (svgInner, n, crossed) {
    var g = el('div', 'kid-group');
    g.dataset.n = n > 10 ? 'many' : n > 5 ? 'some' : 'few';
    for (var i = 0; i < n; i++) {
      var c = el('span', 'kid-item');
      c.appendChild(Kid.svg(svgInner));
      if (crossed && i >= n - crossed) c.dataset.gone = 'true';
      g.appendChild(c);
    }
    return g;
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
