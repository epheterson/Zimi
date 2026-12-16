/* ZimiGames: Watch and learn for the capturing board games that are not chess: Xiangqi, Janggi, Makruk and Shogi (one
   function, the same checks on each engine's own position) and International draughts (its own, because a man jumps
   in chains). One sentence per move, picked by what the board says: checkmate, a promotion, a capture (safe, a trade, a
   win of material, or a risk the engine still takes), a check, a drop from the hand, a piece that now attacks something
   or forks two, a piece leaving a square where it was in danger. Material comes from one table per game. The wording of
   the parts that are the same in chess (check, fork, attacks, escapes, a plain move) is chess's own strings. Our own
   code, GPL-3.0.

     ZimiExplain.captures(E, pos, move, { game, side }) -> { text, facts }
     ZimiExplain.draughts(E, pos, move, { side }) -> { text, facts }

   E is the game's engine (xiangqi-engine.js and the others), pos the position before the move, move the engine's own move,
   game the key of VALUE below, side the player's name in the game's words. */
(function (root) {
  'use strict';
  var KING_VALUE = 200;
  // What a piece is worth in each game (half-points, so every figure is whole); a piece is told by its type number in the engine.
  var VALUE = {
    xiangqi: { 1: 2, 2: 9, 3: 18, 4: 8, 5: 4, 6: 4, 7: KING_VALUE },
    janggi: { 1: 2, 2: 7, 3: 13, 4: 5, 5: 3, 6: 3, 7: KING_VALUE },
    makruk: { 1: 2, 2: 6, 3: 5, 4: 4, 5: 10, 6: KING_VALUE },
    shogi: { 1: 1, 2: 3, 3: 3, 4: 5, 5: 6, 6: 8, 7: 10, 8: KING_VALUE, 9: 6, 10: 6, 11: 6, 12: 6, 14: 10, 15: 12 }
  };
  var SHOGI_PROMOTION = 8;   // a shogi piece's promoted type is its own plus eight (pawn 1 to tokin 9, bishop 6 to horse 14)
  var MAKRUK_QUEEN = 4;
  var DRAUGHTS_EDGE_COLS = [0, 9];

  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };
  var abs = Math.abs;

  // ── Xiangqi, Janggi, Makruk, Shogi ──
  function promotedType(game, type) { return game === 'shogi' ? type + SHOGI_PROMOTION : MAKRUK_QUEEN; }

  function captures(E, pos, m, cfg) {
    var game = cfg.game, value = VALUE[game], us = pos.turn, them = -us, side = cfg.side;
    var word = function (type) { return T(game + '.piece.' + type); };
    var drop = !!(E.isDrop && E.isDrop(m)), f = E.from(m), t = E.to(m);
    var piece = drop ? f : abs(pos.sq[f]), captured = drop ? 0 : abs(pos.sq[t]);
    var promo = !!(E.isPromo && E.isPromo(m)), toName = E.squareName(t), fromName = drop ? '' : E.squareName(f);
    var after = E.clone(pos); E.make(after, m);
    var gives = E.inCheck(after, after.turn), st = E.status(after, [E.key(after)]), mate = st.over && st.result === 'mate';
    var recapturable = !!E.attacked(after, t, them);

    // What the moved piece attacks now: enemy pieces it could take next, that are worth more than it or stand unguarded.
    var next = E.clone(after), targets = [], seen = {};
    next.turn = us;
    E.legalMoves(next).forEach(function (mv) {
      if ((E.isDrop && E.isDrop(mv)) || E.from(mv) !== t) return;
      var tt = E.to(mv), v = abs(next.sq[tt]);
      if (!v || value[v] >= KING_VALUE || seen[tt]) return;
      seen[tt] = 1;
      var guarded = E.attacked(after, tt, them);
      if (!guarded || value[v] > value[abs(after.sq[t])]) targets.push({ type: v, loose: !guarded });
    });
    targets.sort(function (a, b) { return value[b.type] - value[a.type]; });
    // Did a piece leave a square where an enemy piece attacked it and nothing guarded it?
    var escaped = !captured && !drop && !!E.attacked(pos, f, them) && !E.attacked(pos, f, us) && !(E.attacked(after, t, them) && !E.attacked(after, t, us));

    var v = { side: side, piece: word(piece), from: fromName, to: toName }, text, key;
    if (mate) text = T('explain.chess.mate', v);
    else if (promo) {
      v.promo = word(promotedType(game, piece)); v.captured = captured ? word(captured) : '';
      text = T(captured ? 'explain.captures.promoteTakes' : 'explain.captures.promote', v);
    } else if (captured) {
      var gain = value[captured], risk = recapturable ? value[piece] : 0;
      key = !recapturable ? 'takesSafe' : gain > risk ? 'wins' : gain === risk ? 'trades' : 'risky';
      text = T('explain.captures.' + key, { side: side, piece: word(piece), captured: word(captured), to: toName, end: T(gives ? 'explain.chess.endCheck' : 'explain.chess.end') });
    } else if (gives) {
      text = targets.length ? T('explain.chess.checkAttacks', { side: side, piece: word(piece), to: toName, target: word(targets[0].type) }) : T('explain.chess.check', v);
    } else if (drop) text = T('explain.captures.drop', v);
    else if (targets.length > 1) text = T('explain.chess.fork', { side: side, piece: word(piece), to: toName, a: word(targets[0].type), b: word(targets[1].type) });
    else if (targets.length) text = T(targets[0].loose ? 'explain.chess.attacksLoose' : 'explain.chess.attacks', { side: side, piece: word(piece), to: toName, target: word(targets[0].type) });
    else if (escaped) text = T('explain.chess.escapes', v);
    else text = T('explain.chess.plays', v);
    return { text: text, facts: { piece: piece, captured: captured || null, promo: promo, drop: drop, check: gives, mate: mate, recapturable: recapturable, escaped: escaped, targets: targets.length } };
  }

  // ── International draughts ──
  function draughts(E, pos, m, cfg) {
    var side = cfg.side, piece = pos.sq[m.from], isKing = abs(piece) === E.KING, caps = m.caps.length;
    var kings = m.caps.filter(function (s) { return abs(pos.sq[s]) === E.KING; }).length;
    var after = E.clone(pos); E.make(after, m);
    var crowned = !!m.crown, lost = 0;
    E.moves(after).forEach(function (r) { if (r.caps.indexOf(m.to) >= 0 && r.caps.length > lost) lost = r.caps.length; });
    var exposed = lost > 0;
    var from = String(E.numberOf(m.from)), to = String(E.numberOf(m.to)), col = E.colOf(m.to);
    var advance = (pos.turn === E.WHITE ? 1 : -1) * (E.rowOf(m.from) - E.rowOf(m.to));
    var v = { side: side, from: from, to: to }, text;
    if (caps) {
      var end = T(crowned ? 'explain.checkers.endCrowned' : 'explain.checkers.end');
      text = caps === 1 ? T(kings ? 'explain.checkers.jumpKing' : 'explain.checkers.jumpMan', { side: side, from: from, to: to, end: end })
        : T('explain.checkers.jumpMany', { side: side, from: from, to: to, end: end, pieces: T('explain.checkers.pieces', { n: caps }) });
      if (exposed) text += ' ' + T('explain.checkers.replyJump', { lost: T('explain.checkers.pieces', { n: lost }) });
      else if (!crowned) text += ' ' + T('explain.checkers.nothingBack');
    } else if (crowned) text = T('explain.checkers.crowned', v);
    else if (DRAUGHTS_EDGE_COLS.indexOf(col) >= 0) text = T('explain.checkers.edge', v);
    else if (advance > 0 && !exposed && !isKing) text = T('explain.checkers.advance', v);
    else text = T('explain.checkers.moves', v);
    return { text: text, facts: { captures: caps, kingsTaken: kings, crowned: crowned, exposed: exposed } };
  }

  root.ZimiExplain = root.ZimiExplain || {};
  root.ZimiExplain.captures = captures;
  root.ZimiExplain.draughts = draughts;
  if (typeof module !== 'undefined' && module.exports) module.exports = { captures: captures, draughts: draughts };
})(typeof globalThis !== 'undefined' ? globalThis : this);
