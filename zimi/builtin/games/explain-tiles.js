/* ZimiGames: Watch and learn for the tile games. Each function takes the play the game's own computer player makes and words it
   from the facts that chose it, so the sentence and the play cannot disagree:

     ZimiExplain.tiles.dominoes(E, st, p, name) -> { kind, play, text }   kind: 'play' | 'draw' | 'pass'
     ZimiExplain.tiles.dominoesEnd(E, st, names) -> text                  how the round ended
     ZimiExplain.tiles.mahjong4(E, t, p, level, faceName, name) -> { kind, tile, text }   kind: 'win' | 'kong' | 'discard'
     ZimiExplain.tiles.mahjong4Claim(E, t, picks, faceName, nameOf, meldName) -> { q, type, text } | null

   E is DominoEngine (dominoes.js), st the position, p the seat to move. Our own code, GPL-3.0. */
(function (root) {
  'use strict';
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var HARD = 'hard';

  // The pip numbers left open once this play is made (the same reading the computer's own scoring uses).
  function opened(st, t, pl) {
    var open = st.ends ? st.ends.slice() : [t[0], t[1]];
    if (pl.end === 'L') open[0] = t[0] === st.ends[0] ? t[1] : t[0];
    else if (pl.end === 'R') open[1] = t[0] === st.ends[1] ? t[1] : t[0];
    return open;
  }

  function dominoes(E, st, p, name) {
    var hand = st.hands[p], pl = E.choosePlay(st, p, HARD);
    if (!pl) {
      if (E.canDraw(st)) return { kind: 'draw', play: null, text: T('explain.dominoes.draw', { name: name, n: st.boneyard.length }) };
      return { kind: 'pass', play: null, text: T('explain.dominoes.pass', { name: name }) };
    }
    var t = hand[pl.tile], v = { name: name, a: t[0], b: t[1] }, key;
    if (!st.chain.length) key = E.isDouble(t) ? 'leadDouble' : 'lead';
    else {
      var open = opened(st, t, pl), cut = open.filter(function (e) { return st.lacks.some(function (l, q) { return q !== p && l[e]; }); });
      if (cut.length) { key = 'block'; v.end = cut[0]; }
      else if (E.isDouble(t)) key = 'double';
      else {
        var mine = open.filter(function (e) { return hand.some(function (h, i) { return i !== pl.tile && (h[0] === e || h[1] === e); }); });
        if (mine.length) { key = 'keep'; v.end = mine[0]; } else key = 'heavy';
      }
    }
    v.pips = t[0] + t[1];
    return { kind: 'play', play: pl, text: T('explain.dominoes.' + key, v) };
  }

  function dominoesEnd(E, st, names) {
    var r = E.scoreRound(st);
    if (r.winner < 0) return T('explain.dominoes.tie');
    return T('explain.dominoes.' + (r.how === 'out' ? 'out' : 'blocked'), { name: names[r.winner], n: r.points });
  }

  // Mahjong solitaire: of the pairs that can come off now, the one that uncovers the most tiles (the higher layer on a tie).
  function mahjong(E, an, alive, faces, faceName) {
    var free = E.freeList(an, alive), before = free.length, best = null, a, b, i;
    for (a = 0; a < free.length; a++) for (b = a + 1; b < free.length; b++) {
      if (!E.matches(faces[free[a]], faces[free[b]])) continue;
      i = free[a]; var j = free[b];
      alive[i] = alive[j] = 0;
      var opened = E.freeList(an, alive).length - (before - 2), height = an.tiles[i].l + an.tiles[j].l;
      alive[i] = alive[j] = 1;
      if (!best || opened > best.opened || (opened === best.opened && height > best.height)) best = { pair: [i, j], opened: opened, height: height };
    }
    if (!best) return null;
    var fa = faces[best.pair[0]], fb = faces[best.pair[1]], key = best.opened > 0 ? 'frees' : fa !== fb ? 'group' : 'plain';
    return { pair: best.pair, text: T('explain.mahjong.' + key, { tile: faceName(fa), other: faceName(fb), n: best.opened }) };
  }

  // Mahjong for four: the turn of the seat to discard, and the claims on its discard. The facts are the engine's own (its win test,
  // its waits, the suit its computers collect, the order claims are settled in), so the sentence names what the play really does.
  var SUITED = 27, SUIT_MIN = 4, RUN_REACH = 2, SEATS = 4;
  var CLAIM_RANK = { win: 3, kong: 2, pung: 2, chow: 1 };
  function collecting(E, counts) {
    var by = [0, 0, 0], k, s;
    for (k = 0; k < SUITED; k++) by[E.suitOf(k)] += counts[k];
    s = by[0] >= by[1] && by[0] >= by[2] ? 0 : by[1] >= by[2] ? 1 : 2;
    return by[s] >= SUIT_MIN ? s : -1;
  }
  function hasNeighbour(counts, k) {
    for (var d = 1; d <= RUN_REACH; d++) if (k % 9 >= d && counts[k - d] || k % 9 + d <= 8 && counts[k + d]) return true;
    return false;
  }
  function mahjong4(E, t, p, level, faceName, name) {
    var self = E.aiSelf(t, p, level), v = { name: name };
    if (self && self.type === 'win') { v.tile = faceName(t.lastDrawn); v.faan = E.selfOptions(t, p).win.faan; return { kind: 'win', tile: t.lastDrawn, text: T('explain.mj4.win', v) }; }
    if (self && self.type === 'kong') { v.tile = faceName(self.k); return { kind: 'kong', tile: self.k, text: T('explain.mj4.kong', v) }; }
    var tile = E.aiDiscard(t, p, level), counts = E.countsOf(t.hands[p]), suit = collecting(E, counts), own = counts[tile], key;
    counts[tile]--;
    var waits = E.waits(counts, t.melds[p].length);
    v.tile = faceName(tile);
    if (waits.length) { key = 'ready'; v.tiles = waits.map(faceName).join(', '); }
    else if (tile >= SUITED && own < 2) key = 'honour';
    else if (tile < SUITED && own < 2 && !hasNeighbour(counts, tile)) key = 'alone';
    else if (tile < SUITED && suit >= 0 && E.suitOf(tile) !== suit) { key = 'suit'; v.suit = T('mahjong.suit.' + suit); }
    else key = 'least';
    return { kind: 'discard', tile: tile, text: T('explain.mj4.' + key, v) };
  }
  // The claim that wins the discard (win, then pung or kong, then chow; the nearest seat on a tie), worded; null when nobody claims.
  function mahjong4Claim(E, t, picks, faceName, nameOf, meldName) {
    var from = t.lastDiscard.from, best = null, d, q;
    for (d = 1; d < SEATS; d++) {
      q = (from + d) % SEATS;
      if (picks[q] && (!best || CLAIM_RANK[picks[q].type] > CLAIM_RANK[best.pick.type])) best = { q: q, pick: picks[q] };
    }
    if (!best) return null;
    var tile = t.lastDiscard.tile, type = best.pick.type, v = { name: nameOf(best.q), from: nameOf(from), tile: faceName(tile), meld: meldName(type) };
    if (type === 'win') v.faan = t.claims[best.q].win.faan;
    if (type === 'chow') v.run = [0, 1, 2].map(function (i) { return faceName(best.pick.start + i); }).join(', ');
    return { q: best.q, type: type, text: T('explain.mj4.claim.' + type, v) };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.tiles = { dominoes: dominoes, dominoesEnd: dominoesEnd, mahjong: mahjong, mahjong4: mahjong4, mahjong4Claim: mahjong4Claim };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiExplain.tiles;
})(typeof globalThis !== 'undefined' ? globalThis : this);
