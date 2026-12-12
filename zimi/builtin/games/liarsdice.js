/* ZimiGames: Liar's Dice. Our own code, GPL-3.0. No network, no fonts, no modules.
   Bidding in the Perudo manner: ones are wild unless they are what is bid on; bids on ones count half.
   The rules (pure functions, no DOM, so node can test them) and the page (only when there is a document). */
(function (root) {
  'use strict';

  // ── the rules ────────────────────────────────────────────────────────────
  var START_DICE = 5, MIN_PLAYERS = 2, MAX_PLAYERS = 6, FACES = 6;
  var NAMES = ['You', 'Ada', 'Bram', 'Cleo', 'Dov', 'Esme'];


  function createGame(n, seed) {
    n = Math.max(MIN_PLAYERS, Math.min(MAX_PLAYERS, n || 3));
    var rng = root.ZimiUtil.counted(seed === undefined ? Math.floor(Math.random() * 4294967296) : seed);
    var players = [];
    for (var i = 0; i < n; i++) {
      // Each computer has a temperament: how readily it calls, how often it bluffs.
      players.push({ name: NAMES[i], ai: i > 0, n: START_DICE, dice: [], calls: 0.22 + rng() * 0.16, bluff: 0.08 + rng() * 0.2 });
    }
    var g = { players: players, turn: 0, starter: 0, bid: null, over: false, winner: -1, rng: rng, round: 1, last: null };
    rollAll(g);
    return g;
  }

  function rollAll(g) {
    g.players.forEach(function (p) { p.dice = []; for (var i = 0; i < p.n; i++) p.dice.push(1 + Math.floor(g.rng() * FACES)); });
  }
  function totalDice(g) { return g.players.reduce(function (a, p) { return a + p.n; }, 0); }
  function alive(g) { return g.players.map(function (p, i) { return i; }).filter(function (i) { return g.players[i].n > 0; }); }
  function nextAlive(g, i) { var k = i; do { k = (k + 1) % g.players.length; } while (g.players[k].n <= 0); return k; }

  // Is (q, f) a legal bid after prev ({q, f} or null) with `total` dice on the table?
  function isLegal(prev, q, f, total) {
    if (q !== Math.floor(q) || f !== Math.floor(f) || f < 1 || f > FACES || q < 1 || q > total) return false;
    if (!prev) return true;
    if (prev.f === 1) return f === 1 ? q > prev.q : q >= 2 * prev.q + 1;
    if (f === 1) return q >= Math.ceil(prev.q / 2);
    return q > prev.q || (q === prev.q && f > prev.f);
  }
  // The smallest legal quantity on a face, or 0 when none fits on the table.
  function minQty(prev, f, total) {
    for (var q = 1; q <= total; q++) if (isLegal(prev, q, f, total)) return q;
    return 0;
  }
  function legalBids(prev, total) {
    var out = [];
    for (var f = 1; f <= FACES; f++) for (var q = minQty(prev, f, total); q > 0 && q <= total; q++) out.push({ q: q, f: f });
    return out;
  }

  // How many of the face count for a bid: the face itself, plus wild ones unless the bid is on ones.
  function countFace(dice, f) { var n = 0; dice.forEach(function (d) { if (d === f || (f !== 1 && d === 1)) n++; }); return n; }
  function tableCount(g, f) { var n = 0; g.players.forEach(function (p) { n += countFace(p.dice, f); }); return n; }

  // Make a move for the player whose turn it is: {type: 'bid', q, f} or {type: 'challenge'}.
  // Returns false when it is not legal. A challenge returns the result and takes a die from the loser.
  function act(g, move) {
    if (g.over) return false;
    if (move.type === 'bid') {
      if (!isLegal(g.bid, move.q, move.f, totalDice(g))) return false;
      g.bid = { q: move.q, f: move.f, by: g.turn };
      g.turn = nextAlive(g, g.turn);
      return true;
    }
    if (move.type === 'challenge' && g.bid) {
      var actual = tableCount(g, g.bid.f), bidTrue = actual >= g.bid.q;
      var loser = bidTrue ? g.turn : g.bid.by;
      var res = { bid: g.bid, challenger: g.turn, bidder: g.bid.by, actual: actual, bidTrue: bidTrue, loser: loser, dice: g.players.map(function (q) { return q.dice.slice(); }) };
      g.players[loser].n--;
      g.last = res;
      if (alive(g).length === 1) { g.over = true; g.winner = alive(g)[0]; }
      g.bid = null;
      g.turn = g.players[loser].n > 0 ? loser : nextAlive(g, loser);
      g.starter = g.turn;
      return res;
    }
    return false;
  }
  function nextRound(g) { if (g.over) return; g.round++; rollAll(g); }

  // The computer sees its own dice and the dice count, nothing else.
  function binomTail(k, trials, p) {
    if (k <= 0) return 1;
    if (k > trials) return 0;
    var t = 0, c = 1, i;
    for (i = 0; i < k; i++) c = c * (trials - i) / (i + 1); // C(trials, k)
    for (var j = k; j <= trials; j++) {
      t += c * Math.pow(p, j) * Math.pow(1 - p, trials - j);
      c = c * (trials - j) / (j + 1);
    }
    return Math.min(1, t);
  }
  function chance(mine, total, q, f) {
    var unknown = total - mine.length, need = q - countFace(mine, f);
    return binomTail(need, unknown, f === 1 ? 1 / 6 : 1 / 3);
  }

  function aiMove(g) {
    var p = g.players[g.turn], total = totalDice(g), rng = g.rng, mine = p.dice, prev = g.bid;
    var jitter = (rng() - 0.5) * 0.12;
    if (prev) {
      var pt = chance(mine, total, prev.q, prev.f);
      if (pt < p.calls + jitter) return { type: 'challenge' };
    }
    var options = legalBids(prev, total);
    if (!options.length) return { type: 'challenge' };
    options.forEach(function (o) {
      o.p = chance(mine, total, o.q, o.f);
      var own = countFace(mine, o.f);
      var raise = prev ? o.q - prev.q + (o.f === prev.f ? 0 : 0.4) : 0;
      o.value = o.p + 0.12 * Math.min(3, own) - 0.05 * raise;
    });
    var bluffing = rng() < p.bluff, pool;
    if (bluffing) {
      pool = options.filter(function (o) { return o.p >= 0.18 && o.p < 0.42; });
      if (pool.length) { pool.sort(function (a, b) { return b.value - a.value; }); return { type: 'bid', q: pool[0].q, f: pool[0].f }; }
    }
    pool = options.filter(function (o) { return o.p >= 0.4; });
    if (!pool.length) {
      if (prev) return { type: 'challenge' };
      pool = options;
    }
    pool.sort(function (a, b) { return b.value - a.value; });
    var pick = pool[0];
    if (pool.length > 1 && rng() < 0.2) pick = pool[1]; // not always the same line
    return { type: 'bid', q: pick.q, f: pick.f };
  }

  var Engine = { START_DICE: START_DICE, createGame: createGame, isLegal: isLegal, minQty: minQty, legalBids: legalBids, countFace: countFace, tableCount: tableCount, totalDice: totalDice, act: act, nextRound: nextRound, aiMove: aiMove, chance: chance, alive: alive, snapshot: root.ZimiUtil.snapshot, restore: root.ZimiUtil.restore };
  root.LiarsDiceEngine = Engine;

  if (typeof document === 'undefined') return;

  // ── the page ─────────────────────────────────────────────────────────────
  var Play = root.ArcadePlay, $ = Play.$, T = Play.T;
  var SETTINGS_KEY = 'zimi.games.liarsdice.settings', STATS_KEY = 'zimi.games.liarsdice.stats';
  var AI_DELAY_MS = 700, FLASH_MS = 2000, DEMO_PLAYERS = 3;
  Play.applyTheme();

  var els = { opps: $('ld-opps'), who: $('ld-who'), bid: $('ld-bid'), msg: $('ld-msg'), mine: $('ld-mine'), ctl: $('ld-ctl'), qty: $('ld-qty'), faces: $('ld-faces'), bidbtn: $('ld-bidbtn'), liar: $('ld-liar'), plus: $('ld-plus'), minus: $('ld-minus'),
    reveal: $('ld-reveal'), rtext: $('ld-reveal-text'), cups: $('ld-cups'), next: $('ld-next'), nu: $('ld-new') };
  var settings = Play.load(SETTINGS_KEY, { players: 3 }), stats = Play.load(STATS_KEY, { played: 0, won: 0 });
  var g, seats, timer = null, sel = { q: 1, f: 2 };
  // What each player last bid this round, so the table shows how the bidding climbed and not only its top.
  var spoken = {};
  // Each seat is the Computer or a Person; with two or more people the dice hide behind a handoff.
  function seatPlayers(n) {
    seats = root.ZimiSeats.create({ id: 'liarsdice', seats: n, onChange: function () { paint(); } });
    var cpu = 0;
    g.players.forEach(function (p, i) { p.ai = !seats.person(i); p.name = seats.person(i) ? seats.name(i) : root.ZimiSeats.cpuName(cpu++); });
  }
  function newTable() {
    g = createGame(settings.players);
    seatPlayers(settings.players);
  }
  var watch = null, parked = null, revealed = false;   // Watch and learn: the demo's control, the player's own table set aside, a call's cups still up
  function you(i) { return !watch && seats.isYou(i); }
  function nm(i) { return you(i) ? T('board.you') : g.players[i].name; }
  newTable();

  function dieEl(n, cls) { var d = document.createElement('div'); d.className = 'pl-die ' + (cls || ''); Play.pips(d, n); return d; }
  function faceName(f) { return T('liarsdice.face.' + f); }
  function bidText(b) { return T('liarsdice.bid', { q: b.q, face: faceName(b.f) }); }
  function myTurn() { return !watch && !g.over && seats.person(g.turn) && g.players[g.turn].n > 0 && (!seats.hotseat() || seats.view() === g.turn); }

  function paintOpps() {
    els.opps.textContent = '';
    if (g.bid) spoken[g.bid.by] = { q: g.bid.q, f: g.bid.f };
    g.players.forEach(function (p, i) {
      if (i === seats.view() && !watch) return;
      var d = document.createElement('div'); d.className = 'ld-opp' + (i === g.turn && !g.over ? ' ld-turn' : '') + (p.n === 0 ? ' ld-out' : ''); d.setAttribute('role', 'listitem');
      var dots = '', k; if (!watch) for (k = 0; k < p.n; k++) dots += '<i></i>';
      var b = spoken[i], said = p.n === 0 ? T('liarsdice.out') : b ? T('liarsdice.opp.bid', { bid: bidText(b) }) : '';
      if (g.bid && g.bid.by === i) d.classList.add('ld-top');
      d.innerHTML = '<b></b><span class="ld-dots" aria-hidden="true">' + dots + '</span><small></small>';
      d.firstChild.textContent = p.name; d.lastChild.textContent = said;
      d.setAttribute('aria-label', T(said ? 'liarsdice.opp.ariaSaid' : 'liarsdice.opp.aria', { name: p.name, dice: T('liarsdice.dice', { n: p.n }), said: said }));
      if (watch) p.dice.forEach(function (v) { d.querySelector('.ld-dots').appendChild(dieEl(v, 'pl-mini')); });   // the demo shows every cup
      els.opps.appendChild(d);
    });
  }
  function paintBid() {
    els.bid.textContent = '';
    if (!g.bid) { els.who.textContent = g.over ? T('shell.end.over') : you(g.turn) ? T('liarsdice.opens.you') : T('liarsdice.opens.name', { name: nm(g.turn) }); return; }
    els.who.textContent = you(g.bid.by) ? T('liarsdice.said.you') : T('liarsdice.said.name', { name: nm(g.bid.by) });
    var q = document.createElement('span'); q.textContent = Play.num(g.bid.q); els.bid.appendChild(q);
    var x = document.createElement('span'); x.textContent = '×'; x.setAttribute('aria-hidden', 'true'); els.bid.appendChild(x);
    var d = dieEl(g.bid.f); d.setAttribute('role', 'img'); d.setAttribute('aria-label', faceName(g.bid.f)); els.bid.appendChild(d);
  }
  function paintMine() {
    els.mine.textContent = ''; els.mine.hidden = !!watch;
    if (watch) return;
    var V = seats.view(), hide = seats.hotseat() && (seats.viewer < 0 || g.turn !== V);
    g.players[V].dice.forEach(function (v) { els.mine.appendChild(dieEl(hide ? 0 : v, hide ? 'ld-hid' : '')); });
    els.mine.setAttribute('aria-label', !seats.hotseat() ? T('liarsdice.mine.aria') : T(hide ? 'liarsdice.mine.ariaHidden' : 'liarsdice.mine.ariaName', { name: nm(V) }));
  }
  function clampSel() {
    var total = totalDice(g), m = minQty(g.bid, sel.f, total);
    if (!m) { // nothing fits on this face: move to the nearest face that has a bid
      for (var f = 1; f <= 6; f++) if (minQty(g.bid, f, total)) { sel.f = f; m = minQty(g.bid, f, total); break; }
    }
    if (sel.q < m) sel.q = m;
    if (sel.q > total) sel.q = total;
  }
  function paintCtl() {
    var on = myTurn(), total = totalDice(g);
    els.ctl.classList.toggle('ld-wait', !on);
    if (on) clampSel();
    els.qty.textContent = Play.num(sel.q);
    els.faces.textContent = '';
    for (var f = 1; f <= 6; f++) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'pl-die'; Play.pips(b, f);
      b.setAttribute('aria-label', T('liarsdice.face.aria', { n: f })); b.setAttribute('aria-pressed', String(on && sel.f === f));
      b.disabled = !on || !minQty(g.bid, f, total);
      (function (face) { b.addEventListener('click', function () { sel.f = face; sel.q = Math.max(sel.q, minQty(g.bid, face, total)); paintCtl(); }); })(f);
      els.faces.appendChild(b);
    }
    // aria-disabled, not disabled: a tap on them still answers, and says why (see the click handlers)
    els.bidbtn.setAttribute('aria-disabled', String(!on || !isLegal(g.bid, sel.q, sel.f, total))); els.liar.setAttribute('aria-disabled', String(!on || !g.bid));
    els.minus.disabled = !on || sel.q <= 1; els.plus.disabled = !on || sel.q >= total;
    if (on) els.msg.textContent = T('liarsdice.turn.' + (g.bid ? 'raise' : 'open') + (seats.isYou(g.turn) ? '' : 'Name'), { name: nm(g.turn) });
  }
  function paint() {
    paintOpps(); paintBid(); paintMine(); paintCtl();
    if (watch) els.msg.textContent = ''; else if (!myTurn() && !g.over) els.msg.textContent = g.players[g.turn].ai ? T('liarsdice.thinking', { name: nm(g.turn) }) : T('seats.passTo', { name: nm(g.turn) });
  }

  function play(move) {
    var res = act(g, move);
    if (!res) return false;
    if (move.type === 'challenge') return showReveal(res);
    paint(); schedule(); return true;
  }
  function schedule() {
    if (timer) timer.cancel();
    if (g.over) return;
    if (!g.players[g.turn].ai) { if (g.players[g.turn].n > 0) seats.ensure(g.turn, paint, T('liarsdice.passNote')); return; }
    timer = Play.later(function () { var m = aiMove(g); if (m.type === 'bid' || g.bid) play(m); }, AI_DELAY_MS);
  }

  function showReveal(res) {
    var call = you(res.challenger) ? T('liarsdice.reveal.callYou', { bid: bidText(res.bid), actual: res.actual }) : T('liarsdice.reveal.callName', { name: nm(res.challenger), bid: bidText(res.bid), actual: res.actual });
    var lost = T('liarsdice.reveal.' + (res.bidTrue ? 'stands' : 'lie') + (you(res.loser) ? '.you' : '.name'), { name: nm(res.loser) });
    els.rtext.textContent = call + ' ' + lost;
    els.cups.textContent = '';
    res.dice.forEach(function (ds, i) {
      var r = document.createElement('div'); r.className = 'ld-cup';
      var nm = document.createElement('b'); nm.textContent = g.players[i].name; r.appendChild(nm);
      ds.forEach(function (v) { var d = dieEl(v, 'pl-mini' + (v === res.bid.f || (res.bid.f !== 1 && v === 1) ? ' ld-hit' : '')); r.appendChild(d); });
      if (!ds.length) { var s = document.createElement('span'); s.textContent = T('liarsdice.out'); r.appendChild(s); }
      els.cups.appendChild(r);
    });
    els.next.textContent = T(g.over ? 'liarsdice.result' : 'liarsdice.next'); els.next.hidden = !!watch; els.reveal.classList.toggle('gs-end', !!watch);
    paint(); revealed = true;
    Play.openSheet(els.reveal, '#ld-next');
    return true;
  }
  els.next.addEventListener('click', function () {
    Play.closeSheet(els.reveal); revealed = false;
    if (g.over) return finish();
    nextRound(g); sel = { q: 1, f: 2 }; spoken = {}; paint(); schedule();
  });

  // `counted`: a game that comes back from a save has already been put in the record.
  function finish(counted) {
    var won = seats.isYou(g.winner), text, title;
    if (seats.hotseat()) { text = T('liarsdice.end.hot', { name: nm(g.winner) }); title = T('shell.end.wins', { name: nm(g.winner) }); }
    else {
      if (!counted && ZimiShell.mayRecord()) {
        stats.played++;
        if (seats.person(g.winner)) stats.won++;
        Play.save(STATS_KEY, stats);
      }
      var me = seats.people()[0];
      won = seats.person(g.winner);
      var other = g.players[g.winner].name;
      text = won ? T('liarsdice.end.win') : T(g.players[me].n === 0 ? 'liarsdice.end.outWins' : 'liarsdice.end.wins', { name: other });
      text += ' ' + T('liarsdice.end.record', { won: stats.won, played: stats.played });
      title = T(won ? 'shell.end.win' : 'shell.end.lose');
    }
    els.msg.textContent = text;
    // The shell's end: the win's beat or the loss's moment, then the sheet; New game deals again with these seats.
    ZimiShell.endSheet({ title: title, result: seats.hotseat() || won ? 'win' : 'lose', text: text, onNew: begin, after: counted ? 0 : undefined });
  }

  // Menu > New game: how many play and who sits where. Nothing applies until New game is pressed.
  var draft = null, seatsBox = null;
  function paintSeatsBlock() {
    seatsBox.textContent = '';
    seatsBox.appendChild(root.ZimiSeats.create({ id: 'liarsdice', seats: draft.players }).block());
  }
  function menuOptions() {
    draft = { players: settings.players };
    seatsBox = document.createElement('div'); seatsBox.className = 'gs-seats';
    var choices = [];
    for (var n = MIN_PLAYERS; n <= MAX_PLAYERS; n++) choices.push([n, Play.num(n)]);
    var count = Play.optionRow(T('dominoes.numPlayers'), choices, draft.players, function (v) { draft.players = v; paintSeatsBlock(); });
    paintSeatsBlock();
    return { options: [count, seatsBox] };
  }
  function begin() {
    if (timer) timer.cancel();
    newTable(); sel = { q: 1, f: 2 }; spoken = {};
    paint(); seats.begin(function () { paint(); schedule(); });
  }
  els.nu.addEventListener('click', function () {
    if (draft) { settings.players = draft.players; draft = null; Play.save(SETTINGS_KEY, settings); }
    begin();
  });
  els.plus.addEventListener('click', function () { sel.q++; paintCtl(); });
  els.minus.addEventListener('click', function () { sel.q--; paintCtl(); });
  // A tap that cannot do anything says why for two seconds, then the line goes back to what is to do.
  var flashTimer = 0;
  function flash(text) {
    els.msg.textContent = text;
    root.clearTimeout(flashTimer);
    flashTimer = root.setTimeout(function () { if (!g.over) paint(); }, FLASH_MS);
  }
  els.bidbtn.addEventListener('click', function () {
    if (!myTurn()) return;
    if (isLegal(g.bid, sel.q, sel.f, totalDice(g))) play({ type: 'bid', q: sel.q, f: sel.f }); else if (g.bid) flash(T('liarsdice.why.raise', { bid: bidText(g.bid) }));
  });
  els.liar.addEventListener('click', function () {
    if (!myTurn()) return;
    if (g.bid) play({ type: 'challenge' }); else flash(T('liarsdice.why.noBid'));
  });
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.ar-sheet:not([hidden])') || !myTurn()) return;
    if (e.target && e.target.closest && e.target.closest('button') && e.key === 'Enter') return;
    if (e.key === 'ArrowUp') { e.preventDefault(); sel.q++; paintCtl(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); sel.q--; paintCtl(); }
    else if (e.key >= '1' && e.key <= '6') { var f = +e.key; if (minQty(g.bid, f, totalDice(g))) { sel.f = f; paintCtl(); } }
    else if (e.key === 'Enter') { e.preventDefault(); els.bidbtn.click(); }
    else if (e.key === 'l' || e.key === 'L') els.liar.click();
  });

  // Watch and learn: three computers at one table with every cup shown; each bid and each call is offered with its odds
  // (explain-dice.js), the cups come up on a call, and the next sentence says what they showed.
  function watchStep(ctl) {
    if (watch !== ctl) return;
    var who = g.turn, m = aiMove(g), X = root.ZimiExplain.dice, name = nm(who);
    ctl.offer(X.liars(Engine, g, m, name, bidText), function () {
      if (watch !== ctl) return;
      var res = act(g, m);
      if (m.type === 'bid') { paint(); watchStep(ctl); return; }
      showReveal(res);
      ctl.offer(T('explain.liars.' + (res.bidTrue ? 'stands' : 'lie'), { name: nm(res.loser), bid: bidText(res.bid), actual: res.actual, n: g.players[res.loser].n }), function () {
        if (watch !== ctl) return;
        Play.closeSheet(els.reveal); revealed = false;
        if (g.over) { paint(); ctl.finish(T('explain.liars.won', { name: nm(g.winner) })); return; }
        nextRound(g); spoken = {}; paint(); watchStep(ctl);
      });
    });
  }
  ZimiShell.game({
    menu: menuOptions,
    watch: {
      script: 'explain-dice.js', unit: 'step',
      start: function (ctl) {
        if (timer) timer.cancel();
        parked = { g: g, seats: seats, spoken: spoken, sel: sel }; watch = ctl; spoken = {};
        g = createGame(DEMO_PLAYERS); seatPlayers(DEMO_PLAYERS);
        g.players.forEach(function (p, i) { p.ai = true; p.name = T('pig.player', { n: i + 1 }); });
        paint(); ctl.say(T('explain.liars.intro')); watchStep(ctl);
      },
      // takeover: the demo's table goes on as yours; stop: your own table comes back; new: the New game pane follows
      stop: function (kind) {
        var wasUp = revealed;
        watch = null; revealed = false; Play.closeSheet(els.reveal); els.reveal.classList.remove('gs-end'); els.next.hidden = false;
        if (kind === 'takeover') {
          seatPlayers(g.players.length);
          if (wasUp && !g.over) nextRound(g);
          spoken = {}; sel = { q: 1, f: 2 }; paint();
          if (g.over) finish(true); else seats.begin(function () { paint(); schedule(); });
          return;
        }
        g = parked.g; seats = parked.seats; spoken = parked.spoken; sel = parked.sel; paint();
        schedule();
        parked = null;
      }
    }
  });
  paint();
  seats.begin(function () { paint(); schedule(); });
  // Never lose a game: the table (every die, every bid, where the generator stood) and whether the reveal of a call is on
  // screen. Nothing is kept until the first bid.
  ZimiShell.persist({
    save: function () { return watch ? null : g.bid || g.last || g.round > 1 ? { g: Engine.snapshot(g), reveal: !els.reveal.hidden } : null; },
    load: function (data) {
      var saved = data && data.g;
      if (!saved || !Array.isArray(saved.players) || saved.players.length < MIN_PLAYERS) return false;
      g = Engine.restore(saved);
      seatPlayers(g.players.length);
      sel = { q: 1, f: 2 };
      if (timer) timer.cancel();
      if (data.reveal && g.last) return showReveal(g.last);
      paint();
      if (g.over) finish(true); else seats.begin(function () { paint(); schedule(); });
      return true;
    }
  });
  root.__liarsdice = { get g() { return g; } };
})(this);
