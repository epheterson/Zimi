"""Shared by the modules that build on book reader: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
G2Z = "gutenberg2zim-3.0.1"
CHAPTERS = 6
PARAS = 30  # a chapter runs to several pages on a phone


def _page(title, lang, words, rtl_word=None):
    chapters = "".join(
        '<div class="chapter"><a id="ch%d"></a><h2>%s %d</h2>%s</div>'
        % (
            i,
            rtl_word or "CHAPTER",
            i,
            "".join(
                "<p>%s %d.%d %s</p>" % (words, i, j, " ".join([words] * 12))
                for j in range(PARAS)
            ),
        )
        for i in range(1, CHAPTERS + 1)
    )
    contents = "".join(
        '<p><a class="pginternal" href="#ch%d">%s %d</a></p>'
        % (i, rtl_word or "CHAPTER", i)
        for i in range(1, CHAPTERS + 1)
    )
    return (
        '<html lang="%s"><head><meta content="text/html; charset=utf-8" http-equiv="Content-Type"/>\n'
        '<meta content="%s" name="dc.title"/>\n<meta content="Writer, A., 1800-1870" name="dc.creator"/>\n'
        '<link href="http://www.gutenberg.org/ebooks/1" rel="dcterms.isFormatOf"/>\n'
        "<title>%s</title></head><body><div>"
        '<span class="zim_up" style="position: fixed; bottom: 1em; left: 1em;"><a href="#">up</a></span></div>'
        "<h1>%s</h1><p><br/></p><p><br/> <br/></p><h2>By A. Writer</h2><hr/>"
        "<p><b>CONTENTS</b></p>%s%s</body></html>"
        % (lang, title, title, title, contents, chapters)
    ).encode()


def _js(var, rows):
    import json

    return ("var %s = %s;" % (var, json.dumps(rows))).encode()


FILES = {
    "full_by_popularity.js": _js(
        "json_data",
        [
            ["Liber", "A. Writer", "110", 1, "PA"],
            ["Sefer", "A. Writer", "110", 2, "PJ"],
        ],
    ),
    "languages.js": _js(
        "languages_json_data", [["English", "en", 1], ["עברית", "he", 1]]
    ),
    "lang_en_by_title.js": _js("json_data", [["Liber", "", "110", 1, "PA"]]),
    "lang_he_by_title.js": _js("json_data", [["Sefer", "", "110", 2, "PJ"]]),
    "Liber.1": _page("Liber", "en", "reading"),
    "Sefer.2": _page("Sefer", "he", "קריאה", rtl_word="פרק"),
}
