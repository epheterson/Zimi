"""Hand-authored OpenAPI 3.1 description of Zimi's stable agent API.

Served at /openapi.json (unauthenticated, rate-limited). Kept by hand rather
than generated: the stdlib server has no framework to introspect, and a curated
spec documents only the endpoints we commit to keeping stable (see
docs/api-stability.md). `info.version` mirrors the running server VERSION so the
spec never drifts from the build serving it.

The raw-content endpoint is `/w/{zim}/{path}`: it serves an article's original
HTML/asset bytes for the reader, distinct from /read which returns stripped
plain text.
"""

import zimi.server as _srv


def _param(name, schema, required=False, where="query", description=None):
    p = {"name": name, "in": where, "required": required, "schema": schema}
    if description:
        p["description"] = description
    return p


def _error_schema():
    return {
        "type": "object",
        "properties": {"error": {"type": "string"}},
        "required": ["error"],
    }


def _json_response(description, schema):
    return {
        description: {
            "description": description,
            "content": {"application/json": {"schema": schema}},
        }
    }


# Zimipedia is a preview, off unless ZIMI_APPS names it.
_WIKI_PREVIEW = "Zimipedia: answers 404 when the server does not offer it (ZIMI_APPS without wiki)."

# Zimipedia's day: one pick per wiki, and each Wikipedia's dated events.
_WIKI_EVENT = {"type": "object", "properties": {"event_year": {"type": "string"}, "event_text": {"type": "string"}, "path": {"type": "string"}, "title": {"type": "string"}}}
_WIKI_PICKS = {"type": "object", "additionalProperties": {"type": "object", "properties": {
    "zim": {"type": "string"}, "role": {"type": "string", "enum": ["article", "word", "quote", "place", "book", "text", "course", "news", "species"]},
    "path": {"type": "string"}, "title": {"type": "string"}, "lang": {"type": "string"}, "blurb": {"type": "string"},
    "thumbnail": {"type": "string"}, "width": {"type": "integer", "description": "The thumbnail's size in pixels, when it could be read"}, "height": {"type": "integer"},
    "kick": {"type": "string", "description": "A word's part of speech, a quote's author"}}}}
_WIKI_OTD = {"type": "object", "additionalProperties": {"type": "array", "items": _WIKI_EVENT}}
# One book as Bookshelf's endpoints return it.
_BOOK = {"type": "object", "properties": {
    "zim": {"type": "string"}, "id": {"type": "integer"}, "title": {"type": "string"}, "subtitle": {"type": "string"},
    "author": {"type": "string"}, "lang": {"type": "string"}, "shelf": {"type": "string"}, "path": {"type": "string"},
    "cover": {"type": "string"}, "html": {"type": "boolean"}, "born": {"type": "integer"}, "died": {"type": "integer"},
    "era": {"type": "integer"}, "created": {"type": "string"},
}}


def build_openapi():
    """Return the OpenAPI 3.1 document as a plain dict (version from VERSION)."""
    error = _error_schema()

    quote_schema = {
        "type": "object",
        "properties": {
            "zim": {"type": "string"},
            "path": {"type": "string"},
            "title": {"type": "string"},
            "before": {
                "type": "string",
                "description": "The passage up to the sentence, cut at a word with an ellipsis when long",
            },
            "sentence": {"type": "string"},
            "after": {"type": "string"},
            "score": {"type": "number"},
        },
        "required": ["zim", "path", "title", "before", "sentence", "after", "score"],
    }

    chunk_schema = {
        "type": "object",
        "properties": {
            "id": {
                "type": "string",
                "description": "sha256(zim|path|content_rev|seq|size|overlap)[:16]",
            },
            "seq": {"type": "integer"},
            "start": {
                "type": "integer",
                "description": "Char offset into stripped text",
            },
            "end": {"type": "integer"},
            "text": {"type": "string"},
        },
        "required": ["id", "seq", "start", "end", "text"],
    }

    paths = {
        "/search": {
            "get": {
                "summary": "Full-text search across ZIM sources",
                "operationId": "search",
                "parameters": [
                    _param(
                        "q",
                        {"type": "string"},
                        required=True,
                        description='The words. Also: -word leaves out, "exact words" in order, '
                        "a OR b, in:<source> and lang:<code> (negate with -). "
                        "Exclusions and phrases apply to result titles. "
                        'near:<place> or near:"two words" or near:<lat>,<lng>, then an optional '
                        "distance (25km, 10mi; 25 km when none): places on the installed Kiwix "
                        "maps within it, nearest first, in places (each with km), and what was "
                        "measured from in near; the other words must be in a place's name. "
                        'The place may say where: near:"Paris, Texas", near:Springfield, IL, '
                        "near:Paris France.",
                    ),
                    _param(
                        "near_at",
                        {"type": "string"},
                        description="lat,lng: the searcher's own place. Of several places a "
                        "near: names, the nearest to it is taken (else the largest).",
                    ),
                    _param(
                        "zim",
                        {"type": "string"},
                        description="Comma-separated source names",
                    ),
                    _param("collection", {"type": "string"}),
                    _param("lang", {"type": "string"}),
                    _param("limit", {"type": "integer", "default": 5}),
                    _param("fast", {"type": "string", "enum": ["1"]}),
                    _param(
                        "ui",
                        {"type": "string"},
                        description="The reader's language (en, pt-BR). When the query's own words "
                        "show no language, sources in this one rank higher; none are left out.",
                    ),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "results": {
                                    "type": "array",
                                    "items": {"type": "object"},
                                },
                                "by_source": {"type": "object"},
                                "by_language": {"type": "object"},
                                "total": {"type": "integer"},
                                "elapsed": {"type": "number"},
                                "partial": {"type": "boolean"},
                                "detected_language": {
                                    "type": "string",
                                    "description": (
                                        "Language auto-detected from the query, "
                                        "when one could be inferred. Optional."
                                    ),
                                },
                                "did_you_mean": {
                                    "type": "string",
                                    "description": (
                                        "Spelling suggestion, present only when "
                                        "results are sparse and a correction was "
                                        "found. The query's operators (-word, "
                                        "quotes, OR, filters) are kept. Optional."
                                    ),
                                },
                                "near": {
                                    "type": "object",
                                    "description": (
                                        "A near: search's starting place: place, lat, "
                                        "lng, radius_km, unit, found (false when no "
                                        "map names it), others (places of the same "
                                        "name passed over) and by (nearest or "
                                        "largest: how one was picked). Optional."
                                    ),
                                },
                                "places": {
                                    "type": "array",
                                    "description": (
                                        "Places on the installed maps, one group per "
                                        "map (a near: search lists the towns around "
                                        "the starting place, nearest first within "
                                        "each map). Optional."
                                    ),
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "zim": {"type": "string"},
                                            "title": {"type": "string"},
                                            "main_path": {"type": "string"},
                                            "unit": {"type": "string"},
                                            "places": {
                                                "type": "array",
                                                "items": {"type": "object"},
                                            },
                                        },
                                    },
                                },
                                "unsearched": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": (
                                        "The OR alternatives not searched: a query "
                                        "makes at most 8 searches (each alternative "
                                        "is one), and the rest are named here. "
                                        "Optional."
                                    ),
                                },
                                "unfinished": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": (
                                        "Sources the full-text pass stopped "
                                        "waiting for at its deadline: the results "
                                        "are partial and leave them out. Not on "
                                        "fast=1. Optional."
                                    ),
                                },
                                "incomplete": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "zim": {"type": "string"},
                                            "state": {
                                                "type": "string",
                                                "enum": ["building", "titles_only"],
                                            },
                                            "progress": {"type": "integer"},
                                        },
                                    },
                                    "description": (
                                        "Searched sources that may leave the "
                                        "results partial: a title index still "
                                        "building (progress in percent when "
                                        "known), or no full-text index (matches "
                                        "titles only; listed when the search named "
                                        "the source or it answered). Not on "
                                        "fast=1. Optional."
                                    ),
                                },
                            },
                        },
                    ),
                    **_json_response("400", error),
                    **_json_response("404", error),
                },
            }
        },
        "/suggest": {
            "get": {
                "summary": "Title autocomplete",
                "operationId": "suggest",
                "parameters": [
                    _param("q", {"type": "string"}, required=True),
                    _param("zim", {"type": "string"}),
                    _param("collection", {"type": "string"}),
                    _param("limit", {"type": "integer", "default": 10}),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "additionalProperties": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "path": {"type": "string"},
                                        "title": {"type": "string"},
                                    },
                                },
                            },
                        },
                    ),
                    **_json_response("400", error),
                },
            }
        },
        "/read": {
            "get": {
                "summary": "Read an article as stripped plain text",
                "operationId": "read",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("path", {"type": "string"}, required=True),
                    _param("max_length", {"type": "integer"}),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "zim": {"type": "string"},
                                "path": {"type": "string"},
                                "title": {"type": "string"},
                                "content": {"type": "string"},
                                "truncated": {"type": "boolean"},
                                "full_length": {"type": "integer"},
                                "mimetype": {"type": "string"},
                            },
                        },
                    ),
                    **_json_response("400", error),
                    **_json_response("404", error),
                },
            }
        },
        "/chunks": {
            "get": {
                "summary": "Deterministic, embedding-free RAG chunking of an article",
                "operationId": "chunks",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("path", {"type": "string"}, required=True),
                    _param(
                        "size",
                        {
                            "type": "integer",
                            "minimum": 200,
                            "maximum": 4000,
                            "default": 1200,
                        },
                    ),
                    _param(
                        "overlap",
                        {"type": "integer", "minimum": 0, "default": 120},
                        description="Clamped to size/2",
                    ),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "zim": {"type": "string"},
                                "path": {"type": "string"},
                                "title": {"type": "string"},
                                "size": {"type": "integer"},
                                "overlap": {"type": "integer"},
                                "content_rev": {
                                    "type": "string",
                                    "description": "sha256(stripped_text)[:12]",
                                },
                                "truncated": {
                                    "type": "boolean",
                                    "description": "True when the article's text exceeded the per-request cap and was truncated before chunking.",
                                },
                                "total_chunks": {"type": "integer"},
                                "chunks": {"type": "array", "items": chunk_schema},
                            },
                            "required": [
                                "zim",
                                "path",
                                "content_rev",
                                "truncated",
                                "total_chunks",
                                "chunks",
                            ],
                        },
                    ),
                    **_json_response("400", error),
                    **_json_response("404", error),
                },
            }
        },
        "/entries": {
            "get": {
                "summary": "A source's entries, by MIME type or path prefix, paged",
                "description": (
                    "Lists a ZIM's entries (redirects left out) in path order, "
                    "independent of how well it is indexed: "
                    "`mime=application/pdf` finds a document collection's PDFs. "
                    "`mime` ending in `/` matches a family (`video/`). A call "
                    "looks at a bounded number of entries; `next` is the "
                    "`cursor` for the following page and null at the end."
                ),
                "operationId": "entries",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("mime", {"type": "string"}),
                    _param("prefix", {"type": "string"}, description="Path prefix"),
                    _param(
                        "limit",
                        {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
                    ),
                    _param("cursor", {"type": "string"}, description="`next` of the previous page"),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "zim": {"type": "string"},
                                "count": {"type": "integer"},
                                "next": {"type": ["string", "null"]},
                                "entries": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "path": {"type": "string"},
                                            "title": {"type": "string"},
                                            "mime": {"type": "string"},
                                            "size": {"type": "integer"},
                                        },
                                        "required": ["path", "title", "mime", "size"],
                                    },
                                },
                            },
                            "required": ["zim", "count", "next", "entries"],
                        },
                    ),
                    **_json_response("400", error),
                    **_json_response("404", error),
                },
            }
        },
        "/bestanswer": {
            "get": {
                "summary": "The sentence in the library that answers a question, quoted",
                "description": (
                    "Reads the search's top articles and returns the passage "
                    "that answers, with the answering sentence set apart, plus "
                    "up to two more. Never writes a word: every string is the "
                    "article's own text. `answer` is null for a keyword search "
                    "(one or two words, or the search grammar) and when no "
                    "sentence covers the question well enough. Always null unless the "
                    "server runs with ZIMI_BEST_ANSWER=1."
                ),
                "operationId": "bestanswer",
                "parameters": [
                    _param("q", {"type": "string"}, required=True),
                    _param(
                        "zim",
                        {"type": "string"},
                        description="One ZIM, or several separated by commas",
                    ),
                    _param(
                        "limit",
                        {"type": "integer", "minimum": 1, "default": 10},
                        description="The search's per-source limit; the same as the search it follows reads that search's cached results",
                    ),
                    _param(
                        "ui",
                        {"type": "string"},
                        description="The reader's language, as the search it follows sent it",
                    ),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "answer": {
                                    "oneOf": [quote_schema, {"type": "null"}],
                                },
                                "more": {"type": "array", "items": quote_schema},
                            },
                            "required": ["answer"],
                        },
                    ),
                    **_json_response("400", error),
                },
            }
        },
        "/w/{zim}/{path}": {
            "get": {
                "summary": "Raw article content (original HTML/asset bytes) for the reader",
                "operationId": "content",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True, where="path"),
                    _param("path", {"type": "string"}, required=True, where="path"),
                ],
                "responses": {
                    "200": {
                        "description": "Raw article bytes",
                        "content": {"text/html": {"schema": {"type": "string"}}},
                    },
                    "404": {"description": "Not found"},
                },
            }
        },
        "/catalog/search": {
            "get": {
                "summary": "This library as a Kiwix-shaped OPDS catalog (Nearby sharing)",
                "description": "One Atom entry per shared ZIM: name, title, language, flavour, date, size, and links "
                "to /dl/<file> and, when held, /torrent/<file>.torrent. Same gate as /dl/: the sharing switch "
                "and a private-network client. Also served at /catalog/v2/entries.",
                "operationId": "nearbyCatalog",
                "responses": {
                    "200": {
                        "description": "OPDS (Atom) feed",
                        "content": {"application/atom+xml": {"schema": {"type": "string"}}},
                    },
                    "403": {"description": "Sharing is off or the client is not on a private network"},
                },
            }
        },
        "/torrent/{file}": {
            "get": {
                "summary": "The held .torrent of a shared ZIM (Nearby sharing)",
                "operationId": "nearbyTorrent",
                "parameters": [
                    _param("file", {"type": "string"}, required=True, where="path",
                           description="The ZIM's file name plus .torrent"),
                ],
                "responses": {
                    "200": {
                        "description": "The torrent file",
                        "content": {"application/x-bittorrent": {"schema": {"type": "string", "format": "binary"}}},
                    },
                    "403": {"description": "Sharing is off or the client is not on a private network"},
                    "404": {"description": "No torrent is held for that file"},
                },
            }
        },
        "/list": {
            "get": {
                "summary": "List installed ZIM sources",
                "operationId": "list",
                "parameters": [
                    _param(
                        "layout",
                        {"type": "string"},
                        description="When truthy, wrap the response as "
                        '{"zims": [...], "section_order": [...]} — the '
                        "additive envelope carrying the home page's saved "
                        "section order (#37). Omit for the bare array "
                        "(default, unchanged).",
                    )
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "title": {"type": "string"},
                                    "entries": {"type": "integer"},
                                    "category": {
                                        "type": "string",
                                        "description": (
                                            "Effective category: a saved per-ZIM "
                                            "override (#37) when set, otherwise the "
                                            "ZIM dir subfolder the file lives in, "
                                            "otherwise the name-pattern heuristic. "
                                            "May be null."
                                        ),
                                    },
                                    "folder": {
                                        "type": "string",
                                        "description": (
                                            "Raw name of the ZIM dir subfolder this "
                                            "file lives in, prettified into "
                                            "`category`. Absent for root-level files."
                                        ),
                                    },
                                    "article_count": {
                                        "type": "integer",
                                        "description": (
                                            "Real article count (libzim "
                                            "article_count). Optional: absent for "
                                            "ZIMs cached before this field existed."
                                        ),
                                    },
                                    "size_gb": {"type": "number"},
                                    "external": {
                                        "type": "string",
                                        "description": (
                                            "Present when the file lives in a "
                                            "folder another program owns (Project "
                                            "NOMAD, ZIMI_EXTRA_ZIM_DIRS): that "
                                            "folder's label. Zimi reads it in "
                                            "place and never deletes or updates it."
                                        ),
                                    },
                                    "language": {"type": "string"},
                                    "first_seen": {
                                        "type": "number",
                                        "description": (
                                            "Unix time Zimi first saw this ZIM "
                                            "(#34). Drives the 'New' badge and the "
                                            "'Recently added' library filter. "
                                            "Optional: absent for ZIMs cached "
                                            "before this field existed."
                                        ),
                                    },
                                    "updated_at": {
                                        "type": "number",
                                        "description": (
                                            "Unix time the ZIM's file last changed "
                                            "on disk (#34). Set only on an update "
                                            "(greater than first_seen); drives the "
                                            "'Updated' badge and the 'Recently "
                                            "updated' library filter. Null/absent "
                                            "for a fresh install."
                                        ),
                                    },
                                },
                            },
                        },
                    ),
                },
            }
        },
        "/random": {
            "get": {
                "summary": "Random article",
                "operationId": "random",
                "parameters": [
                    _param("zim", {"type": "string"}),
                    _param("notable", {"type": "string", "enum": ["1"]}, description="On a map: a place people know (a city, peak, park, airport) rather than any entry"),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "zim": {"type": "string"},
                                "title": {"type": "string"},
                                "path": {"type": "string"},
                                "error": {"type": "string"},
                            },
                        },
                    ),
                    **_json_response("404", error),
                },
            }
        },
        # ── the apps: content sorted and threaded, ready to read ──
        "/tube": {
            "get": {
                "summary": "Videos across every video ZIM, sources interleaved, one card per talk",
                "operationId": "tube",
                "parameters": [
                    _param("q", {"type": "string"}, description="Keep videos whose title, description or speaker carry every word"),
                    _param("limit", {"type": "integer", "minimum": 1, "maximum": 20000, "default": 60}),
                    _param("offset", {"type": "integer", "minimum": 0, "default": 0}),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "items": {"type": "array", "items": {"type": "object", "properties": {
                                    "zim": {"type": "string"}, "zim_title": {"type": "string"}, "page": {"type": "string"},
                                    "title": {"type": "string"}, "speaker": {"type": "string"}, "description": {"type": "string"},
                                    "duration": {"type": ["integer", "string", "null"]}, "date": {"type": "string"}, "thumb": {"type": "string"},
                                    "also": {"type": "array", "items": {"type": "object"}, "description": "The same talk in other ZIMs"},
                                }}},
                                "total": {"type": "integer"},
                                "sources": {"type": "integer"},
                                "zims": {"type": "array", "items": {"type": "object"}},
                            },
                            "required": ["items", "total"],
                        },
                    ),
                },
            }
        },
        "/tube/play": {
            "get": {
                "summary": "The media behind a video's page: sources, subtitle tracks, poster",
                "operationId": "tubePlay",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("page", {"type": "string"}, required=True),
                ],
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "media": {"type": "array", "items": {"type": "object", "properties": {"path": {"type": "string"}, "type": {"type": "string"}}}},
                                "subs": {"type": "array", "items": {"type": "object"}},
                                "poster": {"type": "string"},
                                "page": {"type": "string"},
                                "ogv": {"type": "string", "description": "Path of the ZIM's own ogv.js decoder, or empty"},
                                "missing": {"type": "boolean", "description": "True when the page names files the ZIM does not carry"},
                            },
                            "required": ["media"],
                        },
                    ),
                    **_json_response("404", error),
                },
            }
        },
        "/wiki/home": {
            "get": {
                "summary": "Every wiki in the library (MediaWiki ZIMs: Wikipedia and its sister projects, and other wikis), grouped by project then language",
                "operationId": "wikiHome",
                "description": _WIKI_PREVIEW,
                "parameters": [
                    _param("day", {"type": "string", "pattern": "^[0-9]{8}$"}, description="YYYYMMDD, yesterday to tomorrow: adds what is already known of that day (picks, otd)"),
                ],
                "responses": {**_json_response("200", {"type": "object", "properties": {"wikis": {"type": "array", "items": {"type": "object", "properties": {
                    "name": {"type": "string"}, "title": {"type": "string"}, "project": {"type": "string"}, "project_title": {"type": "string"},
                    "role": {"type": "string"}, "language": {"type": "string"}, "icon": {"type": "boolean"}, "main_path": {"type": "string"}, "entries": {"type": "integer"},
                }}}, "day": {"type": "string"}, "picks": _WIKI_PICKS, "otd": _WIKI_OTD}, "required": ["wikis"]}),
                    **_json_response("404", error)},
            }
        },
        "/wiki/today": {
            "get": {
                "summary": "The day's pick from each wiki named (an article, a word, a quote, a place, a book...) and each Wikipedia's On this day, worked out once a day and kept",
                "operationId": "wikiToday",
                "description": _WIKI_PREVIEW,
                "parameters": [
                    _param("day", {"type": "string", "pattern": "^[0-9]{8}$"}, required=True, description="YYYYMMDD, yesterday to tomorrow"),
                    _param("zim", {"type": "string"}, required=True, description="Up to 8 wiki names, comma-separated"),
                    _param("parts", {"type": "string"}, description="picks, otd, extras, front, comma-separated: only those (all when left out)"),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {"picks": _WIKI_PICKS, "otd": _WIKI_OTD,
                        "failed": {"type": "array", "items": {"type": "string"}}}, "required": ["picks", "otd", "failed"]}),
                    **_json_response("400", error),
                    **_json_response("404", error),
                },
            }
        },
        "/wiki/article": {
            "get": {
                "summary": "What Zimipedia's reader shows beside a wiki's article: the installed languages that have it (by Wikidata Q-ID), Simple English as a reading level, a mini's fuller build, and the other wikis' pages on its topic",
                "operationId": "wikiArticle",
                "description": _WIKI_PREVIEW,
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("path", {"type": "string"}, required=True),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {
                        "qid": {"type": "string"}, "flavour": {"type": "string"},
                        "languages": {"type": "array", "items": {"type": "object", "properties": {"lang": {"type": "string"}, "name": {"type": "string"}, "zim": {"type": "string"}, "path": {"type": "string"}}}},
                        "level": {"type": ["object", "null"], "properties": {"zim": {"type": "string"}, "path": {"type": "string"}, "title": {"type": "string"}, "simple": {"type": "boolean"}}},
                        "full": {"type": ["object", "null"], "properties": {"zim": {"type": "string"}, "path": {"type": "string"}, "title": {"type": "string"}}},
                        "topic": {"type": "array", "items": {"type": "object", "properties": {"project": {"type": "string"}, "zim": {"type": "string"}, "path": {"type": "string"}, "title": {"type": "string"}}}},
                    }, "required": ["qid", "languages", "level", "full", "topic"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/wiki/onthisday": {
            "get": {
                "summary": "The day's dated events from a Wikipedia's own date page, each naming an article the ZIM holds",
                "operationId": "wikiOnThisDay",
                "description": _WIKI_PREVIEW,
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("date", {"type": "string", "pattern": "^[0-9]{4}$"}, required=True, description="MMDD, yesterday to tomorrow"),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {"events": {"type": "array", "items": {"type": "object", "properties": {
                        "event_year": {"type": "string"}, "event_text": {"type": "string"}, "path": {"type": "string"}, "title": {"type": "string"},
                    }}}}, "required": ["events"]}),
                    **_json_response("400", error),
                    **_json_response("404", error),
                    **_json_response("503", error),
                },
            }
        },
        "/books/home": {
            "get": {
                "summary": "Bookshelf: every Project Gutenberg ZIM as one shelf; the count, the sources, what there is to browse by (languages, LCC shelves, eras) and the first most read and newest books",
                "operationId": "booksHome",
                "responses": {**_json_response("200", {"type": "object", "properties": {
                    "total": {"type": "integer"}, "details": {"type": "boolean"},
                    "sources": {"type": "array", "items": {"type": "object"}}, "languages": {"type": "array", "items": {"type": "object"}},
                    "shelves": {"type": "array", "items": {"type": "object"}}, "eras": {"type": "array", "items": {"type": "object"}},
                    "popular": {"type": "array", "items": _BOOK}, "recent": {"type": "array", "items": _BOOK},
                }, "required": ["total", "popular"]})},
            }
        },
        "/books/list": {
            "get": {
                "summary": "Books on the shelf, filtered and ordered, a page at a time",
                "operationId": "booksList",
                "parameters": [
                    _param("q", {"type": "string"}, description="Words in the title or the author's name"),
                    _param("author", {"type": "string"}),
                    _param("shelf", {"type": "string"}, description="LCC class or subclass (PR, Q)"),
                    _param("lang", {"type": "string"}),
                    _param("era", {"type": "integer"}, description="First year of the hundred years the author worked in (1800; -100 for 100 to 1 BCE)"),
                    _param("sort", {"type": "string", "enum": ["popular", "title", "author", "recent"]}),
                    _param("offset", {"type": "integer"}),
                    _param("limit", {"type": "integer", "maximum": 200}),
                ],
                "responses": {**_json_response("200", {"type": "object", "properties": {"total": {"type": "integer"}, "books": {"type": "array", "items": _BOOK}}, "required": ["total", "books"]})},
            }
        },
        "/books/authors": {
            "get": {
                "summary": "The writers on the shelf with how many books each, by surname, by count or by how read they are",
                "operationId": "booksAuthors",
                "parameters": [
                    _param("q", {"type": "string"}),
                    _param("sort", {"type": "string", "enum": ["name", "books", "popular"]}),
                    _param("offset", {"type": "integer"}),
                    _param("limit", {"type": "integer", "maximum": 200}),
                ],
                "responses": {**_json_response("200", {"type": "object", "properties": {"total": {"type": "integer"}, "authors": {"type": "array", "items": {"type": "object", "properties": {
                    "name": {"type": "string"}, "n": {"type": "integer"}, "born": {"type": "integer"}, "died": {"type": "integer"},
                }}}}, "required": ["total", "authors"]})},
            }
        },
        "/books/book": {
            "get": {
                "summary": "One book with its subjects, its EPUB and more by its author",
                "operationId": "booksBook",
                "parameters": [_param("id", {"type": "integer"}, required=True), _param("zim", {"type": "string"})],
                "responses": {**_json_response("200", _BOOK), **_json_response("404", error)},
            }
        },
        "/exchange/home": {
            "get": {
                "summary": "Every Stack Exchange site in the library, each with its first page and top tags",
                "operationId": "exchangeHome",
                "responses": {**_json_response("200", {"type": "object", "properties": {"sites": {"type": "array", "items": {"type": "object"}}}, "required": ["sites"]})},
            }
        },
        "/exchange/site": {
            "get": {
                "summary": "One page of a site's questions, the site's own order (most voted), or of a tag's",
                "operationId": "exchangeSite",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("page", {"type": "integer", "minimum": 1, "default": 1}),
                    _param("tag", {"type": "string"}),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {
                        "rows": {"type": "array", "items": {"type": "object", "properties": {
                            "id": {"type": "string"}, "title": {"type": "string"}, "page": {"type": "string"}, "votes": {"type": "integer"},
                            "answers": {"type": "integer"}, "accepted": {"type": "boolean"}, "excerpt": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}},
                        }}},
                        "pages": {"type": "integer"},
                    }, "required": ["rows", "pages"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/exchange/q": {
            "get": {
                "summary": "A question with its answers, the accepted one first; bodies as HTML rebased to /w/",
                "operationId": "exchangeQuestion",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("q", {"type": "string"}, required=True, description="The question page's path (questions/<id>/<slug>)"),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {
                        "title": {"type": "string"}, "votes": {"type": "integer"}, "author": {"type": "string"}, "body": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "answers": {"type": "array", "items": {"type": "object", "properties": {"score": {"type": "integer"}, "accepted": {"type": "boolean"}, "author": {"type": "string"}, "body": {"type": "string"}}}},
                    }, "required": ["title", "answers"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/reddot/home": {
            "get": {
                "summary": "Every subreddit ZIM with a shelf per subreddit of its top posts",
                "operationId": "reddotHome",
                "responses": {**_json_response("200", {"type": "object", "properties": {"zims": {"type": "array", "items": {"type": "object"}}}, "required": ["zims"]})},
            }
        },
        "/reddot/random": {
            "get": {
                "summary": "A post by chance: a subreddit, a page of its top posts, a post on it",
                "operationId": "reddotRandom",
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {"zim": {"type": "string"}, "page": {"type": "string"}, "title": {"type": "string"}, "subreddit": {"type": "string"}}, "required": ["zim", "page"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/exchange/random": {
            "get": {
                "summary": "A question by chance: a site, a page of its most voted, a question on it",
                "operationId": "exchangeRandom",
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {"zim": {"type": "string"}, "page": {"type": "string"}, "title": {"type": "string"}}, "required": ["zim", "page"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/map-home": {
            "get": {
                "summary": "Where a map opens when no position is remembered: over its settlements (maps with a place index)",
                "operationId": "mapHome",
                "parameters": [_param("zim", {"type": "string"}, required=True)],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {"lat": {"type": "number"}, "lng": {"type": "number"}, "zoom": {"type": "integer"}, "error": {"type": "string"}}}),
                    **_json_response("404", error),
                },
            }
        },
        "/reddot/sub": {
            "get": {
                "summary": "One page of a subreddit's posts, top or new",
                "operationId": "reddotSub",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("r", {"type": "string"}, required=True, description="The subreddit, as the ZIM names it"),
                    _param("sort", {"type": "string", "enum": ["top", "new"], "default": "top"}),
                    _param("page", {"type": "integer", "minimum": 1, "default": 1}),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {
                        "rows": {"type": "array", "items": {"type": "object", "properties": {
                            "id": {"type": "string"}, "subreddit": {"type": "string"}, "title": {"type": "string"}, "page": {"type": "string"},
                            "score": {"type": "integer"}, "flair": {"type": "string"}, "author": {"type": "string"}, "date": {"type": "string"}, "external": {"type": "string"},
                        }}},
                        "pages": {"type": "integer"},
                    }, "required": ["rows", "pages"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/reddot/post": {
            "get": {
                "summary": "A post with its comment tree (children nested), bodies as HTML rebased to /w/",
                "operationId": "reddotPost",
                "parameters": [
                    _param("zim", {"type": "string"}, required=True),
                    _param("p", {"type": "string"}, required=True, description="The post page's path (r/<sub>/<id>/)"),
                ],
                "responses": {
                    **_json_response("200", {"type": "object", "properties": {
                        "title": {"type": "string"}, "subreddit": {"type": "string"}, "score": {"type": "integer"}, "author": {"type": "string"},
                        "date": {"type": "string"}, "flair": {"type": "string"}, "body": {"type": "string"},
                        "comments": {"type": "array", "items": {"type": "object", "properties": {"author": {"type": "string"}, "score": {"type": "integer"}, "date": {"type": "string"}, "body": {"type": "string"}, "children": {"type": "array", "items": {"type": "object"}}}}},
                    }, "required": ["title", "comments"]}),
                    **_json_response("404", error),
                },
            }
        },
        "/health": {
            "get": {
                "summary": "Liveness + build info",
                "operationId": "health",
                "responses": {
                    **_json_response(
                        "200",
                        {
                            "type": "object",
                            "properties": {
                                "status": {"type": "string"},
                                "version": {"type": "string"},
                                "asset_version": {"type": "string"},
                                "zim_count": {"type": "integer"},
                                "pdf_support": {"type": "boolean"},
                                "offline": {"type": "boolean"},
                            },
                            "required": ["status", "version", "zim_count"],
                        },
                    ),
                },
            }
        },
    }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Zimi API",
            "version": _srv.ZIMI_VERSION,
            "description": (
                "API-first offline knowledge server for ZIM files. Stable, "
                "additive-only agent surface — see docs/api-stability.md."
            ),
        },
        "paths": paths,
    }
