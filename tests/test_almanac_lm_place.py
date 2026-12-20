"""Landmark labels on the 3D view: the boxes placement compares are the boxes drawn, hit areas included, so no two meet.

The drawn label is its box (anchor rounded to a whole pixel by its transform) grown up and down by its hit area. A pair that
placement saw a fraction of a pixel apart once kept a full hit area each and drew 44 px tall rects that met (Apollo 12 and
Luna 9 on a phone). This runs the page's own placement functions in node over many random pairs.
"""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "zimi", "static", "almanac-earth.js")


def _fn(src, name):
    m = re.search(r"^function " + name + r"\(.*?^}", src, re.S | re.M)
    if not m:
        m = re.search(r"^function " + name + r"\(.*$", src, re.M)
    assert m, name
    return m.group(0)


def _var(src, name):
    m = re.search(r"^var " + name + r" = [^;]*;", src, re.M)
    assert m, name
    return m.group(0)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_drawn_label_rects_never_meet():
    src = open(JS, encoding="utf-8").read()
    parts = [_var(src, n) for n in ("AE_LM_HIT_PX", "AE_LM_BOX_H", "AE_LM_PAD_X", "AE_LM_DOT_X")]
    parts += [_fn(src, n) for n in ("_aeLmBox", "_aeLmHitRoom")]
    if "function _aeLmSameColumn" in src:
        parts += [_var(src, "AE_LM_ROOM_PX"), _fn(src, "_aeLmSameColumn")]
    script = "\n".join(parts) + r"""
var W = 390, widths = {}, seed = 7;
function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
function _aeLmTextW(t) { return widths[t]; }
function _aeLmRight() { return W - 8; }
var bad = [];
for (var n = 0; n < 20000 && bad.length < 3; n++) {
  // Two names at random fractional spots near each other; placement as _aeUpdateLandmarks does it.
  var cs = [0, 1].map(function (i) {
    var t = 'L' + n + '_' + i; widths[t] = 20 + rnd() * 50;
    return { row: [t], s: { x: 20 + rnd() * 160, y: 300 + rnd() * 60 } };
  });
  var placed = [];
  cs.forEach(function (c) {
    var bx = c.box = _aeLmBox(c);
    var meets = placed.some(function (q) {
      var col = typeof _aeLmSameColumn === 'function' ? _aeLmSameColumn(bx, q.box) : bx.x0 < q.box.x1 + 1 && q.box.x0 < bx.x1 + 1;
      return col && bx.y0 < q.box.y1 && q.box.y0 < bx.y1;
    });
    if (!meets) placed.push(c);
  });
  if (placed.length < 2) continue;
  // What the browser lays out: the anchor where the transform puts it (whole pixels), the name's width, the hit area as padding.
  var r = placed.map(function (c) {
    var w = AE_LM_PAD_X + widths[c.row[0]], ax = Math.round(c.box.left ? c.s.x + AE_LM_DOT_X : c.s.x - AE_LM_DOT_X), ay = Math.round(c.s.y);
    var x0 = c.box.left ? ax - w : ax, hit = _aeLmHitRoom(c, placed);
    return { x0: x0, x1: x0 + w, y0: ay - AE_LM_BOX_H / 2 - hit, y1: ay + AE_LM_BOX_H / 2 + hit };
  });
  var a = r[0], b = r[1];
  if (a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1) bad.push([a, b]);
}
console.log(JSON.stringify(bad));
"""
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [], out.stdout
