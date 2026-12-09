/* ZimiGames: War, you against Zimi or two people at one screen. The deck is dealt out face down. Both sides turn their top
   card; the higher card takes both (the ace is highest). The same rank is a war: each side lays three cards face down and one face
   up, and the higher of those takes everything on the table. Whoever ends up with every card wins.

   There is nothing to decide, so the page is about the turn itself: the two cards flying out, the winner gathering them, the
   stacks growing and shrinking, and the war.

   State: stacks[2] (face down, top last), table[2] (what each side has laid this battle, in order), ups[2] (1 for a card laid face
   up, beside table), laid[2] (who has laid for this step), phase ('play' | 'war' | 'show' | 'over'), winner (of the battle on show),
   victor (of the game: 0, 1 or -1 for a draw), battles, wars. Seat 0 is you (south), seat 1 is Zimi or the second person (north).
   Pure functions; the page wiring only runs in a browser. */
(function (root) {
  'use strict';
  var Z = root.ZimiCards, T = root.ZimiTable, TX = root.ZimiCards.T;

  var ACE = 1, ACE_HIGH = 14, WAR_DOWN = 3, SUITS = 4;
  // A game of War with all 52 cards can run for a very long time, so the deck is a choice and the shortest one is the default:
  // the lowest rank dealt for each length (the ace and the court cards are in all of them).
  var DECKS = { short: 10, medium: 7, long: 2 }, DEFAULT_DECK = 'short';
  var value = function (id) { var r = Z.rank(id); return r === ACE ? ACE_HIGH : r; };
  var top = function (list) { return list[list.length - 1]; };

  // ── Rules ───────────────────────────────────────────────────────────────
  function deckIds(length) {
    var from = DECKS[length] || DECKS[DEFAULT_DECK], ids = [], r, s;
    for (s = 0; s < SUITS; s++) { ids.push(Z.make(ACE, s)); for (r = from; r <= 13; r++) ids.push(Z.make(r, s)); }
    return ids;
  }
  function deal(order) {
    var half = order.length / 2;
    return { stacks: [order.slice(0, half), order.slice(half)], table: [[], []], ups: [[], []], laid: [false, false], phase: 'play', winner: -1, victor: -1, battles: 0, wars: 0 };
  }
  var count = function (st, seat) { return st.stacks[seat].length; };
  // What a side lays now: one card face up in a battle; in a war three face down and one face up, or as many as it has with the
  // last one face up. A side with no cards left in a war fights on with the card it already has up.
  function layCount(st, seat) { return st.phase === 'war' ? Math.min(WAR_DOWN + 1, count(st, seat)) : Math.min(1, count(st, seat)); }
  function lay(st, seat) {
    if ((st.phase !== 'play' && st.phase !== 'war') || st.laid[seat]) return st;
    var s = Z.clone(st), n = layCount(s, seat), k;
    for (k = 0; k < n; k++) { s.table[seat].push(s.stacks[seat].pop()); s.ups[seat].push(k === n - 1 ? 1 : 0); }
    s.laid[seat] = true;
    return s.laid[0] && s.laid[1] ? settle(s) : s;
  }
  // Both sides have laid: the higher face-up card wins the battle; the same rank is a war.
  function settle(s) {
    var a = value(top(s.table[0])), b = value(top(s.table[1]));
    s.battles++;
    if (a !== b) { s.phase = 'show'; s.winner = a > b ? 0 : 1; return s; }
    if (count(s, 0) === 0 && count(s, 1) === 0) { s.phase = 'over'; s.victor = -1; return s; }   // nothing left to fight a war with
    s.phase = 'war'; s.wars++; s.laid = [false, false];
    return s;
  }
  // The winner gathers the table, shuffled (two decks that only ever cycle can chase each other for ever), under its stack.
  function collect(st, rng) {
    if (st.phase !== 'show') return st;
    var s = Z.clone(st), won = T.shuffleOf(s.table[0].concat(s.table[1]), rng || Math.random);
    s.stacks[s.winner] = won.concat(s.stacks[s.winner]);
    s.table = [[], []]; s.ups = [[], []]; s.laid = [false, false]; s.phase = 'play';
    var loser = 1 - s.winner;
    if (count(s, loser) === 0) { s.phase = 'over'; s.victor = s.winner; }
    s.winner = -1;
    return s;
  }
  var onTable = function (st) { return st.table[0].length + st.table[1].length; };

  // ── Layout ──────────────────────────────────────────────────────────────
  var COLS = 4, SHOW_STACK = 3, STACK_LIFT = 2, ROW_STEP = 0.5, PLAY_GAP = 0.06, COUNT_AT = 0.86, TRAY_H = 56;   // TRAY_H: the row of choices that stands over the status line
  function geo(m) { return T.geometry(m, 1); }
  // The stacks stand at the two ends in the middle of the table's width; the battle is between them: your cards on the lower row,
  // the other side's on the upper one. On a short table (a phone on its side) the two rows stand side by side instead.
  function spots(g) {
    var x = Math.round(g.cx - g.cw / 2), gap = g.ch * PLAY_GAP, mid = (g.yTop + g.statusY - TRAY_H) / 2;
    if (g.short) return { stack: [{ x: g.pad, y: g.southY }, { x: g.pad, y: g.northY }], play: [{ x: Math.round(g.cx + g.cw * 0.6), y: Math.round(mid - g.ch / 2) }, { x: Math.round(g.cx - g.cw * 1.6), y: Math.round(mid - g.ch / 2) }] };
    return { stack: [{ x: x, y: g.southY }, { x: x, y: g.northY }], play: [{ x: x, y: Math.round(mid + gap) }, { x: x, y: Math.round(mid - gap - g.ch) }] };
  }
  function place(st, m, view) {
    var g = geo(m), p = spots(g), slots = [], cards = [], names = (view && view.names) || ['', ''];
    [0, 1].forEach(function (seat) {
      var stack = st.stacks[seat], laid = st.table[seat], n = laid.length;
      var ready = (st.phase === 'play' || st.phase === 'war') && !st.laid[seat] && stack.length > 0;
      slots.push({ id: 'stack' + seat, x: p.stack[seat].x, y: p.stack[seat].y, w: g.cw, h: g.ch, quiet: !stack.length, label: TX('war.stack', { who: names[seat], cards: Z.plural(stack.length, 'card') }) });
      stack.forEach(function (id, k) {
        var depth = Math.max(0, k - (stack.length - SHOW_STACK));
        cards.push({ id: id, pile: 'stack' + seat, idx: k, x: p.stack[seat].x, y: p.stack[seat].y - depth * STACK_LIFT, up: false, hidden: k < stack.length - SHOW_STACK, glow: ready && k === stack.length - 1 && !!view && !view.auto && (seat === 0 || view.two) });
      });
      if (stack.length) T.count(p.stack[seat].x + g.cw / 2, p.stack[seat].y + g.ch * COUNT_AT, stack.length);
      // A battle's cards in a row about the middle: the cards of a war step out sideways, the one that fights last and on top.
      var step = n > 1 ? Math.min(g.cw * ROW_STEP, (g.W - 2 * g.pad - g.cw) / (n - 1)) : 0, x0 = p.play[seat].x - (g.short ? 0 : (n - 1) * step / 2);
      laid.forEach(function (id, k) {
        var fights = k === n - 1;
        cards.push({ id: id, pile: 'play' + seat, idx: k, x: Math.round(x0 + k * step), y: p.play[seat].y, up: !!st.ups[seat][k], glow: fights && st.phase === 'show' && st.winner === seat, dim: fights && st.phase === 'show' && st.winner !== seat });
      });
      slots.push({ id: 'play' + seat, x: p.play[seat].x, y: p.play[seat].y, w: g.cw, h: g.ch, quiet: true, label: n ? TX('war.played', { who: names[seat], card: Z.cardName(top(laid)) }) : TX('war.played.none', { who: names[seat] }) });
    });
    return { height: m.H, slots: slots, cards: cards };
  }

  var api = { DECKS: DECKS, WAR_DOWN: WAR_DOWN, value: value, deckIds: deckIds, deal: deal, lay: lay, layCount: layCount, collect: collect, onTable: onTable, geo: geo, spots: spots, place: place };
  root.ZimiWar = api;

  // ── The page ────────────────────────────────────────────────────────────
  var DECK_KEY = 'war.deck', MODE_KEY = 'war.mode', AUTO_KEY = 'war.auto', DEFAULT_MODE = 'zimi';
  // How long the two cards are looked at before the winner gathers them, how long a war's call stands, and the pace of a game
  // that plays itself.
  var TAG_GAP = 12, SHOW_MS = 1100, WAR_MS = 1100, AUTO_MS = 650, FIRST_MS = 700, OVER_MS = 900, BURST_MS = 1000;
  // A battle won rings up, a battle lost rings down, and a war is three low beats.
  var NOTE_WIN = [523, 659], NOTE_LOSE = [330, 262], NOTE_WAR = [196, 196, 262], NOTE_MS = 130, NOTE_GAP_MS = 110, NOTE_GAIN = 0.12;
  function boot() {
    var d = root.document, t, session, view = { flash: '', names: ['', ''], auto: false }, mode = DEFAULT_MODE, timer = 0, endTimer = 0, held = false, watch = null;
    var Shell = root.ZimiShell;
    var burst = Z.h('div', { class: 'wr-burst', 'aria-hidden': 'true' });
    var tags = [Z.h('div', { class: 'wr-tag', 'aria-hidden': 'true' }), Z.h('div', { class: 'wr-tag', 'aria-hidden': 'true' })];
    Z.pageEls().table.appendChild(burst); tags.forEach(function (tag) { Z.pageEls().table.appendChild(tag); });
    var clear = function () { if (timer) { root.clearTimeout(timer); timer = 0; } };
    var later = function (fn, ms) { clear(); timer = root.setTimeout(function () { timer = 0; fn(); }, ms); };
    var demo = function () { return !!(watch && watch.on); };
    var two = function () { return mode === 'two' && !demo(); };
    function readSettings() {
      var v = Z.store.get(DECK_KEY, DEFAULT_DECK), mo = Z.store.get(MODE_KEY, DEFAULT_MODE);
      mode = mo === 'two' ? 'two' : DEFAULT_MODE;
      view.auto = Z.store.get(AUTO_KEY, 'off') === 'on';
      view.two = two();
      view.names = two() ? [TX('seats.player', { n: 1 }), TX('seats.player', { n: 2 })] : [TX('cards.you'), root.ZimiText.ZIMI];
      return DECKS[v] ? v : DEFAULT_DECK;
    }
    function notes(list) { Shell.notes(list, NOTE_MS, NOTE_GAIN, NOTE_GAP_MS); }
    function cue(name) { Shell.cue(name); }
    function shout(text) {
      burst.textContent = text; burst.classList.remove('wr-on'); void burst.offsetWidth; burst.classList.add('wr-on');
      root.setTimeout(function () { burst.classList.remove('wr-on'); }, BURST_MS);
    }

    function said(st) {
      if (st.phase === 'show') return TX(two() || st.winner ? 'war.takes' : 'war.takes.you', { name: view.names[st.winner], cards: Z.plural(onTable(st), 'card') });
      if (st.phase === 'war') return TX('war.war');
      if (two()) return st.laid[0] === st.laid[1] ? TX('war.tapBoth') : TX('war.waiting', { name: view.names[st.laid[0] ? 1 : 0] });
      return view.auto ? TX('war.playing') : TX('war.tap');
    }
    function hud(st) {
      var out = { chips: [{ name: view.names[0], text: String(st.stacks[0].length) }, { name: view.names[1], text: String(st.stacks[1].length) }], text: '' };
      paintTags();
      if (st.phase === 'over') { out.text = TX('shell.end.over'); out.label = TX('shell.menu.new'); out.action = newGame; return out; }
      out.text = said(st);
      if (!demo()) {
        out.choices = [{ label: TX('war.auto'), pressed: view.auto, onclick: toggleAuto }];
        if (!view.auto && st.phase !== 'show') { out.label = TX('war.flip'); out.action = function () { press(-1); }; }
      }
      return out;
    }
    // Whose stack is whose: a name beside each one.
    function paintTags() {
      var m = t && t.board.metrics();
      if (!m) return;
      var g = geo(m), p = spots(g);
      tags.forEach(function (tag, seat) {
        tag.textContent = view.names[seat];
        tag.style.insetInlineStart = Math.round(p.stack[seat].x + g.cw + TAG_GAP) + 'px'; tag.style.top = Math.round(p.stack[seat].y + g.ch / 2) + 'px';
      });
    }

    function toggleAuto() {
      view.auto = !view.auto; Z.store.set(AUTO_KEY, view.auto ? 'on' : 'off');
      session.follow(session.state); t.paint(); arm();
    }
    // What happens by itself next: the winner gathers the cards a moment after they are shown; a game on Auto turns the next
    // cards; against Zimi, Zimi lays as soon as you have.
    function arm() {
      var st = session.state;
      clear();
      if (held || demo() || d.hidden || st.phase === 'over') return;
      if (st.phase === 'show') { later(gather, SHOW_MS); return; }
      if (view.auto) later(function () { layBoth(); }, st.battles === 0 ? FIRST_MS : st.phase === 'war' ? WAR_MS : AUTO_MS);
    }
    function after(next, before) {
      session.follow(next);
      if (next.phase === 'show' && before.phase !== 'show') {
        cue('flip');
        if (!two()) notes(next.winner === 0 ? NOTE_WIN : NOTE_LOSE);
      } else if (next.phase === 'war' && next.wars > before.wars) {
        notes(NOTE_WAR); shout(TX('war.shout')); Shell.haptic('win');
      } else cue('flip');
      if (next.phase === 'over') { finish(); return; }
      arm();
    }
    function layBoth() {
      var st = session.state, next;
      if (st.phase !== 'play' && st.phase !== 'war') return;
      session.began();
      next = lay(lay(st, 0), 1);
      after(next, st);
    }
    function laySeat(seat) {
      var st = session.state;
      if ((st.phase !== 'play' && st.phase !== 'war') || st.laid[seat] || !layCount(st, seat)) return;
      session.began();
      var next = lay(st, seat);
      // A side with nothing to lay in a war has laid already: its card stands.
      if (!next.laid[1 - seat] && !layCount(next, 1 - seat)) next = lay(next, 1 - seat);
      after(next, st);
    }
    function gather() {
      var st = session.state;
      if (st.phase !== 'show') return;
      var next = collect(st);
      session.follow(next); cue('deal');
      if (next.phase === 'over') { finish(); return; }
      arm();
    }
    // A tap: on a stack it is that side's (with two people each turns their own); anywhere else, the status button and the keys
    // turn for both. A tap while the cards are on show gathers them at once.
    function press(seat) {
      var st = session.state;
      if (held || demo() || st.phase === 'over') return;
      if (st.phase === 'show') { gather(); return; }
      if (two() && seat >= 0) laySeat(seat); else layBoth();
    }
    // The end sheet waits on its own timer: a hidden tab or a Menu clears the turn timer and must not cancel the result.
    function clearEnd() { root.clearTimeout(endTimer); endTimer = 0; }
    function finish() {
      clear(); clearEnd();
      var st = session.state, w = st.victor;
      endTimer = root.setTimeout(function () {
        endTimer = 0;
        var line = TX('war.final', { battles: st.battles, wars: st.wars });
        if (two()) session.lose(w < 0 ? 'draw' : { name: view.names[w] }, [line]);
        else if (w === 0) session.win(st.battles);
        else session.lose(w < 0 ? 'draw' : '', [line]);
      }, OVER_MS);
    }
    d.addEventListener('keydown', function (e) {
      if (e.ctrlKey || e.metaKey || e.altKey || d.querySelector('.ar-sheet') || (e.target && /^(BUTTON|INPUT|A)$/.test(e.target.tagName))) return;
      if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); press(-1); }
      else if (e.key === 'a' || e.key === 'A') { e.preventDefault(); if (!demo()) toggleAuto(); }
    });
    d.addEventListener('visibilitychange', function () { if (d.hidden) clear(); else arm(); });
    Shell.onHold(function (on) { held = on; if (on) clear(); else arm(); });

    function newGame() {
      var length = readSettings();
      clear(); clearEnd(); view.flash = '';
      session.reset(deal(T.shuffleOf(deckIds(length), Math.random)));
      t.paint(); arm();
    }
    function seatOf(pile) { var m = /^(?:stack|play)([01])$/.exec(pile); return m ? +m[1] : -1; }
    t = T.create({
      id: 'war', name: 'War', view: view, geo: geo, place: place, hud: hud, newGame: newGame, cols: COLS,
      tap: function (pile) { press(seatOf(pile)); return true; },
      slotTap: function (pile) { press(seatOf(pile)); },
      canPick: function () { return false; },
      undoOff: function () { return true; },
      stat: function (sec, st) { return Z.fmtTime(sec) + ' · ' + st.stacks[0].length; },
      cascadeOrder: function (st) { return st.stacks[0].slice(-12).map(function (id) { return { id: id }; }); },
      winLines: function (sec, st) { return [TX('war.final', { battles: st.battles, wars: st.wars })]; },
      menuExtra: function () {
        return [
          T.choiceRow(TX('war.against'), MODE_KEY, [{ value: 'zimi', label: root.ZimiText.ZIMI }, { value: 'two', label: TX('war.twoPeople') }], DEFAULT_MODE, function () {}),
          T.choiceRow(TX('war.deck'), DECK_KEY, [{ value: 'short', label: Z.plural(20, 'card') }, { value: 'medium', label: Z.plural(32, 'card') }, { value: 'long', label: Z.plural(52, 'card') }], DEFAULT_DECK, function () {}),
          T.choiceRow(TX('war.auto'), AUTO_KEY, [{ value: 'off', label: TX('shell.off') }, { value: 'on', label: TX('shell.on') }], 'off', function (v) { view.auto = v === 'on'; session.follow(session.state); t.paint(); arm(); })
        ];
      },
      rules: TX('war.rules'), saveOff: demo
    });
    session = t.session;

    // Watch and learn: a short deal that shows all three things that can happen: a battle won, a battle lost and a war.
    // Tops first for each side: you 9 K 7 | 3 4 5 | J; Zimi 6 A 7 | 2 8 10 | Q.
    var WATCH_YOU = [9, 13, 7, 3, 4, 5, 11, 2], WATCH_ZIMI = [6, 1, 7, 2, 8, 10, 12, 3];
    function scriptedDeal() {
      var st = deal([]);
      st.stacks = [WATCH_YOU.map(function (r, k) { return Z.make(r, k % SUITS); }).reverse(), WATCH_ZIMI.map(function (r, k) { return Z.make(r, (k + 2) % SUITS); }).reverse()];
      return st;
    }
    function watchTurn() {
      var st = session.state, a, b;
      if (st.phase === 'over' || (st.wars > 0 && st.phase === 'play')) { watch.on.finish(TX('explain.war.end')); return; }   // the war has been fought and gathered
      if (st.phase === 'show') {
        a = Z.cardName(top(st.table[0])); b = Z.cardName(top(st.table[1]));
        watch.step(TX(st.winner ? 'explain.war.takeZimi' : 'explain.war.takeYou', { a: a, b: b, n: onTable(st) }), function () { session.follow(collect(session.state, function () { return 0.5; })); cue('deal'); watchTurn(); });
        return;
      }
      watch.step(TX(st.phase === 'war' ? 'explain.war.war' : 'explain.war.flip'), function () {
        var before = session.state, next = lay(lay(before, 0), 1);
        session.follow(next);
        if (next.phase === 'war') { notes(NOTE_WAR); shout(TX('war.shout')); } else cue('flip');
        watchTurn();
      });
    }
    watch = T.watcher({
      script: null, intro: 'explain.war.intro',
      begin: function () { clear(); clearEnd(); view.flash = ''; readSettings(); session.reset(scriptedDeal()); t.paint(); watchTurn(); },
      fresh: newGame, resume: function () { newGame(); }
    });
    api.session = session; api.board = t.board;
    newGame();
  }

  if (root.document && root.document.getElementById('zc-table')) boot();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof globalThis !== 'undefined' ? globalThis : window);
