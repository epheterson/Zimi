"""Scanned PDFs, read in the background so search can find their words.

A PDF that is a stack of page pictures has no text layer: the documents index
(docindex.py) holds its title and nothing of what it says. Two steps:

* ``counts``: how many of a collection's PDFs have no text, read from the
  documents index that already holds each PDF's page count and text (a
  sqlite lookup, no PDF opened).
* The reading itself, set by "Read scanned PDFs": Ask first (only when an
  admin asks), Automatically, Never. It runs in a child process at idle
  priority, one PDF collection at a time, through the same gate as every other
  background build (memory floor, one at a time). The text goes into the
  documents index beside the ZIM and into ``<data dir>/docs/<name>.ocr.db``,
  which the next rebuild of that index reads back, so a ZIM is never written
  to and a rebuild never costs the reading again. Search only ever reads the
  index; it never waits for any of this.

The engine. A Tesseract the machine already has (through PyMuPDF's own OCR
support; Tesseract is Apache-2.0) is used when there is one; it costs
nothing to fetch. Otherwise the ``ocr`` add-on fetches
RapidOCR (Apache-2.0) with onnxruntime (MIT): PP-OCR models as ONNX files,
CPU only, about 0.5 s a page, the models carried inside the wheel (about 16 MB)
so nothing is fetched after the install. About 120 MB in all.

The language. The recognizer follows the ZIM's language: Tesseract reads with that language's pack when the machine
has it (English beside it), and RapidOCR reads Cyrillic, Arabic and Devanagari with the recognizer for that script,
fetched with the add-on under the same yes; its own models read Chinese, English and the Latin-script languages.
Anything else falls back to English. Which language read each PDF is kept in the sidecar's ``lang`` column. The runner-up,
PaddleOCR proper, needs the 500 MB PaddlePaddle runtime; Tesseract as an add-on
has no pip wheel to pin on every platform. The add-on is fetched only once the
setting has said yes (Automatically, or an admin pressing Read now under Ask
first), and never under ZIMI_OFFLINE or Never.
"""

import logging
import os
import sqlite3
import threading
import time

from zimi import outbound
from zimi import server as _srv
from zimi.safety import loggable

log = logging.getLogger("zimi")

ENV = "ZIMI_OCR"
PREFS_KEY = "ocr"
POLICY = outbound.FetchPolicy(ENV, PREFS_KEY, outbound.ASK, "Scanned PDFs")
ADDON = "ocr"

# Bounds of one PDF's reading and of one collection's. A 3,000 page scan is
# searchable by its first pages and its title; the run never waits on one.
MAX_OCR_PAGES = 60
MAX_OCR_SECONDS = 4 * 3600
OCR_DPI = 200
# How long a run waits for the add-on's own install before giving up on it.
INSTALL_WAIT_S = 3600
_POLL_S = 2

_SIDECAR_COLUMNS = "path TEXT PRIMARY KEY, size INTEGER, text TEXT, pages INTEGER, engine TEXT, lang TEXT"

#: A ZIM's language (the two-letter code) -> Tesseract's pack name. A language not here reads as English.
TESSERACT_PACKS = {
    "en": "eng", "fr": "fra", "de": "deu", "es": "spa", "pt": "por", "it": "ita", "nl": "nld", "pl": "pol", "sv": "swe",
    "da": "dan", "no": "nor", "nb": "nor", "fi": "fin", "cs": "ces", "sk": "slk", "sl": "slv", "hr": "hrv", "tr": "tur",
    "ro": "ron", "hu": "hun", "el": "ell", "he": "heb", "ca": "cat", "la": "lat", "id": "ind", "ms": "msa", "vi": "vie",
    "ru": "rus", "uk": "ukr", "bg": "bul", "be": "bel", "sr": "srp", "mk": "mkd", "kk": "kaz", "ky": "kir", "mn": "mon",
    "ar": "ara", "fa": "fas", "ur": "urd", "hi": "hin", "mr": "mar", "ne": "nep", "sa": "san",
    "zh": "chi_sim", "ja": "jpn", "ko": "kor", "th": "tha",
}
#: A ZIM's language -> the RapidOCR recognizer for its script (a key of addons.OCR_MODELS). The others are read by the
#: wheel's own models.
SCRIPTS = {
    **dict.fromkeys(("ru", "uk", "bg", "be", "sr", "mk", "kk", "ky", "mn", "tg"), "cyrillic"),
    **dict.fromkeys(("ar", "fa", "ur", "ps", "ug", "sd"), "arabic"),
    **dict.fromkeys(("hi", "mr", "ne", "sa"), "devanagari"),
}
DEFAULT_LANG = "eng"


# ── the counts ────────────────────────────────────────────────────────────


def _docs_db(name):
    from zimi import docindex

    return docindex._builder.path(name)


def _sidecar_path(name):
    return os.path.join(_srv.ZIMI_DATA_DIR, "docs", f"{name}.ocr.db")


def _connect(path, create=False):
    if not create and not os.path.exists(path):
        return None
    conn = sqlite3.connect(path, timeout=30)
    if create:
        conn.execute(f"CREATE TABLE IF NOT EXISTS ocr ({_SIDECAR_COLUMNS})")
        if "lang" not in {r[1] for r in conn.execute("PRAGMA table_info(ocr)")}:  # a sidecar from before languages
            conn.execute("ALTER TABLE ocr ADD COLUMN lang TEXT")
    return conn


def _sidecar_query(name, read, default):
    """``read(conn)`` over collection ``name``'s sidecar, or ``default`` when
    there is none yet or sqlite fails."""
    conn = _connect(_sidecar_path(name))
    if conn is None:
        return default
    try:
        return read(conn)
    except sqlite3.Error:
        return default
    finally:
        conn.close()


def _sidecar_rows(name):
    """{path: (size, has_text)} of what was read already."""
    return _sidecar_query(
        name,
        lambda c: {p: (s, bool(t)) for p, s, t in c.execute("SELECT path, size, text FROM ocr")},
        {},
    )


def counts(name):
    """``{"pdfs", "scans", "read", "pending"}`` for a collection's documents
    index: PDFs read, those with no text layer on any page read (scans),
    those a reading gave text, and scans not yet tried. None when the
    ZIM has no documents index yet. Never opens a PDF or the ZIM."""
    conn = _connect(_docs_db(name))
    if conn is None:
        return None
    try:
        pdfs = conn.execute("SELECT COUNT(*) FROM docs WHERE pages > 0").fetchone()[0]
        blank = {p for (p,) in conn.execute("SELECT path FROM docs WHERE pages > 0 AND body = ''")}
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    done = _sidecar_rows(name)
    read = sum(1 for _s, has in done.values() if has)
    pending = len(_pending(blank, done))
    return {"pdfs": pdfs, "scans": len(blank), "read": read, "pending": pending}


def _pending(blank, done):
    """The blank PDFs with work left: never tried, or read to text the index does not hold (the
    index was rebuilt for a changed file, or stopped before it took the text). A try that gave
    no text stays done."""
    return [p for p in blank if p not in done or done[p][1]]


def languages(name):
    """{path: language} of what was read: Tesseract's pack name ("rus+eng"), or the RapidOCR script ("cyrillic",
    "default" for the wheel's own models); "" for a reading from before languages were kept."""
    return _sidecar_query(
        name, lambda c: {p: lang or "" for p, lang in c.execute("SELECT path, lang FROM ocr")}, {}
    )


def zim_language(name, archive=None):
    """The two-letter code of ZIM ``name``'s first language: the library's record, else the archive's own metadata;
    "" when neither says."""
    code = _srv.zim_lang1(_srv.zim_record(name))
    if not code and archive is not None:
        try:
            raw = archive.get_metadata("Language")
            code = _srv.zim_lang1({"language": bytes(raw).decode("utf-8", "replace").strip()})
        except Exception:
            code = ""
    return code.lower()


def stored_text(name, path, size):
    """What an earlier reading made of ``path`` (the same file: same size),
    for the documents index to carry through its own rebuild; "" when none."""
    got = _sidecar_rows_text(name, path)
    return got[1] if got and got[0] == size else ""


def _sidecar_rows_text(name, path):
    return _sidecar_query(
        name, lambda c: c.execute("SELECT size, text FROM ocr WHERE path = ?", (path,)).fetchone(), None
    )


# ── the engines ───────────────────────────────────────────────────────────


def _pack_present(m, pack):
    try:
        return os.path.exists(os.path.join(m.get_tessdata(), pack + ".traineddata"))
    except Exception:
        return False


class _Tesseract:
    """The Tesseract the host has, through PyMuPDF, reading ``lang`` (a pack name, or packs joined by +)."""

    name = "tesseract"

    def __init__(self, pymupdf, lang=DEFAULT_LANG):
        self._m = pymupdf
        self.lang = lang

    def page_text(self, page):
        tp = page.get_textpage_ocr(language=self.lang, dpi=OCR_DPI, full=True)
        return page.get_text(textpage=tp)


class _Rapid:
    """RapidOCR over onnxruntime, from the ``ocr`` add-on, with the recognizer for ``script`` when its file is there
    (else the wheel's own models, which is what ``lang`` says)."""

    name = "rapidocr"

    def __init__(self, script=None):
        from rapidocr import RapidOCR

        params, self.lang = {}, "default"
        model = _model_file(script)
        if model:
            from rapidocr.utils.typings import LangRec, ModelType, OCRVersion

            params = {
                "Rec.model_path": model,
                "Rec.lang_type": LangRec(script),
                "Rec.ocr_version": OCRVersion.PPOCRV5,
                "Rec.model_type": ModelType.MOBILE,
            }
            self.lang = script
        self._engine = RapidOCR(params=params) if params else RapidOCR()

    def page_text(self, page):
        png = page.get_pixmap(dpi=OCR_DPI).tobytes("png")
        res = self._engine(png)
        return " ".join(getattr(res, "txts", None) or ())


def _model_file(script):
    """The path of the recognizer fetched for ``script`` with the add-on, or None (no script, or not fetched)."""
    from zimi import addons

    if script not in addons.OCR_MODELS:
        return None
    folder = os.environ.get("ZIMI_OCR_MODELS", "")
    if not folder:
        return None  # not activated: a bare file name would be looked up in the working directory
    path = os.path.join(folder, addons.OCR_MODELS[script][0])
    return path if os.path.isfile(path) else None


def _pymupdf_with_tessdata():
    """PyMuPDF when a Tesseract it can use is on this machine, else None."""
    from zimi import docindex

    try:
        m = docindex._pymupdf()
        return m if m is not None and m.get_tessdata() else None
    except Exception:
        return None


def _tesseract(lang=""):
    """A working Tesseract through PyMuPDF, or None. With ``lang`` (a ZIM's), None too when the machine has no pack for
    it, so the caller can look for a better engine; English beside it when that pack is there."""
    m = _pymupdf_with_tessdata()
    if m is None:
        return None
    pack = TESSERACT_PACKS.get(lang, DEFAULT_LANG)
    if not _pack_present(m, pack):
        return _Tesseract(m) if pack == DEFAULT_LANG or not lang else None
    if pack != DEFAULT_LANG and _pack_present(m, DEFAULT_LANG):
        pack += "+" + DEFAULT_LANG
    return _Tesseract(m, pack)


def load_engine(lang=""):
    """The engine to read with now, or None, for a ZIM whose language is ``lang`` (two letters, "" when unknown): a
    host Tesseract with that language's pack; else the add-on's RapidOCR with the recognizer for its script; else a
    host Tesseract reading English. Loads from what is on this machine; fetches nothing."""
    from zimi import addons

    addons.activate()
    t = _tesseract(lang)
    if t is not None:
        return t
    try:
        return _Rapid(SCRIPTS.get(lang))
    except Exception as e:
        log.debug("OCR engine: %s", loggable(e))
    m = _pymupdf_with_tessdata()
    return _Tesseract(m) if m is not None else None


def check_addon(_root):
    """The add-on's proof it works: its modules import and the engine loads."""
    import importlib

    importlib.invalidate_caches()
    importlib.import_module("rapidocr")
    importlib.import_module("onnxruntime")
    _Rapid()


def engine_ready():
    """Whether an engine could be loaded now, and which, without loading its model."""
    from zimi import addons

    if _pymupdf_with_tessdata() is not None:
        return {"ready": True, "engine": "tesseract"}
    return {"ready": addons.installed(ADDON), "engine": "rapidocr"}


# ── the reading ───────────────────────────────────────────────────────────


def _store(docs, side, path, size, text, pages, engine, lang=""):
    """One PDF's reading into the sidecar and the documents index: the index
    row's body and its full-text entry, in one short transaction each so a
    search in between waits for a moment at most."""
    with side:
        side.execute(
            "INSERT OR REPLACE INTO ocr (path, size, text, pages, engine, lang) VALUES (?, ?, ?, ?, ?, ?)",
            (path, size, text, pages, engine, lang),
        )
    if text:
        _replay(docs, path, text)


def _replay(docs, path, text):
    """``text`` as the documents index's body of ``path``, and its full-text entry."""
    row = docs.execute(
        "SELECT rowid, title, description, author, body FROM docs WHERE path = ?", (path,)
    ).fetchone()
    if row is None:
        return
    rowid, title, dsc, aut, old = row
    with docs:
        docs.execute(
            "INSERT INTO docs_fts(docs_fts, rowid, title, description, author, body) VALUES('delete', ?, ?, ?, ?, ?)",
            (rowid, title, dsc, aut, old),
        )
        docs.execute("UPDATE docs SET body = ? WHERE rowid = ?", (text, rowid))
        docs.execute(
            "INSERT INTO docs_fts(rowid, title, description, author, body) VALUES(?, ?, ?, ?, ?)",
            (rowid, title, dsc, aut, text),
        )


def read_pdf(engine, pdf_bytes, max_pages=MAX_OCR_PAGES):
    """``(text, pages_read)`` of a scanned PDF through ``engine``: the pages
    in order, whitespace collapsed."""
    import re

    from zimi import docindex

    m = docindex._pymupdf()
    doc = m.open(stream=pdf_bytes, filetype="pdf")
    parts = []
    try:
        n = min(doc.page_count, max_pages)
        for i in range(n):
            got = engine.page_text(doc[i])
            if got and got.strip():
                parts.append(got)
    finally:
        doc.close()
    return re.sub(r"\s+", " ", " ".join(parts)).strip(), n


def run_zim(zim_name, zim_path, engine=None):
    """Read every scanned PDF of a collection not read yet, one at a time.
    Opens an archive of its own (it runs in a child process, at idle
    priority: search._build_index_child_main). Returns how many it read."""
    from zimi import addons, docindex

    addons.activate()
    conn = _connect(_docs_db(zim_name))
    if conn is None:
        return 0
    try:
        blank = [p for (p,) in conn.execute("SELECT path FROM docs WHERE pages > 0 AND body = '' ORDER BY path")]
    finally:
        conn.close()
    done = _sidecar_rows(zim_name)
    todo = _pending(blank, done)
    if not todo:
        return 0
    archive = _srv.open_archive(zim_path)
    engine = engine or load_engine(zim_language(zim_name, archive))
    if engine is None:
        raise RuntimeError("no OCR engine on this machine")
    docs = sqlite3.connect(_docs_db(zim_name), timeout=30)
    side = _connect(_sidecar_path(zim_name), create=True)
    deadline = time.time() + MAX_OCR_SECONDS
    read = 0
    try:
        for path in todo:
            if time.time() > deadline:
                break
            try:
                item = archive.get_entry_by_path(path).get_item()
                size = item.size
                if size > docindex.MAX_PDF_BYTES:
                    _store(docs, side, path, size, "", 0, engine.name, engine.lang)
                    continue
                cached = stored_text(zim_name, path, size) if path in done else ""
                if cached:  # the same file, read before: put its text back, no reading
                    _replay(docs, path, cached)
                    read += 1
                    continue
                text, pages = read_pdf(engine, bytes(item.content))
            except Exception as e:  # one bad PDF costs its text, not the run
                log.debug("OCR of %s/%s: %s", loggable(zim_name), loggable(path), e)
                # Tried: a PDF the engine cannot read is not read again on every run.
                try:
                    _store(docs, side, path, 0, "", 0, engine.name, engine.lang)
                except Exception as e2:
                    log.debug("OCR of %s/%s: not recorded: %s", loggable(zim_name), loggable(path), e2)
                continue
            _store(docs, side, path, size, text, pages, engine.name, engine.lang)
            read += 1
    finally:
        docs.close()
        side.close()
    return read


# ── when it runs ──────────────────────────────────────────────────────────

_lock = threading.Lock()
_queue = {}  # ZIM name -> whether an admin asked for it by hand
_worker = {"running": False, "current": None, "error": None}


def _wait_for_install():
    from zimi import addons

    deadline = time.time() + INSTALL_WAIT_S
    while time.time() < deadline:
        if addons.available(ADDON):
            return True
        st = addons.status()
        row = next((a for a in st["addons"] if a["key"] == ADDON), {})
        prog = row.get("progress") or {}
        if not prog.get("active") and prog.get("error"):
            return False
        time.sleep(_POLL_S)
    return False


def ensure_engine():
    """True when an engine is on this machine, fetching the add-on if it is
    not. The caller has the setting's yes: Automatically, or an admin's
    press. The add-ons' own Never and ZIMI_OFFLINE still refuse it."""
    from zimi import addons

    if addons.available(ADDON):
        return True
    if POLICY.mode()[0] == outbound.NEVER:
        return False
    ok, err = addons.install(ADDON)
    if not ok and err != "busy":
        return False
    return _wait_for_install()


def _allowed(explicit):
    """Whether the setting lets a reading start: never under Never, and under
    Ask first only on an ``explicit`` request (an admin's press)."""
    mode, _locked = POLICY.mode()
    return not (mode == outbound.NEVER or (mode == outbound.ASK and not explicit))


def _run_one(name, explicit):
    """One collection, through the background gate. The gate is the one every
    other build uses: memory floor first, one build at a time, a child at the
    lowest CPU and disk priority."""
    from zimi.search import (
        _background_end,
        _background_fail,
        _background_ok,
        _background_start,
        _background_step,
        _build_index_isolated,
    )

    if not _allowed(explicit):
        return
    path =_srv.get_zim_files().get(name)
    c = counts(name) if path else None
    if not c or not c["pending"]:
        return
    if not ensure_engine():
        _worker["error"] = "engine"
        _background_fail("ocr", name)
        return
    _worker["error"] = None
    _background_start("ocr")
    _background_step("ocr", name)
    try:
        _build_index_isolated("ocr", name, path, run_zim, _docs_changed, min_entries=0)
        _background_ok("ocr", name)
    except Exception as e:
        _background_fail("ocr", name)
        _worker["error"] = "failed"
        log.warning("Scanned PDFs: %s failed: %s", loggable(name), loggable(e))
    finally:
        _background_end("ocr")
    _docs_changed(name)


def _docs_changed(_name):
    """What was read changes what a search finds: answers kept before it lacked it."""
    try:
        from zimi import docindex

        docindex._forget_answers()
    except Exception as e:
        log.debug("OCR: %s", loggable(e))


def _drain():
    while True:
        with _lock:
            if not _queue:
                _worker["running"] = False
                _worker["current"] = None
                return
            name = next(iter(_queue))
            explicit = _queue.pop(name)
            _worker["current"] = name
        try:
            _run_one(name, explicit)
        except Exception as e:
            log.warning("Scanned PDFs: %s: %s", loggable(name), loggable(e))


def request(names, explicit=False):
    """Queue collections for reading and return at once; a background thread
    does it, one after another. Under Never nothing is queued; under Ask
    first only an ``explicit`` request (an admin's press) is."""
    if not _allowed(explicit):
        return False
    with _lock:
        for n in names:
            _queue[n] = _queue.get(n, False) or explicit
        if _worker["running"]:
            return True
        _worker["running"] = True
    threading.Thread(target=_drain, name="ocr-background", daemon=True).start()
    return True


def on_docs_ready(name):
    """The documents index of ``name`` was read: under Automatically its
    scans are read next. Returns at once (a thread does the reading)."""
    if POLICY.mode()[0] == outbound.AUTO:
        request([name])


def collections():
    from zimi import docindex

    return [z["name"] for z in list(_srv._zim_list_cache or []) if docindex.is_collection(z) and z.get("name")]


def status():
    """The setting and what it would act on, for Server settings. Reads no
    network and opens no PDF."""
    from zimi import addons

    mode, locked = POLICY.mode()
    rows = []
    for name in collections():
        c = counts(name)
        if c and c["pdfs"]:
            rows.append({"name": name, **c})
    with _lock:
        cur = _worker["current"]
        queued = list(_queue)
    return {
        "mode": mode,
        "locked": locked,
        "choices": list(outbound.MODES),
        "env": ENV,
        "engine": engine_ready(),
        "addon_size": addons.size_of(addons.BY_KEY[ADDON]) if addons.supported() else 0,
        "zims": rows,
        "scans": sum(r["scans"] for r in rows),
        "pending": sum(r["pending"] for r in rows),
        "running": cur,
        "queued": queued,
        "error": _worker["error"],
    }
