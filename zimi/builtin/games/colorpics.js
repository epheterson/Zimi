/* ZimiGames: the line pictures the Coloring book and the Picture slide puzzle share. Our own drawings, GPL-3.0.
   A picture lives in a 100 by 100 box: closed shapes drawn back to front, each with its own outline so a part in front hides the
   outline of what it overlaps (each one is a part a tap can fill), then thin detail
   lines and dots that only decorate. Every shape names the color it has when nobody has colored it (an index into PALETTE).
   One builder, svg(), draws a picture for the page, a thumbnail or a puzzle tile. No DOM is needed to read the pictures. */
(function (root) {
  'use strict';

  // The twelve crayons, in the order the palette shows them. `key` names the color in text/<lang>.json (colorpics.color.<key>).
  var PALETTE = [
    { key: 'red', hex: '#d8392b' }, { key: 'orange', hex: '#ef8a17' }, { key: 'yellow', hex: '#f6d32d' }, { key: 'green', hex: '#3fa34d' },
    { key: 'sky', hex: '#8fd0f5' }, { key: 'blue', hex: '#2f5fc4' }, { key: 'purple', hex: '#7d4cc2' }, { key: 'pink', hex: '#f08ab8' },
    { key: 'brown', hex: '#8b5a2b' }, { key: 'gray', hex: '#a3a8ae' }, { key: 'black', hex: '#2b2b2b' }, { key: 'white', hex: '#ffffff' }
  ];
  var RD = 0, OR = 1, YL = 2, GR = 3, SK = 4, BL = 5, PU = 6, PK = 7, BR = 8, GY = 9, BK = 10, WH = 11;
  var BOX = 100, LINE = '#26241f', LINE_W = 1.6, DETAIL_W = 1.3, PAPER = '#ffffff', CRAYON_W = 3.2;
  var STAR_POINTS = 5, STAR_INNER = 0.45;

  // ── the shape words: each returns [svg tag and geometry, default color] ──
  function E(cx, cy, rx, ry, c, rot) { return ['ellipse cx="' + cx + '" cy="' + cy + '" rx="' + rx + '" ry="' + ry + '"' + (rot ? ' transform="rotate(' + rot + ' ' + cx + ' ' + cy + ')"' : ''), c]; }
  function C(cx, cy, r, c) { return ['circle cx="' + cx + '" cy="' + cy + '" r="' + r + '"', c]; }
  function R(x, y, w, h, rx, c) { return ['rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="' + rx + '"', c]; }
  function P(d, c) { return ['path d="' + d + '"', c]; }
  function BG(c) { return R(0, 0, BOX, BOX, 0, c); }
  function GROUND(y, c) { return R(0, y, BOX, BOX - y, 0, c); }
  function STAR(cx, cy, r, c) {
    var d = '', i, a, rr;
    for (i = 0; i < STAR_POINTS * 2; i++) {
      a = Math.PI * i / STAR_POINTS - Math.PI / 2; rr = i % 2 ? r * STAR_INNER : r;
      d += (i ? 'L' : 'M') + (cx + Math.cos(a) * rr).toFixed(1) + ' ' + (cy + Math.sin(a) * rr).toFixed(1);
    }
    return P(d + 'Z', c);
  }

  // A plate or spike: a leaf from a to b along the body with its tip at p, the two sides bowed outward.
  var LEAF_BOW = 0.6;
  function LEAF(ax, ay, px, py, bx, by, c) {
    var gx = (ax + bx + px) / 3, gy = (ay + by + py) / 3;
    function bow(x, y) { var sx = (x + px) / 2, sy = (y + py) / 2; return (sx + (sx - gx) * LEAF_BOW).toFixed(1) + ' ' + (sy + (sy - gy) * LEAF_BOW).toFixed(1); }
    return P('M' + ax + ' ' + ay + 'Q' + bow(ax, ay) + ' ' + px + ' ' + py + 'Q' + bow(bx, by) + ' ' + bx + ' ' + by + 'Z', c);
  }

  // id, set, shapes, detail lines (one path), dots [x, y, r]
  var PICS = [
    { id: 'cat', set: 'animals', shapes: [BG(SK), C(86, 14, 8, YL), P('M0 80Q50 70 100 80V100H0Z', GR),
      P('M62 82C94 94 98 62 86 48C84 44 77 47 80 52C86 62 84 74 62 70Z', OR),
      P('M50 50C30 50 22 70 26 82C28 90 72 90 74 82C78 70 70 50 50 50Z', OR), E(50, 77, 12, 11, WH),
      P('M26 36C24 24 26 12 30 9C38 11 44 16 46 22Z', OR), P('M74 36C76 24 74 12 70 9C62 11 56 16 54 22Z', OR),
      P('M30 28L31 17L38 22Z', PK), P('M70 28L69 17L62 22Z', PK),
      E(50, 40, 26, 21, OR), E(50, 49, 11, 8, WH), P('M45.5 43H54.5Q54.5 48 50 49.5Q45.5 48 45.5 43Z', PK),
      E(40, 86, 9, 5.5, WH), E(60, 86, 9, 5.5, WH)],
      lines: 'M50 49V52M50 52Q46 56 43 53M50 52Q54 56 57 53M31 46L18 43M31 50L19 52M69 46L79 43M69 50L78 52M50 20V27M43 21L44.5 27M57 21L55.5 27M41 83V87M59 83V87', dots: [[39, 37, 3.2], [61, 37, 3.2]] },
    { id: 'dog', set: 'animals', shapes: [BG(SK), GROUND(80, GR),
      P('M72 58C84 54 86 42 82 38C79 40 80 48 70 52Z', BR), R(32, 70, 9, 16, 4, BR), R(60, 70, 9, 16, 4, BR), R(28, 52, 46, 26, 12, BR),
      R(25, 51, 24, 6, 2, RD), C(36, 38, 17, BR), E(21, 40, 6, 13, BK, 12), E(51, 40, 6, 13, BK, -12), E(36, 45, 9, 7, WH), C(84, 82, 7, RD)],
      lines: 'M36 44V48M32 48Q36 52 40 48', dots: [[30, 34, 2], [42, 34, 2], [36, 42, 2.4]] },
    { id: 'fish', set: 'animals', shapes: [BG(BL), P('M0 84Q25 78 50 84T100 84V100H0Z', YL), P('M14 86C8 70 20 64 14 50C24 62 14 72 20 86Z', GR),
      P('M70 50L92 32L88 50L92 68Z', OR), P('M40 33Q52 14 62 33Z', OR), E(48, 50, 28, 19, OR), P('M44 32Q53 50 44 68L55 67.5Q64 50 55 32.5Z', WH),
      P('M38 52C46 53 51 59 49 66C42 64 38 60 38 52Z', YL), C(18, 30, 4, WH), C(25, 18, 3, WH)],
      lines: 'M22 55Q26 58 29 55', dots: [[30, 46, 2.5]] },
    { id: 'butterfly', set: 'animals', shapes: [BG(SK),
      P('M50 46C40 14 8 14 10 40C11 54 36 56 50 50Z', PU), P('M50 46C60 14 92 14 90 40C89 54 64 56 50 50Z', PU),
      P('M50 52C34 54 16 60 22 78C28 92 46 80 50 60Z', PK), P('M50 52C66 54 84 60 78 78C72 92 54 80 50 60Z', PK),
      C(28, 36, 7, YL), C(72, 36, 7, YL), C(33, 70, 5, OR), C(67, 70, 5, OR), E(50, 54, 4.5, 20, BR)],
      lines: 'M48 36Q42 22 36 22M52 36Q58 22 64 22', dots: [[36, 22, 1.4], [64, 22, 1.4]] },
    { id: 'turtle', set: 'animals', shapes: [BG(SK), GROUND(78, YL), C(16, 16, 9, YL),
      P('M16 64L3 66Q5 74 16 73Z', GR),
      P('M30 68V80Q30 85 35 85H43Q47 85 46 80L44 68Z', GR), P('M44 68V80Q44 85 49 85H58Q62 85 60 80L57 68Z', GR),
      P('M20 68V82Q20 87 25 87H33Q37 87 36 82L34 68Z', GR), P('M54 68V82Q54 87 59 87H68Q72 87 70 82L67 68Z', GR),
      P('M64 72C70 66 72 58 74 52C76 42 84 38 90 42C96 46 96 56 90 60C86 62 84 64 82 68C80 74 72 76 64 72Z', GR),
      P('M10 70C10 30 74 30 74 70Z', BR), P('M10 70Q10 66 11 62H73Q74 66 74 70Z', OR), C(42, 47, 8, YL), C(25, 53, 4.5, YL), C(59, 53, 4.5, YL)],
      lines: 'M85 55Q90 57 94 52', dots: [[88, 47, 2.4]] },
    { id: 'elephant', set: 'animals', shapes: [BG(SK), GROUND(82, GR), C(14, 14, 8, YL),
      R(24, 66, 12, 20, 6, GY), R(50, 66, 12, 20, 6, GY), R(16, 66, 12, 22, 6, GY), R(42, 66, 12, 22, 6, GY),
      E(36, 54, 24, 20, GY),
      P('M64 40C78 38 85 50 85 64C85 70 86 74 89 77C87 81 80 82 76 78C74 74 74 66 74 60C74 56 72 54 66 54Z', GY),
      C(62, 42, 16, GY),
      P('M54 29C44 24 37 31 37 42C37 53 45 59 52 55C57 51 58 37 54 29Z', PK)],
      lines: 'M76 62Q80 63.5 84.5 62M76 69Q80 70.5 85 69M13.5 47Q7 52 9 62M62 53Q65.5 56.5 69 54', dots: [[68, 37, 2.4], [9, 63.5, 1.8]] },

    { id: 'car', set: 'vehicles', shapes: [BG(SK), C(84, 16, 9, YL), E(24, 20, 14, 5, WH), GROUND(74, GY),
      P('M22 56L30 36Q32 32 37 32H63Q68 32 71 36L80 56Z', RD), R(6, 50, 88, 24, 10, RD),
      P('M36 37H47V51H28.5Z', WH), P('M52 37H62.5Q64 37 65 39L71 51H52Z', WH),
      R(84, 55, 7, 7, 3, YL), R(8, 56, 7, 9, 3, OR),
      C(27, 73, 9.5, BK), C(27, 73, 4.5, GY), C(73, 73, 9.5, BK), C(73, 73, 4.5, GY)],
      lines: 'M50 55V69', dots: [] },
    { id: 'bus', set: 'vehicles', shapes: [BG(SK), GROUND(78, GY),
      R(8, 30, 84, 46, 8, YL), R(8, 58, 84, 6, 0, OR), R(14, 36, 14, 14, 2, WH), R(32, 36, 14, 14, 2, WH), R(50, 36, 14, 14, 2, WH), R(70, 36, 14, 34, 2, BL),
      C(26, 78, 8, BK), C(26, 78, 3.5, GY), C(56, 78, 8, BK), C(56, 78, 3.5, GY), E(22, 14, 12, 5, WH)],
      lines: 'M77 36V70', dots: [] },
    { id: 'train', set: 'vehicles', shapes: [BG(SK), GROUND(82, GR), C(30, 12, 6, WH), C(41, 9, 4.5, WH),
      P('M24 22H36L34 40H26Z', BK), R(14, 40, 44, 30, 8, RD), R(54, 26, 30, 44, 4, BL), R(50, 20, 38, 8, 3, RD), R(61, 34, 16, 14, 2, YL),
      P('M18 60L5 78H20Z', GY), C(26, 76, 8, BK), C(26, 76, 3, YL), C(46, 76, 8, BK), C(46, 76, 3, YL), C(70, 74, 10, BK), C(70, 74, 4, YL)],
      lines: 'M0 85H100', dots: [] },
    { id: 'boat', set: 'vehicles', shapes: [BG(SK), C(16, 16, 9, YL), E(78, 18, 11, 5, WH),
      P('M18 62H84L74 80H28Z', RD), R(47, 14, 6, 48, 3, BR), P('M54 18L80 56H54Z', WH), P('M47 24L24 56H47Z', YL), P('M52 13L63 17L52 21Z', RD),
      P('M0 74Q12 68 25 74T50 74T75 74T100 74V100H0Z', BL)],
      lines: 'M10 88Q15 84 20 88M58 92Q63 88 68 92', dots: [] },
    { id: 'plane', set: 'vehicles', shapes: [BG(SK), E(74, 18, 13, 6, WH), E(78, 86, 14, 6, WH), E(16, 84, 11, 5, WH),
      P('M10 42L7 20Q7 17 10 17H18L34 42Z', RD), P('M58 42L46 27H40Q38 27 39 29L46 42Z', RD),
      P('M7 43Q7 40 11 40H72C86 40 97 46 97 52C97 57 86 62 72 62H44C30 62 16 58 8 47Q7 45 7 43Z', WH),
      P('M9 44L3 50Q2 53 6 53H20L26 47Z', RD), P('M78 43.5H84C89 45 92 47 93.5 50H78Z', SK),
      C(34, 46, 3.2, SK), C(44, 46, 3.2, SK), C(54, 46, 3.2, SK), C(64, 46, 3.2, SK),
      P('M46 52H64L45 79Q43.5 81 41 81H34Q32.5 79 34 77Z', RD)],
      lines: 'M85 55.5Q89 58 93 55', dots: [] },
    { id: 'balloon', set: 'vehicles', shapes: [BG(SK), P('M0 88Q25 72 50 86T100 82V100H0Z', GR), E(16, 30, 10, 5, WH),
      P('M50 8C22 8 18 36 30 52L40 64H60L70 52C82 36 78 8 50 8Z', RD), P('M50 8C40 8 38 40 44 64H56C62 40 60 8 50 8Z', YL), R(42, 74, 16, 12, 2, BR)],
      lines: 'M41 64L44 74M59 64L56 74M76 22q4 -4 8 0q4 -4 8 0', dots: [] },

    { id: 'rocket', set: 'space', shapes: [BG(BL), STAR(16, 18, 6, YL), STAR(86, 60, 5, YL), STAR(16, 66, 4, YL), C(80, 20, 9, OR),
      P('M39 76Q50 100 61 76Z', OR), P('M44.5 76Q50 92 55.5 76Z', YL),
      P('M36 44C24 54 20 68 20 84L40 74Z', RD), P('M64 44C76 54 80 68 80 84L60 74Z', RD), P('M44 70H56L50 86Z', RD),
      P('M50 6C64 20 68 46 64 76H36C32 46 36 20 50 6Z', WH), P('M50 6C57 12 61 20 63.5 30H36.5C39 20 43 12 50 6Z', RD),
      C(50, 46, 10, YL), C(50, 46, 7, SK)],
      lines: 'M45.5 47Q45.5 42.5 50 42', dots: [] },
    { id: 'planet', set: 'space', shapes: [BG(BL), STAR(14, 16, 5, YL), STAR(86, 84, 6, YL), STAR(16, 86, 4, YL), C(84, 20, 6, GY),
      E(50, 54, 44, 11, YL), C(50, 50, 25, OR), P('M26 43Q50 49 74 43L75 50Q50 56 25 50Z', RD), P('M6 54A44 11 0 0 0 94 54A44 5 0 0 1 6 54Z', YL)],
      lines: '', dots: [] },
    { id: 'astronaut', set: 'space', shapes: [BG(BL), STAR(86, 18, 6, YL), STAR(12, 60, 4, YL), STAR(88, 70, 4, YL), C(14, 16, 7, OR),
      R(29, 42, 42, 32, 6, GY), E(27, 60, 6, 13, WH, 20), E(73, 60, 6, 13, WH, -20), R(37, 74, 11, 18, 5, WH), R(52, 74, 11, 18, 5, WH),
      R(34, 44, 32, 34, 8, WH), R(43, 56, 14, 10, 2, RD), C(50, 28, 19, WH), R(37, 19, 26, 18, 8, SK), R(35, 88, 14, 6, 3, GY), R(51, 88, 14, 6, 3, GY)],
      lines: 'M46 31Q50 34 54 31', dots: [[45, 27, 1.6], [55, 27, 1.6]] },
    { id: 'saucer', set: 'space', shapes: [BG(BL), STAR(14, 18, 5, YL), STAR(90, 40, 4, YL), C(84, 14, 7, WH),
      P('M34 66L12 100H88L66 66Z', YL), P('M28 52C28 14 72 14 72 52Z', SK), E(50, 40, 12, 13, GR), E(50, 54, 42, 12, GY),
      C(20, 54, 3.5, RD), C(38, 60, 3.5, YL), C(62, 60, 3.5, RD), C(80, 54, 3.5, YL)],
      lines: 'M44 30Q41 24 39 22M56 30Q59 24 61 22M45 44Q50 48 55 44', dots: [[45.5, 37, 2.6], [54.5, 37, 2.6], [39, 22, 1.8], [61, 22, 1.8]] },
    { id: 'moon', set: 'space', shapes: [BG(BL), STAR(78, 20, 7, YL), STAR(88, 50, 4, WH), STAR(14, 14, 4, WH), STAR(70, 44, 5, YL),
      P('M56 10A38 38 0 1 0 82 68A34 34 0 0 1 56 10Z', YL), E(22, 87, 16, 6, WH), E(80, 89, 14, 6, WH)],
      lines: 'M30 40Q34 44 38 40M34 56Q39 60 43 55', dots: [] },
    { id: 'satellite', set: 'space', shapes: [BG(BL), STAR(16, 16, 5, YL), STAR(86, 18, 4, YL), STAR(84, 82, 5, YL), C(16, 84, 9, OR),
      R(6, 40, 26, 18, 2, SK), R(68, 40, 26, 18, 2, SK), R(28, 45, 44, 8, 3, GY), R(36, 34, 28, 30, 6, YL), P('M36 38C36 22 64 22 64 38Z', WH), R(47, 12, 6, 26, 3, GY), C(50, 12, 5, RD), C(50, 52, 7, GY)],
      lines: 'M19 40V58M6 49H32M81 40V58M68 49H94', dots: [] },

    { id: 'longneck', set: 'dinosaurs', shapes: [BG(SK), GROUND(82, YL), C(14, 14, 8, YL),
      R(34, 64, 12, 22, 6, GR), R(55, 64, 11, 22, 5.5, GR), R(26, 64, 12, 24, 6, GR), R(47, 64, 12, 24, 6, GR),
      P('M8 70C16 70 22 64 26 56C30 46 40 41 48 42C56 43 63 46 65 32C66 22 68 10 78 9C86 8 92 13 92 19C92 25 87 28 80 27C77 27 77 30 77 32C77 44 76 54 71 61C66 72 52 76 40 74C30 74 24 72 20 70C16 72 12 72 8 70Z', GR),
      C(38, 54, 4, YL), C(50, 58, 3.2, YL), C(43, 66, 3.2, YL)],
      lines: 'M80 22.5Q86 25 90.5 20.5', dots: [[82, 16, 2.2], [89.5, 14.5, 0.8]] },
    { id: 'trex', set: 'dinosaurs', shapes: [BG(SK), C(14, 14, 8, YL), P('M0 84Q50 80 100 84V100H0Z', BR),
      P('M54 64C54 56 72 56 72 66C72 72 69 76 68 80L76 82Q80 83 80 86Q80 88 77 88H58Q55 88 56 84C56 78 54 72 54 64Z', GR),
      LEAF(14, 58, 15, 47, 22, 54.5, OR), LEAF(23, 52, 22, 40, 33, 47, OR), LEAF(36, 46, 33, 33, 45, 38, OR), LEAF(47, 37, 40, 25, 53, 28, OR),
      P('M10 57C17 54 25 50 34 44C42 38 48 32 52 26C54 14 64 8 76 8C88 8 96 14 96 22C96 32 88 38 76 38C70 38 66 40 66 44C68 56 64 70 52 74C40 78 30 72 26 66C20 62 14 61 10 57Z', GR),
      P('M66 44C68 56 64 70 52 74C46 76 40.5 75.5 36 73.75C48 68 58 60 66 44Z', YL),
      P('M60 49C65 48 71 51 74 55C75 58 72 59.5 70 58C67 55 63 55 60 54.5Z', GR),
      P('M30 66C30 58 48 58 48 68C48 74 45 78 44 82L52 84Q56 85 56 88Q56 90 53 90H34Q31 90 32 86C32 80 30 74 30 66Z', GR)],
      lines: 'M68 30Q84 36 95 24M49 86V90M53 87V90M73 84V88M77 85V88', dots: [[73, 19, 3], [91, 16, 1]] },
    { id: 'threehorn', set: 'dinosaurs', shapes: [BG(SK), GROUND(82, GR), C(14, 14, 8, YL),
      R(29, 68, 12, 18, 6, PU), R(54, 68, 11, 18, 5.5, PU), R(20, 66, 13, 22, 6.5, PU), R(46, 66, 13, 22, 6.5, PU),
      P('M6 62C12 54 20 46 32 44C44 40 56 42 62 48C68 54 68 66 60 72C50 76 32 76 24 72C16 70 10 68 6 62Z', PU),
      P('M60 62A6.5 6.5 0 0 1 48.4 57.8A6.5 6.5 0 0 1 42.3 47.1A6.5 6.5 0 0 1 44.4 35A6.5 6.5 0 0 1 53.8 27.1A6.5 6.5 0 0 1 66.2 27.1A6.5 6.5 0 0 1 75.6 35L70 44Z', PK),
      LEAF(72, 40, 85, 22, 79, 41, WH), LEAF(64, 40, 74, 18, 72, 40, WH), LEAF(81, 47, 90, 37, 88, 51, WH),
      P('M58 40C66 34 78 36 84 44C90 48 92 54 90 58C88 62 84 64 78 64C70 66 62 64 58 60C54 54 54 46 58 40Z', PU)],
      lines: 'M74 59Q82 63 89 57', dots: [[70, 48, 2.8], [87.5, 53, 0.9]] },
    { id: 'plates', set: 'dinosaurs', shapes: [BG(SK), GROUND(82, YL), C(14, 14, 8, YL),
      R(34, 66, 12, 20, 6, GR), R(61, 66, 11, 20, 5.5, GR), R(26, 66, 12, 22, 6, GR), R(53, 66, 12, 22, 6, GR),
      LEAF(23, 55, 18, 41, 31, 48, OR), LEAF(31, 44, 28, 28, 42, 37, OR), LEAF(39, 39, 45, 19, 52, 37, OR), LEAF(53, 37, 63, 24, 65, 43, OR), LEAF(68, 45, 79, 38, 77, 51, OR),
      P('M11 61L8 50L15 59.5Z', WH), P('M15 59.5L16 48L21 56.5Z', WH),
      P('M9 60C14 60 20 54 28 46C36 34 52 30 62 38C70 44 76 50 84 51C92 51 97 56 97 62C97 68 91 71 85 70C79 70 75 69 71 71C60 78 36 78 26 72C18 68 14 65 9 60Z', GR),
      C(44, 52, 4, YL), C(54, 62, 3.2, YL), C(34, 62, 3.2, YL)],
      lines: 'M86 66Q91 67.5 95.5 63', dots: [[88, 59, 2.2]] },
    { id: 'flyer', set: 'dinosaurs', shapes: [BG(SK), C(88, 12, 7, YL), E(20, 88, 12, 5, WH), E(72, 84, 14, 5, WH),
      P('M72 36L96 44Q97.5 45.5 96 47L72 50Z', YL),
      P('M26 67C32 60 40 54 50 54C56 54 60 50 62 44C63 40 62 36 60 33C56 30 52 24 46 18C56 18 68 24 74 31C80 32 84 37 83 43C82 48 76 50 72 49C70 56 68 62 62 66C54 72 38 72 26 67Z', BR),
      P('M54 55C50 44 44 32 36 24C28 18 18 16 8 20Q18 30 14 44Q26 40 26 56Q34 54 34 64Z', OR)],
      lines: 'M83 44.5L95 45.5M83 44.5Q79 46 77 44M36 25L14 44M38 27L26 56', dots: [[76, 38, 2.2]] },
    { id: 'egg', set: 'dinosaurs', shapes: [BG(SK), GROUND(80, GR), C(50, 42, 16, GR),
      P('M35 34C35 14 65 14 65 34L59 29L55 35L50 29L45 35L41 29Z', WH),
      P('M26 62L34 56L42 64L50 56L58 64L66 56L74 62C74 84 62 92 50 92C38 92 26 84 26 62Z', WH), C(40, 78, 4.5, OR), C(60, 73, 3.6, OR), C(54, 84, 3.2, OR)],
      lines: 'M45 48Q50 52 55 48', dots: [[44, 41, 2], [56, 41, 2]] }
  ];
  // A blank page: only the paper, for free drawing.
  var BLANK = { id: 'blank', set: 'blank', shapes: [BG(WH)], lines: '', dots: [] };
  var SETS = ['animals', 'vehicles', 'space', 'dinosaurs'];
  var byId = {}; PICS.forEach(function (p) { byId[p.id] = p; }); byId.blank = BLANK;

  function hex(i) { return i >= 0 && PALETTE[i] ? PALETTE[i].hex : PAPER; }
  // What a picture looks like when nothing says otherwise: every shape in its own color.
  function defaults(pic) { return pic.shapes.map(function (s) { return s[1]; }); }
  // Nothing colored yet: paper everywhere.
  function empty(pic) { return pic.shapes.map(function () { return -1; }); }

  // The picture's layers as svg text (no <svg> around it): the fills (each a part, numbered in data-part), the crayon strokes
  // ([color, path]), then every outline and detail on top so a color never hides a line.
  function layers(pic, fills, strokes) {
    var f = '', s = '';
    // Each part carries its own outline and is painted in order, so a part in front hides the outline of whatever it overlaps.
    pic.shapes.forEach(function (sh, i) {
      f += '<' + sh[0] + ' data-part="' + i + '" fill="' + hex(fills ? fills[i] : sh[1]) + '"' + (i ? ' stroke="' + LINE + '"' : '') + '/>';
    });
    (strokes || []).forEach(function (st) { s += strokePath(st[0], st[1]); });
    var dots = pic.dots.map(function (d) { return '<circle cx="' + d[0] + '" cy="' + d[1] + '" r="' + d[2] + '" fill="' + LINE + '" stroke="none"/>'; }).join('');
    return '<g class="cp-fills" stroke-width="' + LINE_W + '" stroke-linejoin="round">' + f + '</g><g class="cp-strokes" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="' + CRAYON_W + '">' + s + '</g>' +
      '<g class="cp-lines" fill="none" stroke="' + LINE + '" stroke-width="' + DETAIL_W + '" stroke-linejoin="round" stroke-linecap="round" pointer-events="none">' +
      (pic.lines ? '<path d="' + pic.lines + '"/>' : '') + dots + '</g>';
  }
  var STROKE_OK = /^[ML0-9. ]+$/;   // a kept stroke is points and nothing else, whatever the storage holds
  function strokePath(color, d) { return !STROKE_OK.test(String(d)) ? '' : '<path d="' + d + '" stroke="' + hex(color) + '"/>'; }
  // A whole picture. `view` crops it ("x y w h" in the 100 box) for a puzzle tile.
  function svg(pic, fills, strokes, view) {
    return '<svg class="cp-pic" viewBox="' + (view || '0 0 ' + BOX + ' ' + BOX) + '" aria-hidden="true" focusable="false">' + layers(pic, fills, strokes) + '</svg>';
  }

  // ── the player's finished pictures: one list, shared by the book (which writes it) and the puzzle (which reads it) ──
  var GALLERY_KEY = 'zimi.games.coloring.gallery', GALLERY_MAX = 24;
  function galleryLoad() {
    var list = [];
    try { list = JSON.parse(root.localStorage.getItem(GALLERY_KEY) || '[]'); } catch (e) { list = []; }
    return (Array.isArray(list) ? list : []).filter(function (g) { return g && byId[g.pic] && Array.isArray(g.fills) && g.fills.length === byId[g.pic].shapes.length; });
  }
  function gallerySave(list) {
    try { root.localStorage.setItem(GALLERY_KEY, JSON.stringify(list.slice(0, GALLERY_MAX))); } catch (e) { /* full or blocked: the page still colors */ }
  }

  // A grid of picture buttons (the book's shelves, the puzzle's picture choice). items: [{ label, html, value, pressed }].
  function grid(host, items, onPick) {
    host.textContent = '';
    host.classList.add('cp-grid');
    return items.map(function (it) {
      var b = root.document.createElement('button');
      b.type = 'button'; b.className = 'cp-tile'; b.setAttribute('aria-label', it.label); b.title = it.label; b.innerHTML = it.html;
      if (it.pressed !== undefined) b.setAttribute('aria-pressed', String(!!it.pressed));
      b.addEventListener('click', function () { onPick(it.value, b); });
      host.appendChild(b);
      return b;
    });
  }

  root.ZimiColorPics = { PALETTE: PALETTE, PICS: PICS, SETS: SETS, BLANK: BLANK, BOX: BOX, byId: byId, hex: hex, defaults: defaults, empty: empty,
    layers: layers, strokePath: strokePath, svg: svg, grid: grid, GALLERY_MAX: GALLERY_MAX, gallery: { load: galleryLoad, save: gallerySave } };
})(this);
