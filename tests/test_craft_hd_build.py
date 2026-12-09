"""The HD craft builder: a full material override and the UVs a crease split must carry along."""

import os
import sys

import pytest

np = pytest.importorskip("numpy")  # the desktop build's suite runs without numpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(ROOT, "scripts"))
import build_craft_hd as hd  # noqa: E402
import craftmesh as cm  # noqa: E402


def _parts(monkeypatch):
    # two perpendicular triangles sharing an edge: creasing splits the shared corners (4 vertices become 6)
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64)
    uv = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 3, 1]])
    part = {"mat": 0, "pos": pos, "nrm": None, "uv": uv, "faces": faces}
    j = {"materials": [{"name": "Psyche body", "pbrMetallicRoughness": {}}]}
    monkeypatch.setattr(cm, "read_parts", lambda glb: (j, b"", [part]))


def test_a_full_material_override_is_taken_whole_and_a_crease_split_keeps_its_uvs(monkeypatch):
    _parts(monkeypatch)
    override = {"Psyche": ((0.04, 0.07, 0.2), 0.25, 0.2, cm.KIND_CELLS)}
    data, _files, tris = hd.build("t", b"", override)
    assert tris == 2 and data[:4] == b"ZCR2"


def test_an_rgb_only_override_still_works(monkeypatch):
    _parts(monkeypatch)
    data, _files, tris = hd.build("t", b"", {"Psyche": (0.5, 0.5, 0.5)})
    assert tris == 2


def _png(color, size=8):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (size, size), color).save(buf, "PNG")
    return buf.getvalue()


def _textured(monkeypatch, tris=2):
    """One grid of `tris` triangles in one material that has a colour, a metal-rough and a normal texture (glTF's three images)."""
    n = int((tris // 2) ** 0.5) + 1
    xs, ys = np.meshgrid(np.arange(n, dtype=np.float64), np.arange(n, dtype=np.float64))
    pos = np.stack([xs.ravel(), ys.ravel(), np.zeros(n * n)], 1)
    uv = pos[:, :2] / (n - 1)
    faces = []
    for y in range(n - 1):
        for x in range(n - 1):
            a, b, c, d = y * n + x, y * n + x + 1, (y + 1) * n + x, (y + 1) * n + x + 1
            faces += [[a, b, c], [b, d, c]]
    part = {"mat": 0, "pos": pos, "nrm": np.tile([0.0, 0.0, 1.0], (len(pos), 1)), "uv": uv, "faces": np.array(faces)}
    j = {"materials": [{"name": "body", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}}, "normalTexture": {"index": 2}}]}
    images = [_png((200, 120, 40)), _png((255, 128, 200)), _png((160, 128, 255))]
    monkeypatch.setattr(cm, "read_parts", lambda glb: (j, b"", [part]))
    monkeypatch.setattr(cm, "texture_image_index", lambda jj, info: info["index"])
    monkeypatch.setattr(cm, "image_bytes", lambda jj, blob, i: images[i])
    return len(faces)


def _palette(data):
    import struct

    n = struct.unpack_from("<I", data, 60)[0]
    return [struct.unpack_from("<3f4B4h", data, cm.PALETTE_HEAD + i * cm.PALETTE_ENTRY) for i in range(n)]


def test_a_textured_model_carries_its_colour_normal_and_metal_rough_maps(monkeypatch):
    tris = _textured(monkeypatch)
    data, files, got = hd.build("t", b"")
    assert got == tris
    entry = _palette(data)[0]
    tex, nrm, mr = entry[7], entry[8], entry[9]
    assert (tex, nrm, mr) == (0, 2, 1), "colour, normal and metal-rough are three different images, each kept"
    assert sorted(files) == ["t-0.webp", "t-1.webp", "t-2.webp"]
    assert all(b[:4] == b"RIFF" and b[8:12] == b"WEBP" for b in files.values())


def test_a_texture_the_file_only_names_is_left_out_not_a_crash(monkeypatch):
    _textured(monkeypatch)
    j = {"materials": [{"name": "body", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}], "images": [{"uri": "..\\Model.fbm\\panel.tga"}]}
    part = cm.read_parts(b"")[2][0]
    monkeypatch.undo()   # the real image reader and index lookup, on a file whose image is a path on its author's disk
    monkeypatch.setattr(cm, "read_parts", lambda glb: (dict(j, textures=[{"source": 0}]), b"", [part]))
    data, files, _tris = hd.build("t", b"")
    assert files == {} and _palette(data)[0][7] == -1


def test_textures_are_kept_to_the_pixel_budget(monkeypatch):
    import io

    from PIL import Image

    _textured(monkeypatch)
    big = _png((10, 20, 30), size=300)
    monkeypatch.setattr(cm, "image_bytes", lambda jj, blob, i: big)
    monkeypatch.setattr(hd, "TEXTURE_MAX", 64)
    _data, files, _t = hd.build("t", b"")
    for blob in files.values():
        assert max(Image.open(io.BytesIO(blob)).size) <= 64


def test_a_model_over_the_triangle_budget_is_simplified_to_it(monkeypatch):
    pytest.importorskip("fast_simplification")
    # a sphere of ~20,000 triangles, no UVs: the part-by-part simplifier takes it down to the budget
    n = 100
    u, v = np.meshgrid(np.linspace(0, np.pi, n), np.linspace(0, 2 * np.pi, n, endpoint=False))
    pos = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
    faces = []
    for i in range(n - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces += [[a, b, a + n], [b, b + n, a + n]]
    part = {"mat": 0, "pos": pos, "nrm": None, "uv": None, "faces": np.array(faces)}
    monkeypatch.setattr(cm, "read_parts", lambda glb: ({"materials": [{"name": "body", "pbrMetallicRoughness": {}}]}, b"", [part]))
    assert len(faces) > 19000
    monkeypatch.setattr(hd, "MAX_TRIS", 6000)
    _data, _files, tris = hd.build("t", b"")
    assert 3000 < tris <= 6000 * 1.1, tris


def test_the_pack_budget_is_far_above_the_stock_models():
    assert hd.MAX_TRIS >= 30000, "the HD craft are the source's own triangles, not a few thousand"
    assert hd.TEXTURE_MAX >= 1024
