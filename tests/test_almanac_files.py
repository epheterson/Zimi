"""The Almanac's file list lives once (zimi/almanacfiles.py) and everything else derives from it.

A file missing from the list would ship behind a stale service-worker cache (the build hash is keyed on it) or be left out of the
Almanac's own ZIM, so a new almanac*.js is one edit to the list and this test fails until that edit is made.
"""

import os

from zimi import almanacfiles, almanacstage

STATIC = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static"
)
#: The Almanac's files that do not carry the almanac- prefix.
UNPREFIXED = ("capability.js", "zone-places.js")


def test_every_almanac_file_under_static_is_listed():
    on_disk = {
        f
        for f in os.listdir(STATIC)
        if f.startswith("almanac") and f.endswith((".js", ".css"))
    }
    on_disk.update(UNPREFIXED)
    assert sorted(on_disk - set(almanacfiles.ALL)) == []


def test_every_listed_file_exists_once():
    assert len(set(almanacfiles.ALL)) == len(almanacfiles.ALL)
    for f in almanacfiles.ALL:
        assert os.path.isfile(os.path.join(STATIC, f)), f


def test_the_zim_stage_uses_the_one_list():
    assert almanacstage.SCRIPTS is almanacfiles.SCRIPTS
    assert almanacstage.LAZY is almanacfiles.LAZY
    assert almanacstage.STYLES is almanacfiles.STYLES
    assert not set(almanacfiles.SERVER_ONLY) & set(
        almanacstage.SCRIPTS + almanacstage.LAZY + almanacstage.STYLES
    )


def test_the_build_hash_covers_the_whole_list(monkeypatch):
    """Changing any listed file's bytes changes the build the service worker keys on."""
    import zimi.http as http

    src = open(http.__file__, encoding="utf-8").read()
    assert "_static_hash(f) for f in _almanacfiles.ALL" in src
    for f in almanacfiles.ALL:
        assert f"_static_hash(\"{f}\")" not in src, "listed by hand again: " + f
