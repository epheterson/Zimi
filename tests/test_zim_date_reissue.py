"""A reissued month (``2026-12a``) reads as a date in every Python consumer, the plain month still does."""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import catalog_hierarchy, nearbycatalog, ownzims, server, streetzim  # noqa: E402
from zimi.zimdate import ZIM_DATE, ZIM_DATE_FILE_RE, ZIM_DATE_ONLY_RE  # noqa: E402

DATES = ["2026-12", "2026-12a"]


@pytest.mark.parametrize("date", DATES)
def test_the_one_pattern(date):
    assert ZIM_DATE_ONLY_RE.match(date)
    assert ZIM_DATE_FILE_RE.search("zimi_games_%s.zim" % date).group(1) == date
    assert not ZIM_DATE_ONLY_RE.match(date + "x1")


@pytest.mark.parametrize("date", DATES)
def test_extract_zim_date(date):
    assert server._extract_zim_date("zimi_games_%s.zim" % date) == ("zimi_games", date)


@pytest.mark.parametrize("date", DATES)
def test_catalog_hierarchy_bundle_with_date_token(date):
    assert catalog_hierarchy._is_bundle("wikipedia_en_all_%s" % date)


@pytest.mark.parametrize("date", DATES)
def test_ownzims_dated_pattern(date):
    assert re.sub(ownzims._DATED, "", "zimi_games_%s.zim" % date) == "zimi_games"
    assert re.search(ZIM_DATE, date)


@pytest.mark.parametrize("date", DATES)
def test_nearby_catalog_split_name_and_day(date):
    assert nearbycatalog.split_name("zimi_games_%s.zim" % date) == ("zimi_games", "", date)
    assert nearbycatalog._day(date) == "2026-12-01"


@pytest.mark.parametrize("date", DATES)
def test_server_sort_key_reads_the_date(date):
    assert server._zim_build_rank("wikipedia_en_all_maxi_%s.zim" % date)[-1] == date


@pytest.mark.parametrize("day", ["2026-09-08", "2026-09-08a"])
def test_streetzim_day_names(day):
    assert streetzim.is_map_file("osm-hawaii-%s.zim" % day)
    assert server._extract_zim_date("osm-hawaii-%s.zim" % day) == ("osm-hawaii", day)
