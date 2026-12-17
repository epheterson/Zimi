"""Shared by the modules that build on home apps live: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HOME = (
    "() => typeof mode !== 'undefined' && mode === 'home' && !homeScope"
    " && !!document.querySelector('#output .apps-grid')"
)
# file, metadata, (days since it arrived, hours since it was updated or None,
# articles). Askubuntu arrived last; CrashCourse's new build landed an hour ago.
LIBRARY = [
    (
        "ted_en_all_2026-01.zim",
        {"Scraper": "ted2zim 3.0.2", "Name": "ted_en_all", "Title": "All TED videos"},
        (60, None, 5000),
    ),
    (
        "blender_2026-01.zim",
        {
            "Scraper": "youtube2zim 3.4",
            "Name": "blender",
            "Title": "Blender Studio films",
        },
        (55, None, 300),
    ),
    (
        "crashcourse_2026-01.zim",
        {"Scraper": "youtube2zim 3.4", "Name": "crashcourse", "Title": "CrashCourse"},
        (50, 1, 800),
    ),
    (
        "gutenberg_en_all_2026-01.zim",
        {
            "Scraper": "gutenberg2zim 3.0.1",
            "Name": "gutenberg_en_all",
            "Title": "Project Gutenberg Library",
        },
        (40, None, 60000),
    ),
    (
        "askubuntu.com_en_all_2026-01.zim",
        {
            "Scraper": "sotoki 2.2",
            "Name": "askubuntu.com_en_all",
            "Title": "Ask Ubuntu",
        },
        (10, None, 900000),
    ),
    (
        "apod_en_all_2026-01.zim",
        {"Name": "apod_en_all", "Title": "Astronomy Picture of the Day"},
        (30, None, 9000),
    ),
    ("water.zim", {"Title": "Water"}, (70, None, 3)),
]
