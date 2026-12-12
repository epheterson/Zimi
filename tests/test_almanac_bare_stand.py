"""Hide controls on the ground (Stand here) hides the way on down, the rover and the phone's buttons too."""

import os
import re

STAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static", "almanac-stand.js")


def test_hide_controls_covers_the_rover_and_phone_buttons():
    src = open(STAND, encoding="utf-8").read()
    # one rule hides the row that holds the ground's own discs
    rule = [ln for ln in src.splitlines() if ".ae-view.ae-bare .ae-stand-tools{" in ln]
    assert rule and "visibility:hidden" in rule[0], rule
    # and every one of those discs is put in that row
    assert "tools.className = 'ae-stand-tools" in src
    for maker in ("_aeStandWalkButton", "_aeStandDriveButton", "_aeStandMotionButton"):
        assert re.search(r"\b%s\(st, tools\);" % maker, src), maker
