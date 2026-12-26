"""A library of fake sources for search_all's full-text pass.

No ZIM is opened: each source is a name, a language and a size, and
``search_zim`` (given here) answers for it. Everything search_all reaches
beyond the full-text pass (titles' exact match, documents, places, did you
mean) answers nothing.
"""

import threading

import zimi.server as server
from zimi import search as _search


class FakeArchive:
    has_fulltext_index = True

    def __init__(self, name):
        self.name = name


def install(monkeypatch, sources, search_zim):
    """``sources``: [(name, language, entries)]. ``search_zim(archive, q,
    limit=10, snippets=True)`` answers for ``archive.name``."""
    names = [s[0] for s in sources]
    locks = {n: threading.Lock() for n in names}
    monkeypatch.setattr(server, "content_zims", lambda: {n: "/x/%s.zim" % n for n in names})
    monkeypatch.setattr(
        server, "_zim_list_cache", [{"name": n, "language": lang, "entries": e} for n, lang, e in sources]
    )
    monkeypatch.setattr(_search, "_get_fts_archive", lambda n: (FakeArchive(n), locks[n]))
    monkeypatch.setattr(_search, "search_zim", search_zim)
    monkeypatch.setattr(_search, "_title_index_exact", lambda n, q: [])
    monkeypatch.setattr(_search, "_with_documents", lambda n, text, lim, results, body: results)
    monkeypatch.setattr(_search, "_search_places", lambda *a, **k: [])
    monkeypatch.setattr(_search, "_maybe_did_you_mean", lambda *a, **k: None)
