/* ZimiGames: Watch and learn for Simon Tatham's puzzles. The wasm has Solve and nothing else to explain with, so the answer is
   read from the save text and cut into the puzzle's own moves. Loaded by the shell when Watch is pressed (game.watch.script),
   never on a puzzle's open. Our own code, GPL-3.0.

     ZimiTathamWatch(host) -> { start(ctl), stop(kind) }

   host is zimi-fit.js's own: its words (T, num), its page (get), its save text (saveText, loadText), the puzzle's name, the
   puzzles whose Show solution leaves no answer (noSolver), the clock (elapsed, setElapsed) and `demo`, the demo in view. */
(function (root) {
  "use strict";
  root.ZimiTathamWatch = function (host) {
    var T = host.T, num = host.num, $ = host.get, loadText = host.loadText, saveText = host.saveText, NAME = host.name, NO_SOLVER = host.noSolver;
    // ── Watch to learn ───────────────────────────────────────────────────────
    // The wasm has Solve and nothing else to explain with: Solve's answer is read from the save text (its SOLVE line), cut into
    // the puzzle's own single moves, and each is played on the puzzle's first position with a sentence saying what it does and
    // the rule it keeps. WATCH_PARTS: puzzle -> how to cut the answer. A move is [move text, sentence id, sentence slots].
    var WATCH_MAX_STEPS = 24, WATCH_REST_MIN = 3, WATCH_FRESH_BEFORE = /^(NSTATES|STATEPOS|SOLVE|MOVE)\b/;
    var PEARL_R = 1, PEARL_U = 2, PEARL_L = 4, PEARL_D = 8, LETTER_A = 97, BORDER_R = 2, BORDER_D = 4, BORDER_U = 1, BORDER_L = 8, WAYS = 8;   // a letter's place in the alphabet; a square's wall flags (up, right, down, left)
    function onePos(x, y) { return { row: num(+y + 1), col: num(+x + 1) }; }
    function gridWidth(text) { var m = /^PARAMS\s*:\d+:(\d+)x(\d+)/m.exec(text); return m ? +m[1] : 0; }
    function listed(id, from) {   // "S;" then moves of the puzzle's own syntax divided by ";"
      return function (solve) {
        return solve.slice(2).split(";").map(function (m) { var s = from(m); return s && [m, s[0], s[1]]; }).filter(Boolean);
      };
    }
    function pointMove(id, letter) { return function (m) { var p = new RegExp("^" + letter + "(\\d+),(\\d+)$").exec(m); return p ? [id, onePos(p[1], p[2])] : null; }; }
    function latinSquare(id, split, letters) {   // the answer is every square's value in reading order: R<column>,<row>,<value> each
      return function (solve) {
        var v = split(solve), n = Math.round(Math.sqrt(v.length));
        return v.map(function (c, i) {
          var p = onePos(i % n, Math.floor(i / n)), value = letters ? c.charCodeAt(0) - LETTER_A + 1 : c;
          p.n = letters ? c : num(c);
          return ["R" + (i % n) + "," + Math.floor(i / n) + "," + value, id, p];
        });
      };
    }
    function bits(id, letter, per) {   // the answer is one 0 or 1 for each square, reading order; the 1s are the moves
      return function (solve, text) {
        var w = gridWidth(text), out = [];
        for (var i = 1; i < solve.length; i++) if (solve[i] === "1") out.push([letter + (i - 1) % w + "," + Math.floor((i - 1) / w) + per, id, onePos((i - 1) % w, Math.floor((i - 1) / w))]);
        return out;
      };
    }
    var WATCH_PARTS = {
      towers: latinSquare("towers", function (s) { return s.slice(1).split(""); }),
      keen: latinSquare("keen", function (s) { return s.slice(1).split(""); }),
      unequal: latinSquare("unequal", function (s) { return s.slice(1).split(""); }),
      solo: latinSquare("solo", function (s) { return s.slice(1).split(","); }),
      lightup: listed("lightup", pointMove("lightup", "L")),
      tents: listed("tents", pointMove("tents", "T")),
      slant: listed("slant", function (m) { var p = /^([\\/])(\d+),(\d+)$/.exec(m); if (!p) return null; var o = onePos(p[2], p[3]); o.d = p[1]; return ["slant", o]; }),
      singles: listed("singles", function (m) { var p = /^([BC])(\d+),(\d+)$/.exec(m); return p ? ["singles" + p[1], onePos(p[2], p[3])] : null; }),
      net: listed("net", function (m) { var p = /^([ACF])(\d+),(\d+)$/.exec(m); return p ? ["net", onePos(p[2], p[3])] : null; }),
      flip: bits("flip", "M", ""),
      pattern: bits("pattern", "F", ",1,1"),
      dominosa: function (solve, text) {
        var w = (+/^PARAMS\s*:\d+:(\d+)/m.exec(text)[1]) + 2;
        return listed("dominosa", function (m) {
          var p = /^D(\d+),(\d+)$/.exec(m); if (!p) return null;
          var a = onePos(p[1] % w, Math.floor(p[1] / w)), b = onePos(p[2] % w, Math.floor(p[2] / w));
          return ["dominosa", { row: a.row, col: a.col, row2: b.row, col2: b.col }];
        })(solve);
      },
      bridges: listed("bridges", function (m) {
        var p = /^L(\d+),(\d+),(\d+),(\d+),(\d+)$/.exec(m); if (!p) return null;
        var a = onePos(p[1], p[2]), b = onePos(p[3], p[4]);
        return ["bridges", { row: a.row, col: a.col, row2: b.row, col2: b.col, n: num(p[5]) }];
      }),
      range: function (solve) {
        return (solve.slice(1).match(/[WB],\d+,\d+/g) || []).map(function (m) { var p = m.split(","); return [m, "range" + p[0], onePos(p[2], p[1])]; });
      },
      group: latinSquare("group", function (s) { return s.slice(1).split(""); }, true),
      magnets: listed("magnets", function (m) {
        var p = /^([+\-.])(\d+),(\d+)$/.exec(m);
        return p ? ["magnets" + { "+": "P", "-": "M", ".": "N" }[p[1]], onePos(p[2], p[3])] : null;
      }),
      pearl: function (solve, text) {   // one number for each square, its lines (right 1, up 2, left 4, down 8): each line between two squares is one move
        var w = gridWidth(text), out = [];
        function line(x, y, x2, y2, a, b) { var p = onePos(x, y), q = onePos(x2, y2); p.row2 = q.row; p.col2 = q.col; out.push(["F" + a + "," + x + "," + y + ";F" + b + "," + x2 + "," + y2, "pearl", p]); }
        var cells = solve.slice(2).split(";").map(function (m) { return /^R(\d+),(\d+),(\d+)$/.exec(m); }).filter(Boolean);
        cells.forEach(function (c) {
          var mask = +c[1], x = +c[2], y = +c[3];
          if (mask & PEARL_R && x < w - 1) line(x, y, x + 1, y, PEARL_R, PEARL_L);
          if (mask & PEARL_D) line(x, y, x, y + 1, PEARL_D, PEARL_U);
        });
        return out;
      },
      rect: function (solve, text) {   // the answer is the walls: the vertical ones row by row, then the horizontal ones; each rectangle is read off them
        var m = /^PARAMS\s*:\d+:(\d+)x(\d+)/m.exec(text), w = +m[1], h = +m[2], ved = solve.slice(1, 1 + h * (w - 1)), hed = solve.slice(1 + h * (w - 1)), seen = {}, out = [];
        function vwall(x, y) { return ved[y * (w - 1) + x - 1] === "1"; }
        function hwall(x, y) { return hed[(y - 1) * w + x] === "1"; }
        for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) {
          if (seen[x + "," + y]) continue;
          var x2 = x + 1, y2 = y + 1, i, j;
          while (x2 < w && !vwall(x2, y)) x2++;
          while (y2 < h && !hwall(x, y2)) y2++;
          for (j = y; j < y2; j++) for (i = x; i < x2; i++) seen[i + "," + j] = true;
          var p = onePos(x, y); p.w = num(x2 - x); p.h = num(y2 - y); p.n = num((x2 - x) * (y2 - y));
          out.push(["R" + x + "," + y + "," + (x2 - x) + "," + (y2 - y), "rect", p]);
        }
        return out;
      },
      palisade: function (solve, text) {   // one letter per square, A plus its wall flags: each wall between two squares is one move
        var m = /^PARAMS\s*:\d+:(\d+)x(\d+)/m.exec(text), w = +m[1], h = +m[2], out = [];
        function wall(x, y, x2, y2, a, b) { var p = onePos(x, y), q = onePos(x2, y2); p.row2 = q.row; p.col2 = q.col; out.push(["F" + x + "," + y + "," + a + "F" + x2 + "," + y2 + "," + b, "palisade", p]); }
        for (var i = 0; i < w * h; i++) {
          var mask = solve.charCodeAt(i + 1) - 65, x = i % w, y = Math.floor(i / w);
          if (mask & BORDER_R && x < w - 1) wall(x, y, x + 1, y, BORDER_R, BORDER_L);
          if (mask & BORDER_D && y < h - 1) wall(x, y, x, y + 1, BORDER_D, BORDER_U);
        }
        return out;
      },
      galaxies: listed("galaxies", function (m) {   // E<x>,<y> on the doubled grid: a wall between the two squares it lies between
        var p = /^E(\d+),(\d+)$/.exec(m); if (!p) return null;
        var x = +p[1], y = +p[2], a = y % 2 ? onePos(x / 2 - 1, (y - 1) / 2) : onePos((x - 1) / 2, y / 2 - 1), b = y % 2 ? onePos(x / 2, (y - 1) / 2) : onePos((x - 1) / 2, y / 2);
        a.row2 = b.row; a.col2 = b.col;
        return ["galaxies", a];
      }),
      inertia: function (solve) {   // one direction, 0 to 7 clockwise from straight up, for each roll
        return solve.slice(1).split("").map(function (d, i) { return [d, "inertia", { n: num(i + 1), dir: T("pz.dir." + d, "") }]; });
      },
      unruly: function (solve, text) {   // one 0 (light) or 1 (dark) for each square
        var w = gridWidth(text);
        return solve.slice(1).split("").map(function (c, i) { var p = onePos(i % w, Math.floor(i / w)); return ["P" + c + "," + i % w + "," + Math.floor(i / w), c === "1" ? "unrulyD" : "unrulyL", p]; });
      },
      filling: function (solve, text) {   // one number for each square, the size of its region
        var w = gridWidth(text);
        return solve.slice(1).split("").map(function (c, i) { var p = onePos(i % w, Math.floor(i / w)); p.n = num(c); return [i + "_" + c, "filling", p]; });
      },
      undead: listed("undead", function (m) {
        var p = /^([GVZ])(\d+)$/.exec(m);
        return p ? ["undead" + p[1], { n: num(+p[2] + 1) }] : null;
      }),
      untangle: listed("untangle", function (m) { var p = /^P(\d+):/.exec(m); return p ? ["untangle", { n: num(+p[1] + 1) }] : null; }),
      map: listed("map", function (m) { var p = /^(\d+):(\d+)$/.exec(m); return p ? ["map", { n: num(+p[2] + 1), c: num(+p[1] + 1) }] : null; }),
      flood: function (solve) {   // the colours to flood with, in order
        var all = solve.slice(1).split(",");
        return all.map(function (c, i) { return ["M" + c, "flood", { n: num(+c + 1), i: num(i + 1), total: num(all.length) }]; });
      },
      loopy: function (solve, text) { return loopyCut(solve, text); },
      tracks: function (solve, text) { return tracksCut(solve, text); },
      signpost: function (solve, text) {   // each square's number and arrow letter in reading order: the moves link each number to the next
        var w = gridWidth(text), at = {}, count = 0, out = [], m, re = /(\d+)[a-h]/g;
        while ((m = re.exec(solve.slice(1)))) { at[+m[1]] = count++; }
        for (var k = 1; k < count; k++) {
          var a = onePos(at[k] % w, Math.floor(at[k] / w)), b = onePos(at[k + 1] % w, Math.floor(at[k + 1] / w));
          a.row2 = b.row; a.col2 = b.col; a.n = num(k); a.next = num(k + 1);
          out.push(["L" + at[k] % w + "," + Math.floor(at[k] / w) + "-" + at[k + 1] % w + "," + Math.floor(at[k + 1] / w), "signpost", a]);
        }
        return out;
      }
    };
    // A line or a loop, followed end to end, so the sentences read as one line growing. Each item has two ends (node ids).
    function walked(items) {
      var at = {}, used = [], out = [];
      items.forEach(function (it, i) { it.ends.forEach(function (p) { (at[p] = at[p] || []).push(i); }); });
      var tip = Object.keys(at).filter(function (p) { return at[p].length === 1; })[0], cur = tip !== undefined ? tip : String(items.length ? items[0].ends[0] : "");
      function free(j) { return !used[j]; }
      for (;;) {
        var i = (at[cur] || []).filter(free)[0];
        if (i === undefined) break;
        used[i] = true;
        var to = String(items[i].ends[0]) === cur ? items[i].ends[1] : items[i].ends[0];
        out.push({ it: items[i], from: cur, to: String(to) });
        cur = String(to);
      }
      items.forEach(function (it, j) { if (!used[j]) out.push({ it: it, from: String(it.ends[0]), to: String(it.ends[1]) }); });
      return out;
    }
    function descOf(text) { var m = /^DESC\s*:\d+:(.*)$/m.exec(text); return m ? m[1] : ""; }
    function loopyEdges(w, h) {   // the edges in the order the game numbers them: by their lower dot, then the higher
      var out = [], d = w + 1;
      for (var y = 0; y <= h; y++) for (var x = 0; x <= w; x++) {
        var a = y * d + x;
        if (x < w) out.push({ ends: [a, a + 1], faces: [[x, y], [x, y - 1]] });
        if (y < h) out.push({ ends: [a, a + d], faces: [[x, y], [x - 1, y]] });
      }
      return out;
    }
    function loopyClues(text) {   // a digit is a number, a letter is that many squares without one
      var out = [];
      descOf(text).split("").forEach(function (c) {
        if (c >= "a" && c <= "z") for (var k = c.charCodeAt(0) - LETTER_A + 1; k > 0; k--) out.push(-1);
        else out.push(+c);
      });
      return out;
    }
    function loopyCut(solve, text) {   // the answer is yes or no for every edge: the yes edges are the loop, walked from one end round to the other
      var m = /^PARAMS\s*:\d+:(\d+)x(\d+)t0/m.exec(text);
      if (!m) return [];
      var w = +m[1], h = +m[2], edges = loopyEdges(w, h), clues = loopyClues(text), yes = [], re = /(\d+)([yn])/g, k;
      while ((k = re.exec(solve.slice(1)))) if (k[2] === "y" && edges[+k[1]]) { edges[+k[1]].move = k[1] + "y"; yes.push(edges[+k[1]]); }
      return walked(yes).map(function (st) {
        var faces = st.it.faces.filter(function (f) { return f[0] >= 0 && f[1] >= 0 && f[0] < w && f[1] < h; });
        var shown = faces.filter(function (f) { return clues[f[1] * w + f[0]] >= 0; })[0], f = shown || faces[0], p = onePos(f[0], f[1]);
        if (shown) p.n = num(clues[f[1] * w + f[0]]);
        return [st.it.move, shown ? "loopyClue" : "loopyFree", p];
      });
    }
    var TRACK_STEP = { R: [1, 0], L: [-1, 0], D: [0, 1], U: [0, -1] }, TRACK_EDGE = "edge";
    function tracksCut(solve, text) {   // every square's own moves are in the answer, so an edge is there from both sides: it is taken once, from its right or lower square
      var m = /^PARAMS\s*:\d+:(\d+)x(\d+)/m.exec(text), w = +m[1], h = +m[2], items = [];
      solve.slice(2).split(";").forEach(function (mv) {
        var p = /^T([UDLR])(\d+),(\d+)$/.exec(mv);
        if (!p) return;
        var x = +p[2], y = +p[3], nx = x + TRACK_STEP[p[1]][0], ny = y + TRACK_STEP[p[1]][1], inside = nx >= 0 && ny >= 0 && nx < w && ny < h;
        if (inside && (p[1] === "L" || p[1] === "U")) return;
        items.push({ ends: [x + "," + y, inside ? nx + "," + ny : TRACK_EDGE + mv], move: mv });
      });
      function pos(node) { var q = node.split(","); return onePos(q[0], q[1]); }
      return walked(items).map(function (st) {
        var a = st.from.indexOf(TRACK_EDGE) === 0 ? st.to : st.from, b = a === st.from ? st.to : st.from, p = pos(a);
        if (b.indexOf(TRACK_EDGE) === 0) return [st.it.move, "tracksEdge", p];
        var q = pos(b); p.row2 = q.row; p.col2 = q.col;
        return [st.it.move, "tracks", p];
      });
    }
    // Two puzzles have no Solve in the wasm, so a small search of our own reads the board from the save's DESC. A search that runs out of
    // nodes or time gives nothing, and Watch falls back to the sentences on how the puzzle is played.
    var SEARCH_NODES = 400000, SEARCH_MS = 1500, JUMP = [[1, 0], [-1, 0], [0, 1], [0, -1]];
    function gridSize(text) { var m = /^PARAMS\s*:\d+:(\d+)x(\d+)/m.exec(text); return m ? [+m[1], +m[2]] : [0, 0]; }
    function searching() {
      var t0 = Date.now(), nodes = 0;
      return function () { return ++nodes > SEARCH_NODES || (nodes % 256 === 0 && Date.now() - t0 > SEARCH_MS); };
    }
    function pegsCut(text) {   // the board is one letter for each square: P a peg, H a hole, O no square; jump pegs until one is left
      var size = gridSize(text), w = size[0], h = size[1], desc = descOf(text), left = 0, out = [], dead = {}, spent = searching();
      if (!w || desc.length !== w * h) return [];
      var cell = desc.split("").map(function (c) { if (c === "P") left++; return c === "P" ? 2 : c === "H" ? 1 : 0; });
      function dfs(pegs) {
        if (pegs === 1) return true;
        var key = cell.join("");
        if (dead[key] || spent()) return false;
        for (var i = 0; i < cell.length; i++) {
          if (cell[i] !== 2) continue;
          for (var k = 0; k < JUMP.length; k++) {
            var x = i % w, y = Math.floor(i / w), tx = x + 2 * JUMP[k][0], ty = y + 2 * JUMP[k][1];
            if (tx < 0 || ty < 0 || tx >= w || ty >= h) continue;
            var over = i + JUMP[k][0] + JUMP[k][1] * w, to = ty * w + tx;
            if (cell[over] !== 2 || cell[to] !== 1) continue;
            cell[i] = 1; cell[over] = 1; cell[to] = 2;
            var p = onePos(x, y), q = onePos(tx, ty);
            out.push([x + "," + y + "-" + tx + "," + ty, "pegs", { row: p.row, col: p.col, row2: q.row, col2: q.col, n: num(pegs - 1) }]);
            if (dfs(pegs - 1)) return true;
            out.pop(); cell[i] = 2; cell[over] = 2; cell[to] = 1;
            if (spent()) return false;
          }
        }
        dead[key] = 1;
        return false;
      }
      return dfs(left) ? out : [];
    }
    function samegameCut(text) {   // one colour number for each square, row by row; a group of two or more touching squares goes, the rest fall and empty columns close up
      var size = gridSize(text), w = size[0], h = size[1], col = descOf(text).split(",").map(Number), dead = {}, out = [], spent = searching();
      if (!w || col.length !== w * h) return [];
      function groupAt(g, i) {
        var c = g[i], seen = [i], mark = {}, at = 0;
        mark[i] = 1;
        while (at < seen.length) {
          var x = seen[at] % w, y = Math.floor(seen[at++] / w);
          [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]].forEach(function (n) {
            var j = n[1] * w + n[0];
            if (n[0] >= 0 && n[1] >= 0 && n[0] < w && n[1] < h && !mark[j] && g[j] === c) { mark[j] = 1; seen.push(j); }
          });
        }
        return seen;
      }
      function without(g, group) {
        var gone = {}, cols = [];
        group.forEach(function (i) { gone[i] = 1; });
        for (var x = 0; x < w; x++) {
          var keep = [];
          for (var y = h - 1; y >= 0; y--) if (g[y * w + x] && !gone[y * w + x]) keep.push(g[y * w + x]);
          if (keep.length) cols.push(keep);
        }
        var n = g.slice().fill(0);
        cols.forEach(function (keep, x) { keep.forEach(function (c, k) { n[(h - 1 - k) * w + x] = c; }); });
        return n;
      }
      function dfs(g, left) {
        if (!left) return true;
        var key = g.join(""), tried = {}, options = [];
        if (dead[key] || spent()) return false;
        g.forEach(function (c, i) {
          if (!c || tried[i]) return;
          var group = groupAt(g, i);
          group.forEach(function (j) { tried[j] = 1; });
          if (group.length > 1) options.push(group);
        });
        options.sort(function (a, b) { return a.length - b.length; });
        for (var k = 0; k < options.length; k++) {
          var group = options[k], first = group[0], p = onePos(first % w, Math.floor(first / w));
          out.push(["M" + group.slice().sort(function (a, b) { return a - b; }).join(","), "samegame", { row: p.row, col: p.col, n: num(group.length) }]);
          if (dfs(without(g, group), left - group.length)) return true;
          out.pop();
          if (spent()) return false;
        }
        dead[key] = 1;
        return false;
      }
      return dfs(col, col.filter(Boolean).length) ? out : [];
    }
    var WATCH_OWN = { pegs: pegsCut, samegame: samegameCut };
    var IN_ORDER = { inertia: 1, flood: 1 };   // each move depends on the ones before it, so none can be tried alone on the first position
    // A move the page has no square for (Map's regions have numbers only in the save text) is placed by looking: the move is
    // tried on a copy of the game, the pixels it changes are where the region is, and the board is read in thirds.
    var WHERE_PIXEL_DIFF = 30, WHERE_MIN_PIXELS = 20, WHERE_THIRDS = 3;
    function canvasPixels(canvas) {
      var c = document.createElement("canvas"); c.width = canvas.width; c.height = canvas.height;
      var x = c.getContext("2d"); x.drawImage(canvas, 0, 0);
      return x.getImageData(0, 0, c.width, c.height).data;
    }
    function changedPlace(head, held, move) {
      var canvas = $("puzzlecanvas");
      if (!canvas || !canvas.width) return null;
      var before = canvasPixels(canvas), sx = 0, sy = 0, n = 0, w = canvas.width, h = canvas.height;
      accepts(head, held.concat([move]));
      var after = canvasPixels(canvas);
      accepts(head, held);
      for (var i = 0; i < before.length; i += 4) {
        if (Math.abs(before[i] - after[i]) + Math.abs(before[i + 1] - after[i + 1]) + Math.abs(before[i + 2] - after[i + 2]) < WHERE_PIXEL_DIFF) continue;
        var p = i / 4; sx += p % w; sy += Math.floor(p / w); n++;
      }
      if (!n) return false;   // the move changes nothing on screen: a region that was given its colour already
      if (n < WHERE_MIN_PIXELS) return null;
      var col = Math.min(WHERE_THIRDS - 1, Math.floor(sx / n / w * WHERE_THIRDS)), row = Math.min(WHERE_THIRDS - 1, Math.floor(sy / n / h * WHERE_THIRDS));
      return T("pz.where." + row + col, "");
    }
    var WATCH_WHERE = { map: changedPlace };
    var LESSONS = { fifteen: 3, sixteen: 3, twiddle: 3, blackbox: 3, mosaic: 3, netslide: 3, cube: 3, pegs: 3, samegame: 3 };   // puzzles whose solver leaves no moves to read: sentences on how to solve them come before the whole answer
    function saveHead(text) { return text.split("\n").filter(function (l) { return l && !WATCH_FRESH_BEFORE.test(l); }); }
    function textWith(head, moves) {
      var n = String(moves.length + 1), out = head.join("\n") + "\nNSTATES :" + n.length + ":" + n + "\nSTATEPOS:" + n.length + ":" + n + "\n";
      return out + moves.map(function (m) { return "MOVE    :" + m.length + ":" + m + "\n"; }).join("");
    }
    // The puzzle reports a move it will not take (a given square, say) with an alert and leaves the game as it was.
    function accepts(head, moves) {
      var bad = false, was = root.alert;
      root.alert = function () { bad = true; };
      try { loadText(textWith(head, moves)); } finally { root.alert = was; }
      return !bad;
    }
    function solutionOf(head) {
      var button = $("solve");
      if (!button || button.disabled) return null;
      loadText(textWith(head, []));
      button.click();
      var m = /^SOLVE\s*:\d+:(.*)$/m.exec(saveText() || "");
      loadText(textWith(head, []));
      return m ? m[1] : null;
    }
    function watchMoves(head, solve) {
      var cut = WATCH_PARTS[NAME];
      var all = cut ? cut(solve, head.join("\n")) : [];
      return IN_ORDER[NAME] ? all : all.filter(function (s) { return accepts(head, [s[0]]); });
    }
    function watchStart(ctl) {
      var parked = { sav: saveText(), t: host.elapsed() }, head = saveHead(parked.sav);
      host.demo = { parked: parked, head: head };
      var own = WATCH_OWN[NAME], solve = own ? "own" : solutionOf(head), steps = own ? own(head.join("\n")) : solve ? watchMoves(head, solve) : [], held = [], i = 0;
      if (own && steps.length && !accepts(head, steps.map(function (s) { return s[0]; }))) steps = [];   // a search that found moves the game will not take is no answer
      ctl.say(T("help." + NAME + ".goal", ""));
      loadText(textWith(head, []));
      function lesson(k) {
        if (host.demo === null || host.demo.ctl !== ctl) return;
        if (k < (LESSONS[NAME] || 0)) { ctl.offer(T("pz.watch." + NAME + k, ""), function () { lesson(k + 1); }); return; }
        if (NO_SOLVER[NAME]) { ctl.finish(T("pz.watch.try", "That is the idea. This puzzle has no solver, so take over now and try it yourself.")); return; }
        ctl.offer(T("pz.watch.reveal", "The solver fills in the whole answer at once. Check each clue against it to see how it fits."), function () {
          loadText(textWith(head, []));
          $("solve").click();
          ctl.finish(T("pz.watch.done", "That is the whole solution. Take over to play on from here, or stop to go back to your own game."));
        });
      }
      function next() {
        if (host.demo === null || host.demo.ctl !== ctl) return;
        if (!solve && !LESSONS[NAME]) { ctl.finish(T("pz.watch.none", "This puzzle has no solver to watch.")); return; }
        if (!steps.length) {   // no step-by-step reading of this puzzle's answer: a few words on how it is solved, then the solver's own move, whole
          lesson(0);
          return;
        }
        if (i >= steps.length) { ctl.finish(T("pz.watch.done", "That is the whole solution. Take over to play on from here, or stop to go back to your own game.")); return; }
        if (i >= WATCH_MAX_STEPS && steps.length - i > WATCH_REST_MIN) {
          var rest = steps.slice(i), n = rest.length;
          ctl.offer(T("pz.watch.rest", "The rest follow the same way, so the solver fills in the last {n} together.", { n: num(n) }), function () {
            held = held.concat(rest.map(function (s) { return s[0]; })); i = steps.length;
            accepts(head, held); next();
          });
          return;
        }
        var s = steps[i], at = WATCH_WHERE[NAME] && WATCH_WHERE[NAME](head, held, s[0]);
        if (at === false) { held.push(s[0]); i++; next(); return; }   // nothing to show for it: on to the next
        if (at) s[2].where = at;
        ctl.offer(T("pz.watch." + s[1] + (WATCH_WHERE[NAME] && !at ? "Any" : ""), "", s[2]), function () { held.push(s[0]); i++; accepts(head, held); next(); });
      }
      host.demo.ctl = ctl; next();
    }
    function watchStop(kind) {
      var d0 = host.demo; host.demo = null;
      if (!d0) return;
      if (kind === "takeover" || kind === "new") return;   // the board on screen is the player's now, or the New game pane takes it
      loadText(d0.parked.sav); host.setElapsed(d0.parked.t);
    }
    return { start: watchStart, stop: watchStop };
  };
})(this);
