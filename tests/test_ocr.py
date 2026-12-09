"""Scanned PDFs (zimi/ocr.py): counted, then read in the background when the setting says so.

Pinned here:
  - the count: a collection with one text PDF and one image-only PDF reports one scan;
  - Ask first / Automatically / Never: nothing is queued or fetched before a yes, Never and ZIMI_OFFLINE never run;
  - the add-on is fetched only after consent (the fetch is stubbed);
  - what the engine reads is found by search, and survives the documents index being rebuilt;
  - search never waits for a reading;
  - one real reading, skipped where no engine is installed.

Run: pytest tests/test_ocr.py -v
"""

import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.server as srv  # noqa: E402
from zimi import addons, docindex, ocr, outbound, p2p, search  # noqa: E402

pymupdf = pytest.importorskip("pymupdf")

NAME = "zimgit-scans"
SCAN_WORDS = "The aquifer below the plain holds the town water"
LISTING = """var DATABASE = [
{'_id': '00000', 'ti': 'Wells', 'dsc': 'Text', 'aut': 'A', 'fp': ['Text.pdf']},
{'_id': '00001', 'ti': 'Pamphlet', 'dsc': 'Pictures only', 'aut': 'B', 'fp': ['Scan.pdf']},
];
"""


def text_pdf():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Chlorination basics for wells.")
    data = doc.tobytes()
    doc.close()
    return data


def scan_pdf(words=SCAN_WORDS):
    """One page that is a picture of ``words``: no text layer."""
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((72, 120), words, fontsize=24)
    pix = page.get_pixmap(dpi=150)
    out = pymupdf.open()
    q = out.new_page(width=page.rect.width, height=page.rect.height)
    q.insert_image(q.rect, pixmap=pix)
    data = out.tobytes()
    src.close()
    out.close()
    return data


class FakeEngine:
    name = "fake"
    lang = "eng"

    def __init__(self, text=SCAN_WORDS, gate=None):
        self.text, self.gate, self.pages = text, gate, 0

    def page_text(self, page):
        if self.gate:
            self.gate.wait(30)
        self.pages += 1
        return self.text


@pytest.fixture
def lib(tmp_path, monkeypatch):
    from conftest_zim import build_fixture_zim

    zdir = tmp_path / "zims"
    zdir.mkdir()
    build_fixture_zim(
        str(zdir / f"{NAME}.zim"),
        {"Scraper": "nautiluszim 1.1.1", "Name": NAME},
        files={"database.js": LISTING.encode(), "files/Text.pdf": text_pdf(), "files/Scan.pdf": scan_pdf()},
    )
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    monkeypatch.delenv("ZIMI_OCR", raising=False)
    monkeypatch.setattr(p2p, "is_offline", lambda: False)
    srv.load_cache(force=True)
    # The reading runs here, not in a child: the child's work, without its start-up.
    monkeypatch.setattr(
        search,
        "_build_index_isolated",
        lambda kind, name, path, build, close, min_entries=None: build(name, path),
    )
    yield NAME
    docindex._builder.wait(120)
    docindex._builder._kept.clear()
    ocr._queue.clear()


def build(name):
    path = srv.get_zim_files()[name]
    docindex.build_docs(name, path)
    docindex._builder.keep(name, path, True)


def hits(name, query):
    return [h["path"] for h in docindex.search(name, query)]


# ── the count ─────────────────────────────────────────────────────────────


def test_the_count_finds_the_pdf_with_no_text(lib):
    assert ocr.counts(lib) is None  # no documents index yet: nothing to say, nothing opened
    build(lib)
    assert ocr.counts(lib) == {"pdfs": 2, "scans": 1, "read": 0, "pending": 1}
    st = ocr.status()
    assert st["scans"] == 1 and st["pending"] == 1
    assert [z["name"] for z in st["zims"]] == [lib]


# ── the setting ───────────────────────────────────────────────────────────


def test_the_default_is_ask_first_and_nothing_runs_unasked(lib, monkeypatch):
    build(lib)
    assert ocr.POLICY.mode() == (outbound.ASK, None)
    fetched = []
    monkeypatch.setattr(addons, "install", lambda key, actor=None: fetched.append(key) or (True, None))
    assert ocr.request([lib]) is False
    ocr.on_docs_ready(lib)
    assert not ocr._queue and fetched == []
    assert ocr.counts(lib)["pending"] == 1


def test_never_and_offline_never_run(lib, monkeypatch):
    build(lib)
    fetched = []
    monkeypatch.setattr(addons, "install", lambda key, actor=None: fetched.append(key) or (True, None))
    monkeypatch.setenv("ZIMI_OCR", "never")
    assert ocr.request([lib], explicit=True) is False
    ocr._run_one(lib, True)
    monkeypatch.setenv("ZIMI_OCR", "auto")
    monkeypatch.setattr(p2p, "is_offline", lambda: True)
    assert ocr.POLICY.mode() == (outbound.NEVER, outbound.LOCKED_OFFLINE)
    assert ocr.request([lib], explicit=True) is False
    ocr._run_one(lib, True)
    assert fetched == [] and ocr.counts(lib)["pending"] == 1


def test_the_add_on_is_fetched_only_after_a_yes(lib, monkeypatch):
    build(lib)
    state = {"have": False, "fetched": []}
    monkeypatch.setattr(addons, "available", lambda key: state["have"])

    def install(key, actor=None):
        state["fetched"].append(key)
        state["have"] = True
        return True, None

    monkeypatch.setattr(addons, "install", install)
    monkeypatch.setattr(ocr, "load_engine", lambda lang="": FakeEngine())
    # Ask first, nobody pressed: not fetched.
    ocr._run_one(lib, False)
    assert state["fetched"] == []
    # An admin pressed Read now: that is the yes.
    ocr._run_one(lib, True)
    assert state["fetched"] == [ocr.ADDON]
    assert ocr.counts(lib)["pending"] == 0


def test_automatically_reads_when_the_index_is_ready(lib, monkeypatch):
    build(lib)
    monkeypatch.setenv("ZIMI_OCR", "auto")
    monkeypatch.setattr(addons, "available", lambda key: True)
    monkeypatch.setattr(ocr, "load_engine", lambda lang="": FakeEngine())
    ocr.on_docs_ready(lib)
    deadline = time.time() + 20
    while time.time() < deadline and ocr.counts(lib)["pending"]:
        time.sleep(0.05)
    assert ocr.counts(lib)["pending"] == 0
    assert hits(lib, "aquifer") == ["files/Scan.pdf"]


def test_the_add_on_is_refused_where_the_add_ons_setting_is_never(lib, monkeypatch):
    build(lib)
    monkeypatch.setenv("ZIMI_ADDONS", "never")
    monkeypatch.setattr(addons, "available", lambda key: False)
    assert addons.install(ocr.ADDON) == (False, "never")
    ocr._run_one(lib, True)
    assert ocr.counts(lib)["pending"] == 1 and ocr._worker["error"] == "engine"


# ── what it reads ─────────────────────────────────────────────────────────


def test_what_the_engine_read_is_found_and_survives_a_rebuild(lib, monkeypatch):
    build(lib)
    assert hits(lib, "aquifer") == []
    engine = FakeEngine()
    assert ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine) == 1
    assert engine.pages == 1
    assert hits(lib, "aquifer") == ["files/Scan.pdf"]
    assert hits(lib, "chlorination") == ["files/Text.pdf"]  # the text layer's PDF is untouched
    c = ocr.counts(lib)
    assert c["read"] == 1 and c["pending"] == 0 and c["scans"] == 0
    # The documents index is rebuilt (a new version of it): the reading is not lost, and not paid twice.
    build(lib)
    assert hits(lib, "aquifer") == ["files/Scan.pdf"]
    assert ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine) == 0 and engine.pages == 1


def _unset_body(name, path):
    """The documents index without the text of ``path``, its full-text entry kept in step: as if the run had
    stopped after the sidecar took the text and before the index did."""
    import sqlite3

    docs = sqlite3.connect(ocr._docs_db(name))
    with docs:
        rowid, ti, dsc, aut, body = docs.execute(
            "SELECT rowid, title, description, author, body FROM docs WHERE path = ?", (path,)
        ).fetchone()
        docs.execute(
            "INSERT INTO docs_fts(docs_fts, rowid, title, description, author, body) VALUES('delete', ?, ?, ?, ?, ?)",
            (rowid, ti, dsc, aut, body),
        )
        docs.execute("UPDATE docs SET body = '' WHERE rowid = ?", (rowid,))
        docs.execute(
            "INSERT INTO docs_fts(rowid, title, description, author, body) VALUES(?, ?, ?, ?, '')", (rowid, ti, dsc, aut)
        )
    docs.close()


def test_text_the_index_never_took_is_put_back_without_reading_again(lib):
    build(lib)
    engine = FakeEngine()
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    _unset_body(lib, "files/Scan.pdf")
    assert hits(lib, "aquifer") == []
    assert ocr.counts(lib)["pending"] == 1, "the repair is work left"
    assert ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine) == 1
    assert engine.pages == 1, "put back from the sidecar, not read again"
    assert hits(lib, "aquifer") == ["files/Scan.pdf"] and ocr.counts(lib)["pending"] == 0


def test_a_changed_pdf_is_read_again(lib):
    import sqlite3

    build(lib)
    engine = FakeEngine()
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    side = sqlite3.connect(ocr._sidecar_path(lib))
    with side:
        side.execute("UPDATE ocr SET size = size + 1")  # what was read was another file at this path
    side.close()
    build(lib)  # the rebuild does not take text read from another file
    assert hits(lib, "aquifer") == []
    assert ocr.counts(lib)["pending"] == 1
    assert ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine) == 1
    assert engine.pages == 2 and hits(lib, "aquifer") == ["files/Scan.pdf"]


def test_a_scan_with_no_words_is_not_tried_again(lib):
    build(lib)
    engine = FakeEngine(text="")
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    assert ocr.counts(lib)["pending"] == 0 and ocr.counts(lib)["scans"] == 1
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    assert engine.pages == 1


def test_a_scan_the_engine_cannot_read_is_not_tried_again(lib):
    class Failing(FakeEngine):
        def page_text(self, page):
            self.pages += 1
            raise RuntimeError("engine crash")

    build(lib)
    engine = Failing()
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    assert engine.pages == 1
    assert ocr.counts(lib)["pending"] == 0
    ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine)
    assert engine.pages == 1


def test_a_run_without_an_engine_says_so(lib, monkeypatch):
    build(lib)
    monkeypatch.setattr(ocr, "load_engine", lambda lang="": None)
    with pytest.raises(RuntimeError):
        ocr.run_zim(lib, srv.get_zim_files()[lib])


# ── the primary path ──────────────────────────────────────────────────────


def test_search_does_not_wait_for_a_reading(lib, monkeypatch):
    build(lib)
    gate = threading.Event()
    monkeypatch.setenv("ZIMI_OCR", "auto")
    monkeypatch.setattr(addons, "available", lambda key: True)
    monkeypatch.setattr(ocr, "load_engine", lambda lang="": FakeEngine(gate=gate))
    ocr.on_docs_ready(lib)
    deadline = time.time() + 10
    while time.time() < deadline and ocr._worker["current"] != lib:
        time.sleep(0.01)
    assert ocr._worker["current"] == lib  # the reading is under way, held inside the engine
    t0 = time.time()
    assert hits(lib, "chlorination") == ["files/Text.pdf"]
    assert docindex.ready(lib)
    assert time.time() - t0 < 1.0
    gate.set()
    deadline = time.time() + 20
    while time.time() < deadline and ocr._worker["running"]:
        time.sleep(0.02)
    assert hits(lib, "aquifer") == ["files/Scan.pdf"]


# ── the real engine ───────────────────────────────────────────────────────


def test_a_real_engine_reads_a_real_scan(lib):
    engine = ocr.load_engine()
    if engine is None:
        pytest.skip("no OCR engine on this machine (Tesseract, or the ocr add-on)")
    build(lib)
    assert ocr.run_zim(lib, srv.get_zim_files()[lib], engine=engine) == 1
    assert hits(lib, "aquifer") == ["files/Scan.pdf"]


# ── the language ──────────────────────────────────────────────────────────


class _Tess:
    """PyMuPDF as far as the engine choice uses it: a tessdata folder."""

    def __init__(self, folder):
        self._folder = folder

    def get_tessdata(self):
        return str(self._folder)


def _host_with(monkeypatch, tmp_path, *packs):
    folder = tmp_path / "tessdata"
    folder.mkdir(exist_ok=True)
    for pack in packs:
        (folder / (pack + ".traineddata")).write_bytes(b"x")
    monkeypatch.setattr(ocr, "_pymupdf_with_tessdata", lambda: _Tess(folder))
    monkeypatch.setattr(addons, "activate", lambda: None)


class _StubRapid:
    name = "rapidocr"
    made = []

    def __init__(self, script=None):
        self.script, self.lang = script, script or "default"
        _StubRapid.made.append(script)


def _no_host(monkeypatch):
    monkeypatch.setattr(ocr, "_pymupdf_with_tessdata", lambda: None)
    monkeypatch.setattr(addons, "activate", lambda: None)


@pytest.mark.parametrize(
    "lang, packs, want",
    [
        ("ru", ("eng", "rus"), "rus+eng"),  # the pack for the ZIM's language, English beside it
        ("ru", ("rus",), "rus"),
        ("fr", ("eng", "fra"), "fra+eng"),
        ("en", ("eng",), "eng"),
        ("", ("eng",), "eng"),  # a ZIM that names no language
        ("xx", ("eng",), "eng"),  # a language nothing is known for
    ],
)
def test_tesseract_reads_with_the_language_pack_of_the_zim(monkeypatch, tmp_path, lang, packs, want):
    _host_with(monkeypatch, tmp_path, *packs)
    engine = ocr.load_engine(lang)
    assert engine.name == "tesseract" and engine.lang == want


def test_a_missing_pack_hands_the_zim_to_the_script_recognizer(monkeypatch, tmp_path):
    _host_with(monkeypatch, tmp_path, "eng")
    monkeypatch.setattr(ocr, "_Rapid", _StubRapid)
    _StubRapid.made.clear()
    for lang, script in (("ru", "cyrillic"), ("uk", "cyrillic"), ("ar", "arabic"), ("fa", "arabic"), ("hi", "devanagari"), ("fr", None)):
        engine = ocr.load_engine(lang)
        assert engine.name == "rapidocr" and engine.script == script, lang
    assert _StubRapid.made == ["cyrillic", "cyrillic", "arabic", "arabic", "devanagari", None]


def test_with_no_pack_and_no_add_on_the_zim_is_read_in_english(monkeypatch, tmp_path):
    _host_with(monkeypatch, tmp_path, "eng")

    def broken(script=None):
        raise ImportError("no rapidocr")

    monkeypatch.setattr(ocr, "_Rapid", broken)
    engine = ocr.load_engine("ru")
    assert engine.name == "tesseract" and engine.lang == "eng"


def test_without_a_host_tesseract_the_add_on_reads_every_language(monkeypatch):
    _no_host(monkeypatch)
    monkeypatch.setattr(ocr, "_Rapid", _StubRapid)
    assert ocr.load_engine("ar").script == "arabic"
    assert ocr.load_engine("de").script is None
    assert ocr.load_engine("").script is None


def test_the_script_recognizer_is_used_only_when_its_file_was_fetched(monkeypatch, tmp_path):
    monkeypatch.setenv("ZIMI_OCR_MODELS", str(tmp_path))
    assert ocr._model_file("cyrillic") is None and ocr._model_file(None) is None
    (tmp_path / addons.OCR_MODELS["cyrillic"][0]).write_bytes(b"onnx")
    assert ocr._model_file("cyrillic") == str(tmp_path / "cyrillic.onnx")
    assert ocr._model_file("arabic") is None


def test_every_script_the_languages_name_has_a_pinned_recognizer():
    assert set(ocr.SCRIPTS.values()) <= set(addons.OCR_MODELS)
    for name, pin in addons.OCR_MODELS.values():
        url, sha, size = pin
        assert name.endswith(".onnx") and url.startswith("https://") and len(sha) == 64 and size > 0
    # The recognizers are part of the add-on's one install, under its one yes.
    assert sum(isinstance(p, addons.Plain) for p in addons.BY_KEY["ocr"].parts) == len(addons.OCR_MODELS)


def test_the_zims_language_is_the_librarys_record_else_its_own_metadata(monkeypatch):
    monkeypatch.setattr(srv, "zim_record", lambda name: {"language": "rus,eng"} if name == "ru" else None)
    assert ocr.zim_language("ru") == "ru"

    class Archive:
        def get_metadata(self, key):
            assert key == "Language"
            return b"ara"

    assert ocr.zim_language("other", Archive()) == "ar"
    assert ocr.zim_language("other") == ""


def test_each_pdf_keeps_the_language_that_read_it(lib, monkeypatch):
    build(lib)
    asked = []

    class Russian(FakeEngine):
        lang = "rus+eng"

    def load(lang=""):
        asked.append(lang)
        return Russian()

    monkeypatch.setattr(addons, "available", lambda key: True)
    monkeypatch.setattr(ocr, "zim_language", lambda name, archive=None: "ru")
    monkeypatch.setattr(ocr, "load_engine", load)
    ocr._run_one(lib, True)
    assert asked == ["ru"]
    assert ocr.languages(lib) == {"files/Scan.pdf": "rus+eng"}


def test_a_sidecar_from_before_languages_gains_the_column(tmp_path):
    import sqlite3

    path = str(tmp_path / "old.ocr.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE ocr (path TEXT PRIMARY KEY, size INTEGER, text TEXT, pages INTEGER, engine TEXT)")
    conn.execute("INSERT INTO ocr VALUES ('a.pdf', 1, 'words', 1, 'tesseract')")
    conn.commit()
    conn.close()
    conn = ocr._connect(path, create=True)
    try:
        assert conn.execute("SELECT path, lang FROM ocr").fetchall() == [("a.pdf", None)]
    finally:
        conn.close()
