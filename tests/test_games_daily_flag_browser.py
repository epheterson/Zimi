"""The daily's flag in the bar is a quiet label like the end sheet's, and a bar hosted in Zimi keeps a stat marked
data-stat-under on its own line under the flag, the way a bar outside Zimi keeps it under the title.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_daily_flag_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import phone_args  # noqa: E402

FLAG = """() => { const f = document.querySelector('.ar-bar h1 .gs-daily-tag'), cs = getComputedStyle(f);
  return { color: cs.color, weight: +cs.fontWeight, accent: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() }; }"""
SHEET_TAG = """() => { const t = document.createElement('div'); t.className = 'gs-share-row'; t.innerHTML = '<span class="gs-daily-tag">x</span>';
  document.body.appendChild(t); const cs = getComputedStyle(t.firstChild); return { color: cs.color, weight: +cs.fontWeight }; }"""


def test_bar_flag_is_as_quiet_as_the_end_sheets_label(browser, served):
    ctx = browser.new_context(**phone_args())
    page = ctx.new_page()
    page.goto("%s/sudoku.html?daily=2031-01-05#lang=en&dir=ltr" % served)
    page.wait_for_selector(".gs-ready .ar-bar h1 .gs-daily-tag")
    bar, sheet = page.evaluate(FLAG), page.evaluate(SHEET_TAG)
    assert (bar["color"], bar["weight"]) == (sheet["color"], sheet["weight"]), (bar, sheet)
    assert bar["weight"] < 600, bar
    ctx.close()


def test_hosted_bar_stacks_a_stat_kept_under_the_name(browser, served):
    ctx = browser.new_context(**phone_args())
    page = ctx.new_page()
    page.goto(served + "/index.html")
    page.evaluate(
        "src => { const f = document.createElement('iframe'); f.id = 'reader-frame'; f.src = src; f.style.cssText = 'width:390px;height:700px'; document.body.appendChild(f); }",
        "solitaire.html?daily=2031-01-05#lang=en&dir=ltr",
    )
    page.wait_for_function(
        "() => { const d = document.getElementById('reader-frame').contentDocument; return d && d.documentElement.classList.contains('gs-ready') && d.querySelector('.gs-daily-flag'); }",
        timeout=30000,
    )
    got = page.evaluate(
        """() => { const d = document.getElementById('reader-frame').contentDocument, stat = d.querySelector('.ar-bar .ar-stat');
          stat.setAttribute('data-stat-under', ''); stat.textContent = '12 moves · Best 40';
          return new Promise(r => setTimeout(() => { const bar = d.querySelector('.ar-bar'), flag = bar.querySelector('.gs-daily-flag');
            r({ stack: bar.classList.contains('gs-bar-stack'), flagBottom: flag.getBoundingClientRect().bottom, statTop: stat.getBoundingClientRect().top }); }, 300)); }"""
    )
    assert got["stack"], got
    assert got["statTop"] >= got["flagBottom"] - 1, got
    ctx.close()
