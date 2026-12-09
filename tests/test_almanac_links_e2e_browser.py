"""The Almanac's links into the library, end to end: a real server, a real Wikipedia ZIM, the page as a person opens it.

The other link tests fake one side (the page's /almanac-links answer, or the server's library). This one fakes
neither: the server scans a Wikipedia fixture holding an article for every title the Almanac curates (no Q-ID
index, as on a full English Wikipedia, so each is found by its title), and a browser boots straight into
#almanac. Every Q-ID the page asks must come back, and the page must show it: the planets and the Sun, and the
holidays of the day the calendar has selected.

Run: pytest tests/test_almanac_links_e2e_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_live_sky_browser import GL_ARGS, browser, served  # noqa: E402,F401

POLL_MS = 100
PLACE = {"lat": 40.71, "lon": -74.01, "name": "New York, New York, United States"}
ZIM_NAME = "wikipedia_en_almanac"
# A day whose worldwide holidays include ones the Almanac curates (Christmas among them).
SELECTED_DAY = (2026, 12, 25)
BODIES = ("planet:earth", "planet:mars", "planet:saturn", "planet:sun")

CURATED_TITLES = """() => {
  const out = {};
  for (const k in AlmanacLinks.MAP) {
    const e = AlmanacLinks.MAP[k];
    if (e && e.q && e.en && !(e.q in out)) out[e.q] = e.en;
  }
  return out;
}"""


def _context(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    ctx.add_init_script(
        "localStorage.setItem('zimi_almanac_place', %s);"
        "sessionStorage.setItem('zimi_almanac_holiday_scope', 'worldwide');" % json.dumps(json.dumps(PLACE))
    )
    return ctx


def _wait_almanac(pg):
    pg.wait_for_function(
        "() => window.AlmanacLinks && typeof _renderAlmanacContent === 'function'"
        " && document.querySelector('#almanac-view .almanac-content')",
        polling=POLL_MS,
        timeout=60000,
    )


@pytest.fixture(scope="module")
def library(browser, served):
    """The served library, with one English Wikipedia holding an article for every curated title."""
    from conftest_zim import Creator, _Article

    import zimi.server as srv

    ctx = _context(browser)
    pg = ctx.new_page()
    pg.goto(served + "/#almanac", wait_until="load")
    _wait_almanac(pg)
    titles = pg.evaluate(CURATED_TITLES)
    ctx.close()
    assert len(titles) > 500, len(titles)

    paths = {}
    for t in set(titles.values()):
        paths[t] = "A/" + t.replace(" ", "_")
    zpath = os.path.join(srv.ZIM_DIR, ZIM_NAME + ".zim")
    with Creator(zpath).config_indexing(False, "eng") as creator:
        creator.set_mainpath(paths["Earth"])
        for t, p in paths.items():
            creator.add_item(_Article(p, t, ("<html><body><p>%s</p></body></html>" % t).encode("utf-8")))
        creator.add_metadata("Language", "eng")
        creator.add_metadata("Title", "Wikipedia")
    srv.load_cache(force=True)
    yield served, titles
    try:
        os.remove(zpath)
    except OSError:
        pass
    srv.load_cache(force=True)


def test_a_boot_into_the_almanac_links_every_curated_qid(browser, library):
    served, titles = library
    ctx = _context(browser)
    pg = ctx.new_page()
    answers = []

    def on_response(r):
        if r.url.endswith("/almanac-links") and r.request.method == "POST":
            try:
                answers.append((json.loads(r.request.post_data)["qids"], r.json().get("links") or {}))
            except Exception as e:  # a broken answer is a finding, not a crash in the listener
                answers.append(([], {"error": str(e)}))

    pg.on("response", on_response)
    # On a big library the list answers after the Almanac has opened; a local one answers at once, so the real
    # answer is held until the Almanac is drawn, the order a reload into #almanac meets on a big library.
    held = []
    pg.route("**/list?layout=1", lambda route: held.append(route))
    try:
        pg.goto(served + "/#almanac", wait_until="load")
        _wait_almanac(pg)
        assert held, "the list was answered before the Almanac opened"
        for route in held:
            route.continue_()
        pg.unroute("**/list?layout=1")
        pg.wait_for_function(
            "(keys) => keys.every((k) => AlmanacLinks.linkFor(k))", arg=list(BODIES), polling=POLL_MS, timeout=30000
        )
        asked = [q for qs, _ in answers for q in qs]
        got = {q for _, links in answers for q in links}
        assert set(asked) == set(titles), "the page asks for every curated Q-ID"
        missing = sorted(set(asked) - got)
        assert not missing, "%d of %d curated Q-IDs did not resolve: %s" % (len(missing), len(asked), missing[:20])

        # The page shows them: the bodies are links, and so is every curated holiday on the selected day.
        pg.wait_for_function(
            "() => document.querySelectorAll('.alm-link[data-alm-key^=\"planet:\"]').length > 0",
            polling=POLL_MS,
            timeout=30000,
        )
        day = pg.evaluate(
            """([y, m, d]) => {
              _almSystem = 'gregorian'; _almYear = y; _almMonth = m;
              _almSelectedJDN = _gregorianToJDN(y, m, d);
              _renderAlmanacContent();
              const evs = (_getAlmanacEvents('gregorian', y, m)[d] || []).filter((e) => e.type === 'holiday');
              const curated = evs.filter((e) => AlmanacLinks.wrapHoliday('x', _th(e.label), e.region) !== 'x');
              const linked = [...document.querySelectorAll('.alm-day-detail .alm-link')].map((e) => e.dataset.almKey);
              return { holidays: evs.map((e) => e.label), curated: curated.length, linked: linked };
            }""",
            list(SELECTED_DAY),
        )
        assert day["curated"] >= 1, day
        holiday_links = [k for k in day["linked"] if k.startswith("holiday:")]
        assert len(holiday_links) == day["curated"], day
        assert "holiday:christmasday" in holiday_links, day
    finally:
        ctx.close()
