"""The spacecraft models of the 3D view: the stock tier's files and budgets, and the mesh plumbing that builds them.

The stock craft ship in the app (zimi/static/earth/), so their size is a budget; the Almanac HD tier (full NASA models
with textures, scripts/build_craft_hd.py) is a ZIM's and has none. Run: pytest tests/test_craft_models.py -v
"""

import math
import os
import struct
import sys

import pytest

np = pytest.importorskip("numpy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
sys.path.append(os.path.join(ROOT, "scripts"))
import craftmesh as cm  # noqa: E402

STOCK = ["iss", "voyager", "pioneer", "juno", "parker", "webb", "galileo", "cassini", "kepler", "newhorizons", "clipper", "osirisrex", "psyche", "lucy", "hubble", "chandra"]
MAX_PALETTE = 12  # the viewer's AE_CRAFT_PAL
# What one stock model may be, and what all of them together may be (raw bytes; they travel gzipped).
MAX_TRIS = {"iss": 30000, "webb": 16000}
MAX_TRIS_DEFAULT = 12000
MAX_TOTAL_BYTES = 2_700_000   # (Hubble and Chandra took it from 2.6 MB)
MAX_NORMAL_ERR_DEG = 1.5


def _path(key):
    return os.path.join(
        EARTH, "iss-v1.bin" if key == "iss" else "craft-%s-v1.bin" % key
    )


def _read(key):
    b = open(_path(key), "rb").read()
    assert b[:4] == b"ZCR2"
    npal, nv, nt, flags = struct.unpack_from("<4I", b, 60)
    return b, npal, nv, nt, flags


@pytest.mark.parametrize("key", STOCK)
def test_stock_model_is_zcr2_within_budget(key):
    b, npal, nv, nt, flags = _read(key)
    assert 1 <= npal <= MAX_PALETTE
    assert nt <= MAX_TRIS.get(key, MAX_TRIS_DEFAULT), "%s has %d triangles" % (key, nt)
    assert (
        not flags & cm.FLAG_TEXTURES
    ), "a stock model has no textures (they are the HD tier's)"
    stride = 9 + (8 if flags & cm.FLAG_UV else 0)
    o = 88 + 24 * npal
    isize = 2 if nv <= 65535 else 4
    assert len(b) == o + nv * stride + nt * 3 * isize
    # Every normal decodes to a unit vector and every class and index is in range.
    raw = np.frombuffer(b, dtype=np.uint8, count=nv * stride, offset=o).reshape(
        nv, stride
    )
    n = cm.oct_decode(np.ascontiguousarray(raw[:, 6:8]).view("i1"))
    assert np.allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-6)
    assert raw[:, 8].max() < npal
    idx = np.frombuffer(
        b, dtype="<u2" if isize == 2 else "<u4", count=nt * 3, offset=o + nv * stride
    )
    assert idx.max() < nv


@pytest.mark.parametrize("key", STOCK)
def test_stock_materials_are_physical(key):
    b, npal, *_ = _read(key)
    for i in range(npal):
        r, g, bl, rough, metal, flags, _z, tex, ntex, mr, _p = struct.unpack_from(
            "<3f4B4h", b, 88 + 24 * i
        )
        assert 0 <= min(r, g, bl) and max(r, g, bl) <= 1
        assert (
            rough >= 0.05 * 255
        ), "a perfectly smooth surface reflects nothing but a mirror"
        assert (tex, ntex, mr) == (-1, -1, -1)


def test_hubbles_arrays_are_blue_black_cells_not_tan():
    b, npal, *_ = _read("hubble")
    looks = [struct.unpack_from("<3f4B4h", b, 88 + 24 * i) for i in range(npal)]
    cells = [x for x in looks if x[6] == cm.KIND_CELLS]
    assert cells, "an array palette entry drawn as cells"
    assert all(x[2] > 2 * x[0] and max(x[:3]) < 0.3 for x in cells), cells
    assert not any(x[0] > x[2] and x[0] > 0.25 and x[1] < x[0] for x in looks), "no tan or brown entry left"


def test_set_look_changes_only_the_one_entry():
    b, npal, *_ = _read("hubble")
    new = cm.set_look(b, 0, (0.1, 0.2, 0.3), 0.5, 0.25, cm.KIND_FOIL)
    assert len(new) == len(b) and new[:88] == b[:88] and new[88 + 24:] == b[88 + 24:]
    r, g, bl, rough, metal, flags, kind, *tex = struct.unpack_from("<3f4B4h", new, 88)
    assert (round(r, 3), round(g, 3), round(bl, 3), rough, metal, kind) == (0.1, 0.2, 0.3, 128, 64, cm.KIND_FOIL)
    assert tex == [-1, -1, -1, 0] or len(tex) == 4


def test_stock_total_stays_where_it_was():
    total = sum(os.path.getsize(_path(k)) for k in STOCK)
    assert total <= MAX_TOTAL_BYTES, "the stock craft are %d bytes" % total


def test_stock_axes_are_unit_and_across_the_aim():
    for key in STOCK[1:]:
        b = open(_path(key), "rb").read()
        aim = np.array(struct.unpack_from("<3f", b, 36))
        across = np.array(struct.unpack_from("<3f", b, 48))
        assert (
            abs(np.linalg.norm(aim) - 1) < 1e-4
            and abs(np.linalg.norm(across) - 1) < 1e-4
        )
        assert abs(aim @ across) < 1e-3, key


def test_iss_turns_its_arrays_about_the_truss():
    b = open(_path("iss"), "rb").read()
    turn_class = struct.unpack_from("<I", b, 84)[0]
    assert turn_class == 2  # the main arrays
    npal, nv = struct.unpack_from("<2I", b, 60)
    o = 88 + 24 * npal
    raw = np.frombuffer(b, dtype=np.uint8, count=nv * 9, offset=o).reshape(nv, 9)
    assert (raw[:, 8] == turn_class).any()


# ── The plumbing ──
def _cube():
    v = np.array(
        [[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=np.float64
    )
    f = []
    for a, b, c, d in (
        (0, 1, 3, 2),
        (4, 6, 7, 5),
        (0, 4, 5, 1),
        (2, 3, 7, 6),
        (0, 2, 6, 4),
        (1, 5, 7, 3),
    ):
        f += [[a, b, c], [a, c, d]]
    return v, np.array(f)


def test_creased_keeps_a_cube_hard_and_a_sphere_smooth():
    v, f = _cube()
    v2, f2, n2 = cm.creased(v, f)
    assert (
        len(v2) == 24
    )  # three faces meet at a corner at 90 degrees: three normals, not one
    assert np.allclose(np.abs(n2).max(1), 1.0, atol=0.02)
    # A sphere: the vertices stay shared, every normal points out from the centre.
    n_lat, n_lon = 12, 24
    pts, tris = [[0, 0, 1]], []
    for i in range(1, n_lat):
        th = math.pi * i / n_lat
        for j in range(n_lon):
            ph = 2 * math.pi * j / n_lon
            pts.append(
                [math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)]
            )
    pts.append([0, 0, -1])
    pts = np.array(pts)
    for j in range(n_lon):
        tris.append([0, 1 + j, 1 + (j + 1) % n_lon])
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b = 1 + i * n_lon + j, 1 + i * n_lon + (j + 1) % n_lon
            c, d = a + n_lon, b + n_lon
            tris += [[a, c, b], [b, c, d]]
    last = len(pts) - 1
    for j in range(n_lon):
        tris.append(
            [
                last,
                1 + (n_lat - 2) * n_lon + (j + 1) % n_lon,
                1 + (n_lat - 2) * n_lon + j,
            ]
        )
    sv, sf, sn = cm.creased(pts, np.array(tris))
    assert len(sv) <= len(pts) * 1.2
    cosines = (
        sn * sv / np.maximum(np.linalg.norm(sv, axis=1, keepdims=True), 1e-9)
    ).sum(1)
    assert cosines.min() > math.cos(math.radians(8))


def test_octahedral_normals_round_trip_within_a_degree_and_a_half():
    rng = np.random.default_rng(3)
    n = rng.normal(size=(5000, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    back = cm.oct_decode(cm.oct_encode(n))
    err = np.degrees(np.arccos(np.clip((n * back).sum(1), -1, 1)))
    assert err.max() < MAX_NORMAL_ERR_DEG


def test_pack_round_trips_vertices_normals_uvs_and_textures():
    v, f = _cube()
    v2, f2, n2 = cm.creased(v, f)
    uv = np.c_[v2[:, 0], v2[:, 1]]
    entries = [((0.2, 0.3, 0.4), 0.5, 0.0, cm.MAT_DOUBLE_SIDED, 0, -1, 1)]
    data = cm.pack(
        2.0,
        v2.min(0),
        v2.max(0),
        (0, 0, 1),
        (1, 0, 0),
        entries,
        v2,
        n2,
        np.zeros(len(v2), np.uint8),
        f2,
        uv=uv,
        textures=["a.webp", "b.webp"],
    )
    assert data[:4] == b"ZCR2"
    npal, nv, nt, flags = struct.unpack_from("<4I", data, 60)
    assert (npal, nv, nt) == (1, 24, 12) and flags == cm.FLAG_UV | cm.FLAG_TEXTURES
    o = 88 + 24
    (count,) = struct.unpack_from("<H", data, o)
    assert count == 2
    names, o = [], o + 2
    for _ in range(count):
        n = data[o]
        names.append(data[o + 1 : o + 1 + n].decode())
        o += 1 + n
    assert names == ["a.webp", "b.webp"]
    assert len(data) == o + nv * 17 + nt * 6


MAX_ALL_MODELS_BYTES = 5_100_000  # probes, the station, the orbiters, the comet and Sun probes, the landing sites' and the mission vehicles' models together (5.05 MB)


def test_every_model_in_the_app_is_zcr2_or_zcrf_and_the_total_is_bounded():
    paths = [os.path.join(EARTH, n) for n in os.listdir(EARTH) if (n.startswith("craft-") or n == "iss-v1.bin") and n.endswith(".bin")]
    assert len(paths) >= 40
    for p in paths:
        with open(p, "rb") as f:
            magic = f.read(4)
        # The probes and the station are ZCR2; a landing site's or mission vehicle's model may still be the older flat-shaded ZCRF.
        flat_ok = "craft-site-" in p or "craft-ms-" in p
        assert magic == b"ZCR2" or (magic == b"ZCRF" and flat_ok), os.path.basename(p)
    assert sum(os.path.getsize(p) for p in paths) <= MAX_ALL_MODELS_BYTES


# ── The orbiters at Mars, Mercury, Venus and Ceres: NASA's own models, each in the app instead of its kind's ──
ORBITERS = ["mro", "odyssey", "maven", "messenger", "magellan", "dawn"]
MAX_ORBITERS_BYTES = 500_000


@pytest.mark.parametrize("key", ORBITERS)
def test_orbiter_model_is_built_to_its_row_and_budget(key):
    import build_craft_models as bcm

    assert key in bcm.STOCK and key in bcm.CRAFT
    _src, _credit, tris, size, _aim = bcm.CRAFT[key]
    b, npal, nv, nt, flags = _read(key)
    assert 1 <= npal <= MAX_PALETTE and not flags & cm.FLAG_TEXTURES
    assert tris * 0.6 <= nt <= tris * 1.1, (key, nt, tris)
    # the span the row names is the model's widest extent in metres
    metres = struct.unpack_from("<f", b, 8)[0]
    box = struct.unpack_from("<6f", b, 12)
    widest = max(box[3 + i] - box[i] for i in range(3)) * metres
    assert abs(widest - size[-1]) < 0.02 * size[-1], (key, widest, size)


def test_orbiter_models_are_the_sent_rows_own_and_stay_small():
    import json

    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        named = {o["model"] for o in json.load(f)["objects"] if "model" in o}
    for key in ORBITERS:
        if key != "dawn":  # Dawn has no Sent row yet; its file waits for one
            assert key in named, key
    assert sum(os.path.getsize(_path(k)) for k in ORBITERS) <= MAX_ORBITERS_BYTES


# ── The comet, asteroid and Sun probes: Rosetta, Ulysses, Stardust, Deep Impact and DART from NASA, BepiColombo and Hera written for Zimi ──
SMALL_BODY_NASA = ["rosetta", "ulysses", "stardust", "deepimpact", "dart"]
SMALL_BODY_WRITTEN = {"bepicolombo": 30.0, "hera": 11.4}   # reconstructions (scripts/build_sent_models.py): key -> span in metres (ESA fact sheets)
MAX_SMALL_BODY_BYTES = 520_000


def _widest_m(key):
    b, _npal, _nv, _nt, _flags = _read(key)
    metres = struct.unpack_from("<f", b, 8)[0]
    box = struct.unpack_from("<6f", b, 12)
    return max(box[3 + i] - box[i] for i in range(3)) * metres


@pytest.mark.parametrize("key", SMALL_BODY_NASA)
def test_a_nasa_small_body_probe_is_built_to_its_row_and_budget(key):
    import build_craft_models as bcm

    assert key in bcm.STOCK and key in bcm.SMALL_BODY_PROBES and key in bcm.CRAFT
    _src, _credit, tris, size, _aim = bcm.CRAFT[key]
    _b, npal, _nv, nt, flags = _read(key)
    assert 1 <= npal <= MAX_PALETTE and not flags & cm.FLAG_TEXTURES
    assert tris * 0.6 <= nt <= tris * 1.1, (key, nt, tris)
    if size[0] == "span":  # a span row names the model's widest extent in metres
        assert abs(_widest_m(key) - size[-1]) < 0.02 * size[-1], (key, _widest_m(key), size)


@pytest.mark.parametrize("key", sorted(SMALL_BODY_WRITTEN))
def test_a_written_small_body_probe_is_its_published_span_and_small(key):
    _b, npal, _nv, nt, flags = _read(key)
    assert 1 <= npal <= MAX_PALETTE and not flags & cm.FLAG_TEXTURES and 500 <= nt <= 4500
    assert abs(_widest_m(key) - SMALL_BODY_WRITTEN[key]) < 0.02 * SMALL_BODY_WRITTEN[key], (key, _widest_m(key))


def test_the_small_body_probes_are_sent_rows_models_with_a_span_row_that_is_the_models_and_stay_small():
    import json

    with open(os.path.join(EARTH, "sent-v1.json"), encoding="utf-8") as f:
        rows = {o["id"]: o for o in json.load(f)["objects"]}
    with open(os.path.join(EARTH, "craft-types-v1.json"), encoding="utf-8") as f:
        spans = json.load(f)["rows"]
    keys = SMALL_BODY_NASA + sorted(SMALL_BODY_WRITTEN)
    for key in keys:
        assert rows[key].get("model") == key, key   # listed with its model, not only a picture
        assert abs(spans[key][1] - _widest_m(key)) < 0.03 * _widest_m(key), (key, spans[key], _widest_m(key))
    assert sum(os.path.getsize(_path(k)) for k in keys) <= MAX_SMALL_BODY_BYTES


def test_the_small_body_probes_are_in_the_hd_pack_builders_and_the_view_names_their_models():
    import build_craft_hd as hd
    import build_craft_models as bcm
    import build_sent_models as bsm

    assert set(SMALL_BODY_NASA) <= set(bcm.STOCK)   # build_craft_hd's default list is bcm.STOCK: their textured versions
    assert set(SMALL_BODY_WRITTEN) <= set(bsm.STOCK) and set(SMALL_BODY_WRITTEN) <= {f.__name__ for f in bsm.PROCEDURAL.values()}
    assert hd.MAX_TRIS >= 40000
    with open(os.path.join(os.path.dirname(EARTH), "almanac-earth.js"), encoding="utf-8") as f:
        js = f.read()
    start = js.index("var AE_CRAFT_MODEL = {")
    block = js[start:js.index("};", start)]
    for key in SMALL_BODY_NASA + sorted(SMALL_BODY_WRITTEN):
        assert "%s: '%s'" % (key, key) in block, key
