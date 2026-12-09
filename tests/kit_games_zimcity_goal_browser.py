"""Shared by the modules that build on games zimcity goal browser: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_zimcity_browser import OURS, browser, site  # noqa: E402,F401
SCENARIO_IDS = [
    "dullsville",
    "sanfrancisco",
    "hamburg",
    "bern",
    "tokyo",
    "detroit",
    "boston",
    "rio",
]


def _page(browser, site, lang="en"):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        locale=lang,
    )
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(site + "zimcity.html#lang=" + lang)
    pg.wait_for_function(
        "() => window.__zimcity && window.__zimcity.city && document.getElementById('cy-funds').textContent"
    )
    pg.evaluate("() => document.getElementById('cy-pause').click()")
    return pg


def _play(pg, i):
    pg.click(".gs-menu-btn")
    pg.click("#cy-scenarios")
    pg.click(OURS + " .cy-sc >> nth=%d >> .cy-sc-go" % i)
    pg.wait_for_function("(id) => window.__zimcity.city.scenario && window.__zimcity.city.scenario.id === id", arg=SCENARIO_IDS[i])   # the one asked for, not one already open


GOAL_BOX = """() => {
  const g = document.getElementById('cy-goal'), r = g.getBoundingClientRect(), kids = [...g.children].map(k => k.getBoundingClientRect());
  const lh = parseFloat(getComputedStyle(g).lineHeight) || 16;
  return { hidden: g.hidden, text: g.textContent, right: r.right, left: r.left, width: window.innerWidth,
           over: g.scrollWidth - g.clientWidth, lines: Math.round(r.height / lh),
           kidsOver: kids.some(k => k.right > r.right + 1 || k.left < r.left - 1), pageOver: document.documentElement.scrollWidth - window.innerWidth };
}"""
