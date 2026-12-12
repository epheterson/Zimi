"""Build zimi/assets/almanac-qid-titles.json: the English Wikipedia title of every Q-ID the 3D view links by.

    python scripts/build_qid_titles.py [--cache DIR] [--refresh]

The 3D view's landmarks (landmarks-v1.json, landmarks-earth-v1.json) and the things people sent away (sent-v1.json)
carry Wikidata Q-IDs, thousands of them, and their cards link each to its article through POST /almanac-links
(interlang.resolve_almanac_qids). A library whose Wikipedia has no Q-ID index (a full English Wikipedia: the index
takes a day and more to build) can still find an article by its exact title, but only when the title is known. The
curated set in almanac-links.js sends its own; this file is the title for the rest, read by the server, so a card asks
with the Q-ID alone and the link works on such a library too.

Each title is the Q-ID's own English Wikipedia sitelink (Wikidata, CC0), so it names the same article the Q-ID does.
A Q-ID with no English article is left out (its card links only where a Q-ID index finds it). Wikidata's answers are
cached (build/qid-titles-cache) and never expire on their own; --refresh asks again.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_landmarks as base  # noqa: E402  (its cached _get and its user agent)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
OUT = os.path.join(ROOT, "zimi", "assets", "almanac-qid-titles.json")
LANDMARK_FILES = ("landmarks-v1.json", "landmarks-earth-v1.json")
BATCH = 50  # wbgetentities takes at most 50 ids a request


def view_qids():
    """Every Q-ID the 3D view's data files carry, sorted."""
    out = set()
    for name in LANDMARK_FILES:
        with open(os.path.join(EARTH, name), encoding="utf-8") as f:
            doc = json.load(f)
        qi = doc["fields"].index("qid")
        for key, rows in doc.items():
            if isinstance(rows, list) and key not in ("fields", "sources"):
                out.update(r[qi] for r in rows if len(r) > qi and r[qi])
    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        out.update(o["qid"] for o in json.load(f)["objects"] if o.get("qid"))
    return sorted(out, key=lambda q: int(q[1:]))


def enwiki_titles(qids, cache):
    """{qid: English Wikipedia title} from Wikidata's sitelinks, for those that have one."""
    out = {}
    for i in range(0, len(qids), BATCH):
        part = qids[i : i + BATCH]
        url = base.WD_API + "?" + urllib.parse.urlencode(
            {"action": "wbgetentities", "ids": "|".join(part), "props": "sitelinks", "sitefilter": "enwiki", "format": "json"}
        )
        name = "enwiki-" + hashlib.md5("|".join(part).encode()).hexdigest()[:12] + ".json"
        for q, ent in json.loads(base._get(url, cache, name, "application/json")).get("entities", {}).items():
            title = ent.get("sitelinks", {}).get("enwiki", {}).get("title")
            if title:
                out[q] = title
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.join(ROOT, "build", "qid-titles-cache"))
    ap.add_argument("--refresh", action="store_true", help="empty the cache first: ask Wikidata again")
    a = ap.parse_args(argv)
    if a.refresh:
        shutil.rmtree(a.cache, ignore_errors=True)
    qids = view_qids()
    titles = enwiki_titles(qids, a.cache)
    doc = {
        "source": "Wikidata (CC0): each Q-ID's English Wikipedia sitelink",
        "titles": {q: titles[q] for q in qids if q in titles},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    print("%d Q-IDs, %d with an English article: %s, %d bytes" % (len(qids), len(doc["titles"]), OUT, os.path.getsize(OUT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
