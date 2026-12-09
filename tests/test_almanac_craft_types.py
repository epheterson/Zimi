"""Every object in the Sent list resolves to a model with a size: its own (NASA's, or a landing site's) or its kind's.

earth/craft-types-v1.json has one row per Sent object (kind, real span in metres, body and dish colours); the kinds are small meshes
(earth/craft-type-<kind>-v1.bin, scripts/build_craft_types.py) shared by every craft of the kind and painted per craft in the viewer.

Run: pytest tests/test_almanac_craft_types.py -v -p no:randomly
"""

import json
import os
import re
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
sys.path.insert(0, os.path.join(ROOT, "scripts"))

MAX_TRIANGLES = 700  # a kind is a few hundred triangles: it is shared, and fetched with the Sent list's first craft
ROLES = 6  # bus, panel, dish, metal, dark, accent


def _json(name):
    with open(os.path.join(EARTH, name), encoding="utf-8") as f:
        return json.load(f)


def _sent():
    return _json("sent-v1.json")["objects"]


def _own_model(o):
    """The model file of a Sent object's own, if the app ships one: a craft's, a landing site's, or the station's."""
    for name in ("craft-%s-v1.bin", "craft-site-%s-v1.bin", "%s-v1.bin"):
        if o.get("model") and os.path.exists(os.path.join(EARTH, name % o["model"])):
            return name % o["model"]
    return None


def _header(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:4] == b"ZCR2"
    metres, *box = struct.unpack_from("<f6f", data, 8)
    pal, nv, nt = struct.unpack_from("<III", data, 60)
    return {"metres": metres, "box": box, "palette": pal, "vertices": nv, "triangles": nt}


def _look_names():
    js = open(os.path.join(ROOT, "zimi", "static", "almanac-craft-types.js"), encoding="utf-8").read()
    block = re.search(r"var AE_CTYPE_LOOK = \{(.*?)\n\};", js, re.S).group(1)
    return set(re.findall(r"^\s*(\w+):", block, re.M))


def test_every_sent_object_resolves_to_a_model_and_a_size():
    table = _json("craft-types-v1.json")
    rows, kinds, colours = table["rows"], set(table["types"]), _look_names()
    own, typed = [], []
    for o in _sent():
        row = rows.get(o["id"])
        assert row is not None, "no type row for " + o["id"]
        kind, span, bus, dish = row
        assert kind in kinds and span > 0 and bus in colours and dish in colours, (o["id"], row)
        (own if _own_model(o) else typed).append(o["id"])
        # the model that stands for it: its own file, or its kind's file at this span
        assert os.path.exists(os.path.join(EARTH, "craft-type-%s-v1.bin" % kind))
    assert set(rows) == {o["id"] for o in _sent()}, "the table holds a row for a Sent object that is not there"
    print("own model: %d, kind's model: %d" % (len(own), len(typed)))
    assert len(own) + len(typed) == len(_sent()) == 153
    assert typed, "the kinds must serve the craft with no model of their own"


def test_kinds_are_small_valid_meshes_shared_by_many():
    table = _json("craft-types-v1.json")
    used = {}
    for row in table["rows"].values():
        used[row[0]] = used.get(row[0], 0) + 1
    for kind in table["types"]:
        h = _header(os.path.join(EARTH, "craft-type-%s-v1.bin" % kind))
        assert 0 < h["triangles"] <= MAX_TRIANGLES, (kind, h)
        assert h["palette"] >= ROLES
        assert max(h["box"][3 + k] - h["box"][k] for k in range(3)) > 0
        assert used.get(kind, 0) >= 1, kind + " is used by nobody"
    assert len([k for k in table["types"] if used.get(k)]) >= 7


def test_kind_files_are_what_the_builder_writes():
    pytest.importorskip("numpy")  # the builder's only dependency; the desktop job does not install it
    import build_craft_types as b

    for name, build in b.TYPES.items():
        with open(os.path.join(EARTH, "craft-type-%s-v1.bin" % name), "rb") as f:
            assert f.read() == build(), name + " is out of date: python3 scripts/build_craft_types.py"
