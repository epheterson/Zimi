"""Settings > Home: the label under the section list has air above it, and a voice picker's value wraps to two lines instead of clipping."""

import os
import re

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static")


def _read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def test_the_label_under_the_section_list_carries_its_own_top_margin():
    # The side column's lists are switch rows under its own switch, with no label of their own; the label that
    # follows the section list is the one over the rows that are off, and it needs the air.
    assert 'class="ms-theme-label reorder-off-label"' in _read("manage.js")
    rule = re.search(r"\.reorder-off-label\s*\{([^}]*)\}", _read("app.css"))
    assert rule and "margin-top" in rule.group(1)


def test_a_voice_value_wraps_instead_of_clipping_on_one_line():
    rule = re.search(r"\.vp-val\s*\{([^}]*)\}", _read("app.css"))
    assert rule, "no .vp-val rule"
    assert "white-space: nowrap" not in rule.group(1)
    assert "line-clamp: 2" in rule.group(1)
