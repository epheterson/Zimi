"""Shared by the modules that build on mapplaces: what they take from it lives here, so no test module imports another."""

import math
import os
import sys
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
EXTENT = 4096
SPRINGFIELD = (39.0, -96.0)
RIVERTON = (38.9828, -96.2713)
FAIRVIEW = (39.0286, -96.0323)
OAK_GROVE = (38.9431, -95.9545)
GREENVILLE = (39.0805, -96.062)
# The largest of the Springfields: a city in Missouri.
SPRINGFIELD_MO = (37.2089, -93.2923)
# A town in the Pacific, under a zoom 9 tile of sea.
SEA_TOWN = (30.0, -140.0)


def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field(num, payload):
    return _varint((num << 3) | 2) + _varint(len(payload)) + payload


def _uint_field(num, n):
    return _varint(num << 3) + _varint(n)


def _zigzag(n):
    return (n << 1) ^ (n >> 31)


def _tile_xy(z, lat, lng):
    n = 2**z
    fx = (lng + 180) / 360 * n
    fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(fx), int(fy), fx - int(fx), fy - int(fy)


def _place_layer(z, places):
    """A ``place`` layer: each (class, name, (lat, lng)) as a point."""
    keys, values, feats = ["class", "name"], [], []
    for cls, name, (lat, lng) in places:
        _x, _y, fx, fy = _tile_xy(z, lat, lng)
        tags = []
        for k, v in (("class", cls), ("name", name)):
            values.append(v)
            tags += [keys.index(k), len(values) - 1]
        geom = [1 | (1 << 3), _zigzag(round(fx * EXTENT)), _zigzag(round(fy * EXTENT))]
        feats.append(
            _field(2, b"".join(_varint(t) for t in tags))
            + _uint_field(3, 1)
            + _field(4, b"".join(_varint(g) for g in geom))
        )
    layer = _uint_field(15, 2) + _field(1, b"place")
    layer += b"".join(_field(2, f) for f in feats)
    layer += b"".join(_field(3, k.encode()) for k in keys)
    layer += b"".join(_field(4, _field(1, v.encode())) for v in values)
    layer += _uint_field(5, EXTENT)
    return _field(3, layer)


def _land(size=3000):
    """A layer of nothing much, big enough that its tile reads as land."""
    return _field(
        3,
        _uint_field(15, 2)
        + _field(1, b"landcover")
        + _field(4, _field(1, b"x" * size)),
    )


def _tile_path(z, lat, lng):
    x, y, _fx, _fy = _tile_xy(z, lat, lng)
    return f"tiles/{z}/{x}/{y}.pbf"


# Cities are read from zoom 9, towns from zoom 10 (under a zoom 9 tile of land).
CITIES = [("Riverton", RIVERTON), ("Springfield", SPRINGFIELD_MO)]
TOWNS = [
    ("Springfield", SPRINGFIELD),
    ("Fairview", FAIRVIEW),
    ("Oak Grove", OAK_GROVE),
    ("Greenville", GREENVILLE),
]


def _map_files():
    by_tile = {}
    for name, ll in CITIES:
        by_tile.setdefault((9, _tile_path(9, *ll)), []).append(("city", name, ll))
    for name, ll in TOWNS:
        by_tile.setdefault((10, _tile_path(10, *ll)), []).append(("town", name, ll))
        by_tile.setdefault((9, _tile_path(9, *ll)), [])
    files = {
        path: _place_layer(z, places) + (_land() if z == 9 else b"")
        for (z, path), places in by_tile.items()
    }
    files.update(
        {
            # The sea: a small zoom 9 tile, and a town under it that is not read.
            _tile_path(9, *SEA_TOWN): _place_layer(9, []),
            _tile_path(10, *SEA_TOWN): _place_layer(10, [("town", "Seaville", SEA_TOWN)]),
            # What ground the map covers, as maps2zim writes it: the tiles read
            # are the ones under it, not the world's 262,144.
            "content/config.json": b'{"boundingBox":[[-145.0,25.0],[-70.0,47.0]]}',
            # The map's own place page for another Springfield (Massachusetts).
            "search/Springfield": (
                b'<html><head><meta http-equiv="refresh" content="0;URL=\'../index.html'
                b"#lat=42.10148&lon=-72.58981&zoom=10'\" /></head><body>Springfield</body></html>"
            ),
        }
    )
    return files


NAME = "maps_en_test_2026-06"
