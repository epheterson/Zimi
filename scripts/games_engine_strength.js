#!/usr/bin/env node
// Strength check for the Chess, Shogi, Xiangqi and Go engines: each level plays the next one up, colours alternating, and the
// stronger level must score more than half the points. Prints one JSON object (the numbers) and exits 1 if a pairing fails.
//
//   node scripts/games_engine_strength.js                 every game, quick settings
//   node scripts/games_engine_strength.js chess go        only these games
//   GAMES=8 MS=200 node scripts/games_engine_strength.js  games per pairing, thinking time per move (ms)
//
// A finished game is a mate (or, in Shogi and Xiangqi, no legal move); a game that reaches the ply cap is adjudicated by one
// fixed referee search (depth 3, no noise) from the side to move: more than JUDGE_EDGE either way wins, else a draw. Go is
// played on 9x9 to the move cap and counted with the engine's own dead-stone estimate and territory score. The noise the
// weak levels add comes from Math.random, which is replaced by a seeded generator, so a run repeats.
// The Strong and Master levels of the wasm engine (Fairy-Stockfish) are a different program and are not measured here.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const dir = path.join(__dirname, '..', 'zimi', 'builtin', 'games');
const GAMES_PER = +process.env.GAMES || 6, MS = +process.env.MS || 120, MAX_PLIES = +process.env.PLIES || 90, JUDGE_EDGE = 60;
const GO_SIZE = 9, GO_MOVES = 70;
// Go's moves and its count are bound by playouts, not the clock, so the match is the same on a slow or loaded machine: the
// engine's random stream runs on from move to move, and one playout more or less anywhere (a move or a count cut short by
// time) changes every game after it. The ceiling is far past where each level's playout budget ends the move; the count
// is asked for its most runs (the engine stops it there).
const GO_CEILING_MS = 600000, GO_COUNT_MS = 600000;

function load(files) {
  const sandbox = { console };
  vm.createContext(sandbox);
  for (const f of files) vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), sandbox, { filename: f });
  return sandbox;
}
let seed = 20261123;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
Math.random = rnd;

const BOARD_GAMES = {
  chess: { files: ['enginekit.js', 'chess-engine.js'], make: s => s.ZimiChessEngine(s.ZimiSearch()) },
  shogi: { files: ['enginekit.js', 'shogi-engine.js'], make: s => s.ZimiShogiEngine(s.ZimiSearch()) },
  xiangqi: { files: ['enginekit.js', 'xiangqi-engine.js'], make: s => s.ZimiXiangqiEngine(s.ZimiSearch()) }
};
const LADDER = ['beginner', 'casual', 'club'];

// One game; returns the points of the first player (1, 0.5 or 0). `first` and `second` are level names.
function playBoard(E, first, second) {
  const pos = E.startPosition(), levels = [first, second];
  for (let ply = 0; ply < MAX_PLIES; ply++) {
    if (!E.legalMoves(pos).length) {   // the side to move has no move: it lost (chess stalemate is a draw)
      const stalemate = E.inCheck && !E.inCheck(pos);
      return stalemate ? 0.5 : ply % 2 === 0 ? 0 : 1;
    }
    const r = E.think(pos, { level: levels[ply % 2], ms: MS });
    if (!r || r.move === undefined || r.move === null) break;
    E.make(pos, r.move);
  }
  const judge = E.think(pos, { depth: 3, ms: 600000, noise: 0 }).score;   // for the side to move
  const forFirst = MAX_PLIES % 2 === 0 ? judge : -judge;
  return forFirst > JUDGE_EDGE ? 1 : forFirst < -JUDGE_EDGE ? 0 : 0.5;
}

function playGo(G, first, second) {
  let st = G.newGame(GO_SIZE);
  const levels = { 1: first, 2: second };
  for (let k = 0; k < GO_MOVES && st.passes < 2; k++) {
    const lvl = levels[st.turn], r = G.genMove(st, GO_CEILING_MS, lvl);
    const next = G.move(st, r.move);
    st = next || G.move(st, -1);
  }
  const dead = G.estimateDead(st, GO_COUNT_MS).dead, sc = G.score(st.board, GO_SIZE, dead, st.caps);
  return sc.black > sc.white ? 1 : 0;   // black is the first player
}

function pairing(name, weak, strong, play) {
  let points = 0;
  for (let g = 0; g < GAMES_PER; g++) {
    const strongFirst = g % 2 === 0;
    const p = strongFirst ? play(strong, weak) : 1 - play(weak, strong);
    points += p;
  }
  return { game: name, strong, weak, games: GAMES_PER, strongPoints: points, strongShare: +(points / GAMES_PER).toFixed(3) };
}

const want = process.argv.slice(2);
const rows = [];
for (const name of Object.keys(BOARD_GAMES)) {
  if (want.length && !want.includes(name)) continue;
  const g = BOARD_GAMES[name], E = g.make(load(g.files));
  for (let i = 0; i + 1 < LADDER.length; i++) rows.push(pairing(name, LADDER[i], LADDER[i + 1], (a, b) => playBoard(E, a, b)));
}
if (!want.length || want.includes('go')) {
  const G = load(['go-engine.js']).makeGoEngine();
  rows.push(pairing('go', 'easy', 'medium', (a, b) => playGo(G, a, b)));
  rows.push(pairing('go', 'medium', 'hard', (a, b) => playGo(G, a, b)));
}
const failed = rows.filter(r => r.strongShare <= 0.5);
console.log(JSON.stringify({ gamesPer: GAMES_PER, ms: MS, maxPlies: MAX_PLIES, rows, failed: failed.map(r => r.game + ' ' + r.weak + '>' + r.strong) }, null, 1));
process.exit(failed.length ? 1 : 0);
