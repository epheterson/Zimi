/* ZimiGames: Music pad. Our own code and our own pictures, GPL-3.0. No network, no fonts, no modules, no sound files:
   every note and every animal is made here from oscillators. The tunes are old nursery tunes, long in the public domain.
   The tunes and how one is followed (pure, so node can test them), then the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the notes and the tunes ──────────────────────────────────────────────
  // Eight bars, one octave of C major from middle C. A tune is the bars to play in order, and how many beats each is held.
  var HZ = [261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25];
  var TUNES = {
    twinkle: { bars: [0, 0, 4, 4, 5, 5, 4, 3, 3, 2, 2, 1, 1, 0], beats: [1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, 2] },
    lamb: { bars: [2, 1, 0, 1, 2, 2, 2, 1, 1, 1, 2, 4, 4], beats: [1, 1, 1, 1, 1, 1, 2, 1, 1, 2, 1, 1, 2] },
    buns: { bars: [2, 1, 0, 2, 1, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 1, 0], beats: [2, 2, 4, 2, 2, 4, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 4] },
    bridge: { bars: [4, 5, 4, 3, 2, 3, 4, 1, 2, 3, 2, 3, 4], beats: [1, 1, 1, 1, 1, 1, 2, 1, 1, 2, 1, 1, 2] }
  };
  var TUNE_IDS = Object.keys(TUNES);
  function startFollow(id) { return { id: id, at: 0 }; }
  // The player plays bar i while following: 'next' when it was the right bar, 'done' when it was the last one, 'other' when not
  // (any bar may be played at any time; only the right one moves the tune on).
  function follow(f, i) {
    var bars = TUNES[f.id].bars;
    if (f.at >= bars.length || bars[f.at] !== i) return 'other';
    f.at++;
    return f.at === bars.length ? 'done' : 'next';
  }
  function tuneAfter(id) { return TUNE_IDS[(TUNE_IDS.indexOf(id) + 1) % TUNE_IDS.length]; }

  root.MusicPadEngine = { HZ: HZ, TUNES: TUNES, startFollow: startFollow, follow: follow, tuneAfter: tuneAfter };
  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T, Shell = root.ZimiShell;
  var TAPE_KEY = 'zimi.games.musicpad.tape', PLAYED_KEY = 'zimi.games.musicpad.played';
  var BEAT_MS = 400, NOTE_MS = 800, NOTE_GAIN = 0.22, RING_TIMES = 4, RING_MS = 160, RING_GAIN = 0.03;   // a bar: its note, and a short bright ring two octaves up
  var PRESS_MS = 170, TAPE_MAX_NOTES = 240, TAPE_MAX_MS = 60000, TAPE_TAIL_MS = 500;
  var END_AFTER_MS = 1300, FLOURISH = [0, 2, 4, 7], FLOURISH_GAP_MS = 110, DEMO_GAP_MS = 260, DEMO_FOLLOW_NOTES = 3;
  // Two marks more than the six the games share, so each of the eight bars has its own shape as well as its own colour.
  var MARKS = Play.SYMBOL_PATHS.concat(['<path d="M12 20.5C4 14.5 3.5 9 7 7c2.2-1.2 4.2 0 5 2 .8-2 2.8-3.2 5-2 3.5 2 3 7.5-5 13.5z"/>', '<path d="M7.5 4.5h9L21 12l-4.5 7.5h-9L3 12z"/>']);
  // An animal's voice: slides of pitch, each [from Hz, to Hz, ms, starts after ms, wave].
  var WAVE_GAIN = { sine: 0.24, triangle: 0.22, sawtooth: 0.07, square: 0.06 };
  var ANIMALS = [
    { name: 'Cat', voice: [[700, 1000, 180, 0, 'triangle'], [1000, 560, 340, 170, 'triangle']] },
    { name: 'Dog', voice: [[420, 170, 130, 0, 'sawtooth'], [440, 170, 150, 230, 'sawtooth']] },
    { name: 'Bird', voice: [[2600, 3600, 70, 0, 'sine'], [2800, 3900, 70, 120, 'sine'], [2600, 3500, 90, 240, 'sine']] },
    { name: 'Frog', voice: [[160, 110, 90, 0, 'square'], [210, 130, 150, 140, 'square']] },
    { name: 'Bee', voice: [[215, 235, 650, 0, 'sawtooth'], [222, 205, 650, 0, 'sawtooth']] },
    { name: 'Owl', voice: [[430, 380, 220, 0, 'sine'], [410, 370, 160, 330, 'sine'], [410, 330, 420, 540, 'sine']] }
  ];
  var TUNE_ART = {
    twinkle: '<path d="M12 3l2.6 5.7 6.2.7-4.6 4.2 1.3 6.1L12 16.6l-5.5 3.1 1.3-6.1-4.6-4.2 6.2-.7z" fill="currentColor"/>',
    lamb: '<circle cx="7" cy="11.5" r="3.6" fill="currentColor"/><circle cx="11.5" cy="9" r="3.8" fill="currentColor"/><circle cx="11.5" cy="14" r="3.8" fill="currentColor"/><circle cx="15" cy="11.5" r="3.4" fill="currentColor"/><path d="M8.5 17v4M13.5 17v4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M17.6 6.2 22.4 8.2 20.6 13.4 17 12z" fill="currentColor" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><circle class="mp-hole" cx="20" cy="9.4" r="0.9"/>',
    buns: '<path d="M2.5 17.5a9.5 9.5 0 0 1 19 0z" fill="currentColor"/><path class="mp-cut" d="M8.5 10.5l7 6M15.5 10.5l-7 6" stroke-width="1.9" stroke-linecap="round"/><path d="M2 20h20" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    bridge: '<path d="M2 19h20M5 19V5M19 19V5M5 8q7 9 14 0M9 19v-6.5M15 19v-6.5M12 19v-5.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
  };
  Play.applyTheme();
  document.documentElement.setAttribute('data-gs-cues', '');   // the pad is the sound: the shell adds no tick of its own

  var els = { msg: $('mp-msg'), soundOn: $('mp-soundon'), tunes: $('mp-tunes'), dots: $('mp-dots'), bars: $('mp-bars'), animals: $('mp-animals'),
    rec: $('mp-rec'), recText: $('mp-rec-text'), play: $('mp-play'), playText: $('mp-play-text'), nu: $('mp-new') };
  var status = Play.status(els.msg);
  var tape = Play.load(TAPE_KEY, []), played = Play.load(PLAYED_KEY, {});
  var bars = [], animalBtns = [], tuneBtns = {};
  var tune = null, listening = false;        // the tune being followed; while listening the pad plays it through once first
  var recording = false, recordedFrom = 0, playingBack = false, timers = [];
  var watch = null;                           // Watch and learn: the demo's control
  if (!Array.isArray(tape)) tape = [];

  function mark(inner) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + inner + '</svg>'; }
  function button(cls, label, inner) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = cls; b.setAttribute('aria-label', label); b.innerHTML = inner;
    return b;
  }
  function animalArt(name) {
    var pic = root.ZimiPictures.sets.animals.pics.filter(function (p) { return p[0] === name; })[0];
    return '<svg viewBox="0 0 64 64" aria-hidden="true">' + pic[1] + '</svg>';
  }
  function later(fn, ms) { timers.push(Play.later(fn, ms)); }
  function stopTimers() { timers.forEach(function (t) { t.cancel(); }); timers = []; }

  // ── sound ──
  function ring(i) { Play.tone(HZ[i], NOTE_MS, NOTE_GAIN); Play.tone(HZ[i] * RING_TIMES, RING_MS, RING_GAIN); }
  function voice(k) { ANIMALS[k].voice.forEach(function (v) { Shell.glide(v[0], v[1], v[2], WAVE_GAIN[v[4]], v[3], v[4]); }); }
  // Sound may be off (a choice made in Settings): the pad says so with one button that turns it on.
  function soundCheck() { els.soundOn.hidden = Shell.sound(); }
  els.soundOn.addEventListener('click', function () { Shell.settings.set('sound', 'on'); soundCheck(); ring(0); });

  function flash(el) { el.classList.add('on'); setTimeout(function () { el.classList.remove('on'); }, PRESS_MS); }
  // who: 'you' (a finger or a key), or the pad itself playing a tune, the tape or the demo
  function hitBar(i, who) {
    flash(bars[i]); ring(i);
    if (who !== 'you') return;
    keep('n', i);
    if (!tune) return;
    if (listening) { stopTimers(); listening = false; status.say(T('musicpad.follow')); }   // playing along cuts the listening short
    var r = follow(tune, i);
    if (r === 'done') tuneDone(); else paintTune();
  }
  function hitAnimal(k, who) {
    flash(animalBtns[k]); voice(k);
    if (who === 'you') keep('a', k);
  }
  function yours(hit, i) {
    if (watch) return;   // a demo is not played over
    if (playingBack) stopTape();
    soundCheck();
    hit(i, 'you');
  }

  // ── the tape ──
  function keep(kind, i) {
    if (!recording) return;
    var at = Math.round(performance.now() - recordedFrom);
    tape.push([at, kind, i]);
    if (tape.length >= TAPE_MAX_NOTES || at >= TAPE_MAX_MS) stopRecording();
  }
  function paintTape() {
    els.rec.setAttribute('aria-pressed', String(recording));
    els.recText.textContent = T(recording ? 'musicpad.stop' : 'musicpad.record');
    els.play.setAttribute('aria-pressed', String(playingBack));
    els.playText.textContent = T(playingBack ? 'musicpad.stop' : 'musicpad.play');
    els.play.disabled = recording || !tape.length;
  }
  function stopRecording() {
    if (!recording) return;
    recording = false; Play.save(TAPE_KEY, tape); paintTape();
    status.say(tape.length ? T('musicpad.recorded') : T('musicpad.start'));
  }
  function stopTape() {
    if (!playingBack) return;
    playingBack = false; stopTimers(); paintTape(); status.say(T('musicpad.start'));
  }
  function playTape() {
    stopRecording(); leaveTune(); stopTimers();
    if (!tape.length) return;
    playingBack = true; paintTape(); status.say(T('musicpad.playing'));
    tape.forEach(function (ev) { later(function () { (ev[1] === 'n' ? hitBar : hitAnimal)(ev[2], 'tape'); }, ev[0]); });
    later(stopTape, tape[tape.length - 1][0] + TAPE_TAIL_MS);
  }
  els.rec.addEventListener('click', function () {
    if (watch) return;
    if (recording) { stopRecording(); return; }
    stopTape(); soundCheck();
    tape = []; recording = true; recordedFrom = performance.now(); paintTape(); status.say(T('musicpad.recording'));
  });
  els.play.addEventListener('click', function () { if (watch) return; soundCheck(); if (playingBack) stopTape(); else playTape(); });

  // ── a tune to follow ──
  function paintTune() {
    var id = tune && tune.id, next = tune && !listening ? TUNES[id].bars[tune.at] : -1, n = tune ? TUNES[id].bars.length : 0, dots = '';
    TUNE_IDS.forEach(function (k) { tuneBtns[k].setAttribute('aria-pressed', String(k === id)); });
    bars.forEach(function (b, i) { b.classList.toggle('next', i === next); });
    for (var k = 0; k < n; k++) dots += '<i' + (k < tune.at ? ' class="on"' : '') + '></i>';
    els.dots.innerHTML = dots;
  }
  function leaveTune() { tune = null; listening = false; paintTune(); }
  // The pad plays the tune through once, in time, then the bar to play next jumps.
  function startTune(id) {
    stopTape(); stopTimers();
    tune = startFollow(id); listening = true; paintTune();
    status.say(T('musicpad.listen', { tune: T('musicpad.tune.' + id) }));
    var at = BEAT_MS, t = TUNES[id];
    t.bars.forEach(function (bar, k) { later(function () { hitBar(bar, 'pad'); }, at); at += t.beats[k] * BEAT_MS; });
    later(function () { listening = false; paintTune(); status.say(T('musicpad.follow')); }, at);
  }
  function tuneDone() {
    var id = tune.id, n = TUNES[id].bars.length;
    played[id] = (played[id] || 0) + 1; Play.save(PLAYED_KEY, played);
    paintTune();   // every dot is on, no bar is next
    FLOURISH.forEach(function (bar, k) { later(function () { hitBar(bar, 'pad'); }, BEAT_MS + k * FLOURISH_GAP_MS); });
    status.say(T('musicpad.done'));
    Shell.endSheet({ result: 'win', title: T('musicpad.done'), after: END_AFTER_MS, stats: [[T('musicpad.notes'), Play.num(n)]],
      newLabel: T('musicpad.next'), onNew: function () { startTune(tuneAfter(id)); }, onClose: function () { if (tune && tune.id === id) leaveTune(); } });
  }
  function freePlay() { stopRecording(); stopTape(); stopTimers(); leaveTune(); status.say(T('musicpad.start')); }

  // ── build ──
  HZ.forEach(function (hz, i) {
    var b = button('mp-bar', T('musicpad.bar', { n: Play.num(i + 1) }), '<span class="mp-plate">' + mark(MARKS[i]) + '</span>');
    b.style.setProperty('--k', i);
    b.addEventListener('click', function (e) { if (e.detail === 0) yours(hitBar, i); });   // Enter or Space; a finger has already played on the way down
    els.bars.appendChild(b); bars.push(b);
  });
  ANIMALS.forEach(function (a, k) {
    var b = button('mp-animal', T('memory.pic.' + a.name.toLowerCase()), animalArt(a.name));
    b.addEventListener('click', function () { yours(hitAnimal, k); });
    els.animals.appendChild(b); animalBtns.push(b);
  });
  TUNE_IDS.forEach(function (id) {
    var b = button('ar-btn mp-tune', T('musicpad.tune.' + id), mark(TUNE_ART[id]));
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { if (watch) return; soundCheck(); if (tune && tune.id === id) freePlay(); else startTune(id); });
    els.tunes.appendChild(b); tuneBtns[id] = b;
  });
  // A bar sounds the moment a finger lands, and a finger sliding across the bars plays each one it reaches; several fingers play a chord.
  var held = {};
  function barAt(e) {
    var el = document.elementFromPoint(e.clientX, e.clientY), b = el && el.closest ? el.closest('.mp-bar') : null;
    return b ? bars.indexOf(b) : -1;
  }
  function reach(e) {
    var i = barAt(e);
    if (i >= 0 && held[e.pointerId] !== i) { held[e.pointerId] = i; yours(hitBar, i); }
  }
  els.bars.addEventListener('pointerdown', function (e) { if (e.button) return; held[e.pointerId] = -1; reach(e); });
  els.bars.addEventListener('pointermove', function (e) { if (held[e.pointerId] !== undefined) reach(e); });
  function lift(e) {
    if (held[e.pointerId] === undefined) return;
    delete held[e.pointerId];
    Play.tone(HZ[0], 1, 0.0001);   // some phones let sound start only as a finger lifts: an unheard note here wakes it for the next bar
  }
  document.addEventListener('pointerup', lift);
  document.addEventListener('pointercancel', lift);
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector('.ar-sheet:not([hidden])')) return;
    var n = '12345678'.indexOf(e.key);
    if (n >= 0) { e.preventDefault(); yours(hitBar, n); }
    else if (e.key === 'r' || e.key === 'R') els.rec.click();
    else if ((e.key === 'p' || e.key === 'P') && !els.play.disabled) els.play.click();
  });
  els.nu.addEventListener('click', freePlay);
  Play.onHidden(function () { stopRecording(); stopTape(); });

  // Watch and learn: the pad shows each of its parts in turn.
  function scale() { HZ.forEach(function (hz, i) { later(function () { hitBar(i, 'pad'); }, i * DEMO_GAP_MS); }); }
  var DEMO = [
    ['bars', scale],
    ['animals', function () { hitAnimal(0, 'pad'); later(function () { hitAnimal(2, 'pad'); }, BEAT_MS * 2); }],
    ['tune', function () { startTune('buns'); }],
    ['follow', function () {
      tune = startFollow('buns'); listening = false; paintTune();
      TUNES.buns.bars.slice(0, DEMO_FOLLOW_NOTES).forEach(function (bar, k) { later(function () { hitBar(bar, 'pad'); follow(tune, bar); paintTune(); }, (k + 1) * BEAT_MS * 2); });
    }],
    ['record', leaveTune]
  ];
  function watchStep(mine, k) {
    if (watch !== mine) return;
    if (k >= DEMO.length) { mine.finish(T('musicpad.watch.done')); return; }
    mine.offer(T('musicpad.watch.' + DEMO[k][0]), function () {
      if (watch !== mine) return;
      stopTimers(); DEMO[k][1]();
      watchStep(mine, k + 1);
    });
  }
  Shell.game({
    sound: true,
    inProgress: function () { return false; },   // nothing is lost by starting again: the tape is kept until the next recording
    stats: function () {
      return TUNE_IDS.filter(function (id) { return played[id]; }).map(function (id) { return [T('musicpad.tune.' + id), Play.num(played[id])]; });
    },
    watch: {
      script: null, unit: 'step',
      start: function (ctl) { freePlay(); watch = ctl; ctl.say(T('musicpad.watch.intro')); watchStep(ctl, 0); },
      stop: function () { watch = null; freePlay(); }
    }
  });

  paintTape(); paintTune(); soundCheck();
  status.say(T('musicpad.start'));
  root.__musicpad = { get tune() { return tune; }, get tape() { return tape; }, get recording() { return recording; }, get playingBack() { return playingBack; }, get listening() { return listening; } };
})(this);
