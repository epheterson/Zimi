/* ZimiGames: the shell every game shares. Our own code, GPL-3.0. No network, no modules.

   One bar (back, title, one stat, Undo or Pause, Menu) and one Menu sheet with the same rows in every
   game: New game, Settings, How to play, Stats, About this game (Watch and learn and History sit
   before Stats in the games that have them). The rules are docs/design/games.md.

   It loads synchronously in <head> (scripts/games_shell.py writes the tag), so the settings
   are on <html> before the first paint; the bar and the sheet are built when the page is
   ready. A game's own buttons are not rewritten: the shell moves them into the Menu and
   clicks the originals, so every game's own code keeps working as it was.

   A game may tell the shell more (all optional):
     ZimiShell.game({ stats: fn -> text or [text], sound: true, hints: true, inProgress: fn, about: fn -> text,
                      settings: fn -> [nodes] (the game's own rows in Settings, built each time the pane opens; use .gs-row, .gs-seg),
                      menu: fn -> { options: [nodes] }, newGame: fn,
                      moveTimer: true, watch: { script, start(ctl), stop(kind) } })
   and reads the settings with ZimiShell.settings.get('anim'), etc.

   What a game calls (every string goes through T, see text.js):

     ZimiShell.sheet({ title, text, body: [nodes], actions: [{ label, primary, onclick }], onClose })
         One sheet anatomy for every start sheet and dialog: the pebble and the title, one line of text,
         option rows, actions last with the primary last. Focus lands on the sheet itself; Esc closes.
         Use it only when the choice changes the game (players, seats, mode); a game with no real choice
         opens ready to play with one line ("Tap to start"). Returns { el, close }.

     ZimiShell.endSheet({ result: 'win' | 'lose' | 'draw' | 'over', title, name, team, stats: [[label, value]], extra: [nodes under the chips], after, onNew, onClose, newLabel })
         The end of a game, the same in every game. The title is the result ("You win", "You lose", "Draw";
         `name` makes it "Name wins" for games with several people; 'over' is "Game over", for solo score
         games with no win state). At most two stat chips, then Close and New game in amber. It appears
         `after` ms from now (default 600: call it when the last animation ends) and ignores keys for its
         first 600 ms, so a player still pressing Space or Enter cannot dismiss or restart it unseen.
         onNew defaults to the game's own New game; a loss looks like a win. Closing the sheet leaves the result line and a large
         New game over the bottom of the board until a new game starts, so no game is a dead end. `newLabel` (T('shell.nextLevel'))
         names the amber button for a game that goes on to a next level rather than a new game.

     ZimiShell.status(el)            makes el the game's one status line (role=status, aria-live=polite);
                                     returns { say(text), reason(text, ms) } where reason shows for 2 s,
                                     then goes back to the line before it.
     ZimiShell.shake(el)             the illegal-move shake (120 ms; an outline flash under reduced motion).
     ZimiShell.reducedMotion()       the one answer: Animation is Off, which is the default where the device asks for less motion and gives way to a choice.
     ZimiShell.settings, .anim(), .ms(n), .sound(), .stripClock(text)   as before.

     ZimiShell.persist({ save, load, started })
         (`started(data)`, optional: false when the kept state is only a board that was dealt, so the splash offers New game, not Resume.
         A game that keeps its own state outside persist says so with ZimiShell.game({ resumable: fn }).)
         Never lose a game: leaving a game and coming back puts the same position on the screen. `save()` returns
         the game's state as plain JSON (null when there is nothing worth keeping: no move made yet). The shell
         calls it when the page is hidden or closed and shortly after every tap or key, and keeps the result in
         localStorage under the page's name. `load(data)` is called at once if something is kept; return false (or
         throw) when it no longer fits and the shell forgets it. A game that builds its own state first can
         skip `load` and ask ZimiShell.saved() for the data instead. A finished game is saved as finished (so
         it comes back to its end sheet). Only an explicit New game or a puzzle's day rolling over discards a
         save: the game then returns null from save(), or calls ZimiShell.forget(). A kept save is never written over or
         removed until the game has read it (ZimiShell.saved()) or forgotten it, so a library game that reads it once the
         library answers loses nothing to a tap or a pagehide before then. Arcade games restore paused.
     ZimiShell.saved()  the kept data or null.   ZimiShell.saveNow()  save right now.   ZimiShell.forget()  discard.

   Where a game overrides a shared rule it says why in a comment where it happens. */
(function (root) {
  'use strict';
  // FNV-1a over UTF-8: ZimiGames' one hash (ZimiShell.hash), for the day's seeds and picks; zimi/gamelinks.py _fnv1a is the same in
  // Python (a test holds them together). A seed is a promise to everyone who played that day: never change it.
  function fnv1a(text) {
    var bytes = unescape(encodeURIComponent(String(text))), hash = 0x811c9dc5;
    for (var i = 0; i < bytes.length; i++) { hash ^= bytes.charCodeAt(i); hash = Math.imul(hash, 0x01000193) >>> 0; }
    return hash >>> 0;
  }
  // ── Rooms: one definition each ─────────────────────────────────────────────────────────────────────────────────────────────
  // A room is a place with its own light: a filter over what games.json says of a game (shelf.js reads it), a name (shelf.room.<id>),
  // and two token sets, light and dark, that replace the shared custom properties while the room is on. Nothing else changes per room:
  // no game's CSS names a room. ground..ink3, accent and the table are what the neutrals and the felt of a card table already are;
  // glow, lift and texture are the shelf's own light (games.css); wood is the shelf's table. tests/test_games_rooms_theme.py holds
  // every text pair here to WCAG AA.
  var GRAIN = 'url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'160\' height=\'160\'%3E%3Cfilter id=\'n\'%3E%3CfeTurbulence type=\'fractalNoise\' baseFrequency=\'.9\' numOctaves=\'2\' stitchTiles=\'stitch\'/%3E%3CfeColorMatrix values=\'0 0 0 0 .45 0 0 0 0 .38 0 0 0 0 .25 0 0 0 .09 0\'/%3E%3C/filter%3E%3Crect width=\'160\' height=\'160\' filter=\'url(%23n)\'/%3E%3C/svg%3E")';
  function policyOf(room, key) { return room && room.policy ? room.policy[key] : undefined; }
  var ROOMS = [
    { id: 'all', key: 'shelf.room.all', filter: null, tokens: null },
    // policy: what the room decides for the games opened from it, read through Shell.policy(key). level and sound are where a game starts
    // (a default, never a lock: a choice made in the game stands for that game); layout: 'grid' shows the room as one grid of big tiles
    // (shelf.js shows one grid and a held control to leave; a game's Menu drops Stats, History and About).
    { id: 'night', key: 'shelf.room.night', filter: { minPlayers: 3 }, favorites: ['hearts.html', 'holdem.html', 'bridge.html', 'spades.html', 'dominoes.html', 'yacht.html', 'ludo.html', 'mahjong4.html'], tokens: {
      light: { ground: '#f8e3c1', surface: '#ffedcb', surface2: '#fff4d2', line: '#d5c1a0', strong: '#87714b', ink: '#2c1302', ink2: '#634632', ink3: '#715440', accent: '#983e1b', accentInk: '#ffffff', table: '#682229', tableDeep: '#520c17', wood: '#8a5a33', woodDark: '#5e3a1e', glow: 'radial-gradient(75% 55% at 50% -10%, rgba(255,196,100,.55), rgba(255,196,100,.14) 55%, transparent 76%)', lift: '0 10px 20px -12px rgba(80,40,0,.5)', texture: 'none' },
      dark: { ground: '#180b03', surface: '#211409', surface2: '#2b1d12', line: '#392a1f', strong: '#887363', ink: '#f8e9d2', ink2: '#bdaf99', ink3: '#a49680', accent: '#eeb154', accentInk: '#0a0a0c', table: '#430610', tableDeep: '#2f0003', wood: '#5a3a26', woodDark: '#38220f', glow: 'radial-gradient(75% 55% at 50% -10%, rgba(255,184,92,.28), rgba(255,160,60,.07) 55%, transparent 76%)', lift: 'inset 0 1px 0 rgba(255,225,170,.13), 0 12px 22px -10px rgba(0,0,0,.7)', texture: 'none' }
    } },
    { id: 'solo', key: 'shelf.room.solo', filter: { maxPlayers: 1, notKind: 'arcade' }, favorites: ['solitaire.html', 'sudoku.html', 'minesweeper.html', '2048.html', 'mahjong.html', 'freecell.html'], tokens: {
      light: { ground: '#e9e8df', surface: '#f0efe6', surface2: '#f5f4eb', line: '#cfcec5', strong: '#76756b', ink: '#363631', ink2: '#595853', ink3: '#64635e', accent: '#2c6454', accentInk: '#ffffff', table: '#23504e', tableDeep: '#0d3d3b', wood: '#cdbf9d', woodDark: '#b5a581', glow: 'radial-gradient(80% 45% at 50% 0%, rgba(255,255,255,.45), transparent 72%)', lift: 'none', texture: 'repeating-linear-gradient(0deg, rgba(60,50,20,.035) 0 1px, transparent 1px 3px), repeating-linear-gradient(90deg, rgba(60,50,20,.028) 0 1px, transparent 1px 3px)' },
      dark: { ground: '#0f1516', surface: '#161d1e', surface2: '#1d2425', line: '#282f31', strong: '#70797b', ink: '#cacbc6', ink2: '#9e9f9a', ink3: '#8b8d88', accent: '#8ebea8', accentInk: '#0a0a0c', table: '#022d2b', tableDeep: '#001c1b', wood: '#44504f', woodDark: '#2e3837', glow: 'radial-gradient(80% 45% at 50% 0%, rgba(255,255,255,.045), transparent 72%)', lift: 'none', texture: 'repeating-linear-gradient(0deg, rgba(255,255,255,.022) 0 1px, transparent 1px 3px), repeating-linear-gradient(90deg, rgba(255,255,255,.018) 0 1px, transparent 1px 3px)' }
    } },
    { id: 'arcade', key: 'shelf.room.arcade', filter: { kind: 'arcade' }, favorites: ['snake.html', 'stacker.html', 'pinball.html', 'bricks.html', 'paddles.html', 'rocks.html', 'hopper.html', 'muncher.html'], tokens: {
      light: { ground: '#efeafa', surface: '#f9f4ff', surface2: '#fef9ff', line: '#d6d1e1', strong: '#777182', ink: '#1c152f', ink2: '#4f4866', ink3: '#5d5574', accent: '#b01474', accentInk: '#ffffff', table: '#462e69', tableDeep: '#341b55', wood: '#5b3f8f', woodDark: '#3d2766', glow: 'radial-gradient(60% 40% at 6% -4%, rgba(210,40,150,.15), transparent 70%), radial-gradient(55% 38% at 100% 0%, rgba(40,160,220,.13), transparent 70%)', lift: '0 2px 0 var(--accent-line)', texture: 'none' },
      dark: { ground: '#060212', surface: '#0e081b', surface2: '#171226', line: '#2a253b', strong: '#797291', ink: '#ede8f7', ink2: '#b3aebc', ink3: '#9a96a3', accent: '#4ae9f9', accentInk: '#0a0a0c', table: '#271143', tableDeep: '#17002f', wood: '#2f1d58', woodDark: '#190e36', glow: 'radial-gradient(60% 40% at 6% -4%, rgba(255,40,160,.26), transparent 70%), radial-gradient(55% 38% at 100% 0%, rgba(40,230,250,.17), transparent 70%)', lift: '0 0 0 1px rgba(74,233,249,.2), 0 0 20px -2px rgba(74,233,249,.24)', texture: 'none' }
    } },
    { id: 'kids', key: 'shelf.room.kids', policy: { level: 'easy', sound: 'on', layout: 'grid' }, filter: { kind: 'kids', also: ['fourinarow.html', 'dotsandboxes.html', 'crazyeights.html', 'higherlower.html', 'jigsaw.html', 'ludo.html', 'war.html', 'wordsearch.html', 'guessword.html', 'pictureslide.html'] }, favorites: ['fourinarow.html', 'memory.html', 'noughts.html', 'snakesandladders.html', 'ludo.html', 'dotsandboxes.html', 'crazyeights.html', 'jigsaw.html'], tokens: {
      light: { ground: '#faefd6', surface: '#fff6dd', surface2: '#fffce2', line: '#ded3bb', strong: '#7f7358', ink: '#191731', ink2: '#4a4968', ink3: '#585776', accent: '#b12d26', accentInk: '#ffffff', table: '#214f7c', tableDeep: '#0b3c67', wood: '#e3bf86', woodDark: '#c79b57', glow: 'radial-gradient(50% 35% at 12% 0%, rgba(255,205,60,.34), transparent 70%), radial-gradient(45% 30% at 96% 6%, rgba(110,180,255,.26), transparent 70%)', lift: '2px 2px 0 var(--line-strong)', texture: GRAIN },
      dark: { ground: '#17112a', surface: '#221d37', surface2: '#2c2642', line: '#3b3653', strong: '#787198', ink: '#f1ebd5', ink2: '#b7b19c', ink3: '#9e9884', accent: '#f9d544', accentInk: '#0a0a0c', table: '#002a4e', tableDeep: '#00183b', wood: '#7a5c36', woodDark: '#553d22', glow: 'radial-gradient(50% 35% at 12% 0%, rgba(255,214,70,.15), transparent 70%), radial-gradient(45% 30% at 96% 6%, rgba(140,120,255,.22), transparent 70%)', lift: '2px 2px 0 rgba(0,0,0,.45)', texture: GRAIN }
    } },
  ];
  // Node (the tests, recent.js and librarykit.js there) asks for the hash and the rooms.
  if (!root.document && typeof module !== 'undefined' && module.exports) { module.exports = { hash: fnv1a, rooms: ROOMS }; return; }
  var d = root.document;
  // ZimiText first (text.js beside this file): it must exist before anything below draws a string. A page
  // that did not load it writes the tag here, synchronously, so the strings are ready before the first paint.
  if (!root.ZimiText && d && d.currentScript && d.currentScript.src && d.readyState === 'loading') {
    d.write('<script src="' + d.currentScript.src.replace(/shell\.js(\?.*)?$/, 'text.js') + '"><\/script>');
  }
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  // The folder this file is in: a page one level down (puzzles/<name>.html) finds games.json and its manual from here, not from itself.
  var HOME = d && d.currentScript && d.currentScript.src ? d.currentScript.src.replace(/shell\.js(\?.*)?$/, '') : '';

  // ── a failure to start is never silent ──
  // A script that did not load, or threw while the page was starting (a kept old file beside a new one, a failed
  // fetch), left a blank page. It now says so, with a Reload. Plain English on purpose: the strings (text.js) may be
  // the very file that failed. Errors later in play are the game's own and are not announced here.
  var START_GRACE_MS = 2500;
  var starting = true, failed = false, lastWhy = '';
  // The banner tells the server too, so a failure seen on someone's phone shows in Zimi's log with its cause.
  // Under Kiwix or any other reader the endpoint is not there and the request just fails.
  function reportStart(outcome) {
    try {
      root.fetch('/games/start-error', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ page: root.location.pathname, why: lastWhy, outcome: outcome }) }).catch(function () {});
    } catch (x) {}
  }
  // The banner speaks the player's language when the strings loaded (text.js is rarely the file that failed); plain English only if not.
  function bannerText(key, english) { return root.ZimiText && root.ZimiText.has && root.ZimiText.has(key) ? T(key) : english; }
  function failedToStart(late) {
    if (failed || (!starting && !late) || !d) return;
    failed = true;
    function paint() {
      var box = d.createElement('div');
      box.className = 'gs-start-alert';
      box.setAttribute('role', 'alert');
      box.dir = (d.documentElement && d.documentElement.dir) || 'ltr';
      box.style.cssText = 'position:fixed;left:12px;right:12px;top:12px;z-index:2147483647;padding:14px 16px;border-radius:12px;background:#fff;color:#1b2233;border:2px solid #c62828;font:600 16px/1.35 system-ui,sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.3);display:flex;gap:12px;align-items:center;justify-content:space-between';
      var msg = d.createElement('span'); msg.textContent = bannerText('shell.failedStart', 'This game failed to start.');
      var btn = d.createElement('button'); btn.type = 'button'; btn.textContent = bannerText('shell.reload', 'Reload');
      btn.style.cssText = 'font:inherit;padding:8px 16px;border-radius:8px;border:0;background:#d97706;color:#fff;cursor:pointer';
      btn.addEventListener('click', function () { root.location.reload(); });
      box.appendChild(msg); box.appendChild(btn);
      (d.body || d.documentElement).appendChild(box);
      reportStart('banner');
      // A slow start (a puzzle's wasm still on its way over the internet) can draw after the grace: the banner then
      // covers a working game, so it watches for a while and steps down once the game is on screen.
      var looks = 0, watch = root.setInterval(function () {
        if (!nothingDrawn()) { box.remove(); root.clearInterval(watch); reportStart('drew ' + (looks + 1) + ' s after the banner'); }
        else if (++looks >= LATE_DRAW_LOOKS) root.clearInterval(watch);
      }, LATE_DRAW_EVERY_MS);
    }
    if (d.body) paint(); else d.addEventListener('DOMContentLoaded', paint);
  }
  // A thrown error only counts when the game then has nothing on screen: an error from a later corner of a game
  // that did start (a ResizeObserver loop note, a late listener) must not cover a working table with an alarm.
  var NOTHING_DRAWN_MIN = 3, BOARD_MIN_PX = 120;
  var LATE_DRAW_EVERY_MS = 1000, LATE_DRAW_LOOKS = 60;   // a minute of looking for a game that drew late
  function nothingDrawn() {
    // A game that put up its own sheet (a setup, a start, a menu) ran far enough to draw it: that is a start
    // (ZimiKart's setup covers a board not drawn until Start, and read as a blank page).
    var sheets = d.querySelectorAll('.gs-sheet:not([hidden]) button, .ar-sheet:not([hidden]) button');
    for (var k = 0; k < sheets.length; k++) { var b = sheets[k].getBoundingClientRect(); if (b.width > 4 && b.height > 4) return false; }
    var n = 0, els = d.querySelectorAll('body *');
    for (var i = 0; i < els.length && n < NOTHING_DRAWN_MIN; i++) {
      var el = els[i];
      if (el.closest && el.closest('.ar-bar, .gs-sheet, .ar-sheet, .gs-start-alert, script, style')) continue;
      if (!/^(CANVAS|SVG|svg|BUTTON|IMG)$/.test(el.tagName) && !(el.childNodes.length === 1 && el.firstChild.nodeType === 3 && el.textContent.trim())) continue;
      var r = el.getBoundingClientRect();
      // A puzzle is one canvas and nothing else: a board that size is a game on screen by itself.
      if (el.tagName === 'CANVAS' && r.width >= BOARD_MIN_PX && r.height >= BOARD_MIN_PX) return false;
      if (r.width > 4 && r.height > 4) n++;
    }
    return n < NOTHING_DRAWN_MIN;
  }
  function sameSite(src) { try { return new URL(src, root.location.href).origin === root.location.origin; } catch (x) { return true; } }
  function threwWhileStarting(e) {
    if (e && /ResizeObserver loop/.test(e.message || '')) return;
    root.setTimeout(function () { if (nothingDrawn()) failedToStart(true); }, START_GRACE_MS);
  }
  root.addEventListener('error', function (e) {
    var t = e && e.target;
    if (t && t !== root && t.tagName !== 'SCRIPT') return;   // an image or a sound that did not load is not a start
    // Nor is another site's script: Cloudflare adds its analytics beacon to pages it serves, and a blocker drops it.
    if (t && t.tagName === 'SCRIPT' && t.src && !sameSite(t.src)) return;
    // Either way the banner waits and asks the page: a helper that failed to load or a stray throw can leave a game
    // that plays fine, and only a page with nothing of the game on it is a failure to start. The cause is kept for a report.
    var why = t && t !== root && t.tagName === 'SCRIPT' ? 'script did not load: ' + (t.src || '') : (e && (e.message || e.reason)) || 'error';
    lastWhy = String(why).slice(0, 300);
    try { root.localStorage.setItem('zimi.games.lastStartError', JSON.stringify({ at: Date.now(), page: root.location.pathname, why: String(why).slice(0, 300) })); } catch (x) {}
    if (root.console) root.console.warn('ZimiGames start:', why);
    if (starting || (t && t.tagName === 'SCRIPT')) threwWhileStarting(e);
  }, true);
  root.addEventListener('unhandledrejection', function (e) { if (starting) threwWhileStarting(e); });
  root.addEventListener('load', function () { root.setTimeout(function () { starting = false; }, START_GRACE_MS); });
  // An app, not a page to read: a reader (Zimi's) leaves out highlight, note and lookup.
  if (d.head && !d.querySelector('meta[name="zimi-app"]')) {
    var app = d.createElement('meta'); app.name = 'zimi-app'; d.head.appendChild(app);
  }
  // The tab icon is the ZIM's felt with the pebble alone (favicon.svg); the full tile is mush at 16px. Found beside this script.
  if (d.head && !d.querySelector('link[rel~="icon"]') && d.currentScript && d.currentScript.src) {
    var fav = d.createElement('link'); fav.rel = 'icon'; fav.type = 'image/svg+xml';
    fav.href = d.currentScript.src.replace(/shell\.js(\?.*)?$/, 'favicon.svg'); d.head.appendChild(fav);
  }
  var KEY = 'zimi.games.settings';
  var DEFAULTS = { timer: 'show', moveTimer: 0, hints: 'on', anim: 'normal', sound: 'off', confirm: 'on' };
  // Each choice is [value, string id]; a binary setting is On and Off. A name never carries its state.
  var CHOICES = {
    timer: [['show', 'shell.on'], ['hide', 'shell.off']],
    moveTimer: [[0, 'shell.off'], [15, 'shell.seconds'], [30, 'shell.seconds'], [60, 'shell.seconds']],
    hints: [['on', 'shell.on'], ['off', 'shell.off']],
    anim: [['normal', 'shell.normal'], ['fast', 'shell.fast'], ['off', 'shell.off']],
    sound: [['off', 'shell.off'], ['on', 'shell.on']],
    confirm: [['on', 'shell.on'], ['off', 'shell.off']]
  };
  var LABEL_IDS = { timer: 'shell.set.timer', moveTimer: 'shell.set.moveTimer', hints: 'shell.set.hints', anim: 'shell.set.anim', sound: 'shell.set.sound', confirm: 'shell.set.confirm' };
  function labelOf(key) { return T(LABEL_IDS[key]); }
  function choiceText(c) { return T(c[1], { n: c[0] }); }
  // Elements that are only a clock (a clock with a score in it is trimmed by stripClock instead).
  var TIMER_SELECTOR = '#su-clock, #mj-time, [data-gs-timer]';
  var CLOCK_PREFIX = /^\d+:\d\d(?: · )?/;
  var HINT_SELECTOR = '[id$="-hint"], [id$="-hints"]';
  var MOVE_TIMER_TICK_MS = 250;

  // ── the page ──
  var ID = (root.location.pathname.split('/').pop() || '').replace(/\.html?$/, '') || 'index';
  var Shell = { id: ID };
  root.ZimiShell = Shell;
  // Scripts ran: the shelf's "needs scripts" line (games.css) goes.
  if (d && d.documentElement) d.documentElement.classList.add('gs-js');
  // Kiwix JS: this page in a frame that is not Zimi's reader (kiwix-serve's viewer has /content/ in its path and no toolbar over the page).
  // No Zimi server answers there, so nothing asks for one (/games-day, librarykit's probes), and its toolbar of KIWIX_JS_TOOLBAR_PX over the
  // frame's bottom is kept clear through --host-bottom, which games.css folds into --safe-b.
  var KIWIX_JS_TOOLBAR_PX = 48;
  var kiwixJs = !!d && root.parent !== root && !inZimi() && String(root.location && root.location.pathname).indexOf('/content/') < 0;
  if (kiwixJs && d.documentElement.style) d.documentElement.style.setProperty('--host-bottom', KIWIX_JS_TOOLBAR_PX + 'px');
  Shell.kiwixJs = kiwixJs;
  // kiwix-serve itself: it names a ZIM's pages /content/<zim>/ (Zimi's are /w/<zim>/), and has no Zimi routes either.
  var kiwixServe = !!d && String(root.location && root.location.pathname).indexOf('/content/') >= 0;

  // kiwix-serve's viewer: this page in its #content_iframe under its own toolbar. The viewer sizes the frame to the window minus
  // the toolbar and 4px, and when the page inside scrolls it slides the toolbar away without sizing the frame again: a strip (4px,
  // then 45px) of the viewer's white under the page, which shows on a table that fills the screen. The frame is sized here to
  // reach the bottom of the window wherever the toolbar is. Another origin has no toolbar to reach.
  function fillKiwixViewer() {
    var frame, bar, win;
    try {
      win = root.parent;
      frame = win.document.getElementById('content_iframe');
      bar = win.document.getElementById('kiwixtoolbar');
    } catch (e) { return; }
    if (!frame || !bar || frame.contentWindow !== root) return;
    function size() {
      var vv = win.visualViewport, h = (vv ? vv.height : win.innerHeight) - frame.getBoundingClientRect().top;
      if (h > 0) frame.style.height = h + 'px';
    }
    size();
    if (win.MutationObserver) new win.MutationObserver(size).observe(bar, { attributes: true, attributeFilter: ['style', 'class'] });
    if (win.visualViewport) win.visualViewport.addEventListener('resize', size);
    win.addEventListener('resize', size);
  }
  if (d && root.parent !== root && String(root.location && root.location.pathname).indexOf('/content/') >= 0) fillKiwixViewer();

  // ── the daily edition ──
  // A page opened with ?daily=YYYY-MM-DD plays that day's edition: the same deal, board or puzzle for everyone on that date,
  // on every Zimi, at the one difficulty the game keeps for its dailies. The date travels in the address, so the edition never
  // depends on a device's clock or time zone: the shelf writes the server's day there (/games-day), and a shared link is the
  // same game tomorrow. The seed is the hash of the date and the page, and nothing in the daily path asks Math.random.
  // A game takes part with one line here, and its deal asks ZimiShell.seed() or ZimiShell.random() where it asked Math.random
  // (ZimiUtil.newSeed() and ZimiCards.random() are those for engines that also run without a shell).
  //   true    the game's deal is seeded
  //   'own'   the game has its own daily (a word, a crossword): it reads the day from ZimiShell.day() and tells the shell
  //           when a round is the day's with ZimiShell.game({ daily: fn -> true })
  //   'WxH..' a Simon Tatham puzzle: the type its dailies are, written as its game IDs write it
  var DAILY = {
    'solitaire.html': true, 'spider.html': true, 'freecell.html': true, 'pyramid.html': true, 'golf.html': true, 'tripeaks.html': true,
    'yukon.html': true, 'fortythieves.html': true, 'canfield.html': true, 'scorpion.html': true, 'acesup.html': true, 'accordion.html': true,
    'calculation.html': true, 'beleaguered.html': true, 'eightoff.html': true, 'montecarlo.html': true,
    'mahjong.html': true, 'sudoku.html': true, 'minesweeper.html': true, 'codebreaker.html': true, 'memory.html': true, '2048.html': true,
    'stacker.html': true, 'snake.html': true, 'blast.html': true, 'echo.html': true, 'rocks.html': true, 'lastline.html': true,
    'muncher.html': true, 'crossing.html': true, 'quest.html': true, 'maze.html': true, 'wordsearch.html': true, 'kakuro.html': true,
    'fiveletters.html': 'own', 'spellingbee.html': 'own', 'minicrossword.html': 'own', 'chesspuzzles.html': 'own', 'wordshake.html': 'own',
    'puzzles/blackbox.html': 'w8h8m5M5', 'puzzles/bridges.html': '7x7i30e10m2d1', 'puzzles/cube.html': 'c4x4', 'puzzles/dominosa.html': '6db',
    'puzzles/fifteen.html': '4x4', 'puzzles/filling.html': '13x9', 'puzzles/flip.html': '5x5c', 'puzzles/flood.html': '12x12c6m5',
    'puzzles/galaxies.html': '7x7dn', 'puzzles/group.html': '6dn', 'puzzles/inertia.html': '10x8', 'puzzles/keen.html': '6dn',
    'puzzles/lightup.html': '7x7b20s4d1', 'puzzles/loopy.html': '10x10t0dn', 'puzzles/magnets.html': '6x5dtS', 'puzzles/map.html': '20x15n30dn',
    'puzzles/mosaic.html': '10x10', 'puzzles/net.html': '7x7', 'puzzles/netslide.html': '3x3b1', 'puzzles/palisade.html': '5x5n5',
    'puzzles/pattern.html': '15x15', 'puzzles/pearl.html': '8x8dt', 'puzzles/pegs.html': '7x7cross', 'puzzles/range.html': '9x6',
    'puzzles/rect.html': '9x9', 'puzzles/samegame.html': '5x5c3s2', 'puzzles/signpost.html': '5x5c', 'puzzles/singles.html': '6x6dk',
    'puzzles/sixteen.html': '4x4', 'puzzles/slant.html': '8x8de', 'puzzles/tents.html': '8x8dt', 'puzzles/towers.html': '5dh',
    'puzzles/tracks.html': '8x8dt', 'puzzles/twiddle.html': '3x3n2', 'puzzles/undead.html': '5x5dn', 'puzzles/unequal.html': '5dk',
    'puzzles/unruly.html': '8x8dn', 'puzzles/untangle.html': '10'
  };
  var DAY_RE = /^(\d{4})-(\d\d)-(\d\d)$/;
  function isDay(s) {
    var m = DAY_RE.exec(s || ''), t = m && new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return !!t && t.getUTCMonth() === +m[2] - 1 && t.getUTCDate() === +m[3];
  }
  function ymd(y, m, dd) { var p = function (n) { return (n < 10 ? '0' : '') + n; }; return y + '-' + p(m) + '-' + p(dd); }
  // The server's day now: its UTC offset (kept from its last answer at /games-day) on the device's clock, else the device's own day.
  var OFFSET_KEY = 'zimi.games.serverOffset';
  function keptOffset() { try { var v = root.localStorage.getItem(OFFSET_KEY); return v === null ? null : +v; } catch (e) { return null; } }
  function deviceDay() {
    var off = keptOffset(), t = new Date();
    if (off === null || isNaN(off)) return ymd(t.getFullYear(), t.getMonth() + 1, t.getDate());
    t = new Date(Date.now() + off * 60000);
    return ymd(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
  }
  // The page as the shelf names it: "sudoku.html", "puzzles/loopy.html".
  var PAGE = (function () {
    var src = d && d.currentScript && d.currentScript.src, p = decodeURIComponent(root.location.pathname || '');
    var base = src ? decodeURIComponent(new root.URL('.', src).pathname) : '';
    return base && p.indexOf(base) === 0 ? p.slice(base.length) : ((/(?:puzzles\/)?[^/]*$/.exec(p) || [''])[0]);
  })();
  function dailySeed(day, page) { return fnv1a('zimi-daily|' + day + '|' + page); }
  // A broken or cut-off shared link (?daily=%E0%A4%A) is no daily, not a page that cannot start.
  var asked = /(?:^|[?&])daily=([^&]*)/.exec(root.location.search || ''), askedDay = '';
  if (asked) { try { askedDay = decodeURIComponent(asked[1]); } catch (e) { askedDay = ''; } }
  Shell.page = PAGE;
  Shell.DAILY = DAILY;
  Shell.dailySeed = dailySeed;
  Shell.hash = fnv1a;

  // ── Rooms, applied ──
  // The room is in the page's hash ("#lang=fr&room=kids"), so Back and a bookmark return to it; the shelf, which remembers its last room,
  // also reads that. A game takes it from the tile that opened it. Tokens reach the page as one style element, made the first time a room
  // is on, so a page in no room carries none of this.
  var ROOM_FADE_MS = 360, ROOM_KEY = 'zimi.games.room';
  var roomNow = 'all', roomFadeTimer = 0;
  function roomById(id) { for (var i = 0; i < ROOMS.length; i++) if (ROOMS[i].id === id) return ROOMS[i]; return null; }
  function rgbOf(hex) { return parseInt(hex.slice(1, 3), 16) + ',' + parseInt(hex.slice(3, 5), 16) + ',' + parseInt(hex.slice(5, 7), 16); }
  function roomDecls(t, dark) {
    var a = rgbOf(t.accent);
    return '--ground:' + t.ground + ';--surface:' + t.surface + ';--surface2:' + t.surface2 + ';--line:' + t.line + ';--line-strong:' + t.strong +
      ';--ink:' + t.ink + ';--ink2:' + t.ink2 + ';--ink3:' + t.ink3 + ';--accent:' + t.accent + ';--accent-ink:' + t.accentInk +
      ';--accent-glow:rgba(' + a + ',' + (dark ? 0.14 : 0.1) + ');--accent-line:rgba(' + a + ',0.3)' +
      ';--shadow-popup:0 8px 32px ' + (dark ? 'rgba(0,0,0,0.55)' : 'rgba(' + rgbOf(t.ink) + ',0.16)') + ';--scrim:rgba(' + rgbOf(t.ground) + ',' + (dark ? 0.7 : 0.55) + ')' +
      ';--room-table:' + t.table + ';--room-table-deep:' + t.tableDeep + ';--room-wood:' + t.wood + ';--room-wood-dark:' + t.woodDark +
      ';--room-glow:' + t.glow + ';--room-lift:' + t.lift + ';--room-texture:' + t.texture;
  }
  // Light, then dark by the device and by the page's own choice (data-theme), each beating the shared neutrals' same-scheme rule.
  function roomCss() {
    return ROOMS.filter(function (r) { return r.tokens; }).map(function (r) {
      var at = 'html:not(.night-red)[data-room="' + r.id + '"]', dark = roomDecls(r.tokens.dark, true);
      return at + '{' + roomDecls(r.tokens.light, false) + '}@media (prefers-color-scheme:dark){' + at + ':not([data-theme="light"]){' + dark + '}}' + at + '[data-theme="dark"]{' + dark + '}';
    }).join('');
  }
  function hashWith(id) {
    var keep = String(root.location.hash || '').replace(/^#/, '').split('&').filter(function (kv) { return kv && kv.indexOf('room=') !== 0; });
    if (id !== 'all') keep.push('room=' + id);
    return keep.length ? '#' + keep.join('&') : '';
  }
  function roomOfPage() {
    var m = /(?:^|[#&])room=([a-z]+)/.exec(root.location.hash || '');
    if (m && roomById(m[1])) return m[1];
    if (d.querySelector('meta[name="zimi-games-host"]')) { try { var v = root.localStorage.getItem(ROOM_KEY); if (roomById(v)) return v; } catch (e) { /* blocked */ } }
    return 'all';
  }
  // animate: the light changes over ROOM_FADE_MS (games.css), unless Animation is Off.
  Shell.setRoom = function (id, animate) {
    var r = roomById(id) || ROOMS[0], html = d.documentElement;
    if (r.id === roomNow) return;
    if (r.tokens && !d.getElementById('gs-rooms')) { var st = d.createElement('style'); st.id = 'gs-rooms'; st.textContent = roomCss(); d.head.appendChild(st); }
    if (animate && !reducedMotion()) {
      html.classList.add('gs-room-fade');
      root.clearTimeout(roomFadeTimer);
      roomFadeTimer = root.setTimeout(function () { html.classList.remove('gs-room-fade'); }, ROOM_FADE_MS + 80);
    }
    if (r.tokens) html.setAttribute('data-room', r.id); else html.removeAttribute('data-room');
    roomNow = r.id;
  };
  Shell.room = function () { return roomNow; };
  Shell.rooms = ROOMS;
  Shell.roomHash = hashWith;
  Shell.setRoom(roomOfPage(), false);
  Shell.isDay = isDay;
  Shell.daily = DAILY[PAGE] && isDay(askedDay) ? { day: askedDay, seed: dailySeed(askedDay, PAGE), kind: DAILY[PAGE] } : null;
  // The day this page plays: the daily's, else the server's (worked out from its last answer), else the device's (outside Zimi).
  Shell.day = function (sep) { var s = Shell.daily ? Shell.daily.day : deviceDay(); return sep === '' ? s.replace(/-/g, '') : s; };
  // A deal's seed and random source: the day's in a daily, else chance.
  Shell.seed = function () { return Shell.daily ? Shell.daily.seed : Math.floor(Math.random() * 4294967296); };
  // A daily page loads util.js (a test holds every DAILY page to it), whose generator is the one every deal uses.
  Shell.random = function () { return Shell.daily ? root.ZimiUtil.mulberry32(Shell.daily.seed) : Math.random; };
  Shell.dailyHref = function (page, day) { return HOME + page + '?daily=' + day; };
  // The server's day, asked once a page: inside Zimi /games-day answers in the server's time zone, so every
  // person on one server plays the same edition and it changes at the server's midnight. Its UTC offset is kept, so a page that
  // cannot wait (a word game's first round) works out the same day itself. Elsewhere (Kiwix, a file) the device's.
  var serverDay = null;
  Shell.serverDay = function () {
    if (!serverDay) {
      serverDay = (root.fetch && !kiwixJs && !kiwixServe ? root.fetch('/games-day', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }) : Promise.resolve(null))
        .then(function (j) {
          if (!j || !isDay(j.day)) return deviceDay();
          if (typeof j.utcOffsetMin === 'number') { try { root.localStorage.setItem(OFFSET_KEY, String(j.utcOffsetMin)); } catch (e) { /* blocked */ } }
          return j.day;
        }, function () { return deviceDay(); });
    }
    return serverDay;
  };
  // A game with its own daily, opened from its ordinary tile, keeps the server's offset fresh. The first time (no offset kept yet)
  // a day it guessed wrong is put right at once: an untouched page opens again on the server's day.
  if (DAILY[PAGE] === 'own' && !Shell.daily && d && d.readyState) {
    var guessed = deviceDay();
    Shell.serverDay().then(function (day) { if (day !== guessed && !touched) root.location.reload(); });
  }

  function h(tag, attrs, kids) {
    var e = d.createElement(tag), k;
    for (k in (attrs || {})) {
      if (k === 'text') e.textContent = attrs[k]; else if (k === 'class') e.className = attrs[k]; else if (k === 'onclick') e.addEventListener('click', attrs[k]); else e.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (n) { if (n) e.appendChild(typeof n === 'string' ? d.createTextNode(n) : n); });
    return e;
  }

  // ── settings: global, with per-game overrides ──
  var data = { g: {}, games: {} };
  function load() {
    try {
      var v = JSON.parse(root.localStorage.getItem(KEY));
      data = { g: (v && v.g) || {}, games: (v && v.games) || {} };
    } catch (e) { data = { g: {}, games: {} }; }
  }
  function save() { try { root.localStorage.setItem(KEY, JSON.stringify(data)); } catch (e) { /* private window: settings last for this page */ } }
  function deviceReducedMotion() { try { return !!root.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; } }
  function valid(key, value) { return (CHOICES[key] || []).some(function (c) { return c[0] === value; }); }

  var listeners = [];
  var settings = Shell.settings = {
    // The value in force for a game: its own choice, else the global one, else the room's, else the default.
    get: function (key, game) {
      var o = (data.games[game || ID] || {})[key];
      if (valid(key, o)) return o;
      if (valid(key, data.g[key])) return data.g[key];
      var room = policyOf(roomById(roomNow), key);   // the room's starting point: under any choice the player made, for this game or for all
      if (valid(key, room)) return room;
      // A game that makes sounds (Echo's pads, the pinball table) plays them until the player turns Sound off.
      if (key === 'sound' && Shell.gameInfo && Shell.gameInfo.sound) return 'on';
      return key === 'anim' && deviceReducedMotion() ? 'off' : DEFAULTS[key];
    },
    // Has anybody chosen this (so a game should not override it with its own default)?
    explicit: function (key, game) { return valid(key, (data.games[game || ID] || {})[key]) || valid(key, data.g[key]); },
    hasOverride: function (key, game) { return valid(key, (data.games[game || ID] || {})[key]); },
    // scope 'all' (default) or 'game'. Choosing for all games drops this game's own choice.
    set: function (key, value, scope) {
      if (!valid(key, value)) return;
      if (scope === 'game') { (data.games[ID] = data.games[ID] || {})[key] = value; }
      else { data.g[key] = value; if (data.games[ID]) delete data.games[ID][key]; }
      save(); apply(); emit(key);
    },
    // Forget this game's own choices.
    reset: function (game) { delete data.games[game || ID]; save(); apply(); emit('*'); },
    hasOverrides: function (game) { return Object.keys(data.games[game || ID] || {}).length > 0; },
    on: function (fn) { listeners.push(fn); },
    off: function (fn) { listeners = listeners.filter(function (f) { return f !== fn; }); },
    reload: function () { load(); apply(); emit('*'); }
  };
  function emit(key) { listeners.slice().forEach(function (fn) { try { fn(key); } catch (e) { /* a listener must not stop the others */ } }); }

  // The settings as attributes on <html>, for the stylesheet.
  function apply() {
    var r = d.documentElement;
    r.setAttribute('data-timer', settings.get('timer'));
    r.setAttribute('data-anim', settings.get('anim'));
    r.setAttribute('data-hints', settings.get('hints'));
    r.setAttribute('data-sound', settings.get('sound'));
  }
  load(); apply();
  // ── A room's starting point for a game ─────────────────────────────────────────────────────────────────────────────────────────
  // Shell.policy(key) is what the room decides (ROOMS policy), undefined outside a room that has one. The shell's own settings consult it
  // (settings.get: the game's own choice, then the room, then the global one). A game's own setting (its level) is handed over once:
  // Shell.presetOnce('level', function (v) { settings.level = v; save(); }) writes the game's own storage the first time it opens from the
  // room, so the game starts there and what the player chooses afterwards stays. What was handed over is kept apart from the settings.
  var PRESET_KEY = 'zimi.games.presets';
  function presetTakenBefore(key) {
    var spot = roomNow + ':' + ID + ':' + key, seen = {};
    try { seen = JSON.parse(root.localStorage.getItem(PRESET_KEY)) || {}; } catch (e) { /* blocked: it applies each time */ }
    if (seen[spot]) return true;
    seen[spot] = 1;
    try { root.localStorage.setItem(PRESET_KEY, JSON.stringify(seen)); } catch (e) { /* private window */ }
    return false;
  }
  Shell.policy = function (key) { return policyOf(roomById(roomNow), key); };
  Shell.presetOnce = function (key, apply) {
    var v = Shell.policy(key);
    if (v === undefined || ID === 'index' || presetTakenBefore(key)) return false;
    apply(v);
    return true;
  };
  // The common case: a game whose settings object has a `level` and a function that saves it. `allowed` (a list) skips a level the game has not.
  Shell.presetLevel = function (settings, save, allowed) {
    return Shell.presetOnce('level', function (v) { if (!allowed || allowed.indexOf(v) >= 0) { settings.level = v; save(); } });
  };
  d.documentElement.classList.add('gs');
  // Red, the shell's night-vision theme: the shell keeps the choice under zimi_app_theme in this origin's storage, so inside Zimi
  // this page reads it (and follows a change); in Kiwix, another origin, the key is absent and the page stays as it was.
  // Red is dark underneath (data-theme), and leaving it puts back what the page had pinned.
  var RED_KEY = 'zimi_app_theme', redOn = false, pinnedTheme = null;
  function followRed() {
    var on = false, r = d.documentElement;
    try { on = root.localStorage.getItem(RED_KEY) === 'red'; } catch (e) { /* blocked: no Red */ }
    if (on === redOn) return;   // outside Zimi, and in every theme but Red, the page is not touched
    redOn = on;
    r.classList[on ? 'add' : 'remove']('night-red');
    if (on) { pinnedTheme = r.getAttribute('data-theme'); r.setAttribute('data-theme', 'dark'); }
    else if (pinnedTheme) r.setAttribute('data-theme', pinnedTheme); else r.removeAttribute('data-theme');
  }
  followRed();
  root.addEventListener('storage', function (e) { if (e.key === RED_KEY || e.key === null) followRed(); });
  // Inside Zimi a game is part of the app: it wears Zimi's theme (stamped on Zimi's own <html>), not the device's, and follows
  // a change. Pinned on the root, so every rule answers the same way: a sheet Zimi could not retune (an import, a style added
  // later) no longer shows the device's face beside the app's.
  (function followHostTheme() {
    var top = null, r = d.documentElement;
    try { top = inZimi() ? root.parent.document.documentElement : null; } catch (e) { top = null; }
    if (!top) return;
    function wear() {
      var t = top.getAttribute('data-theme');
      if (t !== 'light' && t !== 'dark') return;
      if (redOn) pinnedTheme = t; else r.setAttribute('data-theme', t);   // Red is dark underneath; leaving it goes back to the app's
    }
    wear();
    if (root.MutationObserver) new root.MutationObserver(wear).observe(top, { attributes: true, attributeFilter: ['data-theme'] });
  })();
  // Rapid taps on a board, a pad or a key (ZimiKart, Echo, the arcade) double-tapped into a text selection and the iOS callout.
  // Nothing on a game page is for selecting but its reading: How to play and About, its text, and its fields.
  if (d.head) {
    var noSelect = d.createElement('style');
    noSelect.textContent = 'html.gs body{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}' +
      'html.gs :is(.gs-help,.gs-about,.gs-text,.bg-help,input,textarea,select,[contenteditable]){-webkit-user-select:text;user-select:text;-webkit-touch-callout:default}';
    d.head.appendChild(noSelect);
  }
  root.addEventListener('storage', function (e) { if (e.key === KEY) settings.reload(); });

  // Animation helpers for games that time things in script.
  var SPEED_SCALE = { normal: 1, fast: 0.35, off: 0 };
  Shell.anim = function () { return settings.get('anim'); };
  Shell.ms = function (ms) { return Math.round(ms * SPEED_SCALE[settings.get('anim')]); };
  // A clock's text without its time when the timer is hidden ("0:42 · 12" becomes "12").
  Shell.stripClock = function (text) { return settings.get('timer') === 'hide' ? String(text).replace(CLOCK_PREFIX, '') : text; };
  // The bar's one stat: a clock with something after it ("0:42 · 12", "0:42 · 3-1") is the clock alone while the timer is
  // shown, and what follows it when the timer is hidden. A text with no clock is left as the game wrote it.
  var STAT_SEP = ' \u00b7 ', CLOCK_TEXT = /^\d+:\d\d(:\d\d)?$/;
  Shell.barStat = function (text) {
    var parts = String(text).split(STAT_SEP);
    if (parts.length < 2 || !CLOCK_TEXT.test(parts[0])) return text;
    return settings.get('timer') === 'hide' ? parts[1] : parts[0];
  };
  Shell.sound = function () { return settings.get('sound') === 'on'; };

  // ── what a game tells us ──
  var game = Shell.gameInfo = {};
  Shell.game = function (info) {
    var gotWatch = info && info.watch && info.watch !== game.watch;
    Object.keys(info || {}).forEach(function (k) { game[k] = info[k]; });
    apply();
    // A game that hands over its Watch after the splash or the Menu is already up (an engine or a library that answered late,
    // a second Watch replacing the first): draw the open pane again. The splash and the Menu both read game.watch as they draw.
    var top = paneStack[paneStack.length - 1];
    if (gotWatch && sheet && !sheet.hidden && (top === introPane || top === rootPane)) render();
    return Shell;
  };

  // ── saved games: leaving and coming back never loses the position ──
  // A daily keeps its own save beside the game's ordinary one (zimi.games.save.sudoku@2026-11-04); another day's is dropped.
  var SAVE_BASE = 'zimi.games.save.' + ID, SAVE_KEY = SAVE_BASE + (Shell.daily ? '@' + Shell.daily.day : ''), SAVE_VERSION = 1, SAVE_DEBOUNCE_MS = 400;
  if (Shell.daily) {
    try {
      for (var si = root.localStorage.length - 1; si >= 0; si--) {
        var sk = root.localStorage.key(si);
        if (sk && sk.indexOf(SAVE_BASE + '@') === 0 && sk !== SAVE_KEY) root.localStorage.removeItem(sk);
      }
    } catch (e) { /* blocked storage: nothing kept to drop */ }
  }
  var saver = null, saveTimer = 0, saveWired = false;
  // A kept save the game has not read yet (library games read it only once the library answers) is never touched:
  // a tap or a pagehide before then has nothing of the game's to write, and a null save() is not "forget".
  var saveUnread = false, saveRead = false;
  function readSave() {
    try {
      var v = JSON.parse(root.localStorage.getItem(SAVE_KEY));
      return v && v.v === SAVE_VERSION && v.data !== undefined && v.data !== null ? v.data : null;
    } catch (e) { return null; }
  }
  function forgetSave() { Shell.clearRest(); saveUnread = false; root.clearTimeout(saveTimer); try { root.localStorage.removeItem(SAVE_KEY); } catch (e) { /* blocked */ } }
  function writeSave() {
    root.clearTimeout(saveTimer);
    if (!saver || saveUnread || watching || demoGap) return;   // a demo is never the player's game: it keeps nothing
    var data = null;
    try { data = saver.save(); } catch (e) { data = null; }
    try {
      if (data === null || data === undefined) root.localStorage.removeItem(SAVE_KEY);
      else root.localStorage.setItem(SAVE_KEY, JSON.stringify({ v: SAVE_VERSION, at: Date.now(), data: data }));
    } catch (e) { /* full or blocked: play on without it */ }
  }
  function saveSoon() { root.clearTimeout(saveTimer); saveTimer = root.setTimeout(writeSave, SAVE_DEBOUNCE_MS); }
  Shell.persist = function (opts) {
    saver = opts || null;
    if (!saveWired && saver) {
      saveWired = true;
      d.addEventListener('visibilitychange', function () { if (d.hidden) writeSave(); });
      root.addEventListener('pagehide', writeSave);
      ['pointerup', 'keyup'].forEach(function (t) { d.addEventListener(t, saveSoon, true); });
    }
    var kept = readSave();
    saveUnread = !!saver && !saver.load && kept !== null && !saveRead;
    if (saver && saver.load && kept !== null) {
      var fits = false;
      restoring = true;
      try { fits = saver.load(kept) !== false; } catch (e) { fits = false; }
      restoring = false;
      if (!fits) forgetSave();
      else dropFinished();
    }
    return Shell;
  };
  // A finished game that comes back from a save opens on a new one, unless it was finished in this tab's visit (a reload, or back
  // from a link the end sheet offered), and a daily keeps its day's result. The game's load calls endSheet for the old result; that
  // call is taken here, and the new game starts once the bar's New button exists.
  var restoring = false, restoredEnd = false, FINISHED_HERE = 'zimi.games.finishedHere.' + ID;
  function finishedHere(set) {
    try { if (set) root.sessionStorage.setItem(FINISHED_HERE, '1'); else return root.sessionStorage.getItem(FINISHED_HERE) === '1'; } catch (e) { return !set; }
    return true;
  }
  function dropFinished() {
    if (!restoredEnd || !newBtn) return;
    restoredEnd = false; forgetSave(); newBtn.click();
  }
  Shell.saved = function () { saveRead = true; saveUnread = false; return readSave(); };
  Shell.peekSave = readSave;   // whether something is kept, without taking it
  Shell.saveNow = writeSave; Shell.forget = forgetSave;
  // A move the player did not make with a tap (the computer's reply) is kept too: a save written only on a tap holds the position before it.
  Shell.saveSoon = saveSoon;

  // ── the narrator: one line under the bar while a demo runs ──
  var strip = null;
  Shell.narrate = function (text) {
    var el = strip && strip.querySelector('.gs-watch-text');
    if (el) el.textContent = text || '';
  };

  // ── the move timer: a thin bar under the bar, for a person's turn ──
  var MS_PER_S = 1000, MOVE_TIMER_LOW_MS = 5000;   // the bar turns red with this long left
  var mt = { key: undefined, timer: 0, left: 0, total: 0, expire: null, bar: null, label: null, held: false };
  Shell.moveTimer = {
    supported: function () { return !!game.moveTimer; },
    seconds: function () { return +settings.get('moveTimer') || 0; },
    // Begin a person's turn. onExpire runs when the time is up.
    start: function (onExpire) {
      Shell.moveTimer.stop();
      var secs = Shell.moveTimer.seconds();
      if (!secs || !mt.bar) return;
      mt.total = mt.left = secs * MS_PER_S; mt.expire = onExpire;
      mt.bar.hidden = false; paintTimer();
      mt.timer = root.setInterval(function () {
        if (mt.held || d.hidden) return;
        mt.left -= MOVE_TIMER_TICK_MS; paintTimer();
        if (mt.left <= 0) { var f = mt.expire; Shell.moveTimer.stop(); if (f) f(); }
      }, MOVE_TIMER_TICK_MS);
    },
    stop: function () { root.clearInterval(mt.timer); mt.timer = 0; mt.key = undefined; mt.expire = null; if (mt.bar) mt.bar.hidden = true; },
    hold: function (on) { mt.held = !!on; }
  };
  // A person's turn begins (active) or the turn is not a person's: one call for both.
  // `key` names the turn (a move count): the same turn asked again keeps its clock running.
  Shell.turn = function (active, onExpire, key) {
    if (!active) { Shell.moveTimer.stop(); return; }
    if (mt.timer && mt.key === key && key !== undefined) return;
    Shell.moveTimer.start(onExpire); mt.key = key;
  };
  function paintTimer() {
    var frac = Math.max(0, mt.left / mt.total);
    mt.bar.firstChild.style.transform = 'scaleX(' + frac + ')';
    mt.label.textContent = T('shell.seconds', { n: Math.ceil(Math.max(0, mt.left) / MS_PER_S) });
    mt.bar.classList.toggle('gs-low', mt.left <= MOVE_TIMER_LOW_MS);
  }

  // ── the bar ──
  var bar, menuBtn, newBtn, extras = [], holder, hasUndo = false;
  // Hint and Help stand in the bar of every game that has them, in one place and one order: Undo or Pause, Hint, Help, Menu.
  // Hint is the game's own button (so its handler, its key and its disabled state are the game's), moved out of the page and
  // drawn as an icon; Help opens How to play. A game without a hint button, or without rules, has no such button.
  var hintBtn = null, helpBtn = null, BAR_HINT_SELECTOR = 'button[id$="-hint"]';
  // The icon is a mask over the button, not a child of it: a game that rewrites its button's words cannot wipe it out.
  // A button that is always an icon is gs-bar-ic; one that gives up its word only when the bar is tight (Undo, Menu) is
  // gs-bar-ic-tight, drawn as an icon under .gs-bar-tight (fitTitle).
  function barIcon(btn, name, onlyWhenTight) {
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="' + ICONS[name] + '"/></svg>';
    btn.classList.add(onlyWhenTight ? 'gs-bar-ic-tight' : 'gs-bar-ic');
    btn.style.setProperty('--gs-bar-ic', 'url("data:image/svg+xml,' + root.encodeURIComponent(svg) + '")');
  }
  function hintOffered() { return !!hintBtn && !hintBtn.hidden && settings.get('hints') !== 'off'; }
  function openHelp() { openMenu(); paneStack = []; show(helpPane); }
  function barHintAndHelp() {
    if (hintBtn) {
      var row = hintBtn.parentNode;
      barIcon(hintBtn, 'hint'); hintBtn.classList.add('gs-bar-hint');   // its name stays the game's own word for it
      bar.appendChild(hintBtn);
      if (row !== bar && !row.children.length) row.hidden = true;   // a row that held only Hint is no row
    }
    if (helpFor(ID)) {
      helpBtn = h('button', { class: 'ar-btn gs-bar-help', type: 'button', 'aria-haspopup': 'dialog' });
      barIcon(helpBtn, 'how');
      helpBtn.addEventListener('click', openHelp);
      bar.appendChild(helpBtn);
      var name = function () { helpBtn.title = T('shell.menu.how'); helpBtn.setAttribute('aria-label', helpBtn.title); };
      name();
      if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(name);
    }
  }
  function isNewLike(b) { return /(^|-)(new|menu|level|newgame)$/.test(b.id) || /^new\b/i.test(b.textContent.trim()); }
  // data-gs-bar: a page's own button that stays in the bar (like Undo), and is absent while disabled (the puzzles' Redo).
  function keepInBar(b) { return /undo$/.test(b.id) || /pause$/.test(b.id) || b.id === 'ms-flagmode' || b.hasAttribute('data-gs-help') || (b.hasAttribute('data-gs-bar') && !inZimi()); }   // in Zimi's own bar only Undo or Pause fit: the rest go to the Menu
  function buildBar() {
    bar = d.querySelector('.ar-bar');
    if (!bar) return false;
    hintBtn = d.querySelector(BAR_HINT_SELECTOR);
    var controls = Array.prototype.filter.call(bar.children, function (c) { return c.classList.contains('ar-btn'); });
    controls.forEach(function (b) {
      if (/undo$/.test(b.id)) hasUndo = true;
      if (keepInBar(b) || b === hintBtn) return;
      if (b.id === 'zc-menu') { b.hidden = true; return; }
      if (!newBtn && isNewLike(b)) { newBtn = b; b.hidden = true; return; }
      if (isNewLike(b)) { b.hidden = true; return; }
      extras.push(b);
    });
    // Out of the bar at once; the Menu puts them back in its own sheet.
    holder = h('div', { hidden: '' }, extras);
    d.body.appendChild(holder);
    // Timers are only a clock: tagged here so the stylesheet can hide them.
    Array.prototype.forEach.call(d.querySelectorAll(TIMER_SELECTOR), function (t) { t.setAttribute('data-gs-timer', ''); });
    // Back is one 44 px target with a name for screen readers; the page's own chevron text stays unseen.
    var backLink = bar.querySelector('.ar-back');
    if (backLink) {
      backLink.setAttribute('aria-label', T('shell.back'));
      // Back returns to the room the game was opened from.
      if (roomNow !== 'all') backLink.setAttribute('href', String(backLink.getAttribute('href') || 'index.html').replace(/#.*$/, '') + hashWith(roomNow));
    }
    menuBtn = h('button', { class: 'ar-btn gs-menu-btn', type: 'button', 'aria-haspopup': 'dialog', text: T('shell.menu') });
    menuBtn.addEventListener('click', openMenu);
    // The clock sits before the buttons, the Menu last.
    var firstBtn = Array.prototype.filter.call(bar.children, function (c) { return c.classList.contains('ar-btn') && !c.hidden; })[0];
    Array.prototype.forEach.call(bar.querySelectorAll('.ar-stat'), function (s) { bar.insertBefore(s, firstBtn || null); keepOneStat(s); });
    // The bar never shifts: Undo has its place from the first frame (disabled until there is a move), and a page's own bar
    // button (the puzzles' Redo) keeps its room too, unseen while disabled.
    Array.prototype.forEach.call(bar.querySelectorAll('[data-gs-bar]:not([id$="undo"])'), hideWhileDisabled);
    barHintAndHelp();
    bar.appendChild(menuBtn);
    barIcon(menuBtn, 'settings', true);
    Array.prototype.forEach.call(bar.querySelectorAll(':scope > button[id$="undo"]'), function (b) { barIcon(b, 'undo', true); });
    // The move timer's thin bar, right under the header.
    mt.label = h('span', { class: 'gs-turn-n', 'aria-hidden': 'true' });
    mt.bar = h('div', { class: 'gs-turn', hidden: '', 'aria-hidden': 'true' }, [h('i'), mt.label]);
    bar.parentNode.insertBefore(mt.bar, bar.nextSibling);
    strip = h('div', { class: 'gs-watch', hidden: '', role: 'region', 'aria-label': T('shell.menu.watch') });
    mt.bar.parentNode.insertBefore(strip, mt.bar.nextSibling);
    return true;
  }

  // The stat is rewritten to the one value whenever a game paints it (the guard stops our own write from looping).
  function keepOneStat(el) {
    if (!root.MutationObserver) return;
    var fit = function () { var t = el.textContent, one = Shell.barStat(t); if (one !== t) el.textContent = one; };
    new root.MutationObserver(fit).observe(el, { childList: true, characterData: true, subtree: true });
    fit();
  }
  function hideWhileDisabled(btn) {
    var sync = function () { btn.classList.toggle('gs-absent', btn.disabled); };
    if (root.MutationObserver) new root.MutationObserver(sync).observe(btn, { attributes: true, attributeFilter: ['disabled'] });
    sync();
  }

  // The tab's title, one format for every page: "Chess · ZimiGames" (the shelf is just "ZimiGames"). A page may be
  // written with its own ending (" - ZimiGames", ", an unfinished puzzle from Simon Tatham's ...") or none; the name is
  // what is left once those are taken off, and ZimiShell.setTitle(name) is how a page that renames itself says so.
  var TAB_SUFFIX = 'ZimiGames', TAB_SEP = ' \u00b7 ';
  function bareName(s) { return String(s || '').replace(/\s+[-\u00b7]\s+ZimiGames$/, '').replace(/,( an unfinished puzzle)? from .*$/, '').trim(); }
  Shell.setTitle = function (name) {
    name = bareName(name);
    d.title = !name || name === TAB_SUFFIX ? TAB_SUFFIX : name + TAB_SEP + TAB_SUFFIX;
  };

  function titleOf() {
    var t = d.querySelector('.ar-bar h1'), s = '';
    if (!t) return bareName(d.title);
    Array.prototype.forEach.call(t.childNodes, function (n) { if (n.nodeType === 3) s += n.nodeValue; });
    return s.trim() || d.title;
  }

  // A game's name and blurb in the player's language: game.<page>.title, .blurb, .tile in the string table (puzzles are
  // game.puzzles.<name>.*). Used for the bar's title, the tab, About, and every tile on the shelf and the puzzles page.
  function pageStem() {
    var m = /(?:^|\/)(puzzles\/)?([^/]+)\.html?$/.exec((root.location && root.location.pathname) || '');
    return m ? (m[1] ? 'puzzles.' : '') + m[2] : '';
  }
  // A game's shelf picture: thumbs/<stem>.svg, a puzzle's (stem puzzles.<name>) in thumbs/puzzles/<name>.svg.
  function thumbOf(stem) { return HOME + 'thumbs/' + stem.replace(/^puzzles\./, 'puzzles/') + '.svg'; }
  function gameWord(stem, part) {
    var k = 'game.' + stem + '.' + part;
    return root.ZimiText && root.ZimiText.has(k) ? T(k) : '';
  }
  // The names people know a game by (text/<lang>.json game.<stem>.aka: "Simon|Q813197, Genius"): [{name, qid}], the game's own name left out.
  function foldName(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ''); }
  function knownNames(stem) {
    var own = foldName(gameWord(stem, 'title'));
    return gameWord(stem, 'aka').split(', ').map(function (part) {
      var at = part.indexOf('|');
      return { name: at < 0 ? part : part.slice(0, at), qid: at < 0 ? '' : part.slice(at + 1) };
    }).filter(function (n) { return n.name && foldName(n.name) !== own; });
  }
  // "Like Simon, Genius": the lead-in is the language's (T), each name a node that becomes a link once the library says it has the
  // article. `names` is [{name, qid}]; the paragraph is returned empty of links until linkKnownNames runs.
  var LIKE_MARK = '\u0000', LIKE_ON_CARD = 2;
  function likeLine(names, cls) {
    var p = h('p', { class: cls }), parts = T('shell.about.like', { names: LIKE_MARK }).split(LIKE_MARK);
    p.appendChild(d.createTextNode(parts[0]));
    names.forEach(function (n, i) {
      if (i) p.appendChild(d.createTextNode(', '));
      p.appendChild(h('span', { class: 'gs-like-name', 'data-qid': n.qid, text: n.name }));
    });
    p.appendChild(d.createTextNode(parts.slice(1).join('')));
    return p;
  }
  // Which encyclopedia articles this library holds (Zimi answers /games-links; anywhere else the names stay plain text). Asked once, and
  // only when a game's About is opened.
  var articlesHeld = null;
  function libraryArticles() {
    if (!articlesHeld) articlesHeld = typeof fetch !== 'function' ? Promise.resolve({}) : fetch('/games-links').then(function (r) { return r.ok ? r.json() : {}; }).then(function (j) { return (j && j.articles) || {}; }, function () { return {}; });
    return articlesHeld;
  }
  function linkKnownNames(scope) {
    var spans = Array.prototype.filter.call(scope.querySelectorAll('.gs-like-name[data-qid]'), function (s) { return s.getAttribute('data-qid'); });
    if (!spans.length) return;
    libraryArticles().then(function (held) {
      spans.forEach(function (s) {
        var found = held[s.getAttribute('data-qid')];
        if (!found || !found.length || !s.isConnected) return;
        s.replaceWith(h('a', { class: 'gs-like-name', href: HOME + 'about.html#qid=' + s.getAttribute('data-qid'), text: s.textContent }));
      });
    });
  }
  function hrefStem(href) {
    var m = /^(?:\.\/)?(puzzles\/)?([^/?#]+)\.html?(?:[?#].*)?$/.exec(href || '');
    return m ? (m[1] ? 'puzzles.' : '') + m[2] : '';
  }
  Shell.localizeTiles = function (scope) {
    Array.prototype.forEach.call((scope || d).querySelectorAll('a.ar-game[href]'), function (a) {
      var stem = hrefStem(a.getAttribute('href')), strong = a.querySelector('strong'), span = a.querySelector('.ar-game-text > span');
      // A small tile (the Daily row's) takes the game's short name when it has one ("Crossword"); the game keeps its full name.
      var title = (a.closest('.ar-daily') && gameWord(stem, 'short')) || gameWord(stem, 'title'), blurb = gameWord(stem, 'tile') || gameWord(stem, 'blurb');
      if (strong && title) strong.textContent = title;
      if (span && blurb) span.textContent = blurb;
      // The names people know it by ("Simon"): the shelf's search reads them off the tile.
      var names = gameWord(stem, 'aka') ? gameWord(stem, 'aka').split(', ').map(function (p) { return p.split('|')[0]; }) : [];
      if (names.length) a.setAttribute('data-aka', names.join(', '));
      // The card says the first two, quietly ("Like Simon, Genius"); the tile is one link, so they are text here and links in About.
      var like = knownNames(stem).slice(0, LIKE_ON_CARD), text = a.querySelector('.ar-game-text'), old = a.querySelector('.gs-like');
      if (old) old.remove();
      if (like.length && text) text.appendChild(h('small', { class: 'gs-like', text: T('shell.about.like', { names: like.map(function (n) { return n.name; }).join(', ') }) }));
    });
  };
  // The bar's h1 is English in the page; it takes the table's word for the game's title when it still says that title, however it
  // is spelled in the markup (case, typographic or straight apostrophes, entities, spacing). A title the page means to differ from
  // the game's name carries its own data-t key and is translated by the page kit.
  function plainTitle(s) { return String(s || '').replace(/[\u2018\u2019]/g, "'").replace(/\s+/g, ' ').trim().toLowerCase(); }
  function localizeName() {
    var h1 = d.querySelector('.ar-bar h1'), stem = pageStem(), en = root.ZimiText && root.ZimiText.table && root.ZimiText.table.en;
    if (!h1 || !stem || !en) return '';
    var node = Array.prototype.filter.call(h1.childNodes, function (n) { return n.nodeType === 3 && n.nodeValue.trim(); })[0];
    if (!node) return '';
    var keys = ['game.' + stem + '.title'].concat(stem === 'puzzles' ? ['shelf.section.puzzles'] : []);
    for (var i = 0; i < keys.length; i++) {
      if (plainTitle(en[keys[i]]) === plainTitle(node.nodeValue) && root.ZimiText.has(keys[i])) { node.nodeValue = T(keys[i]); return node.nodeValue; }
    }
    return '';
  }

  // A long name ("International Draughts") beside Undo and Menu on a phone: the title steps down a pixel at a time to
  // TITLE_MIN_PX before it is cut with an ellipsis.
  var TITLE_MIN_PX = 12;
  // A stat that would leave the title cut ("2048" as "2." beside "24 · Bestwert 24" at 390 px in German) goes on a second
  // line under the title (gs-bar-stack), the way a daily's tag does, and the title gets the stat's width. A name still cut
  // beside Undo, Hint, Help and Menu takes the words of Undo and Menu (gs-bar-tight: they become icons like the other two);
  // then the name steps down to TITLE_ONE_LINE_MIN_PX, then takes two lines (gs-bar-two: "International / Draughts"), and
  // one cut even at the smallest size carries its whole name as its tooltip.
  var TITLE_ONE_LINE_MIN_PX = 14;
  function fitTitle() {
    var h1 = d.querySelector('.ar-bar h1');
    if (!h1) return;
    var bar = h1.parentNode, stat = bar.querySelector(':scope > .ar-stat');
    var cut = function () { return h1.scrollWidth > h1.clientWidth + 0.5 || h1.scrollHeight > h1.clientHeight + 0.5; };
    var shrink = function (min) {
      h1.style.fontSize = '';
      var px = parseFloat(root.getComputedStyle(h1).fontSize);
      while (cut() && px > min) { px -= 1; h1.style.fontSize = px + 'px'; }
    };
    bar.classList.remove('gs-bar-stack', 'gs-bar-tight', 'gs-bar-two');
    h1.style.fontSize = '';
    // The stat goes under the title before the title is made small: "Snake" at 14px beside "Apples 3 · Best 12" read as cut.
    // A game whose stat is words ("Apples 3 · Best 12") keeps it under the title at every width (data-stat-under), not beside it on a desktop.
    var always = stat && stat.hasAttribute('data-stat-under');
    if ((always || cut()) && stat && stat.offsetWidth && stat.textContent.trim()) bar.classList.add('gs-bar-stack');
    if (cut()) bar.classList.add('gs-bar-tight');
    shrink(TITLE_ONE_LINE_MIN_PX);
    // Two lines only where the bar has the height for them: no stat under the name, no tag inside it, and a space to break at.
    if (cut() && !bar.classList.contains('gs-bar-stack') && !h1.children.length && /\s/.test(h1.textContent.trim())) bar.classList.add('gs-bar-two');
    shrink(TITLE_MIN_PX);
    if (cut()) h1.title = h1.textContent.trim(); else h1.removeAttribute('title');
  }
  // The bar changes as the game goes (a score grows, Pause becomes Resume, a button shows or hides): it is laid out again.
  // fitTitle itself changes only the title's style and the bar's class, which are not watched.
  function watchBar() {
    var bar = d.querySelector('.ar-bar');
    if (bar && root.MutationObserver) new root.MutationObserver(fitTitle).observe(bar, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
  }

  // ── motion, status and the shake ──
  // The one answer to "should this move?": the device asks for less motion, or Animation is Off.
  // The game's own Animation choice outranks the device: settings.get('anim') is 'off' by default on a device that asks for less motion,
  // and whatever the player chose once they have chosen.
  function reducedMotion() { return settings.get('anim') === 'off'; }
  Shell.reducedMotion = reducedMotion;
  var SHAKE_MS = 120, REASON_MS = 2000;
  // The illegal-move shake: 120 ms sideways, or an outline flash for a player who asked for less motion.
  Shell.shake = function (el) {
    if (!el) return;
    var cls = reducedMotion() ? 'gs-flash' : 'gs-shake';
    el.classList.remove('gs-shake', 'gs-flash');
    void el.offsetWidth;
    el.classList.add(cls);
    root.setTimeout(function () { el.classList.remove(cls); }, reducedMotion() ? REASON_MS / 4 : SHAKE_MS);
  };
  // A game's one status line: polite for screen readers, say() for the line, reason() for a refusal that gives way
  // to the line before it after two seconds.
  var statusLines = [];   // every status line made, so a demo can blank them (the player's last result is not the demo's to show)
  Shell.status = function (el) {
    el.setAttribute('role', 'status'); el.setAttribute('aria-live', 'polite');
    var line = el.textContent, timer = 0;
    var api = {
      say: function (text) { line = text; root.clearTimeout(timer); if (!watching) el.textContent = text; },
      reason: function (text, ms) {
        root.clearTimeout(timer); if (!watching) el.textContent = text;
        timer = root.setTimeout(function () { if (!watching) el.textContent = line; }, ms || REASON_MS);
      },
      show: function (on) { root.clearTimeout(timer); el.textContent = on ? line : ''; }
    };
    statusLines.push(api);
    return api;
  };
  function showStatusLines(on) { statusLines.forEach(function (s) { s.show(on); }); }

  // ── the arcade pause: opening the Menu and leaving the page both pause a running game ──
  function pauseButton() { return d.querySelector('.ar-bar [id$="pause"]'); }
  // Shell.pausing says why while the click runs ('menu' or 'away'), so a game may resume itself when the Menu closes.
  function pauseNow(why) {
    var pause = pauseButton();
    // Running is the state whose key is play.pause (the label is translated); a button with no key falls back to its English label.
    var key = pause && pause.getAttribute('data-t');
    if (pause && !pause.disabled && (key ? key === 'play.pause' : /^pause/i.test(pause.textContent.trim()))) {
      Shell.pausing = typeof why === 'string' ? why : 'away';
      try { pause.click(); } catch (e) { /* not running */ } finally { Shell.pausing = null; }
    }
  }
  function watchBlur() {
    d.addEventListener('visibilitychange', function () { if (d.hidden) pauseNow(); });
    root.addEventListener('blur', pauseNow);
    root.addEventListener('pagehide', pauseNow);
  }

  // ── the status line is one aria-live slot ──
  function markStatusLines() {
    Array.prototype.forEach.call(d.querySelectorAll('.bg-status, .pl-msg, .ms-msg, .ct-status'), function (el) {
      if (!el.getAttribute('role')) el.setAttribute('role', 'status');
      if (!el.getAttribute('aria-live')) el.setAttribute('aria-live', 'polite');
    });
  }

  // ── records: a line of wins and losses is hidden until there is a first game, and the number is a sans figure ──
  var RECORD_SELECTOR = '.bg-stats, #wk-stats';
  function recordsCount(el) { return /[1-9]/.test(el.textContent); }
  function watchRecords() {
    Array.prototype.forEach.call(d.querySelectorAll(RECORD_SELECTOR), function (el) {
      var paint = function () { el.hidden = !recordsCount(el); };
      paint();
      if (root.MutationObserver) new root.MutationObserver(paint).observe(el, { childList: true, characterData: true, subtree: true });
    });
  }

  // ── sheets ──
  // The one anatomy: the pebble and the title, one line of text, option rows, actions with the primary last.
  // Focus goes to the sheet itself, never into a field; Esc closes it; a tap on the scrim closes it.
  var SHEET_GUARD_MS = 600;
  function sheetKeys(el, card, close, guard) {
    var openedAt = Date.now();
    el.addEventListener('keydown', function (e) {
      if (guard && Date.now() - openedAt < SHEET_GUARD_MS) { e.preventDefault(); e.stopPropagation(); return; }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key !== 'Tab') return;
      var f = Array.prototype.filter.call(card.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),a[href]'), function (n) { return n.offsetParent !== null; });
      if (!f.length) { e.preventDefault(); return; }
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && (d.activeElement === first || d.activeElement === card)) { e.preventDefault(); last.focus(); } else if (!e.shiftKey && d.activeElement === last) { e.preventDefault(); first.focus(); }
    });
  }
  // A sheet whose only action is Close (its choices apply as they are made) closes from a quiet × beside its title instead
  // of a full-width button: the one loud thing on such a sheet would otherwise be the way out.
  function closeOnly(actions) {
    return !!actions && actions.length === 1 && !actions[0].onclick && actions[0].label === T('shell.close');
  }
  Shell.sheet = function (opts) {
    var prev = d.activeElement, el, card, api = { el: null, close: null }, quietClose = closeOnly(opts.actions);
    card = h('div', { class: 'ar-sheet-card', role: 'dialog', 'aria-modal': 'true', 'aria-label': opts.title, tabindex: '-1' });
    var title = h('h2', { text: opts.title });
    if (quietClose) {
      var x = h('button', { class: 'gs-x', type: 'button', 'aria-label': T('shell.close') });
      x.addEventListener('click', function () { api.close(); });
      card.appendChild(h('div', { class: 'gs-head ar-sheet-head' }, [title, x]));
    } else card.appendChild(title);
    if (opts.text) card.appendChild(h('p', { class: 'gs-text', text: opts.text }));
    (opts.body || []).forEach(function (n) { card.appendChild(n); });
    api.close = function () {
      if (!api.el) return;
      api.el.remove(); api.el = null;
      holdSheets(false);
      if (prev && prev.focus && d.contains(prev)) try { prev.focus(); } catch (e) { /* gone */ }
      if (opts.onClose) opts.onClose();
    };
    if (opts.actions && opts.actions.length && !quietClose) {
      var row = h('div', { class: 'ar-sheet-actions' });
      opts.actions.forEach(function (a) {
        var b = h('button', { class: 'ar-btn' + (a.primary ? ' gs-primary' : ''), type: 'button', text: a.label });
        b.addEventListener('click', function () { if (a.keep) { if (a.onclick) a.onclick(); } else { api.close(); if (a.onclick) a.onclick(); } });
        row.appendChild(b);
      });
      card.appendChild(row);
    }
    el = api.el = h('div', { class: 'ar-sheet' + (opts.end ? ' gs-end' : '') }, [card]);
    el.addEventListener('pointerdown', function (e) { if (e.target === el) api.close(); });
    sheetKeys(el, card, api.close, !!opts.guard);
    d.body.appendChild(el);
    holdSheets(true);
    try { card.focus({ preventScroll: true }); } catch (e) { /* no focus */ }
    return api;
  };
  // ── the start: a quick moment, not a wall of text ──
  // The game's own art and name, one Play, the choices as compact chips and the one line that says how it starts. It sits over the
  // playfield under the bar (Menu and Back stay reachable); a tap on it, Play or the game's own start key ends it at once.
  //   Shell.splash({ hint, chips: [['Best', '120']], onPlay }) -> { close }   (hint and a chip's label may be functions, asked again when the words arrive)
  // One start, never two: where the launch screen is up (or may yet come up, before the page is ready) the card waits, and the launch
  // screen's New game is its Play. The card is only drawn when the launch screen is not the start: there is none, or it was closed another way.
  var booted = false, launchUp = false, waitingStart = null;
  Shell.splash = function (opts) {
    var entry = { opts: opts, card: null };
    if (booted && !launchUp) entry.card = splashCard(opts); else waitingStart = entry;
    return { close: function () { if (waitingStart === entry) waitingStart = null; if (entry.card) entry.card.close(); } };
  };
  function drawWaitingStart() { var w = waitingStart; waitingStart = null; if (w) w.card = splashCard(w.opts); }
  // The launch screen's New game with nothing under way: the waiting start runs (an arcade game begins), as its own Play would.
  function launchPlay() {
    var w = waitingStart; waitingStart = null;
    closeMenu();
    if (w && w.opts.onPlay) w.opts.onPlay();
  }
  function splashCard(opts) {
    var stem = pageStem(), nameNow = function () { return gameWord(stem, 'title') || titleOf(); }, name = nameNow(), art = null, play, el;
    if (stem) {
      art = h('img', { class: 'gs-sp-art', src: thumbOf(stem), alt: '' });
      art.addEventListener('error', function () { art.remove(); });
    }
    var said = function (v) { return typeof v === 'function' ? v() : v; }, labels = [];
    var chips = (opts.chips || []).slice(0, 3).map(function (c) { var l = h('span', { text: said(c[0]) }); labels.push([l, c[0]]); return h('span', { class: 'gs-chip' }, [l, h('b', { text: String(c[1]) })]); });
    var hint = opts.hint ? h('p', { class: 'gs-sp-hint', text: said(opts.hint) }) : null;
    play = h('button', { class: 'ar-btn gs-primary gs-sp-play', type: 'button', text: T('shelf.play') });
    var title = h('h2', { text: name });
    el = h('div', { class: 'gs-splash', role: 'group', 'aria-label': name }, [h('div', { class: 'gs-sp-card' }, [
      art, title, chips.length ? h('div', { class: 'gs-chips' }, chips) : null, play, hint
    ].filter(Boolean))]);
    el.addEventListener('pointerdown', function (e) { if (e.button || !opts.onPlay) return; e.preventDefault(); opts.onPlay(); });
    play.addEventListener('click', function () { if (opts.onPlay) opts.onPlay(); });
    d.body.appendChild(el);
    // The words arrive after the first paint when the player's language is not English: the name and Play follow them.
    var words = function () { if (!el.isConnected) return; name = nameNow(); title.textContent = name; el.setAttribute('aria-label', name); play.textContent = T('shelf.play');
      if (hint) hint.textContent = said(opts.hint);
      labels.forEach(function (l) { l[0].textContent = said(l[1]); });
    };
    if (root.ZimiText && root.ZimiText.onChange) root.ZimiText.onChange(function () { root.setTimeout(words, 0); });
    return { el: el, close: function () { el.remove(); } };
  }

  var END_TITLES = { win: 'shell.end.win', lose: 'shell.end.lose', draw: 'shell.end.draw', over: 'shell.end.over' };

  // ── the end of a game is a moment ──
  // A win lands: a pebble stamps the middle of the game, a ring opens from it, a few pebbles scatter and confetti in the
  // mark's own colours falls (about 1.8 s, the game's own flourish plays first), then the sheet comes up with its title heavier and its numbers counting up.
  // A loss is dignified: no motion over the board, the sheet settles in softly. A draw is plain. A tap, a key or the
  // sheet being asked for early skips the beat; under reduced motion there is none and the sheet is there at once.
  var BEAT_MS = 1800, LOSS_BEAT_MS = 1100, COUNT_MS = 600, MOMENT_OUT_MS = 300, SKIP_SETTLE_MS = 250, SKIP_GRACE_MS = 450, SCATTER = 14, SCATTER_REACH = 120, CONFETTI = 44, CONFETTI_COLOURS = 5, GOLDEN = 2.399963, HAPTIC = { win: [14, 70, 26], lose: [30] };
  // A game that comes back to its end sheet on reload has had no tap yet: the browser refuses a buzz then and logs an error, so none is tried.
  function userActive() { var ua = root.navigator && root.navigator.userActivation; return !ua || ua.hasBeenActive; }
  function haptic(result) {
    try { if (HAPTIC[result] && root.navigator && root.navigator.vibrate && userActive() && !reducedMotion()) root.navigator.vibrate(HAPTIC[result]); } catch (e) { /* no haptics here */ }
  }
  Shell.haptic = haptic;
  // One shared audio context, made on first use (which follows a tap); none while the page is hidden or Sound is off.
  var audio = null, TONE_GAIN = 0.22, TONE_ATTACK_S = 0.02, NOTE_GAP_MS = 140;
  // Sound on means heard: an iPhone mutes a page's sounds and voice with its silent switch unless the page asks for
  // playback, the way a video does. Asked of this page and the Zimi around it, before the first sound.
  Shell.wantPlayback = function () {
    [root, root.parent].forEach(function (w) { try { if (w && w.navigator.audioSession) w.navigator.audioSession.type = 'playback'; } catch (e) { /* another origin, or no audio session here */ } });
  };
  function audioCtx() {
    if (!Shell.sound() || d.hidden) return null;
    try {
      if (!audio) Shell.wantPlayback();
      audio = audio || new (root.AudioContext || root.webkitAudioContext)();
      if (audio.state === 'suspended') audio.resume();
      return audio;
    } catch (e) { return null; }   // no audio on this device: play on silently
  }
  // A voice: one oscillator with a short attack whose pitch slides from one frequency to another (a chirp, a bark, a hoot).
  // `wave` is the oscillator's shape, a sine unless named.
  Shell.glide = function (from, to, ms, gain, delayMs, wave) {
    var a = audioCtx();
    if (!a) return;
    try {
      var o = a.createOscillator(), g = a.createGain(), t = a.currentTime + (delayMs || 0) / MS_PER_S, len = ms / MS_PER_S, peak = gain || TONE_GAIN;
      o.type = wave || 'sine'; o.frequency.value = from;
      if (to !== from) { o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + len); }
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + TONE_ATTACK_S); g.gain.exponentialRampToValueAtTime(0.0001, t + len);
      o.connect(g); g.connect(a.destination); o.start(t); o.stop(t + len + 0.05);
    } catch (e) { /* no audio on this device: play on silently */ }
  };
  // A note: a soft sine that stays on its pitch.
  Shell.tone = function (freq, ms, gain, delayMs) { Shell.glide(freq, freq, ms, gain, delayMs); };
  // A run of notes, one every gapMs: a jingle (silent unless Sound is on).
  Shell.notes = function (list, ms, gain, gapMs) { list.forEach(function (f, i) { Shell.tone(f, ms, gain, i * gapMs); }); };
  // A click: a short burst of noise through a band-pass. 'lift' is higher and quieter than 'place' (card on card);
  // 'wood' is lower and rounder, a piece set on a board.
  var CLICK = { lift: { hz: 3200, gain: 0.05, ms: 22 }, place: { hz: 1900, gain: 0.09, ms: 30 }, wood: { hz: 700, gain: 0.13, ms: 38 } }, CLICK_Q = 1.4;
  Shell.click = function (kind, delayMs) {
    var c = CLICK[kind] || CLICK.place, a = audioCtx();
    if (!a) return;
    try {
      var n = Math.ceil(a.sampleRate * c.ms / MS_PER_S), buf = a.createBuffer(1, n, a.sampleRate), data = buf.getChannelData(0), i;
      for (i = 0; i < n; i++) data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3);
      var src = a.createBufferSource(), bp = a.createBiquadFilter(), g = a.createGain();
      src.buffer = buf; bp.type = 'bandpass'; bp.frequency.value = c.hz; bp.Q.value = CLICK_Q; g.gain.value = c.gain;
      src.connect(bp); bp.connect(g); g.connect(a.destination); src.start(a.currentTime + (delayMs || 0) / MS_PER_S);
    } catch (e) { /* no audio on this device: play on silently */ }
  };
  // The end's notes: three rising for a win, two falling for a loss (C5 E5 G5; G4 D4), quiet.
  var END_NOTES = { win: [523, 659, 784], lose: [392, 294] };
  function endNotes(result) { Shell.notes(END_NOTES[result] || [], 420, 0.16, NOTE_GAP_MS); }
  // The named cues the shared kits play, so most games make a sound with no code of their own. Quiet and short: wood and felt,
  // not beeps. A cue (other than the end's) inside CUE_GAP_MS of the last one is dropped: a board redrawn, a pile of cards flipping
  // at once, and a kit's own capture cue wins over the generic place the board's redraw would add.
  var CUE_GAP_MS = 45, RIGHT_GAP_MS = 110, CARD_GAP_MS = 55, lastCueAt = 0;
  var CUES = {
    place: function () { Shell.click('wood'); },
    move: function () { Shell.click('lift'); },
    capture: function () { Shell.click('wood'); Shell.tone(196, 90, 0.08, 25); },
    flip: function () { Shell.click('lift'); },
    deal: function () { Shell.click('lift'); Shell.click('lift', CARD_GAP_MS); Shell.click('place', CARD_GAP_MS * 2); },
    win: function () { endNotes('win'); },
    lose: function () { endNotes('lose'); },
    tick: function () { Shell.tone(988, 45, 0.05); },
    error: function () { Shell.tone(165, 110, 0.08); },
    right: function () { Shell.tone(660, 110, 0.12); Shell.tone(880, 160, 0.12, RIGHT_GAP_MS); },
    wrong: function () { Shell.tone(196, 160, 0.12); }
  };
  Shell.cue = function (name) {
    var now = Date.now(), fn = CUES[name], ending = name === 'win' || name === 'lose';
    if (!fn || !Shell.sound() || !userActive() || (!ending && now - lastCueAt < CUE_GAP_MS)) return;   // no tap yet: no sound
    lastCueAt = now; fn();
  };
  // A game with no cue of its own (tiles, words, a puzzle's board) still answers an accepted input: a tap or key that changes the
  // page, with no cue played since, gets a soft tick. The page is watched only for a moment after each input, never standing; the
  // Menu, sheets and the splash are the shell's, not the game's, and stay as they are. A key held down does not repeat it.
  var TAP_HEARD_MS = 250, TAP_GAP_MS = 150, TAP_SKIP = '.gs-menu-btn, .gs-sheet, .gs-splash, .gs-moment, .gs-rest, .ar-sheet, [hidden]';
  var tapAt = 0, tapSeen = 0, tapWatch = null;
  function inputHeard(e) {
    var t = e.target;
    if (e.repeat || !Shell.sound() || !root.MutationObserver || !d.body || d.documentElement.hasAttribute('data-gs-cues') || (t && t.closest && t.closest(TAP_SKIP))) return;   // data-gs-cues: a page that plays its own
    tapAt = Date.now();
    if (tapWatch) tapWatch.disconnect();
    tapWatch = new root.MutationObserver(function () {
      var now = Date.now();
      tapWatch.disconnect();
      if (now - tapAt > TAP_HEARD_MS || lastCueAt >= tapAt || now - tapSeen < TAP_GAP_MS) return;
      tapSeen = now; Shell.cue('tick');
    });
    tapWatch.observe(d.body, { childList: true, subtree: true, attributes: true, characterData: true });
    root.setTimeout(function () { if (tapWatch && Date.now() - tapAt >= TAP_HEARD_MS) tapWatch.disconnect(); }, TAP_HEARD_MS + 20);
  }
  d.addEventListener('pointerdown', inputHeard, true);
  d.addEventListener('keydown', inputHeard, true);
  // Where the stamp lands: in the free space under what the page shows, never on it; with no such space, where the overlay puts it.
  // A centred page has half its spare room under it: a band too low for the full stamp takes a smaller one, down to STAMP_TIGHT_PX.
  var STAMP_PX = 84, STAMP_ROOM_PX = 132, STAMP_TIGHT_PX = 72;
  function stampSpot(overlay) {
    var at = overlay.querySelector('.gs-m-at'), H = root.innerHeight || 0, base = overlay.getBoundingClientRect().top, bottom = 0, y;
    Array.prototype.forEach.call(d.body.querySelectorAll('*'), function (e) {
      if (e.children.length || e.closest('.gs-moment, .ar-sheet, .gs-rest, .ar-bar, script, style')) return;
      var r = e.getBoundingClientRect(), cs = root.getComputedStyle(e);
      if (!r.width || !r.height || cs.position === 'fixed' || cs.visibility === 'hidden') return;
      if (r.bottom <= H - STAMP_PX / 2) bottom = Math.max(bottom, r.bottom);
      else if (r.top < H && r.height >= STAMP_ROOM_PX) bottom = H;   // a board that runs to the bottom leaves no room (a thin footer line down there does not count)
    });
    // Room: the middle of it. None: the stamp keeps its place in the overlay (a spot above the overlay would be clipped away).
    var room = H - bottom;
    if (!at || room < STAMP_TIGHT_PX) return;
    at.style.top = Math.round(bottom + room / 2 - base) + 'px';
    if (room < STAMP_ROOM_PX) at.style.transform = 'scale(' + (room / STAMP_ROOM_PX).toFixed(3) + ')';
  }
  function momentNode() {
    var kids = [h('i', { class: 'gs-m-ring' }), h('img', { class: 'gs-m-stamp', src: HOME + 'mark.svg', alt: '' })], i, a, r;
    for (i = 0; i < SCATTER; i++) {
      a = i * GOLDEN; r = SCATTER_REACH * (0.55 + 0.45 * ((i * 7) % 5) / 4);
      kids.push(h('i', { class: 'gs-m-bit gs-m-bit' + (i % 3), style: '--dx:' + Math.round(Math.cos(a) * r) + 'px;--dy:' + Math.round(Math.sin(a) * r) + 'px;--s:' + (6 + (i % 4) * 2) + 'px' }));
    }
    var rain = [];
    for (i = 0; i < CONFETTI; i++) {   // each piece's place, drift, turn and start is a function of its number: the same fall every win
      rain.push(h('i', { class: 'gs-m-conf gs-m-conf' + (i % CONFETTI_COLOURS), style: '--x:' + (((i * 0.618034) % 1) * 100).toFixed(1) + '%;--sway:' + (((i * 37) % 11) - 5) * 9 + 'px;--turn:' + (((i * 53) % 9) - 4) * 150 + 'deg;--delay:' + ((i * 29) % 13) * 40 + 'ms;--fall:' + (1050 + ((i * 17) % 7) * 70) + 'ms' }));
    }
    return h('div', { class: 'gs-moment', 'aria-hidden': 'true' }, [h('div', { class: 'gs-m-rain' }, rain), h('div', { class: 'gs-m-at' }, kids)]);
  }
  // A loss, dignified and still a moment: the board goes quiet (desaturated, dimmed), a ring closes in and the pebble settles in the middle.
  function lossNode() {
    return h('div', { class: 'gs-moment gs-moment-lose', 'aria-hidden': 'true' }, [h('div', { class: 'gs-m-at' }, [h('i', { class: 'gs-m-ring' }), h('img', { class: 'gs-m-stamp', src: HOME + 'mark.svg', alt: '' })])]);
  }
  // The figures in the chips count up from nothing; the chip says its final value to a screen reader at once.
  function countUp(chips) {
    chips.forEach(function (c) {
      if (c.classList.contains('gs-chip-static')) return;
      var b = c.querySelector('b'), to = b ? parseInt(b.textContent, 10) : NaN, text = b && b.textContent;
      if (!b || !/^\d+$/.test(text) || to < 2) return;
      c.setAttribute('aria-label', c.textContent);
      var t0 = null;
      (function step(now) {
        if (!b.isConnected) return;
        t0 = t0 === null ? now : t0;
        var k = Math.min(1, (now - t0) / COUNT_MS);
        b.textContent = k < 1 ? String(Math.round(to * (1 - Math.pow(1 - k, 3)))) : text;
        if (k < 1) root.requestAnimationFrame(step);
      })(root.performance ? root.performance.now() : 0);
      b.textContent = '0';
    });
  }
  // After a finished game's sheet is closed the board is not a dead end: the result and a large New game stay on it, over the
  // bottom of the screen, until a new game starts (by this button, the Menu, the game's own button or a discarded save).
  var rest = null;
  function clearRest() { if (rest) { rest.remove(); rest = null; } }
  Shell.clearRest = clearRest;
  function showRest(title, label, onNew) {
    clearRest();
    if (watching) return;   // a demo plays on a board of its own: the player's last result is not its to show
    var btn = h('button', { class: 'ar-btn gs-primary gs-rest-new', type: 'button', text: label });
    btn.addEventListener('click', function () { onNew(); });
    rest = h('div', { class: 'gs-rest', role: 'status' }, [h('p', { text: title }), btn]);
    d.body.appendChild(rest);
    if (newBtn) newBtn.addEventListener('click', clearRest, { once: true });
  }
  // ── results: what was played, kept on this device ──
  // Every finished game (the end sheet) is counted once: its page's played and won, and a daily its day. Nothing leaves the
  // device. Stats are a page to look at (Menu > Stats > All games, the shelf's Daily row), never a badge or a nag.
  var STATS_KEY = 'zimi.games.stats', STATS_DAYS_KEPT = 400, STATS_TOP_GAMES = 8, COPIED_MS = 1600;
  // Zimi's shell writes the signed-in player's name here (app.js SK.GAMES_PERSON); the share line's name is the player's choice.
  var PERSON_KEY = 'zimi_games_person', SIGNED_KEY = 'zimi_games_signed', SHARE_NAME_KEY = 'zimi.games.shareName';
  function blankStats() { return { v: 1, g: {}, days: {}, best: 0 }; }
  function readStats() {
    try { var v = JSON.parse(root.localStorage.getItem(STATS_KEY)); if (v && v.v === 1 && v.g && v.days) return v; } catch (e) { /* blocked */ }
    return blankStats();
  }
  function dayBefore(day) {
    var m = DAY_RE.exec(day), t = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3] - 1));
    return t.getUTCFullYear() + '-' + String(t.getUTCMonth() + 1).padStart(2, '0') + '-' + String(t.getUTCDate()).padStart(2, '0');
  }
  // Days in a row with a daily done (of one page, or of any), ending today, or yesterday while today's is still to play.
  function streakOf(all, today, page) {
    var done = function (day) { var x = all.days[day]; return !!x && (page ? !!x[page] : Object.keys(x).length > 0); };
    var day = done(today) ? today : dayBefore(today), n = 0;
    while (isDay(day) && done(day)) { n++; day = dayBefore(day); }
    return n;
  }
  function addResult(all, page, result, daily) {
    if (page === '__proto__' || page === 'constructor' || page === 'prototype') return;
    if (daily === '__proto__' || daily === 'constructor' || daily === 'prototype') daily = null;
    var g = all.g[page] || (all.g[page] = { n: 0, w: 0 });
    g.n++;
    if (result === 'win') g.w++;
    if (daily) {
      (all.days[daily] || (all.days[daily] = {}))[page] = result;
      Object.keys(all.days).sort().slice(0, -STATS_DAYS_KEPT).forEach(function (k) { delete all.days[k]; });
      all.best = Math.max(all.best || 0, streakOf(all, daily));
    }
    return all;
  }
  var ACHIEVEMENTS = [
    ['firstWin', function (t) { return t.wins >= 1; }], ['firstDaily', function (t) { return t.dailies >= 1; }],
    ['tenGames', function (t) { return t.finished >= 10; }], ['fiveKinds', function (t) { return t.kinds >= 5; }],
    ['fiveInDay', function (t) { return t.mostInDay >= 5; }], ['week', function (t) { return t.best >= 7; }],
    ['hundred', function (t) { return t.finished >= 100; }], ['month', function (t) { return t.best >= 30; }]
  ];
  function totals(all, today) {
    var t = { finished: 0, wins: 0, kinds: 0, dailies: 0, mostInDay: 0, streak: streakOf(all, today), best: all.best || 0 };
    Object.keys(all.g).forEach(function (p) { t.finished += all.g[p].n; t.wins += all.g[p].w; t.kinds++; });
    Object.keys(all.days).forEach(function (k) { var n = Object.keys(all.days[k]).length; t.dailies += n; t.mostInDay = Math.max(t.mostInDay, n); });
    t.best = Math.max(t.best, t.streak);
    t.earned = ACHIEVEMENTS.filter(function (a) { return a[1](t); }).map(function (a) { return a[0]; });
    return t;
  }
  Shell.stats = { read: readStats, add: addResult, streak: streakOf, totals: totals, dayBefore: dayBefore, ACHIEVEMENTS: ACHIEVEMENTS.map(function (a) { return a[0]; }) };
  // The day a round counts for as a daily, or null: a seeded daily's date; an own-daily game's round when it says it is the day's.
  function roundDaily() {
    if (game.daily) return game.daily() ? Shell.day() : null;
    return Shell.daily && Shell.daily.kind !== 'own' ? Shell.daily.day : null;
  }
  // Counted once a game: the player touched it since the page opened or since the last count (a finished game that comes back from
  // its save opens on a new game, uncounted), and a Watch and learn demo is never the player's.
  // A round counts for the day it began: an own-daily game played across midnight is still that day's.
  var touched = false, roundDay = null;
  if (d) ['pointerdown', 'keydown'].forEach(function (t) {
    d.addEventListener(t, function (e) {
      if (e.target && e.target.closest && e.target.closest('.ar-bar, .ar-sheet, .gs-watch')) return;
      touched = true;
      dayStarted();
    }, true);
  });
  function countResult(result) {
    if (!touched || !Shell.mayRecord()) return null;
    touched = false;
    var day = roundDaily() && (roundDay || roundDaily());   // still a daily round, and the day it began
    roundDay = null;
    var all = readStats();
    if (day && all.days[day] && all.days[day][PAGE]) return day;   // the day's daily is counted once, however often it is opened
    all = addResult(all, PAGE, result, day);
    try { root.localStorage.setItem(STATS_KEY, JSON.stringify(all)); } catch (e) { /* full or blocked: play on */ }
    if (day) dayRun(day, result);
    return day;
  }
  // ── a daily's run, for this server's boards ──
  // The day's own key holds each game's run: when the player first touched it (kept, so a daily picked up again later counts
  // from its start) and, once it ends, how it ended and how long it took. Only the last week is kept.
  var DAY_RUN_PREFIX = 'zimi.games.day.', DAY_RUNS_KEPT = 7;
  function dayRuns(day) { try { var v = JSON.parse(root.localStorage.getItem(DAY_RUN_PREFIX + day)); return v && typeof v === 'object' ? v : {}; } catch (e) { return {}; } }
  function putDayRuns(day, runs) {
    try {
      root.localStorage.setItem(DAY_RUN_PREFIX + day, JSON.stringify(runs));
      var old = [];
      for (var i = 0; i < root.localStorage.length; i++) { var k = root.localStorage.key(i); if (k && k.indexOf(DAY_RUN_PREFIX) === 0) old.push(k); }
      old.sort().slice(0, -DAY_RUNS_KEPT).forEach(function (k) { root.localStorage.removeItem(k); });
    } catch (e) { /* full or blocked: the board goes without it */ }
  }
  function dayStarted() {
    var day = roundDay || roundDaily();   // an own-daily game's round too, opened from its ordinary page
    if (!day || (Shell.isWatching && Shell.isWatching())) return;
    roundDay = day;
    var runs = dayRuns(day);
    if (runs[PAGE]) return;
    runs[PAGE] = { start: Date.now() };
    putDayRuns(day, runs);
  }
  function dayRun(day, result) {
    var runs = dayRuns(day), run = runs[PAGE] || {};
    if (run.r) return;
    var now = Date.now();
    runs[PAGE] = { start: run.start || now, r: result, ms: Math.max(0, now - (run.start || now)) };
    putDayRuns(day, runs);
  }

  // ── a game's best, in one shape for every board ──
  // zimi.games.best.<page>: {score, better: 'high'|'low', at}. Each game keeps its own best its own way; this reads it (the
  // first time too, so a best from before the boards counts) and keeps the one shape beside it.
  var BEST_PREFIX = 'zimi.games.best.';
  var scoreOf = function (key, field) { return function () { try { var v = JSON.parse(root.localStorage.getItem(key)); return v && typeof v[field] === 'number' ? v[field] : null; } catch (e) { return null; } }; };
  var BOARDS = {
    '2048.html': { better: 'high', read: scoreOf('zimi.games.2048.best', 'score'), house: [24000, 2400] },
    'bricks.html': { better: 'high', read: scoreOf('zimi.games.bricks.best', 'score'), house: [4200, 600] },
    'stacker.html': { better: 'high', read: scoreOf('zimi.games.stacker.best', 'score'), house: [30000, 2000] },
    'crossing.html': { better: 'high', read: scoreOf('zimi.games.crossing.best', 'score'), house: [1200, 150] },
    'lander.html': { better: 'high', read: scoreOf('zimi.games.lander.best', 'score'), house: [2500, 300] },
    'lastline.html': { better: 'high', read: scoreOf('zimi.games.lastline.best', 'score'), house: [9000, 900] },
    'muncher.html': { better: 'high', read: scoreOf('zimi.games.muncher.best', 'score'), house: [12000, 1200] },
    'pinball.html': { better: 'high', read: scoreOf('zimi.games.pinball.best', 'score'), house: [150000, 15000] },
    'rocks.html': { better: 'high', read: scoreOf('zimi.games.rocks.best', 'score'), house: [25000, 2500] },
    'echo.html': { better: 'high', read: scoreOf('zimi.games.echo.best', 'length'), house: [20, 5] }
  };
  Shell.BOARDS = BOARDS;
  function bestNow(page) {
    try { var v = JSON.parse(root.localStorage.getItem(BEST_PREFIX + page)); return v && typeof v.score === 'number' ? v : null; } catch (e) { return null; }
  }
  // The game's own best, carried into the one shape when it is better than what is kept there.
  function syncBest(page) {
    var b = BOARDS[page];
    if (!b) return;
    var score = b.read(), kept = bestNow(page);
    if (typeof score !== 'number' || !(score > 0)) return;
    if (kept && kept.better === b.better && (b.better === 'high' ? kept.score >= score : kept.score <= score)) return;
    try { root.localStorage.setItem(BEST_PREFIX + page, JSON.stringify({ score: score, better: b.better, at: Date.now() })); } catch (e) { /* blocked */ }
  }
  Shell.syncBest = syncBest;
  syncBest(PAGE);

  // ── this server's boards ──
  // Asked of Zimi (/games/board) when the board is opened, never on the way to a game. Only for a player signed in: the boards
  // name the people on this server. An arcade game's board starts as a house table, cabinet style, that real scores push down.
  var HOUSE_INITIALS = ['ACE', 'BOB', 'CJM', 'DOT', 'EVA', 'FOX', 'GUS', 'HAL', 'IKE', 'JAY', 'KIT', 'LOU', 'MAX', 'NED', 'OLA', 'PAZ',
    'RAY', 'SAM', 'TED', 'UMA', 'VIC', 'WES', 'YUL', 'ZOE'];
  var HOUSE_ROWS = 8, BOARD_ROWS = 10;
  function houseTable(page) {
    var b = BOARDS[page];
    if (!b || !b.house) return [];
    var top = b.house[0], low = b.house[1], step = Math.pow(low / top, 1 / (HOUSE_ROWS - 1)), seed = fnv1a('zimi-house|' + page), out = [];
    for (var i = 0; i < HOUSE_ROWS; i++) {
      var raw = top * Math.pow(step, i), unit = raw >= 1000 ? 50 : raw >= 100 ? 10 : 1;
      var who = HOUSE_INITIALS[(seed + i * 7) % HOUSE_INITIALS.length];
      out.push({ name: who, score: Math.max(unit, Math.round(raw / unit) * unit), house: true });
    }
    return out;
  }
  function fmtRunTime(ms) {
    var sec = Math.round(ms / 1000), m = Math.floor(sec / 60), s2 = sec % 60;
    return (m >= 60 ? Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0') : String(m)) + ':' + String(s2).padStart(2, '0');
  }
  // A row: rank, name and value. The viewer's own row says so in words as well as colour; a daily left unsolved or unfinished is
  // the quiet row, never as loud as a time.
  function boardRow(i, name, value, cls, you) {
    return h('li', { class: 'gs-board-row' + (cls ? ' ' + cls : '') + (you ? ' gs-you' : '') }, [h('span', { class: 'gs-board-rank', text: String(i + 1) }),
      h('span', { class: 'gs-board-name' }, [name, you ? h('span', { class: 'gs-you-mark', text: ' ' + T('board.youMark') }) : null]), h('span', { class: 'gs-board-val', text: value })]);
  }
  function boardList(rows) { return h('ol', { class: 'gs-board' }, rows); }
  function boardBody(page, j, day) {
    var F = function (n) { return root.ZimiText ? root.ZimiText.number(n) : String(n); }, out = [];
    if (day && DAILY[page]) {
      out.push(h('h3', { class: 'gs-subhead', text: T('board.today') }));
      out.push(j.runs.length ? boardList(j.runs.map(function (r, i) {
        return boardRow(i, r.name, r.r === 'win' ? fmtRunTime(r.ms) : T('board.r.' + r.r), r.r === 'win' ? '' : 'gs-board-quiet', r.you);
      })) : h('p', { class: 'gs-text', text: T('board.noneToday') }));
    }
    if (BOARDS[page]) {
      var real = j.best.map(function (b) { return { name: b.name, score: b.score, you: b.you }; });
      var all = real.concat(houseTable(page)).sort(function (a, b) { return b.score - a.score; }).slice(0, BOARD_ROWS);
      out.push(h('h3', { class: 'gs-subhead', text: T('board.allTime') }));
      out.push(boardList(all.map(function (b, i) { return boardRow(i, b.name, F(b.score), b.house ? 'gs-house' : '', !b.house && b.you); })));
      if (all.some(function (b) { return b.house; })) out.push(h('p', { class: 'gs-board-note', text: T('board.house') }));
    }
    out.push(boardSwitch(j));
    return out;
  }
  // Whether the player is on this server's boards: theirs to choose, on until they turn it off (kept with their games).
  var BOARD_ON_KEY = 'zimi.games.board';
  function boardSwitch(j) {
    if (!j.you || !j.you.name) return h('p', { class: 'gs-board-note', text: T('board.nameFirst') });
    var box = h('input', { type: 'checkbox', class: 'gs-board-on' });
    box.checked = j.you.on;
    box.addEventListener('change', function () { try { root.localStorage.setItem(BOARD_ON_KEY, box.checked ? 'on' : 'off'); } catch (e) { /* blocked */ } });
    return h('label', { class: 'gs-share-name gs-board-me' }, [box, h('span', { text: T('board.showMe') })]);
  }
  function boardFetch(q) {
    return root.fetch('/games/board?' + q, { credentials: 'same-origin' }).then(function (r) {
      if (r.status === 401) return { signedOut: true };
      return r.ok ? r.json() : null;
    }).catch(function () { return null; });
  }
  function boardMessage(key) { return [h('p', { class: 'gs-text', text: T(key) })]; }
  // One game's boards, as a sheet: today's daily (when the game has one) and its best scores (an arcade game).
  Shell.boardSheet = function (page) {
    page = page || PAGE;
    syncBest(page);
    withDay(function (day) {
      boardFetch('page=' + encodeURIComponent(page) + '&day=' + encodeURIComponent(day)).then(function (j) {
        var body = !j ? boardMessage('board.unreachable') : j.signedOut ? boardMessage('board.signIn') : boardBody(page, j, day);
        Shell.sheet({ title: T('board.title', { game: pageName(page) }), body: body, actions: [{ label: T('shell.close'), primary: true }] });
      });
    });
  };
  Shell.boardParts = { house: houseTable, dayRuns: dayRuns, dayRun: dayRun };   // the tests' handle
  Shell.hasBoard = function (page) { page = page || PAGE; return !!(DAILY[page] || BOARDS[page]); };
  // The server's dailies today: each one played here, who leads it and how many played.
  function serverBoardsInto(box) {
    withDay(function (day) {
      boardFetch('day=' + encodeURIComponent(day)).then(function (j) {
        box.textContent = '';
        if (!j || j.signedOut) { box.appendChild(h('p', { class: 'gs-text', text: T(j ? 'board.signIn' : 'board.unreachable') })); return; }
        var pages = Object.keys(j.games).sort(function (a, b) { return j.games[b].n - j.games[a].n; });
        if (!pages.length) { box.appendChild(h('p', { class: 'gs-text', text: T('board.noneToday') })); return; }
        // A row a game: its name, who leads and how many played; a tap opens that game's board.
        box.appendChild(boardList(pages.map(function (p) {
          var g = j.games[p], lead = g.lead;
          var leads = T('board.leads', { name: lead.name, n: g.n }) + (lead.you ? ' ' + T('board.youMark') : '');
          var open = h('button', { class: 'gs-board-day', type: 'button' }, [
            h('span', { class: 'gs-board-name' }, [h('span', { text: pageName(p) }), h('small', { class: lead.you ? 'gs-you' : '', text: leads })])]);
          open.addEventListener('click', function () { Shell.boardSheet(p); });
          return h('li', { class: 'gs-board-row gs-board-row-day' }, [open]);
        })));
        box.appendChild(boardSwitch(j));
      });
    });
  }
  // The page's name in the player's language, for the stats and the share line.
  function pageName(page) {
    var m = /^(puzzles\/)?([^/]+)\.html$/.exec(page || '');
    return (m && gameWord((m[1] ? 'puzzles.' : '') + m[2], 'title')) || (page === PAGE ? titleOf() : page);
  }
  // Copy (or, on a phone, the system's share sheet) the text; the button says what happened, where the finger is.
  Shell.share = function (text, btn) {
    var nav = root.navigator || {}, label = btn ? btn.textContent : '';
    var told = function (key) { if (!btn) return; btn.textContent = T(key); root.setTimeout(function () { btn.textContent = label; }, COPIED_MS); };
    var coarse = root.matchMedia && root.matchMedia('(pointer: coarse)').matches;
    // The clipboard first, then a hidden field and the old copy command (a frame without the clipboard permission has no other way).
    var copy = function () {
      var fall = function () {
        var ok = false, box = d && d.createElement && d.createElement('textarea');
        try {
          if (box && d.body) { box.value = text; box.setAttribute('readonly', ''); box.style.cssText = 'position:fixed;opacity:0;top:0'; d.body.appendChild(box); box.select(); ok = !!d.execCommand('copy'); box.remove(); }
        } catch (e) { ok = false; }
        told(ok ? 'shell.copied' : 'shell.copyFail');
      };
      try { nav.clipboard.writeText(text).then(function () { told('shell.copied'); }, fall); } catch (e) { fall(); }
    };
    // A page in a frame may not be allowed the system's share sheet: then it copies, and the button says so (silence was the failure).
    if (coarse && nav.share) {
      try { return nav.share({ text: text }).catch(function (e) { if (!e || e.name !== 'AbortError') copy(); /* the person closing the share sheet is not a failure */ }); } catch (e) { return copy(); }
    }
    copy();
  };
  // The daily's line to paste: the game and the date, the result as a square (or the game's own squares) with its chips, the streak.
  // Nothing in it gives the day's answer away.
  var RESULT_SQUARE = { win: '🟩', lose: '🟥', draw: '🟨', over: '⬜' };
  // The signed-in player's name, as Zimi's shell keeps it for the games (none: not signed in, or password off).
  function personName() { try { return root.localStorage.getItem(PERSON_KEY) || ''; } catch (e) { return ''; } }
  function signedIn() { try { return root.localStorage.getItem(SIGNED_KEY) === '1'; } catch (e) { return false; } }
  // Whether the share line carries that name: the player's choice, off until they turn it on.
  function shareWithName() { try { return root.localStorage.getItem(SHARE_NAME_KEY) === 'on'; } catch (e) { return false; } }
  function shareText(day, result, chips) {
    var who = shareWithName() ? personName() : '';
    var lines = [(who ? who + ' · ' : '') + T('daily.share', { game: pageName(PAGE), day: day })];
    lines.push(game.share ? game.share() : [RESULT_SQUARE[result] || RESULT_SQUARE.over].concat(chips.map(function (c) { return c[0] + ' ' + c[1]; })).join(' '));
    var n = streakOf(readStats(), day, PAGE);
    if (n > 1) lines.push(T('daily.streak', { n: n }));
    return lines.join('\n');
  }
  // The daily's streak, in the end sheet of every daily the same way (a game that keeps its own streak chip says `ownStreak`).
  function streakLine(day) {
    var n = streakOf(readStats(), day);
    return n ? h('p', { class: 'gs-daily-streak', text: T('daily.streakLabel') + ': ' + T('daily.streakDays', { n: n }) }) : null;
  }
  function shareRow(day, result, chips) {
    var btn = h('button', { class: 'ar-btn gs-share', type: 'button', text: T('daily.shareIt') });
    btn.addEventListener('click', function () { Shell.share(shareText(day, result, chips), btn); });
    var kids = [h('span', { class: 'gs-daily-tag', text: T('daily.tag') })];
    if (personName()) {
      var box = h('input', { type: 'checkbox', class: 'gs-share-name-box' });
      box.checked = shareWithName();
      box.addEventListener('change', function () { try { root.localStorage.setItem(SHARE_NAME_KEY, box.checked ? 'on' : 'off'); } catch (e) { /* blocked */ } });
      kids.push(h('label', { class: 'gs-share-name' }, [box, h('span', { text: T('daily.shareName') })]));
    }
    kids.push(btn);
    return h('div', { class: 'gs-share-row' }, kids);
  }
  // Who these stats are (signed in): the name, a tap away from changing it in Zimi.
  function personLine() {
    if (!signedIn()) return null;
    var who = personName();
    var change = h('button', { class: 'gs-person-change', type: 'button', text: T(who ? 'stats.changeName' : 'stats.setName') });
    change.addEventListener('click', function () { try { root.parent.postMessage({ zimi: 'games-edit-name' }, root.location.origin); } catch (e) { /* not in Zimi */ } });
    return h('p', { class: 'gs-person' }, [h('span', { text: who ? T('stats.playingAs', { name: who }) : T('stats.noName') }), change]);
  }
  // The stats page: the streak line first, then the totals, then what was earned (quiet, never announced).
  // The day the stats count to: a daily's, else the server's (asked once), so the streak here is the shelf's.
  function withDay(fn) { if (Shell.daily) fn(Shell.daily.day); else Shell.serverDay().then(fn); }
  function statsBody(day) {
    var all = readStats(), t = totals(all, day), F = function (n) { return root.ZimiText ? root.ZimiText.number(n) : String(n); };
    var lines = [[T('daily.streakLabel'), T('daily.streakDays', { n: t.streak })], [T('stats.best'), T('daily.streakDays', { n: t.best })],
      [T('stats.dailies'), F(t.dailies)], [T('stats.finished'), F(t.finished)], [T('stats.wins'), F(t.wins)], [T('stats.kinds'), F(t.kinds)]];
    var most = Object.keys(all.g).sort(function (a, b) { return all.g[b].n - all.g[a].n; }).slice(0, STATS_TOP_GAMES)
      .map(function (p) { return [pageName(p), T('stats.playedWon', { played: T('stats.played', { n: all.g[p].n }), won: T('stats.wonCount', { n: all.g[p].w }) })]; });   // numbers, not text: each count picks its own plural form
    var earned = h('ul', { class: 'gs-earned' }, ACHIEVEMENTS.map(function (a) {
      var got = t.earned.indexOf(a[0]) >= 0, name = T('stats.a.' + a[0]);
      return h('li', { class: got ? 'gs-got' : '', 'aria-label': got ? name : T('stats.notYet', { name: name }) }, [h('span', { 'aria-hidden': 'true', text: got ? '✓' : '–' }), h('span', { 'aria-hidden': 'true', text: name })]);
    }));
    var boards = null;
    if (signedIn()) {
      boards = h('div', { class: 'gs-boards' });
      serverBoardsInto(boards);
    }
    return [personLine(), h('div', { class: 'gs-stats' }, [statRows(lines)])].filter(Boolean)
      .concat(boards ? [h('h3', { class: 'gs-subhead', text: T('board.serverToday') }), boards] : []).concat(most.length ? [h('h3', { class: 'gs-subhead', text: T('stats.most') }), h('div', { class: 'gs-stats' }, [statRows(most)])] : [])
      .concat([h('h3', { class: 'gs-subhead', text: T('stats.earned') }), earned]);
  }
  Shell.statsSheet = function () { withDay(function (day) { Shell.sheet({ title: T('stats.title'), body: statsBody(day), actions: [{ label: T('shell.close'), primary: true }] }); }); };

  // End sheets still waiting on their beat, and the ones up: a demo starting takes both away (a saved game's result comes back late).
  var waitingEnds = [], liveEnds = [];
  function dropEnds() {
    waitingEnds.forEach(function (stop) { stop(); }); waitingEnds = [];
    liveEnds.forEach(function (api) { if (api && api.close) api.close(); }); liveEnds = [];
    clearRest();
  }
  Shell.endSheet = function (opts) {
    if (restoring && !Shell.daily && !finishedHere()) { restoredEnd = true; return; }
    if (!restoring && !watching) finishedHere(true);
    if (watching) return;   // a demo ends in its own sentence: no end sheet, no count, no board
    countResult(opts.result || 'over');
    var daily = roundDaily();
    if (daily) opts = Object.assign({}, opts, { extra: (opts.extra || []).concat([opts.ownStreak ? null : streakLine(daily), shareRow(daily, opts.result, opts.stats || [])]).filter(Boolean) });
    syncBest(PAGE);   // the game has kept its own best by the time it ends; the board's shape follows it
    if (Shell.hasBoard() && signedIn()) {
      var boardBtn = h('button', { class: 'gs-person-change gs-board-open', type: 'button', text: T('board.open') });
      boardBtn.addEventListener('click', function () { Shell.boardSheet(); });
      opts = Object.assign({}, opts, { extra: (opts.extra || []).concat([boardBtn]) });
    }
    // `title`: the caller's own headline, already in the player's language ("2nd of 5", "Solved"), over the result's.
    var title = opts.title ? String(opts.title) : opts.name ? T(opts.team ? 'shell.end.winsTeam' : 'shell.end.wins', { name: opts.name }) : T(END_TITLES[opts.result] || END_TITLES.over);
    // A figure that is a name and not an amount (a year) says [label, value, 'static']: it never counts up from nothing.
    var chips = (opts.stats || []).slice(0, 2).map(function (s) { return h('span', { class: 'gs-chip' + (s[2] === 'static' ? ' gs-chip-static' : '') }, [h('span', { text: s[0] }), h('b', { text: String(s[1]) })]); });
    var begin = function () { assisted = false; dirty = false; clearRest(); if (Shell.daily) leaveDaily(); else if (opts.onNew) opts.onNew(); else if (newBtn) newBtn.click(); };
    // A game with options of its own offers them first (Next puzzle and the like are not a new game: they go straight on).
    var newGame = function () { if (opts.newLabel) begin(); else offerNew(begin, function () { showRest(title, label, newGame); }); };
    var length = opts.result === 'win' ? BEAT_MS : opts.result === 'lose' ? LOSS_BEAT_MS : 0;
    var after = opts.after === undefined ? (length && !reducedMotion() ? length : SHEET_GUARD_MS) : opts.after;
    // A win or a loss always gets its whole beat, even when a game asks for a shorter wait for its own flourish.
    if (length && after > 0 && !reducedMotion()) after = Math.max(after, length);
    var beat = length > 0 && after > 0 && !reducedMotion(), shown = false, opened = null, timers = [], overlay = null, release = function () {};
    var label = opts.newLabel || T('shell.menu.new');
    var show = function () {
      if (shown) return;
      shown = true; release(); clearRest();
      if (watching) return;
      if (!beat) Shell.cue(opts.result);   // with no beat the sheet is the end (a saved end shown again is silent)
      var started = false, api = Shell.sheet({
        title: title, text: opts.text, guard: true, end: true,
        onClose: function () { if (!started) showRest(title, label, newGame); if (opts.onClose) opts.onClose(); },
        body: (chips.length ? [h('div', { class: 'gs-chips' }, chips)] : []).concat(opts.extra || []),
        actions: [{ label: T('shell.close') }, { label: label, primary: true, keep: true, onclick: function () { started = true; api.close(); newGame(); } }]
      });
      opened = api && api.el; liveEnds.push(api);
      var card = opened && opened.querySelector('.ar-sheet-card');
      if (card && opts.result && !reducedMotion()) card.classList.add('gs-end-' + opts.result);
      if (opts.result === 'win' && !reducedMotion()) countUp(chips);
    };
    if (!(after > 0)) { show(); return; }
    haptic(opts.result);
    if (beat) {
      // The moment lands in the last stretch before the sheet; a game that took longer on its own flourish has finished by then.
      timers.push(root.setTimeout(function () { if (!shown) { overlay = opts.result === 'win' ? momentNode() : lossNode(); d.body.appendChild(overlay); stampSpot(overlay); Shell.cue(opts.result); } }, Math.max(0, after - length)));
    }
    // A tap or key anywhere skips the beat (the sheet is up at once); a tap on the bar (Menu, Back) is the player doing something else.
    var armedAt = Date.now();
    var skip = function (e) {
      if (shown) return;
      // The burst of taps that made the winning move (a double tap, a second finger) is not a request to skip.
      if (Date.now() - armedAt < SKIP_GRACE_MS) return;
      var bar = e.target && e.target.closest && e.target.closest('.ar-bar');
      release();
      if (bar) { shown = true; return; }
      show();
      // The tap that skipped the beat must not also press a button of the sheet it brought up.
      var up = opened;
      if (up) { up.style.pointerEvents = 'none'; root.setTimeout(function () { up.style.pointerEvents = ''; }, SKIP_SETTLE_MS); }
    };
    release = function () {
      timers.forEach(root.clearTimeout); timers = [];
      // The stamp stays under the sheet's scrim and fades with it, rather than vanishing as the sheet arrives.
      if (overlay) { var gone = overlay; gone.classList.add('gs-m-out'); root.setTimeout(function () { gone.remove(); }, MOMENT_OUT_MS); overlay = null; }
      ['pointerdown', 'keydown'].forEach(function (ev) { d.removeEventListener(ev, skip, true); });
    };
    ['pointerdown', 'keydown'].forEach(function (ev) { d.addEventListener(ev, skip, true); });
    timers.push(root.setTimeout(show, after));
    waitingEnds.push(function () { shown = true; release(); });
  };

  // ── the Menu sheet ──
  var sheet, card, paneStack = [], opener = null, watchPaused = false;
  function ensureSheet() {
    if (sheet) return;
    card = h('div', { class: 'ar-sheet-card gs-card', role: 'dialog', 'aria-modal': 'true', 'aria-label': titleOf(), tabindex: '-1' });
    sheet = h('div', { class: 'ar-sheet gs-sheet', hidden: '' }, [card]);
    sheet.addEventListener('pointerdown', function (e) { if (e.target === sheet) dismissMenu(); });
    sheetKeys(sheet, card, function () { if (paneStack.length > 1) back(); else dismissMenu(); }, false);
    // Enter on the splash itself (focus is on the sheet, not in a control) is its main button: New game, or Resume.
    card.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' || e.target !== card || !introUp()) return;
      var go = card.querySelector('.gs-intro-actions .gs-primary');
      if (go) { e.preventDefault(); e.stopPropagation(); go.click(); }
    });
    d.body.appendChild(sheet);
  }
  // A game's own clock waits while the Menu (and Settings inside it) or any other sheet is open: fn(true) when the first one
  // opens, fn(false) when the last one closes (a sheet opened from the Menu does not release the clock early).
  var holdListeners = [], sheetsUp = 0;
  Shell.onHold = function (fn) { holdListeners.push(fn); };
  function holdSheets(on) {
    sheetsUp = Math.max(0, sheetsUp + (on ? 1 : -1));
    if (on ? sheetsUp === 1 : sheetsUp === 0) holdListeners.forEach(function (fn) { fn(on); });
  }
  function holdAll(on) { Shell.moveTimer.hold(on); Shell.watchHold(on); holdSheets(on); }
  function openMenu() {
    ensureSheet();
    if (!sheet.hidden) return;
    opener = d.activeElement;
    pauseNow('menu');   // a running arcade game waits while the menu is open
    holdAll(true);
    paneStack = [];
    sheet.hidden = false;
    show(rootPane);
  }
  function closeMenu() {
    if (!sheet || sheet.hidden) return;
    sheet.hidden = true; paneStack = [];
    var declined = pendingNew; pendingNew = null;
    if (declined && declined.cancelled) declined.cancelled();
    holdAll(false);
    if (launchUp) { launchUp = false; drawWaitingStart(); }   // closed without New game: the game's own start card is the way in
    if (opener && opener.focus && d.contains(opener)) try { opener.focus(); } catch (e) { /* gone */ }
  }
  Shell.openMenu = openMenu; Shell.closeMenu = closeMenu;

  // A pane is a function that fills the card: show(fn) pushes it, back() pops.
  function show(fn) { paneStack.push(fn); render(); }
  function back() { if (paneStack.length <= 1) { closeMenu(); return; } paneStack.pop(); render(); }   // the first pane's back closes
  function render() {
    var fn = paneStack[paneStack.length - 1];
    card.textContent = '';
    fn();
    // Focus lands on the sheet, never into a control; a pane the person is changing keeps its place in the tab order.
    try { card.focus({ preventScroll: true }); } catch (e) { /* no focus */ }
  }
  function head(title, isRoot) {
    var row = h('div', { class: 'gs-head' + (isRoot ? ' gs-head-root' : '') });
    if (!isRoot) row.appendChild(h('button', { class: 'gs-back', type: 'button', 'aria-label': T('shell.back'), onclick: back }));
    row.appendChild(h('h2', { text: title }));
    row.appendChild(h('button', { class: 'gs-x', type: 'button', 'aria-label': T('shell.close'), onclick: dismissMenu }));
    card.appendChild(row);
  }

  function hasHints() { return !!game.hints || !!d.querySelector(HINT_SELECTOR); }
  function hasTimer() { return !!d.querySelector('#zc-stat') || !!d.querySelector(TIMER_SELECTOR); }
  function hasBacks() { return !!(root.ZimiCards && root.ZimiCards.backsSheet && d.querySelector('.zc-table')); }
  var DIRTY_EVENTS = ['pointerdown', 'keydown'];
  var dirty = false;
  function markDirty(e) { if (e.target && e.target.closest && e.target.closest('main, .zc-table, [role="main"], #stage, canvas')) dirty = true; }
  function underway() { return game.inProgress ? !!game.inProgress() : dirty; }

  // New game: one tap when nothing is under way. When a game is, one pane asks ("Start a new game?" and what is lost),
  // with the game's own options in that same pane and Start last; without options its button says New game.
  function startNew() {
    var go = pendingNew && pendingNew.go;
    pendingNew = null;
    // The last game's end sheet, up under the Menu or still on its beat, goes with it: it never comes back over the new deal.
    assisted = false; dirty = false; dropEnds(); closeMenu(); stopWatching('new');
    if (go) go(); else if (newBtn) newBtn.click();
  }
  // New game from a place with no Menu open (the end sheet, the button left on a finished board): a game with options of its own
  // gets the New game pane first, and Cancel puts back what was there. `go` starts the game; `cancelled` restores the place.
  var pendingNew = null;
  function offerNew(go, cancelled) {
    if (Shell.daily || !menuOptions().length) { go(); return; }
    pendingNew = { go: go, cancelled: cancelled };
    openMenu(); paneStack = []; show(newPane);
  }
  // A daily is one game: New game from it is an ordinary game of the same page, and the daily stays kept (its own save).
  function leaveDaily() {
    writeSave();
    try { root.sessionStorage.setItem(NOSPLASH_KEY, '1'); } catch (e) { /* the splash shows once more */ }
    var q = (root.location.search || '').replace(/([?&])daily=[^&]*&?/, '$1').replace(/[?&]$/, '');
    root.location.replace(root.location.pathname + q + (root.location.hash || ''));
  }
  Shell.leaveDaily = leaveDaily;
  function newGameTapped() {
    if (Shell.daily) { closeMenu(); leaveDaily(); return; }
    var options = menuOptions();
    if (!options.length && !(underway() && settings.get('confirm') === 'on')) { startNew(); return; }
    show(newPane);
  }
  // A game of ours whose Simon Tatham twin stays in the ZIM, off the shelf (puzzles/zimi-fit.js: FOLDED), links to it from its New game
  // pane: Mines has no-guess boards and other grids, Solo has killer and jigsaw, Guess has your own pegs and colours.
  var MORE_CHEVRON = '<svg class="gs-more-chev" aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>';
  var MORE_VERSIONS = { minesweeper: ['puzzles/mines.html', 'pz.more.mines'], sudoku: ['puzzles/solo.html', 'pz.more.solo'], codebreaker: ['puzzles/guess.html', 'pz.more.guess'] };
  function newPane() {
    var asking = underway() && settings.get('confirm') === 'on', options = capturedOptions ? capturedOptions.options : [];
    head(asking ? T('shell.new.ask') : T('shell.menu.new'), false);
    if (asking) card.appendChild(h('p', { class: 'gs-text', text: T('shell.new.lost') }));
    if (options.length) {
      var box = h('div', { class: 'gs-options' });
      options.forEach(function (n) { box.appendChild(n); });
      if (MORE_VERSIONS[ID]) {   // a quiet row of the sheet's own: the label, what is there, a chevron
        var more = h('a', { class: 'gs-more', href: HOME + MORE_VERSIONS[ID][0] }, [h('span', { class: 'gs-more-text' }, [h('small', { text: T('pz.more') }), h('span', { text: T(MORE_VERSIONS[ID][1]) })])]);
        more.insertAdjacentHTML('beforeend', MORE_CHEVRON);
        box.appendChild(more);
      }
      card.appendChild(box);
    }
    card.appendChild(h('div', { class: 'ar-sheet-actions gs-actions' }, [
      h('button', { class: 'ar-btn', type: 'button', text: T('shell.cancel'), onclick: back }),
      h('button', { class: 'ar-btn gs-primary', type: 'button', text: options.length ? T('shell.start') : T('shell.menu.new'), onclick: startNew })
    ]));
  }

  function seg(key, opts) {
    var value = settings.get(key), row = h('div', { class: 'gs-seg', role: 'group', 'aria-label': labelOf(key) });
    CHOICES[key].forEach(function (c) {
      row.appendChild(h('button', { class: 'ar-btn', type: 'button', 'aria-pressed': String(c[0] === value), text: choiceText(c), onclick: function () { opts.onPick(key, c[0]); } }));
    });
    return row;
  }
  function chevronRow(label, hint, onclick) {
    return h('button', { class: 'gs-item', type: 'button', onclick: onclick }, [h('span', { class: 'gs-item-l', text: label }), h('span', { class: 'gs-item-r', text: hint || '' })]);
  }

  // The root: New game as a button of its own, then one grid of icon tiles (the game's own buttons first, then the same tiles in
  // every game), so the way to what the player wants is a glance and a tap, not a list to read. The page footer's About link lives here.
  function aboutLink() { return d.querySelector('.gm-about a[href]'); }
  var SVG_NS = 'http://www.w3.org/2000/svg', ICON_PX = 22;
  // One stroke icon each (24 x 24, drawn in the text's colour); `ICON_OF` finds a game's own button's by its id or words.
  var ICONS = {
    plus: 'M12 5v14M5 12h14', settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4', how: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.6 9.4a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1.1 1-1.1 1.7M12 17h.01',
    stats: 'M5 20V11M12 20V4M19 20v-6', history: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2', about: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v6M12 7.5h.01',
    watch: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z', hint: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z',
    undo: 'M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3', redo: 'M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3', restart: 'M4 12a8 8 0 1 0 2.5-5.8M4 4v5h5',
    flag: 'M5 21V4M5 4h12l-2.5 4L17 12H5', solve: 'M5 12.5l4.5 4.5L19 7', giveup: 'M6 6l12 12M18 6L6 18', rules: 'M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4zM8 9h7M8 13h5',
    pause: 'M8 5v14M16 5v14', pencil: 'M4 20l1-4L16 5l3 3L8 19l-4 1zM14 7l3 3', erase: 'M8 20h11M5 15l9-9 5 5-6 6H8z', dot: 'M12 12h.01',
    coins: 'M12 4c-4.4 0-8 1.3-8 3s3.6 3 8 3 8-1.3 8-3-3.6-3-8-3zM4 7v5c0 1.7 3.6 3 8 3s8-1.3 8-3V7M4 12v5c0 1.7 3.6 3 8 3s8-1.3 8-3v-5',
    layers: 'M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5', speed: 'M4 18a8 8 0 1 1 16 0M12 18l4-6M12 18h.01',
    city: 'M3 21V10l5-3v14M8 21V4h7v17M15 21v-9h6v9M3 21h18M11 8h1M11 12h1M11 16h1',
    folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
    thermo: 'M10 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0zM12 9v8',
    person: 'M12 4a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM6 20c0-3.3 2.7-6 6-6s6 2.7 6 6'
  };
  var ICON_OF = [[/undo/i, 'undo'], [/redo/i, 'redo'], [/hint|tip/i, 'hint'], [/give|resign|concede|quit/i, 'giveup'], [/solution|solve|reveal|check/i, 'solve'], [/restart|reset|replay|again|shuffle|reshuffle/i, 'restart'], [/flag/i, 'flag'], [/rule|help|how/i, 'rules'], [/pause/i, 'pause'], [/pencil|note|mark/i, 'pencil'], [/erase|clear/i, 'erase']];
  function iconNode(name) {
    var svg = d.createElementNS(SVG_NS, 'svg'), path = d.createElementNS(SVG_NS, 'path');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('width', ICON_PX); svg.setAttribute('height', ICON_PX); svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('class', 'gs-icon');
    [['fill', 'none'], ['stroke', 'currentColor'], ['stroke-width', '1.9'], ['stroke-linecap', 'round'], ['stroke-linejoin', 'round']].forEach(function (kv) { svg.setAttribute(kv[0], kv[1]); });
    path.setAttribute('d', ICONS[name] || ICONS.dot); svg.appendChild(path);
    return svg;
  }
  // A game's own button may name its icon (data-gs-icon="coins"); otherwise its id or words pick one.
  function iconFor(b) {
    if (b.getAttribute('data-gs-icon') && ICONS[b.getAttribute('data-gs-icon')]) return b.getAttribute('data-gs-icon');
    var hay = b.id + ' ' + b.textContent, hit = ICON_OF.filter(function (m) { return m[0].test(hay); })[0];
    return hit ? hit[1] : 'dot';
  }
  function tile(icon, label, hint, onclick) {
    var b = h('button', { class: 'gs-item gs-tile', type: 'button', onclick: onclick }, [iconNode(icon), h('span', { class: 'gs-item-l', text: label })]);
    if (hint) b.title = hint;
    return b;
  }
  function rootPane() {
    head(titleOf(), true);
    var options = menuOptions(), grid = h('div', { class: 'gs-grid gs-list' });
    if (newBtn) {
      var go = h('button', { class: 'gs-item gs-newgame', type: 'button', onclick: newGameTapped }, [iconNode('plus'), h('span', { class: 'gs-item-l', text: T('shell.menu.new') })]);
      card.appendChild(go);
    }
    if (extras.length) {
      var box = h('div', { class: 'gs-extras' });
      extras.forEach(function (b) {
        b.classList.add('gs-moved', 'gs-tile');
        // A button that draws its own icon (FreeCell's Hint) keeps it as the tile's, and an icon-only one says its name under it.
        var own = b.querySelector('svg'), name = b.getAttribute('aria-label'), said = b.querySelector('.gs-item-l');
        if (own && !own.classList.contains('gs-icon')) { own.classList.add('gs-icon'); own.setAttribute('width', ICON_PX); own.setAttribute('height', ICON_PX); }
        else if (!b.querySelector('.gs-icon')) b.insertBefore(iconNode(iconFor(b)), b.firstChild);
        if (name && !b.textContent.replace(said ? said.textContent : '', '').trim()) {
          if (!said) b.appendChild(said = h('span', { class: 'gs-item-l' }));
          said.textContent = name;
        }
        box.appendChild(b);
      });
      if (!box.dataset.wired) { box.dataset.wired = '1'; box.addEventListener('click', function (e) { if (e.target.closest('.ar-btn')) closeMenu(); }); }
      grid.appendChild(box);
    }
    grid.appendChild(tile('settings', T('shell.menu.settings'), summary(), function () { show(settingsPane); }));
    if (helpFor(ID)) grid.appendChild(tile('how', T('shell.menu.how'), '', function () { show(helpPane); }));
    if (game.watch && !Shell.daily) grid.appendChild(tile('watch', T('shell.menu.watch'), watching ? T('shell.running') : '', function () { show(watchPane); }));
    if (historyFor(ID)) grid.appendChild(tile('history', T('shell.menu.history'), '', function () { show(historyPane); }));
    grid.appendChild(tile('stats', T('shell.menu.stats'), '', function () { show(statsPane); }));
    if (aboutLink()) grid.appendChild(tile('about', T('shell.menu.about'), '', function () { show(aboutPane); }));
    centreLastRow(grid);
    card.appendChild(grid);
    var home = homeLine();
    if (home) card.appendChild(home);
    void options;
  }
  // The tiles run three to a row; a short last row (one tile or two) sits in the middle instead of leaving an empty cell at its end.
  var MENU_COLUMNS = 3;
  function centreLastRow(grid) {
    var tiles = grid.querySelectorAll('.gs-tile'), n = tiles.length, left = n % MENU_COLUMNS;
    if (left === 1) tiles[n - 1].classList.add('gs-tile-mid');
    else if (left === 2) { tiles[n - 2].classList.add('gs-tile-left'); tiles[n - 1].classList.add('gs-tile-right'); }
  }
  function summary() {
    var bits = [];
    if (settings.get('anim') !== 'normal') bits.push(T('shell.summary.anim', { mode: choiceText(CHOICES.anim.filter(function (c) { return c[0] === settings.get('anim'); })[0]) }));
    if (hasTimer() && settings.get('timer') === 'hide') bits.push(T('shell.summary.timer'));
    return bits.join(', ');
  }

  // The game's own options (cards: draw one or three, players), shown in the New game pane.
  var capturedOptions = null;
  function menuOptions() {
    capturedOptions = null;
    if (game.menu) {
      try { capturedOptions = game.menu() || null; } catch (e) { capturedOptions = null; }
    }
    return capturedOptions ? capturedOptions.options : [];
  }

  function settingsPane() {
    head(T('shell.menu.settings'), false);
    var scope = paneState.scope || 'all';
    function pick(key, value) { settings.set(key, value, paneState.scope === 'game' ? 'game' : 'all'); render(); }
    function row(key, note) {
      card.appendChild(h('div', { class: 'gs-row' }, [h('label', { text: labelOf(key) }), seg(key, { onPick: pick }), note ? h('p', { class: 'gs-note', text: note }) : null]));
    }
    card.appendChild(h('div', { class: 'gs-scope' }, [
      h('span', { text: T('shell.set.scope') }),
      h('div', { class: 'gs-seg', role: 'group', 'aria-label': T('shell.set.scope') }, [
        h('button', { class: 'ar-btn', type: 'button', 'aria-pressed': String(scope === 'all'), text: T('shell.set.allGames'), onclick: function () { paneState.scope = 'all'; render(); } }),
        h('button', { class: 'ar-btn', type: 'button', 'aria-pressed': String(scope === 'game'), text: T('shell.set.thisGame'), onclick: function () { paneState.scope = 'game'; render(); } })
      ])
    ]));
    if (hasTimer()) row('timer');
    if (game.moveTimer) row('moveTimer', T('shell.set.moveTimerNote'));
    if (hasHints()) row('hints');
    if (game.settings) { var own = null; try { own = game.settings(); } catch (e) { own = null; } (own || []).forEach(function (n) { card.appendChild(n); }); }
    row('anim', deviceReducedMotion() && !settings.explicit('anim') ? T('shell.set.reducedNote') : '');
    row('sound');   // every game has the row; it starts on only for a game that makes its own sounds
    if (newBtn) row('confirm');
    if (hasBacks()) {
      card.appendChild(h('div', { class: 'gs-row' }, [h('label', { text: T('shell.set.cardBack') }), h('button', { class: 'ar-btn', type: 'button', text: T('shell.choose'), onclick: function () { closeMenu(); root.ZimiCards.backsSheet(); } })]));
    }
    if (settings.hasOverrides()) {
      card.appendChild(h('button', { class: 'gs-link', type: 'button', text: T('shell.set.useAll'), onclick: function () { settings.reset(); render(); } }));
    }
  }
  var paneState = {};

  // How to play: goal, a turn, the end, a tip; the page's old key hint last.
  // The data for this game, with any part the game itself overrides (Mancala's two rule sets).
  // The words come from the string table (help.<game>.goal and so on); the game's own override wins per part.
  var HELP_FIELDS = ['goal', 'turn', 'end', 'tip', 'keys', 'keysTouch'];
  function helpFor(id) {
    var base = null;
    HELP_FIELDS.forEach(function (f) {
      var k = 'help.' + id + '.' + f;
      if (root.ZimiText && root.ZimiText.has(k)) { base = base || {}; base[f] = T(k); }
    });
    if (!base) return null;
    var own = game.help ? game.help() : null;
    return own ? Object.assign({}, base, own) : base;
  }
  // The key line a game gives, in its touch wording on a touch screen when it has one.
  function helpKeys(hp) { return (coarsePointer() && hp.keysTouch) || hp.keys || keysLine(); }
  function keysLine() {
    var p = d.querySelector('.bg-help'), s = '';
    if (!p) return '';
    (p.textContent.match(/[^.]+\./g) || []).forEach(function (t) { if (/\bkeys?\b|\bEnter\b|\bpress\b/i.test(t)) s += t.trim() + ' '; });
    return s.trim();
  }
  // How to play, one shape for every game (after Wordle's): the goal as one line, what you do and how it
  // ends as bullets, the game's own examples under their label, then the tip and the keys as quiet notes. No Goal / Your
  // turn labels: the shape says which is which. The shelf's long-press menu shows the same, without the examples.
  // A game hands examples over with ZimiShell.game({ help: fn -> { examples: [node, ...] } }).
  function helpList(hp, keys) {
    var box = h('div', { class: 'gs-help gs-how' });
    if (hp.goal) box.appendChild(h('p', { class: 'gs-how-line', text: hp.goal }));
    var steps = ['turn', 'end'].filter(function (f) { return hp[f]; });
    if (steps.length) box.appendChild(h('ul', { class: 'gs-how-list' }, steps.map(function (f) { return h('li', { text: hp[f] }); })));
    if (hp.examples && hp.examples.length) box.appendChild(h('div', { class: 'gs-how-ex' }, [h('h3', { text: T('shell.help.examples') })].concat(hp.examples)));
    if (hp.tip) box.appendChild(h('p', { class: 'gs-how-note', text: hp.tip }));
    if (keys) box.appendChild(h('p', { class: 'gs-how-note', text: keys }));
    return box;
  }
  function helpPane() {
    head(T('shell.menu.how'), false);
    var hp = helpFor(ID);
    card.appendChild(helpList(hp, helpKeys(hp)));
    (hp.extra || []).forEach(function (n) { card.appendChild(n); });   // a game's own addition, e.g. a piece key
    var art = game.splashCard ? game.splashCard() : null;   // the article the game is drawing on right now
    if (art) card.appendChild(art);
  }
  // The splash, the launch screen of every game: its name and picture, its history, how to play, and the buttons: New game (Resume
  // first when a game is under way) and Watch to learn. It comes up on every plain open; a game's ? button and Help bring it back.
  // It is a pane of the Menu, so the game waits behind it and New game or Resume is just closing it.
  // Not on a deep link into a game (a daily, a shared seed or puzzle id, a hash), where the person is bound for one particular game.
  function coarsePointer() { return !!(root.matchMedia && root.matchMedia('(pointer: coarse)').matches); }
  // Something to resume: a kept game the person has played (a save the game says has a move in it, `persist({ started })`), a game
  // that keeps its own state and says so (`game({ resumable })`), or this page's own game under way. A board that was only dealt
  // is never one, whether it was kept or is just on the table when the splash opens.
  function keptStarted() {
    var data = readSave();
    return data !== null && (!saver || !saver.started || !!saver.started(data));
  }
  function underwaySaved() { return keptStarted() || !!(game.resumable && game.resumable()) || (dirty && underway()); }
  function introPane() {
    var stem = pageStem(), name = gameWord(stem, 'title') || titleOf(), hp = helpFor(ID), story = historyFor(ID), going = underwaySaved();
    head(name, true);
    var art = null, storyEl = null, helpEl = null;
    if (stem) {
      art = h('img', { class: 'gs-sp-art gs-intro-art', src: thumbOf(stem), alt: '' });
      art.addEventListener('error', function () { art.remove(); });
      card.appendChild(art);
    }
    // The game on the table is already a fresh one, so New game is just getting on with it. A game with options of its own
    // shows them first, under its picture and above the history, so a launch is where they are chosen; the board is dealt
    // again only when one was changed. A game under way keeps them one tap away, under New game.
    var options = going || watching ? [] : menuOptions();
    if (options.length) {
      var box = h('div', { class: 'gs-options gs-intro-options' });
      options.forEach(function (n) { box.appendChild(n); });
      box.addEventListener('click', function () { introChanged = true; });
      box.addEventListener('change', function () { introChanged = true; });
      card.appendChild(box);
    }
    // With the options first there is no room for everything on a phone: the history stays, cut to two lines until the row
    // is opened, and how to play sits behind one closed row. A game whose how to play shows worked examples (Five Letters'
    // tiles) keeps it open.
    var shown = hp && hp.examples && hp.examples.length, more = null;
    if (options.length && hp && !shown) more = h('details', { class: 'gs-intro-more' }, [h('summary', { text: T('shell.menu.how') })]);
    var tuck = function (n, keepOut) { (more && !keepOut ? more : card).appendChild(n); };
    if (story) card.appendChild(storyEl = h('p', { class: 'gs-text gs-intro-story', text: story }));
    // The key line is for a keyboard: on a touch screen only a game's own touch wording shows (a keyboard line would crowd the buttons pinned below it).
    if (hp) tuck(helpEl = helpList(hp, coarsePointer() ? (hp.keysTouch || '') : (hp.keys || keysLine())), shown);
    if (game.splashCard) {   // the article the game draws on, where it knows one at the start (GamesLib.articleCard)
      var extra = null;
      try { extra = game.splashCard(); } catch (e) { extra = null; }
      if (extra) tuck(extra);
    }
    if (more) card.appendChild(more);
    // Nothing under way: New game is the one primary. A game under way: Resume is primary, New game and Watch and learn beside it.
    var acts = [];
    if (game.watch && !Shell.daily && !watching) acts.push(h('button', { class: 'ar-btn gs-intro-watch', type: 'button', onclick: function () { closeMenu(); startWatching(); } }, [iconNode('watch'), h('span', { text: T('shell.menu.watch') })]));
    if (going) {
      acts.push(h('button', { class: 'ar-btn', type: 'button', text: T('shell.menu.new'), onclick: newGameTapped }));
      acts.push(h('button', { class: 'ar-btn gs-primary', type: 'button', text: T('shell.resume'), onclick: closeMenu }));
    } else {
      acts.push(h('button', { class: 'ar-btn gs-primary', type: 'button', text: T('shell.menu.new'), onclick: function () { if (introChanged && !waitingStart) startNew(); else launchPlay(); } }));
    }
    card.appendChild(h('div', { class: 'ar-sheet-actions gs-actions gs-intro-actions' }, acts));
    if (box) fitIntro({ box: box, art: art, story: storyEl, help: helpEl, examples: !!shown });
  }
  // A splash with options gives way in steps until it fits the screen without scrolling: the history keeps one line, the
  // picture goes, how to play folds, and last a long list of options scrolls in a box of its own above the pinned buttons.
  // Each step is taken only while the card still overflows. A how to play with worked examples (Five Letters' tiles) is the
  // game's lesson and never folds: there the options give way instead, down to a smaller box.
  var OPTIONS_MIN_PX = 132;   // about three rows of choices: the least a list that scrolls in its own box still shows
  var OPTIONS_MIN_BESIDE_EXAMPLES_PX = 88;   // about two rows, beside a how to play that stays open
  function fitIntro(p) {
    var over = function () { return card.scrollHeight > card.clientHeight + 1; };
    var steps = [
      function () { if (p.story) p.story.classList.add('gs-intro-story-short'); },
      function () { if (p.art) p.art.style.display = 'none'; },
      function () {
        if (!p.help || p.help.parentNode !== card || p.examples) return;
        var row = h('details', { class: 'gs-intro-more' }, [h('summary', { text: T('shell.menu.how') })]);
        card.insertBefore(row, p.help); row.appendChild(p.help);
      },
      function () {
        var excess = card.scrollHeight - card.clientHeight;
        p.box.style.maxHeight = Math.max(p.examples ? OPTIONS_MIN_BESIDE_EXAMPLES_PX : OPTIONS_MIN_PX, p.box.offsetHeight - excess) + 'px';
        p.box.classList.add('gs-intro-scroll');
      }
    ];
    for (var i = 0; i < steps.length && over(); i++) steps[i]();
  }
  // Whether the splash's options were touched since it opened (kept outside the pane: a redraw of the pane keeps the choice).
  var introChanged = false;
  function introUp() { return !!sheet && !sheet.hidden && paneStack[paneStack.length - 1] === introPane; }
  // Closing the splash another way (Escape, its ×, a tap beside it) keeps the choices shown on it: a board dealt under other
  // options is dealt again. A real-time game's run still waits for its own start card, as before.
  function dismissMenu() {
    if (introUp() && introChanged && !waitingStart) startNew(); else closeMenu();
  }
  // Straight to the splash (a game's ? button, and every launch): the Menu opens on that pane.
  Shell.showHelp = function () { introChanged = false; openMenu(); paneStack = []; show(introPane); return true; };
  // A browser under automation is not a launch, so it is not stopped by one (?intro=1 asks for it). A page the game itself
  // reloaded to leave a daily (sessionStorage flag) is not one either.
  var NOSPLASH_KEY = 'zimi.games.nosplash';
  // What Zimi and the shelf put in every game's hash (its language, text direction, room) says nothing about this game.
  // Anything else there is a game's own place (a shared puzzle, a position) and goes straight to it.
  var SHELL_HASH_KEYS = ['lang', 'dir', 'room'];
  function hashNamesAPlace() {
    return String(root.location.hash || '').replace(/^#/, '').split('&').some(function (kv) {
      return kv && SHELL_HASH_KEYS.indexOf(kv.split('=')[0]) < 0;
    });
  }
  function introWanted() {
    if (Shell.daily || kiwixServe || hashNamesAPlace() ||/[?&](seed|daily|room|join|id)=/.test(root.location.search || '')) return false;
    try { if (root.sessionStorage.getItem(NOSPLASH_KEY)) { root.sessionStorage.removeItem(NOSPLASH_KEY); return false; } } catch (e) { /* no session storage */ }
    if (reloaded() && underwaySaved()) return false;   // a reload mid-game goes straight back to it
    return !(root.navigator && root.navigator.webdriver) || /[?&]intro=1(&|$)/.test(root.location.search || '');
  }
  function reloaded() {
    try { var nav = root.performance.getEntriesByType('navigation')[0]; return !!nav && nav.type === 'reload'; } catch (e) { return false; }
  }
  // For a page that is not the game (the shelf): the list for game `id`, or null when it has no help.
  Shell.helpList = function (id) { var hp = helpFor(id); return hp ? helpList(hp, (coarsePointer() && hp.keysTouch) || hp.keys) : null; };

  // The game's own row in games.json, fetched once for the History and About panes (null when there is none).
  var rowPromise = null;
  function gameRow() {
    if (!rowPromise) {
      rowPromise = !root.fetch ? Promise.resolve(null) : root.fetch(HOME + 'games.json').then(function (r) { return r.json(); }).then(function (rows) {
        return (rows || []).filter(function (x) { return x.path === ID + '.html' || (x.path || '').slice(-ID.length - 6) === '/' + ID + '.html'; })[0] || null;
      }).catch(function () { return null; });
    }
    return rowPromise;
  }
  // Facts as short words, never raw data: where and when it began as one phrase, how many play, how long it takes.
  var REGION_IDS = { 'East Asia': 'eastAsia', 'South Asia': 'southAsia', 'Southeast Asia': 'southeastAsia', 'Middle East': 'middleEast', 'Americas': 'americas', 'Europe': 'europe', 'Africa': 'africa', 'Worldwide/Modern': 'worldwide' };
  function yearWords(year, era) {
    var approx = /^c\./.test(era || ''), n = Math.abs(year);
    var bit = year < 0 ? T('shell.year.bc', { n: n }) : year < 1000 ? T('shell.year.ad', { n: n }) : String(n);
    return approx ? T('shell.year.about', { year: bit }) : bit;
  }
  function originWords(row) {
    var o = row.origin || {}, when = '';
    if (typeof o.year === 'number') when = yearWords(o.year, o.era);
    else if (o.era) { var m = /^(\d+)s$/.exec(o.era); when = m ? T('shell.year.decade', { n: m[1] }) : String(o.era); }
    var where = REGION_IDS[row.region] ? T('shell.region.' + REGION_IDS[row.region]) : '';
    return [where, when].filter(Boolean).join(', ');
  }
  function playersWords(p) {
    var m = /^(\d+)(?: to (\d+))?$/.exec(String(p || ''));
    if (!m) return '';
    return m[2] ? T('shell.players.range', { a: m[1], b: m[2] }) : T('shell.players.n', { n: +m[1] });
  }
  function lengthWords(l) {
    var m = /^(\d+) min(\+)?$/.exec(String(l || ''));
    return m ? T(m[2] ? 'shell.length.minPlus' : 'shell.length.min', { n: +m[1] }) : '';
  }
  // History carries where and when (one line under its own sentences); About carries how many play and how long.
  var HISTORY_FACTS = ['shell.meta.origin'], ABOUT_FACTS = ['shell.meta.players', 'shell.meta.length'];
  function factRows(row, keys) {
    var all = [['shell.meta.origin', originWords(row)], ['shell.meta.players', playersWords(row.players)], ['shell.meta.length', lengthWords(row.length)]];
    return all.filter(function (f) { return f[1] && keys.indexOf(f[0]) >= 0; });
  }
  // History: a few plain sentences, then the facts games.json holds about the game, if it has any.
  function historyFor(id) { return root.ZimiText && root.ZimiText.has('history.' + id) ? T('history.' + id) : ''; }
  function historyPane() {
    head(T('shell.menu.history'), false);
    card.appendChild(h('p', { class: 'gs-text gs-history', text: historyFor(ID) }));
    var facts = h('dl', { class: 'gs-help gs-meta' });
    card.appendChild(facts);
    gameRow().then(function (row) {
      if (!row || !facts.isConnected) return;
      factRows(row, HISTORY_FACTS).forEach(function (f) { facts.appendChild(h('dt', { text: T(f[0]) })); facts.appendChild(h('dd', { text: f[1] })); });
    });
  }
  // About: what the game is, in the Menu where the game is, so reading it never leaves the table.
  // The About text of a game's games.json row: what it is, why it matters, how many play, how long, a Tatham puzzle's credit.
  // `source` is what the game is playing from right now (only the game itself knows).
  function aboutInto(body, row, source) {
    var stem = hrefStem(row.path), facts = h('dl', { class: 'gs-help gs-meta' });
    body.appendChild(h('p', { class: 'gs-text', text: gameWord(stem, 'blurb') || row.blurb || gameWord(stem, 'title') || row.title }));
    if (row.why) body.appendChild(h('p', { class: 'gs-text', text: gameWord(stem, 'why') || row.why }));
    var like = knownNames(stem);
    if (like.length) { var line = likeLine(like, 'gs-text gs-aka'); body.appendChild(line); linkKnownNames(line); }
    if (source) body.appendChild(typeof source === 'string' ? h('p', { class: 'gs-text gs-source', text: source }) : source);   // a node: a credit with links
    factRows(row, ABOUT_FACTS).forEach(function (f) { facts.appendChild(h('dt', { text: T(f[0]) })); facts.appendChild(h('dd', { text: f[1] })); });
    if (facts.childNodes.length) body.appendChild(facts);
    // The game's own article (about.html finds it in the library, or says where it would be).
    if (row.qid) body.appendChild(h('p', { class: 'gs-text' }, [h('a', { href: HOME + 'about.html#qid=' + row.qid, text: T('shell.about.read', { game: gameWord(stem, 'title') || row.title }) })]));
    var pz = /^puzzles\/([a-z]+)\.html$/.exec(row.path || '');
    if (pz) {
      body.appendChild(h('p', { class: 'gs-text', text: T('shell.about.credit') }));
      body.appendChild(h('p', { class: 'gs-text' }, [h('a', { href: HOME + 'puzzles/LICENCE', text: T('shell.about.licence') }), ' \u00b7 ', h('a', { href: HOME + 'puzzles/doc/' + pz[1] + '.html', text: T('shell.about.manual') })]));
    }
  }
  Shell.aboutInto = aboutInto;
  Shell.historyFor = historyFor;
  // About: what the game is, in the Menu where the game is, so reading it never leaves the table.
  function aboutPane() {
    head(T('shell.menu.about'), false);
    var body = h('div', { class: 'gs-about' });
    card.appendChild(body);
    gameRow().then(function (row) {
      if (!body.isConnected) return;
      if (!row) { body.appendChild(h('p', { class: 'gs-text', text: titleOf() })); return; }
      aboutInto(body, row, game.about ? game.about() : '');
    });
  }

  // Stats: a labelled list. A line "Medium: 3 won, 1 lost" is a label and its figures; a line with no label stands alone.
  function statRows(lines) {
    var dl = h('dl', { class: 'gs-statlist' });
    lines.forEach(function (t) {
      if (Array.isArray(t)) { dl.appendChild(h('dt', { text: String(t[0]) })); dl.appendChild(h('dd', { text: String(t[1]) })); return; }
      var m = /^([^:]{1,40}):\s+(.+)$/.exec(String(t).trim());
      if (m) { dl.appendChild(h('dt', { text: m[1] })); dl.appendChild(h('dd', { text: m[2] })); }
      else dl.appendChild(h('dd', { class: 'gs-stat-alone', text: String(t).trim() }));
    });
    return dl;
  }
  function statsPane() {
    head(T('shell.menu.stats'), false);
    var lines = [], s = game.stats ? game.stats() : null;
    if (s) lines = [].concat(s);
    else {
      var el = d.querySelector('.bg-stats, .zc-stats, #wk-stats');
      if (el && el.textContent.trim()) lines = [el.textContent.trim()];
    }
    lines = lines.filter(function (t) { return t && (Array.isArray(t) || String(t).trim()); });
    var box = h('div', { class: 'gs-stats' }), pane = paneStack[paneStack.length - 1];
    card.appendChild(box);
    if (Shell.hasBoard() && signedIn()) card.appendChild(chevronRow(T('board.open'), '', function () { Shell.boardSheet(); }));
    card.appendChild(chevronRow(T('stats.all'), '', function () { show(allStatsPane); }));
    withDay(function (day) {
      if (paneStack[paneStack.length - 1] !== pane) return;   // the player has moved on
      var n = DAILY[PAGE] ? streakOf(readStats(), day, PAGE) : 0;
      if (n) lines.push([T('daily.streakLabel'), T('daily.streakDays', { n: n })]);
      if (!lines.length) box.replaceWith(h('p', { class: 'gs-text', text: T('shell.stats.none') }));
      else box.appendChild(statRows(lines));
    });
  }
  function allStatsPane() {
    head(T('stats.title'), false);
    var pane = paneStack[paneStack.length - 1];
    withDay(function (day) { if (paneStack[paneStack.length - 1] === pane) statsBody(day).forEach(function (n) { card.appendChild(n); }); });
  }

  // ── Watch and learn (the driver is in watch.js, fetched when first wanted) ──
  var watching = false, watchApi = null;
  // Taking over a demo keeps its position but not its credit: what the computer got to is never the player's record until a New game.
  var assisted = false;
  Shell.isWatching = function () { return watching; };
  // What a game finished building while a demo had the page: handed back to its stop() once the demo ends (false: nothing is watching, use it now).
  var deferred = null;
  Shell.defer = function (v) { if (!watching) return false; deferred = v; return true; };
  Shell.mayRecord = function () { return !watching && !assisted; };
  Shell.watchHold = function (on) { if (watchApi && watchApi.hold) watchApi.hold(on); };
  function watchPane() {
    head(T('shell.menu.watch'), false);
    if (watching) {
      card.appendChild(h('p', { class: 'gs-text', text: T('shell.watch.running') }));
      card.appendChild(h('div', { class: 'ar-sheet-actions gs-actions' }, [h('button', { class: 'ar-btn gs-primary', type: 'button', text: T('shell.watch.stop'), onclick: function () { closeMenu(); stopWatching('stop'); } })]));
      return;
    }
    card.appendChild(h('p', { class: 'gs-text', text: T('shell.watch.intro') }));
    card.appendChild(h('div', { class: 'ar-sheet-actions gs-actions' }, [h('button', { class: 'ar-btn gs-primary', type: 'button', text: T('shell.watch.start'), onclick: function () { closeMenu(); startWatching(); } })]));
  }
  function loadScript(src, done) {
    var s = d.createElement('script'); s.src = src; s.onload = function () { done(); }; s.onerror = function () { done(new Error(src)); };
    d.head.appendChild(s);
  }
  var assistedBefore = false;
  var keptAtWatch = null;   // the player's game as the demo found it (null: nothing in progress)
  // Watch another: from one demo's end until the next begins (watch.js is fetched again) the board is still the demo's, so
  // nothing is saved; a next demo that never comes gives the player's game back.
  var demoGap = false;
  function startWatching(again) {   // again: the player's own game is already kept (Watch another)
    var go = function (err) {
      if (err || !root.ZimiWatch) {
        if (demoGap) { demoGap = false; giveBack(keptAtWatch); assisted = assistedBefore; keptAtWatch = null; }
        return;
      }
      if (!again) assistedBefore = assisted;
      assisted = false; deferred = null;
      if (!again) { writeSave(); keptAtWatch = readSave(); }
      if (game.watch.tour) { var run = game.watch.tour(); game.watch.start = run.start; game.watch.stop = run.stop; game.watch.handsOver = run.takeover; }   // a tour game's session, made once tour.js is here
      watching = true; demoGap = false; dropEnds(); showStatusLines(false); watchApi = root.ZimiWatch.create({ strip: strip, game: game, id: ID, stop: stopWatching, another: watchAnother });
      d.documentElement.classList.add('gs-watching');
      watchApi.begin();
    };
    var need = [game.watch.script].filter(Boolean);
    loadScript(HOME + 'watch.js', function (err) {   // from the folder shell.js is in: a page one folder down (the puzzles) has no watch.js beside it
      if (err) return go(err);
      if (!need.length || root.ZimiExplain && root.ZimiExplain[ID]) return go();
      loadScript(HOME + need[0], go);
    });
  }
  // kind: 'takeover' keeps the position and lets the person play on; 'stop' and 'new' end the demo.
  function stopWatching(kind) {
    if (!watching) return;
    if (kind === 'takeover' && game.watch && game.watch.handsOver === false) kind = 'stop';   // a tour that gives the player's own round back
    watching = false; d.documentElement.classList.remove('gs-watching'); showStatusLines(true);
    if (kind === 'takeover') assisted = true;
    var api = watchApi; watchApi = null;
    var wasPending = api ? api.end(kind) : false;
    var late = deferred; deferred = null;
    // Stop with a game of the player's kept: the fresh board a game's stop deals on the way is never saved (an empty one would
    // delete the save); once the player's game is back it is written again.
    var holding = kind === 'stop' && keptAtWatch !== null && !demoGap;
    if (holding) demoGap = true;
    try { if (game.watch && game.watch.stop) game.watch.stop(kind, wasPending, late); } finally { if (holding) demoGap = false; }
    if (kind === 'stop') giveBack(keptAtWatch);
    if (holding) writeSave();
    if (kind === 'stop' && keptAtWatch !== null) assisted = assistedBefore;
    keptAtWatch = null;
  }
  // The player's own game, kept when the demo began, comes back; a game that parks its own has already restored it.
  function giveBack(kept) {
    var back = saver && (saver.restore || saver.load);   // restore: for a game that reads its own save at start, so `load` would take it up twice
    if (kept === null || !back) return;
    var now = null;
    try { now = JSON.stringify(saver.save()); } catch (e) { now = null; }
    if (now !== JSON.stringify(kept)) { try { back(kept); } catch (e) { /* the game's own fresh one stays */ } }
  }
  // Watch another: a fresh demo, with the player's own game still the one a later Stop gives back.
  function watchAnother() {
    var kept = keptAtWatch, was = assistedBefore;
    demoGap = true;
    stopWatching('new');
    keptAtWatch = kept; assistedBefore = was;
    startWatching(true);
  }
  Shell.stopWatching = stopWatching;

  // ── inside Zimi: one header ──
  // Zimi's reader (same origin) has its own top bar. There the game's name, its Undo or Pause and its
  // Menu live in that bar and this page's own bar steps aside (a clock or score in it stays). Anywhere
  // else (Kiwix, a browser tab) nothing here runs. The page tells Zimi what it has; Zimi asks it to act.
  var HOST_CSS = 'html.gs-hosted .ar-bar > :not(.ar-stat):not(#ms-flagmode):not(.gs-daily-flag) { display: none !important; }' +
    'html.gs-hosted .ar-bar:not(:has(.ar-stat, #ms-flagmode, .gs-daily-flag)) { display: none; }' +
    // Inside Zimi the game's name is Zimi's; a daily says so at the start of the strip that is left.
    'html.gs-hosted .ar-bar > .gs-daily-flag { display: block; margin-inline-end: auto; }' +
    // A stat kept under the name (data-stat-under) goes under the daily's flag, the same two lines as outside Zimi.
    'html.gs-hosted .ar-bar.gs-bar-stack { grid-template-columns: minmax(0, 1fr); }' +
    'html.gs-hosted .ar-bar.gs-bar-stack > .gs-daily-flag { grid-row: 1; grid-column: 1; }' +
    'html.gs-hosted .ar-bar.gs-bar-stack > .ar-stat { grid-row: 2; grid-column: 1; justify-self: start; }' +
    'html.gs-hosted .ar-bar { min-height: 0; padding-block: 4px; justify-content: flex-end; }' +
    // A sheet covers the whole page here: the strip of score left of the bar is not a control to keep in reach.
    'html.gs-hosted body .ar-sheet { top: 0; }' +
    // Over a card table the line that is left (the hand, the clock) lies on the felt: a pale strip between Zimi's header and the table read as unstyled chrome.
    'html.gs-hosted body:has(.zc-table) .ar-bar { background: var(--felt-deep); border-bottom: 0; }' +
    'html.gs-hosted body:has(.zc-table) .ar-bar > .ar-stat { color: rgba(var(--on-felt-rgb), 0.82); }' +
    'html.gs-hosted body:has(.zc-table) .ar-bar:has(> .ar-stat:empty) { display: none; }' +
    'html.gs-hosted .ar-shelf .ar-brand, html.gs-hosted .ar-shelf > header > p { display: none; }';
  // The bar carried the pebble; here it is hidden behind Zimi's header. The pebble lies on the ground of the game instead, 20px in
  // the bottom-right corner, under everything (the felt of a card table, the page's ground elsewhere): a maker's mark on the table,
  // never over a board, a card or a control. docs/design/games.md, the mark.
  var MARK_PX = 20, MARK_GAP = 12;
  function hostMarkCss(url) {
    var at = 'content:"";position:absolute;pointer-events:none;width:' + MARK_PX + 'px;height:' + MARK_PX + 'px;background:url(' + url + ') center/contain no-repeat;';
    // While a sheet is up the mark is not shown: it sits 12px in from the corner, where the sheet's rounded corner lets it peek out.
    return 'html.gs-hosted body:has(.ar-sheet:not([hidden]))::before, html.gs-hosted body:has(.ar-sheet:not([hidden])) .zc-table::before, html.gs-mark-off body::before, html.gs-mark-off .zc-table::before{opacity:0}' +
      'html.gs-hosted body:has(> .ar-bar) .zc-table::before{' + at + 'z-index:-1;right:' + MARK_GAP + 'px;bottom:' + MARK_GAP + 'px}' +
      'html.gs-hosted body:has(> .ar-bar):not(:has(.zc-table))::before{' + at.replace('absolute', 'fixed') + 'z-index:-1;right:' + MARK_GAP + 'px;bottom:calc(' + MARK_GAP + 'px + var(--safe-b, 0px))}' +
      ':root[data-theme="dark"].gs-hosted body:has(> .ar-bar):not(:has(.zc-table))::before{filter:drop-shadow(1px 0 0 var(--mark-ring)) drop-shadow(-1px 0 0 var(--mark-ring)) drop-shadow(0 1px 0 var(--mark-ring)) drop-shadow(0 -1px 0 var(--mark-ring))}' +
      '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]).gs-hosted body:has(> .ar-bar):not(:has(.zc-table))::before{filter:drop-shadow(1px 0 0 var(--mark-ring)) drop-shadow(-1px 0 0 var(--mark-ring)) drop-shadow(0 1px 0 var(--mark-ring)) drop-shadow(0 -1px 0 var(--mark-ring))}}';
  }
  function inZimi() {
    try { var f = root.parent !== root && root.parent.document.getElementById('reader-frame'); return !!f && f.contentWindow === root; } catch (e) { return false; }
  }
  // The screen's safe edges, as --safe-b, -l and -r on the root (games.css reads env() for them by default).
  // Two things hide the home indicator's edge from a page. WebKit gives a frame no safe-area insets, so inside Zimi's reader
  // the insets are read in Zimi's page and the frame keeps the part it reaches into. And on an iPhone the window that
  // reaches the bottom of the screen can still read 0 (a page without viewport-fit=cover, a browser that draws its bar over
  // the page): there a home-indicator iPhone's own edge is the least the bottom gets. A browser bar below the page keeps
  // the indicator clear itself, and the window then stops short of the screen's bottom, so nothing is added.
  var INDICATOR_PX = 34, INDICATOR_SIDEWAYS_PX = 21, HOME_BUTTON_LONG_SIDE = 812;
  function indicatorFloor(w) {
    if (!/iPhone/.test(w.navigator.userAgent || '')) return 0;
    var long = Math.max(w.screen.width, w.screen.height), short = Math.min(w.screen.width, w.screen.height);
    if (long < HOME_BUTTON_LONG_SIDE) return 0;   // an iPhone with a home button has no indicator
    var sideways = w.innerWidth > w.innerHeight;
    return w.innerHeight >= (sideways ? short : long) - 1 ? (sideways ? INDICATOR_SIDEWAYS_PX : INDICATOR_PX) : 0;
  }
  function safeEdges() {
    try {
      var w = hosted ? root.parent : root, probe;
      // On its own, a page whose screen needs no floor keeps the live env() values (games.css): a measured px would go
      // stale when the insets change without a resize (a rotation's second step, an emulated inset).
      if (!hosted && !indicatorFloor(w)) {
        ['--safe-b', '--safe-l', '--safe-r'].forEach(function (k) { d.documentElement.style.removeProperty(k); });
        return;
      }
      probe = w.document.createElement('div');
      probe.style.cssText = 'position:fixed;visibility:hidden;pointer-events:none;padding:0 env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)';
      w.document.body.appendChild(probe);
      var cs = w.getComputedStyle(probe), st = d.documentElement.style;
      var bottom = Math.max(parseFloat(cs.paddingBottom) || 0, indicatorFloor(w)), left = parseFloat(cs.paddingLeft) || 0, right = parseFloat(cs.paddingRight) || 0;
      probe.remove();
      var r = hosted ? root.frameElement.getBoundingClientRect() : { left: 0, right: w.innerWidth, bottom: w.innerHeight };
      var reach = function (inset, gap) { return Math.max(0, inset - gap) + 'px'; };
      st.setProperty('--safe-b', 'calc(' + reach(bottom, w.innerHeight - r.bottom) + ' + var(--host-bottom, 0px))');
      st.setProperty('--safe-l', reach(left, r.left));
      st.setProperty('--safe-r', reach(right, w.innerWidth - r.right));
    } catch (e) { /* not reachable: the page's own env() stands */ }
  }
  var hosted = Shell.hosted = inZimi();
  if (hosted) {
    d.documentElement.classList.add('gs-hosted');
    var hostStyle = d.createElement('style'); hostStyle.textContent = HOST_CSS + hostMarkCss(HOME + 'mark.svg'); d.head.appendChild(hostStyle);
    watchMark();
  }
  // The mark lies under everything, so a control that reaches its corner (a bottom keyboard's backspace on a tall phone) would
  // hide half of it: the mark steps aside for as long as anything a finger can use sits on that corner.
  var MARK_PROBE_SELECTOR = 'button, a, input, select, textarea, canvas, [role="button"], [tabindex], .zc-card';
  var MARK_RECHECK_MS = 300;
  function markRect() {
    var table = d.querySelector('.zc-table');
    var box = table ? table.getBoundingClientRect() : { right: root.innerWidth, bottom: root.innerHeight };
    var lift = table ? MARK_GAP : parseFloat(root.getComputedStyle(d.body, '::before').bottom) || MARK_GAP;
    var right = box.right - MARK_GAP, bottom = box.bottom - lift;
    return { left: right - MARK_PX, right: right, top: bottom - MARK_PX, bottom: bottom };
  }
  // The mark keeps its own width of clear room on the sides that face the page: a hand's last card ending beside it reads as a
  // badge stuck on the card. Sampled every half mark, so nothing a finger uses fits between two samples.
  function markSamples(from, to) { var out = [], step = MARK_PX / 2; for (var v = from + 1; v < to; v += step) out.push(v); out.push(to - 1); return out; }
  function markIsCovered() {
    var r = markRect(), xs = markSamples(r.left - MARK_PX, r.right), ys = markSamples(r.top - MARK_PX, r.bottom);
    return xs.some(function (x) {
      return ys.some(function (y) {
        return d.elementsFromPoint(x, y).some(function (e) { return e.matches(MARK_PROBE_SELECTOR) || !!e.closest(MARK_PROBE_SELECTOR); });
      });
    });
  }
  function watchMark() {
    var timer = 0, on = false;
    function check() {
      timer = 0;
      var covered = false;
      try { covered = markIsCovered(); } catch (e) { /* no layout yet */ }
      if (covered !== on) { on = covered; d.documentElement.classList.toggle('gs-mark-off', on); }
    }
    function later() { if (!timer) timer = root.setTimeout(check, MARK_RECHECK_MS); }
    root.addEventListener('resize', later);
    root.addEventListener('load', later);
    if (root.MutationObserver) new root.MutationObserver(later).observe(d.documentElement, { childList: true, subtree: true, attributes: true });
    later();
  }
  // ── where this came from ──
  // The page ends on Zimi's footer, the line Home ends on: "Zimi <version> · Powered by Kiwix" (zimifooter.js, the one
  // definition, with zimifooter.css beside it). Inside Zimi it says the version, read from the page that holds this one; read
  // from a file or from Kiwix it says the version the ZIM was built with (zimibuild.js, which ownzims writes into the ZIM; never the
  // reader's clock; a page read from its folder has none and says no year). The shelf's last line, and the foot of a game's Menu.
  function footerOpts() {
    var version = '';
    if (hosted) { try { version = (root.parent && root.parent._zimiVersion) || ''; } catch (e) { /* not reachable */ } }
    version = version || root.ZIMI_BUILT_VERSION || '';
    return { version: version, year: version ? '' : root.ZIMI_BUILT_YEAR, poweredBy: T('shell.footer.powered') };
  }
  function homeLine() {
    if (!root.ZimiFooter) return null;
    var box = d.createElement('div');
    box.innerHTML = root.ZimiFooter.html(footerOpts());
    return box.firstChild;
  }
  Shell.homeLine = homeLine;
  // Not loadScript: that name is the page's own loader above (Watch and learn), and a second declaration would replace it.
  function loadHomeScript(name, then) {
    var s = d.createElement('script');
    s.src = HOME + name;
    s.onload = s.onerror = then;
    d.head.appendChild(s);
  }
  if (d.head) {
    var footerCss = d.createElement('link'); footerCss.rel = 'stylesheet'; footerCss.href = HOME + 'zimifooter.css'; d.head.appendChild(footerCss);
    // The shelf's very last line, under Credits: the page ends on it.
    var placeHome = function () {
      var shelf = d.querySelector('.ar-shelf'), line = shelf && homeLine();
      if (line) shelf.appendChild(line);
    };
    // The files can arrive before the shelf's header is parsed (shell.js runs in the head): then it waits for the page.
    var drawn = function () { if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', placeHome); else placeHome(); };
    loadHomeScript('zimifooter.js', function () { if (hosted) drawn(); else loadHomeScript('zimibuild.js', drawn); });
  }
  // Measured now, again once the page is laid out (before that a phone may still report the default 980 px layout's
  // height), and whenever the window changes (turning the phone, a browser bar coming or going).
  if (d.body) safeEdges();
  d.addEventListener('DOMContentLoaded', safeEdges);
  root.addEventListener('load', safeEdges);
  root.addEventListener('resize', safeEdges);
  if (root.visualViewport) root.visualViewport.addEventListener('resize', safeEdges);
  function hostAct() { return d.querySelector('.ar-bar [id$="undo"], .ar-bar [id$="pause"]'); }
  function hostSay() {
    var a = hostAct(), msg = { zimi: 'game', title: titleOf(), menu: !!menuBtn, help: !!helpBtn };
    if (hintOffered()) msg.hint = { disabled: !!hintBtn.disabled };
    if (a) msg.act = { kind: /undo$/.test(a.id) ? 'undo' : 'pause', label: a.textContent.trim(), disabled: !!a.disabled };
    root.parent.postMessage(msg, root.location.origin);
  }
  function hostReady() {
    hostSay();
    var a = hostAct();
    if (a && root.MutationObserver) new root.MutationObserver(hostSay).observe(a, { attributes: true, attributeFilter: ['disabled'], childList: true, characterData: true, subtree: true });
    if (hintBtn && root.MutationObserver) new root.MutationObserver(hostSay).observe(hintBtn, { attributes: true, attributeFilter: ['disabled', 'hidden'] });
    if (hintBtn) settings.on(hostSay);   // Hints off takes the button out of Zimi's bar too
    root.addEventListener('message', function (e) {
      if (e.source !== root.parent || e.origin !== root.location.origin || !e.data || e.data.zimi !== 'game-do') return;
      if (e.data.what === 'menu') openMenu();
      else if (e.data.what === 'act') { var b = hostAct(); if (b && !b.disabled) b.click(); }
      else if (e.data.what === 'hint') { if (hintOffered() && !hintBtn.disabled) hintBtn.click(); }
      else if (e.data.what === 'help') { if (helpBtn) openHelp(); }
      else if (e.data.what === 'hello') hostSay();
    });
    root.addEventListener('pagehide', function () { root.parent.postMessage({ zimi: 'game-gone' }, root.location.origin); });
  }

  var shellSrc = d.currentScript && d.currentScript.src;

  // ── live tiles ──
  // Leaving a game in progress, the shell keeps a small picture of the table for the shelf's tile and the game table
  // (recent.js reads it). A game may hand one over: ZimiShell.game({ snapshot: fn }) returning a canvas or an
  // svg string. Without one, the largest canvas on the page is used. Nothing is kept for a game not under way.
  var SNAP_KEY = 'zimi.games.snaps', SNAP_CAP = 8, SNAP_W = 320, SNAP_H = 180, SNAP_JPEG_QUALITY = 0.72, SNAP_PIXEL_ART_MAX = 200;
  function snapPath() {
    var base = shellSrc && new root.URL('.', shellSrc).pathname, p = decodeURIComponent(root.location.pathname);
    return base && p.indexOf(base) === 0 ? p.slice(base.length) : '';
  }
  function bigCanvas() {
    var best = null, area = 0;
    Array.prototype.forEach.call(d.querySelectorAll('main canvas, #stage canvas, body > canvas'), function (c) {
      var r = c.getBoundingClientRect(), a = r.width * r.height;
      if (a > area && c.width > 8 && c.height > 8) { best = c; area = a; }
    });
    return best;
  }
  // A canvas as a 16 by 9 picture: fitted whole on its own background colour; pixel art is kept sharp and lossless.
  function canvasPicture(c) {
    var out = d.createElement('canvas'), x = out.getContext('2d'), pixel = Math.max(c.width, c.height) <= SNAP_PIXEL_ART_MAX;
    out.width = SNAP_W; out.height = SNAP_H;
    var corner = c.getContext && c.getContext('2d') ? c.getContext('2d').getImageData(0, 0, 1, 1).data : null;
    x.fillStyle = corner && corner[3] ? 'rgb(' + corner[0] + ',' + corner[1] + ',' + corner[2] + ')' : root.getComputedStyle(d.body).backgroundColor;
    x.fillRect(0, 0, SNAP_W, SNAP_H);
    x.imageSmoothingEnabled = !pixel;
    var k = Math.min(SNAP_W / c.width, SNAP_H / c.height), w = Math.round(c.width * k), hh = Math.round(c.height * k);
    x.drawImage(c, Math.round((SNAP_W - w) / 2), Math.round((SNAP_H - hh) / 2), w, hh);
    return pixel ? out.toDataURL('image/png') : out.toDataURL('image/jpeg', SNAP_JPEG_QUALITY);
  }
  // A game built from page elements (squares, pieces, dice) has no canvas: tablesnap.js paints its table as an svg.
  // It loads once the page is up, when the game has neither a snapshot() nor a canvas, so a game left at once still has it.
  function loadTableSnap() {
    if (game.snapshot || bigCanvas() || root.ZimiTableSnap || !shellSrc || d.querySelector('script[data-tablesnap]')) return;
    var s = d.createElement('script'); s.src = new root.URL('tablesnap.js', shellSrc).href; s.setAttribute('data-tablesnap', '');
    d.head.appendChild(s);
  }
  function takeSnapshot() {
    var src = game.snapshot ? game.snapshot() : bigCanvas() || (root.ZimiTableSnap && root.ZimiTableSnap.picture(d, game.table));
    if (!src) return null;
    if (typeof src === 'string') return /^\s*<svg[\s>]/.test(src) ? { svg: src } : null;
    try { return { img: canvasPicture(src) }; } catch (e) { return null; }   // a tainted or lost canvas: no picture
  }
  function readSnaps() { try { var v = JSON.parse(root.localStorage.getItem(SNAP_KEY)); return v && typeof v === 'object' ? v : {}; } catch (e) { return {}; } }
  function keepSnapshot() {
    var path = snapPath();
    if (!path || watching) return;   // the demo's table is not the player's: the tile keeps the last real one
    var all = readSnaps(), snap = underway() ? takeSnapshot() : null;
    if (snap) { snap.at = Date.now(); all[path] = snap; } else delete all[path];
    Object.keys(all).sort(function (a, b) { return all[b].at - all[a].at; }).slice(SNAP_CAP).forEach(function (k) { delete all[k]; });
    try { root.localStorage.setItem(SNAP_KEY, JSON.stringify(all)); } catch (e) { /* full or blocked: the tile keeps its art */ }
  }
  function watchSnapshots() {
    d.addEventListener('visibilitychange', function () { if (d.hidden) keepSnapshot(); });
    root.addEventListener('pagehide', keepSnapshot);
  }

  // ── controllers ──
  // A controller (USB or Bluetooth) is read by gamepad.js, loaded the first time one reports in: nothing here until then.
  function padsReady() { return !!(root.ZimiGamepad || d.querySelector('script[data-gamepad]')); }
  function loadPads() {
    if (padsReady() || !shellSrc) return;
    var s = d.createElement('script'); s.src = new root.URL('gamepad.js', shellSrc).href; s.setAttribute('data-gamepad', '');
    d.head.appendChild(s);
  }
  if (root.navigator && root.navigator.getGamepads) {
    root.addEventListener('gamepadconnected', loadPads);
    // Already connected before this page loaded: the browser reports it again on the first button press.
    var early = root.navigator.getGamepads();
    for (var gi = 0; early && gi < early.length; gi++) if (early[gi] && early[gi].connected) { loadPads(); break; }
  }

  // ── the column holds still ──
  // The frame centres a page's column in the room under the bar (games.css). Centring alone slides the whole board
  // whenever a line appears under it mid-round. So the middle is found by the stylesheet until the player first touches
  // the page, then held as a fixed top: what appears later grows downward into the lower margin. The column is centred
  // afresh only when it changes size itself (the phone turned, or the content outgrew the room and has to move anyway).
  var HELD_MAIN = 'main.pl-main, main.bg-main, main.ms-main, main.mj-main';
  var HOLD_SLACK = 0.5;   // px: a top margin thinner than this is no margin, nothing to hold
  function firstInFlow(main) {
    for (var el = main.firstElementChild; el; el = el.nextElementSibling) {
      var pos = root.getComputedStyle(el).position;
      if (pos !== 'absolute' && pos !== 'fixed' && el.getClientRects().length) return el;
    }
    return null;
  }
  function holdColumn(main) {
    main.style.paddingTop = ''; main.style.justifyContent = '';
    var first = firstInFlow(main); if (!first) return;
    var cs = root.getComputedStyle(main), pad = parseFloat(cs.paddingTop) || 0;
    var margin = first.getBoundingClientRect().top - parseFloat(root.getComputedStyle(first).marginTop || 0) - main.getBoundingClientRect().top - (parseFloat(cs.borderTopWidth) || 0) - pad;
    if (margin <= HOLD_SLACK) return;
    var was = first.getBoundingClientRect().top;
    main.style.paddingTop = (pad + margin) + 'px'; main.style.justifyContent = 'flex-start';
    // A page that finds its middle another way (spacers of its own, an auto margin) would be pushed down twice: it is left as it was.
    if (Math.abs(first.getBoundingClientRect().top - was) > HOLD_SLACK) { main.style.paddingTop = ''; main.style.justifyContent = ''; }
  }
  function watchColumn() {
    var main = d.querySelector(HELD_MAIN); if (!main || !root.ResizeObserver) return;
    var held = false, size = '';
    function sizeNow() { var r = main.getBoundingClientRect(); return Math.round(r.width) + 'x' + Math.round(r.height); }
    function hold() { holdColumn(main); size = sizeNow(); }
    d.addEventListener('pointerdown', function () {
      if (held) return;
      held = true; hold();
      // An observer also reports once when it starts, and again after a hold of its own: only a new size is a reason to centre again.
      new root.ResizeObserver(function () { if (sizeNow() !== size) hold(); }).observe(main);
    }, true);
  }

  // ── start ──
  function ready() {
    booted = true;
    var named = localizeName();
    Shell.localizeTiles();
    Shell.setTitle(named || d.title);
    // The shelf, About and the puzzles list only tell Zimi their name: no Menu of their own.
    var built = !d.querySelector('meta[name="zimi-games-host"]') && buildBar();
    if (hosted) hostReady();
    if (!built) return;
    DIRTY_EVENTS.forEach(function (t) { d.addEventListener(t, markDirty, true); });
    watchSnapshots(); loadTableSnap(); watchBlur(); watchRecords(); markStatusLines(); watchColumn();
    d.documentElement.classList.add('gs-ready');
    dropFinished();
    // A daily says so under the game's name, so the player knows this board is the day's, not one of their own.
    var h1 = Shell.daily && d.querySelector('.ar-bar h1');
    if (h1 && !h1.querySelector('small')) h1.appendChild(h('small', { class: 'gs-daily-tag', 'data-t': 'daily.tag', text: T('daily.tag') }));
    if (h1) h1.parentNode.insertBefore(h('span', { class: 'gs-daily-tag gs-daily-flag', 'data-t': 'daily.tag', text: T('daily.tag') }), h1.nextSibling);
    fitTitle(); watchBar(); root.addEventListener('resize', fitTitle);
    if (helpFor(ID)) d.documentElement.classList.add('gs-help');
    if (introWanted()) { launchUp = true; Shell.showHelp(); } else drawWaitingStart();
    // Settings that a game paints itself (a clock's text) are repainted when they change.
    settings.on(function () { if (game.paint) game.paint(); });
  }
  if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', ready); else ready();
})(typeof globalThis !== 'undefined' ? globalThis : window);
