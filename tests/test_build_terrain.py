"""scripts/build_terrain.py: heights from a source raster to the shipped 1024 x 512 map and the Almanac HD tiles.

Synthetic rasters stand in for the downloads (they are hundreds of MB to 2 GB): an uncompressed 16-bit strip file
(the planetary mosaics' layout, read straight off the disk), a raster whose left edge is longitude 0 (Mercury's, rolled
to -180..180), holes filled, the coarse file's header and size, and a tile's 16-bit heights surviving lossless WebP.
"""

import importlib.util
import os
import struct

import pytest

# The terrain build's own tools, which a machine that never builds terrain need not have.
BUILD_TOOLS = "opt-in: the terrain build's tools (numpy, Pillow, scipy) are not installed"
np = pytest.importorskip("numpy", reason=BUILD_TOOLS)
Image = pytest.importorskip("PIL.Image", reason=BUILD_TOOLS)
pytest.importorskip("scipy.ndimage", reason=BUILD_TOOLS)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def bt(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "build_terrain_under_test", os.path.join(ROOT, "scripts", "build_terrain.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "MASTER_W", 64)
    monkeypatch.setattr(mod, "MASTER_H", 32)
    monkeypatch.setattr(mod, "COARSE_W", 16)
    monkeypatch.setattr(mod, "COARSE_H", 8)
    return mod


def _source(tmp_path, raster):
    path = str(tmp_path / "src.tif")
    Image.fromarray(raster.astype(np.uint16)).save(
        path
    )  # uncompressed strips, one 16-bit sample a pixel
    return path


def _use(bt, monkeypatch, path, **spec):
    base = {
        "url": "x",
        "lon0": -180,
        "scale": 1.0,
        "offset": 0.0,
        "nodata": None,
        "shift": 0.0,
    }
    base.update(spec)
    monkeypatch.setitem(bt.SOURCES, "t", base)
    monkeypatch.setattr(bt, "source_path", lambda key, cache, update=False: path)


def test_a_strip_file_is_read_and_averaged_to_the_master(bt, monkeypatch, tmp_path):
    raster = np.tile(
        np.arange(256, dtype=np.uint16) * 10, (128, 1)
    )  # height rises eastward, 10 m a column
    _use(bt, monkeypatch, _source(tmp_path, raster))
    m = bt.master("t", str(tmp_path))
    assert m.shape == (32, 64)
    # Master column 0 averages source columns 0..3 (a 4:1 reduction): 15 m; the last, 2535 m.
    assert m[0, 0] == pytest.approx(15, abs=0.01) and m[-1, -1] == pytest.approx(
        2535, abs=0.01
    )
    assert (np.diff(m[0]) > 0).all()


def test_scale_offset_and_the_reference_shift_apply(bt, monkeypatch, tmp_path):
    raster = np.full((64, 128), 40000, dtype=np.uint16)
    _use(
        bt,
        monkeypatch,
        _source(tmp_path, raster),
        scale=0.5,
        offset=-10000.0,
        shift=300.0,
    )
    assert bt.master("t", str(tmp_path)).mean() == pytest.approx(
        40000 * 0.5 - 10000 + 300
    )


def test_a_picture_that_starts_at_longitude_0_is_turned_to_minus_180(
    bt, monkeypatch, tmp_path
):
    raster = np.zeros((64, 128), dtype=np.uint16)
    raster[:, :32] = 1000  # longitudes 0..90 east
    _use(bt, monkeypatch, _source(tmp_path, raster), lon0=0)
    m = bt.master("t", str(tmp_path))
    east = m[:, 32 + 0 : 32 + 16]  # master columns for longitude 0..90
    assert (east == 1000).all() and (m[:, :32] == 0).all()


def test_holes_are_filled_from_what_is_round_them(bt, monkeypatch, tmp_path):
    raster = np.full((64, 128), 500, dtype=np.uint16)
    raster[:8] = 0  # the polar rows have no data
    _use(bt, monkeypatch, _source(tmp_path, raster), nodata=0)
    m = bt.master("t", str(tmp_path))
    assert (
        np.isfinite(m).all()
        and m.min() == pytest.approx(500)
        and m.max() == pytest.approx(500)
    )


def test_the_shipped_map_has_its_header_and_size(bt):
    m = np.arange(32 * 64, dtype=np.float32).reshape(32, 64) - 1000
    data = bt.coarse_bytes(m)
    assert (
        data[:4] == b"ZTRN"
        and struct.unpack("<BBHH", data[4:10]) == (2, 0, 16, 8)
        and len(data) == 10 + 16 * 8 * 2
    )
    back = bt.decode_heights(data[10:], 16, 8)
    assert back[0, 0] == round(bt.block_mean(m, 16, 8)[0, 0])


def test_the_planes_give_back_every_height_to_the_metre(bt):
    rng = np.random.default_rng(3)
    a = np.clip(np.cumsum(rng.integers(-300, 300, (40, 64)), axis=1), -9000, 21000).astype("<i2")
    a[5, :] = [-16000, 16000] * 32   # a very wide step between neighbours
    got = bt.decode_heights(bt.encode_heights(a), 64, 40)
    assert (got == a).all()


def test_a_tile_keeps_its_heights_through_lossless_webp(bt, tmp_path):
    heights = np.linspace(-9000, 21000, 256 * 256).reshape(256, 256)
    path = str(tmp_path / "t.webp")
    bt._save_tile(heights, path)
    px = np.asarray(Image.open(path).convert("RGB")).astype(np.int32)
    got = px[..., 0] * 256 + px[..., 1] - bt.TILE_OFFSET
    assert np.abs(got - np.rint(heights)).max() == 0


def test_the_tile_pyramid_has_every_level(bt, monkeypatch, tmp_path):
    raster = np.tile(np.arange(256, dtype=np.uint16) * 10, (128, 1))
    _use(bt, monkeypatch, _source(tmp_path, raster))
    monkeypatch.setattr(
        bt, "TILE", 8
    )  # tiny tiles: level z holds 2^(z+1) x 2^z of them, 8 px each
    monkeypatch.setattr(bt, "MASTER_W", 8 * 2**3 * 2)
    monkeypatch.setattr(bt, "MASTER_H", 8 * 2**3)
    out = str(tmp_path / "out")
    assert bt.terrain_tiles("t", str(tmp_path), out, max_level=3) == 3
    for z in range(4):
        n = len(
            [
                f
                for _r, _d, fs in os.walk(os.path.join(out, "terrain", "t", str(z)))
                for f in fs
            ]
        )
        assert n == 2 ** (z + 1) * 2**z


def test_the_deepest_level_keeps_the_source_size_and_the_rest_are_full_tiles(bt, monkeypatch, tmp_path):
    # A source 256 px round (0.71 px a degree) with tiles of 8: level 4's 32 columns hold 8 px each; level 5 would
    # magnify. Cut natively at level 5 the deepest tiles are 4 px, every level above a full tile.
    raster = np.tile(np.arange(256, dtype=np.uint16) * 10, (128, 1))
    _use(bt, monkeypatch, _source(tmp_path, raster))
    monkeypatch.setattr(bt, "TILE", 8)
    out = str(tmp_path / "out")
    assert bt.native_level("t", str(tmp_path)) == 4
    assert bt.terrain_tiles("t", str(tmp_path), out, max_level=5, native=True) == 5
    assert bt.TOP_PX["t"] == 4
    with Image.open(os.path.join(out, "terrain", "t", "5", "0", "0.webp")) as t:
        assert t.size == (4, 4)
    with Image.open(os.path.join(out, "terrain", "t", "4", "0", "0.webp")) as t:
        assert t.size == (8, 8)


def test_a_hole_is_filled_smoothly_and_the_ground_round_it_is_kept(bt):
    a = np.full((64, 128), 100.0, dtype=np.float32)
    a[:, 64:] = 300.0
    a[:20, :] = np.nan   # a pole never seen
    out = bt._fill_holes(a)
    assert not np.isnan(out).any()
    assert np.array_equal(out[20:], a[20:])   # measured ground untouched
    assert 100.0 <= out[:20].min() and out[:20].max() <= 300.0


def test_the_sources_are_pinned_and_public_domain_bodies_only():
    spec = importlib.util.spec_from_file_location(
        "bt_pins", os.path.join(ROOT, "scripts", "build_terrain.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert set(mod.PINS) == set(mod.SOURCES)
    assert set(mod.SOURCES) == {"earth", "moon", "mars", "venus", "mercury", "ceres", "vesta", "pluto", "charon", "phobos", "enceladus"}
    # Every body with a shipped map is one the view can stand on.
    src = open(
        os.path.join(ROOT, "zimi", "static", "almanac-earth.js"), encoding="utf-8"
    ).read()
    for k in mod.SOURCES:
        assert "'%s'" % k in src.split("var AE_STAND_KEYS = ")[1].split(";")[0]
        path = os.path.join(ROOT, "zimi", "static", "earth", "terrain-%s-v2.bin" % k)
        with open(path, "rb") as fh:
            head = fh.read(10)
        w, h = struct.unpack("<HH", head[6:10])   # each shipped map's own size: the file is whole
        assert os.path.getsize(path) == 10 + w * h * 2 and w >= 256


def test_the_land_mask_survives_its_runs_and_the_shipped_file_is_whole():
    spec = importlib.util.spec_from_file_location("bl_under_test", os.path.join(ROOT, "scripts", "build_landmask.py"))
    bl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bl)
    rng = np.random.default_rng(3)
    mask = (rng.random((16, 40)) > 0.6).astype(np.uint8)
    mask[0, :] = 1   # a row that starts on land, and one that is all sea
    mask[1, :] = 0
    assert (bl.decode(bl.encode(mask)) == mask).all()
    shipped = open(os.path.join(ROOT, "zimi", "static", "earth", "land-v1.bin"), "rb").read()
    full = bl.decode(shipped)
    assert full.shape == (bl.HEIGHT, bl.WIDTH) and 0.28 < full.mean() < 0.38
    assert full[int((90 - 38.5) / 180 * bl.HEIGHT), int((180 - 98) / 360 * bl.WIDTH)] == 1   # Kansas
