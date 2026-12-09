"""Build the Earth's countries and seas for the 3D view's "what is under me": zimi/static/earth/places-v1.bin.

    python scripts/build_places.py [ne_50m_admin_0_countries.geojson ne_50m_geography_marine_polys.geojson]

The UFO, the station's follow and a walk name the country (or the sea) under them. Natural Earth's 1:50 million
countries and marine polygons (public domain, the repository scripts/build_landmask.py reads) are rasterised to
1440 x 720 (plate carree, a quarter of a degree, 28 km at the equator, longitude -180 at the left, latitude +90 at
the top). Seas are painted first, the largest first so a gulf lies over its ocean, countries over them.

Format: "ZPLC", u32 length of the names, that many bytes of JSON ({"w","h","names"}: row i + 1 of the names is
[kind, key, English name, Wikidata Q-ID or ""]; kind "c" a country with its ISO 3166 code as key, "s" a sea with its
Natural Earth name), then per row (from the north) a u16 run count and that many (u16 value, u16 length) pairs.
Value 0 is nowhere named. Reading it back is almanac-earth.js _aePlaceParse. A sea's name in the reader's language
comes from landmarks-earth-v1.json's own rows (by Q-ID), a country's from Intl.DisplayNames.
"""

import json
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
WIDTH, HEIGHT = 1440, 720
MAGIC = b"ZPLC"
OUT = os.path.join(ROOT, "zimi", "static", "earth", "places-v1.bin")
LANDMARKS = os.path.join(ROOT, "zimi", "static", "earth", "landmarks-earth-v1.json")
SKIP_SEA_CLASSES = ("reef", "river")
# Natural Earth splits the oceans by hemisphere; the landmarks list has one row each.
OCEAN_ALIAS = {
    "north atlantic ocean": "atlantic ocean", "south atlantic ocean": "atlantic ocean",
    "north pacific ocean": "pacific ocean", "south pacific ocean": "pacific ocean",
}


def fetch(path, name):
    if not os.path.exists(path):
        subprocess.run(["curl", "-sSL", "-o", path, BASE + name], check=True)
    with open(path) as f:
        return json.load(f)


def rings_of(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return polys


def ring_area(ring):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        a += x0 * y1 - x1 * y0
    return abs(a) / 2


def paint(grid, geom, value):
    """Even-odd scanline fill of every polygon of a feature at the row centres."""
    for poly in rings_of(geom):
        rows = {}
        for ring in poly:
            for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
                if y0 == y1:
                    continue
                lo, hi = (y0, y1) if y0 < y1 else (y1, y0)
                r0 = max(0, int((90 - hi) / 180 * HEIGHT - 0.5) + 0)
                r1 = min(HEIGHT - 1, int((90 - lo) / 180 * HEIGHT + 0.5))
                for r in range(r0, r1 + 1):
                    y = 90 - (r + 0.5) * 180 / HEIGHT
                    if lo <= y < hi:
                        rows.setdefault(r, []).append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        for r, xs in rows.items():
            xs.sort()
            row = grid[r]
            for a, b in zip(xs[0::2], xs[1::2]):
                c0 = max(0, int((a + 180) / 360 * WIDTH + 0.5))
                c1 = min(WIDTH, int((b + 180) / 360 * WIDTH + 0.5))
                for c in range(c0, c1):
                    row[c] = value


def encode(grid):
    out = bytearray()
    for row in grid:
        runs, prev, n = [], row[0], 0
        for v in row:
            if v == prev:
                n += 1
            else:
                runs.append((prev, n))
                prev, n = v, 1
        runs.append((prev, n))
        out += struct.pack("<H", len(runs))
        for v, n in runs:
            out += struct.pack("<HH", v, n)
    return bytes(out)


def main():
    scratch = os.environ.get("TMPDIR", "/tmp")
    cpath = sys.argv[1] if len(sys.argv) > 1 else os.path.join(scratch, "ne_50m_admin_0_countries.geojson")
    mpath = sys.argv[2] if len(sys.argv) > 2 else os.path.join(scratch, "ne_50m_geography_marine_polys.geojson")
    countries = fetch(cpath, "ne_50m_admin_0_countries.geojson")["features"]
    seas = fetch(mpath, "ne_50m_geography_marine_polys.geojson")["features"]
    with open(LANDMARKS) as f:
        rows = json.load(f)["earth"]
    qid_of = {}
    for r in rows:
        if r[3] in ("ocean", "sea", "bay", "strait"):
            qid_of.setdefault(r[0].lower(), (r[0], r[4]))
    names = []
    grid = [[0] * WIDTH for _ in range(HEIGHT)]

    def area(feat):
        return sum(ring_area(p[0]) for p in rings_of(feat["geometry"]))

    for feat in sorted(seas, key=area, reverse=True):
        p = feat["properties"]
        if p["featurecla"] in SKIP_SEA_CLASSES or not p.get("name"):
            continue
        en = p["name"].title() if p["name"].isupper() else p["name"]
        shown, qid = qid_of.get(OCEAN_ALIAS.get(en.lower(), en.lower()), (en, ""))
        names.append(["s", en, shown, qid])
        paint(grid, feat["geometry"], len(names))
    for feat in sorted(countries, key=area, reverse=True):
        p = feat["properties"]
        code = p.get("ISO_A2_EH") if p.get("ISO_A2_EH") not in (None, "-99") else p.get("WB_A2")
        code = code if code and code != "-99" else ""
        names.append(["c", code, p["NAME"], ""])
        paint(grid, feat["geometry"], len(names))
    head = json.dumps({"w": WIDTH, "h": HEIGHT, "names": names}, ensure_ascii=False, separators=(",", ":")).encode()
    with open(OUT, "wb") as f:
        f.write(MAGIC + struct.pack("<I", len(head)) + head + encode(grid))
    print(OUT, os.path.getsize(OUT), "bytes,", len(names), "names")


if __name__ == "__main__":
    main()
