"""The scanned-PDF line reads right for one PDF and for several, in every language, and Offline readiness holds its place while the list is read."""

import json
import os

STATIC = os.path.join(os.path.dirname(__file__), "..", "zimi", "static")


def _read(*parts):
    with open(os.path.join(STATIC, *parts), encoding="utf-8") as f:
        return f.read()


def test_every_language_has_the_one_and_the_other_form():
    for name in sorted(os.listdir(os.path.join(STATIC, "i18n"))):
        if not name.endswith(".json"):
            continue
        data = json.loads(_read("i18n", name))
        assert "ocr_summary" not in data, name
        assert "{n}" in data["ocr_summary_one"] and "{n}" in data["ocr_summary_other"], name


def test_english_one_pdf_is_singular():
    data = json.loads(_read("i18n", "en.json"))
    assert data["ocr_summary_one"] == "{n} scanned PDF has no searchable text"
    assert data["ocr_summary_other"] == "{n} scanned PDFs have no searchable text"


def test_manage_picks_the_form_by_count():
    assert "tPlural('ocr_summary', o.scans)" in _read("manage.js")


def test_offline_readiness_paints_a_placeholder_before_the_list_arrives():
    js = _read("manage.js")
    body = js[js.index("async function _renderOfflineReady"):]
    assert body.index("_loadingHtml()") < body.index("await _offlineFetch()")
