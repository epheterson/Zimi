"""Shared by the modules that build on highlights live: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FILLER = [
    "Keepers trimmed the wick at dusk and wound the clockwork that turned the lens %d.",
    "Ships counted the flashes, %d of them, to know which headland lay ahead.",
    "The tower was whitewashed each spring, and the gallery rail was painted %d times.",
]


def _article(newer=False):
    """A mwoffliner-shaped article. The newer build adds text before the
    passages, re-spaces and re-cases one and drops another."""
    fill = "".join(
        "<p>%s</p>" % (FILLER[i % 3] % i) for i in range(40 if not newer else 46)
    )
    storm = (
        "When the storm came in 1881 the old lighthouse lost its lamp, and the keeper wrote it down."
        if not newer
        else "When the Storm came in\n   1881 THE OLD\n LIGHTHOUSE lost its lamp, and the keeper wrote it down."
    )
    oil = (
        "<p>Lamp oil was carried up two hundred steps every evening.</p>"
        if not newer
        else ""
    )
    extra = (
        "<p>Etymology: from the Greek pharos, the island of the first great light.</p>"
        "<p>The old lighthouse was painted white in 1920.</p>"
        if newer
        else ""
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Lighthouse</title></head><body>"
        '<h1 id="firstHeading">Lighthouse</h1>'
        '<div id="mw-content-text"><div class="mw-parser-output">'
        + extra
        + "<p>A lighthouse is a tower that guides ships. The old lighthouse stood on the northern cape for two centuries.</p>"
        "<p>Sailors in the fog trusted the old lighthouse to take them past the reef.</p>"
        "<p>"
        + storm
        + "</p>"
        + oil
        + '<h2 id="History">History</h2>'
        + fill
        + "</div></div></body></html>"
    ).encode()


ARABIC = (
    '<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1"><title>منارة</title></head><body>'
    '<h1 id="firstHeading">منارة</h1><div id="mw-content-text"><div class="mw-parser-output">'
    "<p>كانت المنارة القديمة على الرأس الشمالي مدة قرنين.</p>"
    "<p>ثم هدمت العاصفة المنارة القديمة في الشتاء، وكتب الحارس ذلك في دفتره.</p>"
    "<p>وبنى الناس المنارة القديمة من جديد بالحجر الأبيض.</p>"
    + "".join("<p>كان الحارس يشعل المصباح كل مساء رقم %d.</p>" % i for i in range(30))
    + "</div></div></body></html>"
).encode()


def _build(path, entries, meta):
    from conftest_zim import _MediaItem
    from libzim.writer import Creator, Hint

    class _Page(_MediaItem):
        def get_title(self):
            return self._t

        def get_hints(self):
            return {Hint.FRONT_ARTICLE: True}

    with Creator(path).config_indexing(False, "eng") as cr:
        cr.set_mainpath(next(iter(entries)))
        for p, (mime, blob, title) in entries.items():
            it = _Page(p, mime, blob)
            it._t = title
            cr.add_item(it)
        for k, v in meta.items():
            cr.add_metadata(k, v)


def _wiki(path, newer=False):
    _build(
        path,
        {
            "A/Lighthouse": ("text/html", _article(newer), "Lighthouse"),
            "A/Plain": ("text/html", _article(), "Plain"),
            "A/Manara": ("text/html", ARABIC, "منارة"),
        },
        {
            "Title": "Lights",
            "Language": "eng",
            "Description": "lights",
            "Date": "2026-01-01",
        },
    )
