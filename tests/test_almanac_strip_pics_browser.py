"""The strip's little pictures of what stands at a site: each model drawn once, framed on its box and lit so white paint is not a glare.

A light-coloured model, lit as a dark one is, came out nearly white; a wide or tall one was cut at the picture's edge or left small in it. And the first pass over a
site drew parts whose time had not been set yet (before a landing, after a liftoff). Now every picture lands in a band of lightness, sits inside its frame with a margin,
and a part with no time yet is neither listed nor drawn.

Headless Chromium at a phone's size, software GL.

Run: pytest tests/test_almanac_strip_pics_browser.py -v
"""

import os
import sys

import pytest

# Local gate: it draws every model the strip can show, a minute's GPU work that software GL on CI cannot finish in time.
pytestmark = pytest.mark.local_gate

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_sites_browser import _visit, page, served  # noqa: E402,F401

PIC_PX = 128
LUMA_BAND = (95, 172)   # the mean lightness (0-255) of what a picture draws; the washed-out ones came out near 200
MARGIN_PX = 3           # the picture's own edge: nothing may touch it
MIN_SPAN_PX = 56        # nor may a model be left small in it
FILL_PX = 80            # a picture fills most of its cell: the longer side of what is drawn, in pixels, at least (a tall rocket seen from a corner is the least)
THIN_MODELS = ()        # (none: a model drawn narrow still has its longer side filling the cell)
GREY_MODELS = ("viking", "alsep", "luna9", "venera", "tv")   # light-painted: the ones that washed out
OTHERS = ("lm", "saturn5", "mer", "psep", "insight")         # a wide, a tall, a dark one

STATS = """async (models) => {
  const st = _ae.site, N = %d, out = {};
  for (const m of models) {
    delete _asPics[m]; delete _asPicTries[m];
    let url = '';
    for (let k = 0; k < 40 && !url; k++) { _asModelReady(st, m); await new Promise(r => setTimeout(r, 250)); if (st.models[m]) { _asPicTries[m] = 0; url = _asModelPic(st, m); } }
    if (!url) { out[m] = null; continue; }
    const img = new Image(); img.src = url; await img.decode();
    const cv = document.createElement('canvas'); cv.width = cv.height = N; const cx = cv.getContext('2d'); cx.drawImage(img, 0, 0);
    const d = cx.getImageData(0, 0, N, N).data; let n = 0, sum = 0, x0 = N, x1 = 0, y0 = N, y1 = 0;
    for (let p = 0; p < N * N; p++) {
      if (d[p * 4 + 3] < 128) continue;
      n++; sum += 0.2126 * d[p * 4] + 0.7152 * d[p * 4 + 1] + 0.0722 * d[p * 4 + 2];
      const x = p %% N, y = (p / N) | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    out[m] = { luma: sum / n, box: [x0, y0, x1, y1], span: Math.max(x1 - x0, y1 - y0) + 1 };
  }
  return out;
}""" % PIC_PX


def _open(page):
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => _ae.site && _ae.site.placed", timeout=60_000, polling=250)


def test_a_light_model_is_not_washed_out_and_every_model_sits_inside_its_frame(page):
    _open(page)
    got = page.evaluate(STATS, list(GREY_MODELS + OTHERS))
    for m, s in got.items():
        assert s, m
        assert LUMA_BAND[0] <= s["luma"] <= LUMA_BAND[1], (m, "lightness", s)
        x0, y0, x1, y1 = s["box"]
        assert min(x0, y0) >= MARGIN_PX and max(x1, y1) <= PIC_PX - 1 - MARGIN_PX, (m, "touches the edge", s)
        assert s["span"] >= MIN_SPAN_PX, (m, "small in its frame", s)


def test_every_model_the_strip_can_show_draws_a_picture_that_fills_its_cell(page):
    _open(page)
    names = page.evaluate("() => _asData.thumbs.models")
    wheels = page.evaluate("() => ['lrv-wheel', 'curiosity-wheel', 'perseverance-wheel'].map(m => m.replace(/-wheel$/, '-body'))")
    got = page.evaluate(STATS, list(dict.fromkeys(names + wheels)))
    assert len(got) >= 40, got
    empty = [m for m, s in got.items() if not s]
    assert not empty, ("no picture", empty)   # the rovers among them: the strip's key for a rover is its body
    for m, s in got.items():
        x0, y0, x1, y1 = s["box"]
        assert min(x0, y0) >= MARGIN_PX and max(x1, y1) <= PIC_PX - 1 - MARGIN_PX, (m, "touches the edge", s)
        assert s["span"] >= FILL_PX or m in THIN_MODELS, (m, "small in its cell", s)
    middle = [m for m, s in got.items() if abs((s["box"][0] + s["box"][2]) / 2 - PIC_PX / 2) > PIC_PX * 0.16 and m not in THIN_MODELS]
    assert not middle, ("off centre", middle)


def test_a_part_whose_time_is_not_set_is_not_listed_or_drawn(page):
    _open(page)
    got = page.evaluate("""() => {
      const st = _ae.site, parts = st.siteParts.map(p => p.body || p), was = parts.map(p => p.timeOn);
      parts.forEach(p => { delete p.timeOn; });
      const timed = st.def.parts.some(pd => pd.from !== undefined || pd.until !== undefined), before = _asStripParts(st).length, renders = _asPicRenders;
      _asPics = {}; _asPicTries = {};
      _asStrip(st);   // the first pass over the site, before the times are set
      const drawn = _asPicRenders - renders;
      _asPartsByTime(st);
      const after = _asStripParts(st).length;
      parts.forEach((p, i) => { p.timeOn = was[i]; });
      return { timed, before, drawn, after, parts: parts.length };
    }""")
    assert got["timed"] and got["parts"] > 0, got  # Apollo 17 has parts that come and go
    assert got["before"] == 0 and got["drawn"] == 0, got  # unset: nothing listed, nothing rendered
    assert got["after"] > 0, got  # once set, they are there
