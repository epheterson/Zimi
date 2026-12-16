"""Shared by the modules that build on place autocomplete: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_mapplaces import (  # noqa: E402
    EXTENT,
    _field,
    _land,
    _tile_path,
    _tile_xy,
    _uint_field,
    _varint,
    _zigzag,
)
NAME = "maps_en_places_2026-06"
# (class, tags, (lat, lng)); rank is the tiles' own, 1 the biggest.
PLACES = [
    ("city", {"name": "Springfield", "rank": 6}, (39.80, -89.64)),  # Illinois
    ("city", {"name": "Springfield", "rank": 7}, (37.21, -93.29)),  # Missouri
    ("town", {"name": "Springfield"}, (42.10, -72.59)),  # Massachusetts
    ("town", {"name": "Springfield"}, (44.05, -123.02)),  # Oregon
    ("town", {"name": "Springdale"}, (36.19, -94.13)),  # Arkansas
    ("city", {"name": "Paris", "rank": 1, "capital": 2}, (48.857, 2.352)),
    ("town", {"name": "Paris"}, (33.66, -95.56)),  # Texas
    ("city", {"name": "Köln", "name:en": "Cologne", "rank": 5}, (50.94, 6.96)),
    ("city", {"name": "Boston", "rank": 4}, (42.36, -71.06)),
]


def _place_layer(z, places):
    """A ``place`` layer: each (class, tags, (lat, lng)) as a point."""
    keys, values, feats = [], [], []
    for cls, tags, (lat, lng) in places:
        _x, _y, fx, fy = _tile_xy(z, lat, lng)
        pairs = []
        for k, v in (("class", cls), *tags.items()):
            if k not in keys:
                keys.append(k)
            if isinstance(v, int):  # a sint_value, as the real tiles' rank is
                values.append(_uint_field(6, _zigzag(v)))
            else:
                values.append(_field(1, v.encode()))
            pairs += [keys.index(k), len(values) - 1]
        geom = [1 | (1 << 3), _zigzag(round(fx * EXTENT)), _zigzag(round(fy * EXTENT))]
        feats.append(
            _field(2, b"".join(_varint(t) for t in pairs))
            + _uint_field(3, 1)
            + _field(4, b"".join(_varint(g) for g in geom))
        )
    layer = _uint_field(15, 2) + _field(1, b"place")
    layer += b"".join(_field(2, f) for f in feats)
    layer += b"".join(_field(3, k.encode()) for k in keys)
    layer += b"".join(_field(4, v) for v in values)
    layer += _uint_field(5, EXTENT)
    return _field(3, layer)


def _map_files():
    by_tile = {}
    for cls, tags, ll in PLACES:
        z = 9 if cls == "city" else 10
        by_tile.setdefault((z, _tile_path(z, *ll)), []).append((cls, tags, ll))
        if z == 10:
            by_tile.setdefault((9, _tile_path(9, *ll)), [])
    files = {
        path: _place_layer(z, places) + (_land() if z == 9 else b"")
        for (z, path), places in by_tile.items()
    }
    files["content/config.json"] = b'{"boundingBox":[[-125.0,32.0],[10.0,52.0]]}'
    return files
