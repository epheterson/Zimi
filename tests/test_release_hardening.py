"""The publish gate takes only v<major>.<minor>.<patch>."""

import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))



def _gate():
    path = os.path.join(ROOT, ".github", "workflows", "publish-release.yml")
    text = open(path, encoding="utf-8").read()
    job = text[text.index("  version:") : text.index("  publish-pypi:")]
    return job, re.search(r"=~ (\^v.*?\$) \]\]", job).group(1)


def test_the_gate_names_a_dotted_version_and_checks_it_in_a_step():
    job, rx = _gate()
    assert "contains(github.event.release.tag_name, '.')" in job
    ok = re.compile(rx)
    for good in ("v1.16.2", "v10.0.31"):
        assert ok.match(good)
    for bad in ("v", "vision", "v1.16", "v1.16.2-rc1", "v-data.pack", "almanac-tiles"):
        assert not ok.match(bad)

