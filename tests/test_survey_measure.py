"""The survey's flow measurements are pure functions over the progress lines
the create API streams; these pin what a gap and a backwards counter are."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.survey_measure import flow_facts  # noqa: E402


def test_flow_facts_reads_gaps_and_backwards_counters():
    ev = [
        {"ts": 10.0, "line": "fetching https://e.com/"},
        {"ts": 10.4, "line": "carried 12 assets, 4000 bytes"},
        {"ts": 25.0, "line": "carried 9 assets, 9000 bytes"},
        {"ts": 26.0, "line": "ZIM written"},
    ]
    f = flow_facts(ev, started=9.5)
    assert f["first_line_s"] == 0.5
    assert f["longest_gap_s"] == 14.6
    assert f["backwards"] == ["carried 9 assets, 9000 bytes"]
    assert f["lines"] == 4


def test_flow_facts_with_no_lines_is_honest_not_zero():
    f = flow_facts([], started=1.0)
    assert f["first_line_s"] is None
    assert f["longest_gap_s"] is None
    assert f["lines"] == 0


def test_a_counter_that_only_climbs_is_not_backwards():
    ev = [
        {"ts": 1.0, "line": "  [1/25] https://e.com/  (3 queued, 1.2 MB fetched)"},
        {"ts": 2.0, "line": "  [2/25] https://e.com/a  (7 queued, 2.0 MB fetched)"},
        {"ts": 3.0, "line": "archived 94 image variants"},
    ]
    assert flow_facts(ev, started=0.0)["backwards"] == []


# ---- from test_survey_sites.py ----
# The creation survey's site list and job matrix are data; these pin the
# shape the runner and the report rely on.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.survey_sites import SITES, matrix  # noqa: E402


def test_twenty_six_sites_and_twelve_have_a_released_zim():
    assert len(SITES) == 26
    assert sum(1 for s in SITES if s.released) == 12
    assert len({s.key for s in SITES}) == 26, "keys name folders; they must be unique"


def test_the_matrix_covers_every_site_with_every_engine():
    jobs = matrix()
    page = [j for j in jobs if j.mode == "page"]
    assert len(page) == 78
    for s in SITES:
        assert {j.engine for j in page if j.site.key == s.key} == {
            "builtin",
            "rendered",
            "alive",
        }
    site_jobs = [j for j in jobs if j.mode == "site"]
    assert len(site_jobs) == 24
    assert all(j.extra["max_pages"] == 25 for j in site_jobs)
    assert all(j.site.released for j in site_jobs)
    assert len([j for j in jobs if j.mode == "video"]) == 2
    assert len(jobs) == 104
