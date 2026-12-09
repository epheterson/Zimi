"""A world drawn close up holds still: Mars's tiles at the nearest the camera may come, and Stand here's ground while the head turns.

Mars sits thousands of Earth radii from the scene's origin. Its tiles reach the GPU as float32, so the picture is steady only while every tile is placed by a
camera-relative matrix made in double precision (the vertex shader multiplies the tile's own small coordinates by it, never a world position). The first test
reads the real tile meshes, rounds what the GPU rounds (the matrix, the projection, each product and sum), turns the view a hair a frame, and bounds how far a
vertex's drawn place moves from the exact one, and how much that error changes from one frame to the next (the part a person sees as wiggling).

Run: pytest tests/test_almanac_mars_steady_browser.py -v
"""

import os
import pathlib
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tests.kit_almanac_hd_browser as hd
from browser_slots import WEBGL_ARGS

# Local gate: Mars held still while the camera nears and the head turns.
pytestmark = pytest.mark.local_gate

GL_ARGS = WEBGL_ARGS + ["--disable-accelerated-2d-canvas"]
MARS_LEVEL = 3
FRAMES = 40
TURN = 0.0007          # radians the view turns a frame: a slow drag
ERROR_PX = 0.02        # how far a vertex's drawn place may be from the exact one, at the nearest the camera may come
JITTER_PX = 0.02       # how far that error may change between two frames

# The tiles' vertices as the GPU places them, against the exact place: the matrix and the projection rounded to float32, the sums rounded as the shader does.
MEASURE = """([frames, turn]) => new Promise((resolve) => {
  const S = _ae.gl, T = S.THREE, cam = S.camera, f = Math.fround;
  const b = S.hd.bodies.find(x => x.key === 'mars');
  const half = [_ae.w / 2, _ae.h / 2];
  let prev = null, worst = 0, jitter = 0, seen = 0, n = 0;
  function place(m, P, p, round) {
    const r = round ? f : (v => v), e = m.elements.map(r), q = P.elements.map(r);
    const x = p[0], y = p[1], z = p[2];
    const v = [0, 1, 2].map(i => r(r(r(r(e[i] * x) + r(e[4 + i] * y)) + r(e[8 + i] * z)) + e[12 + i]));
    const c = [0, 1, 2, 3].map(i => r(r(r(r(q[i] * v[0]) + r(q[4 + i] * v[1])) + r(q[8 + i] * v[2])) + q[12 + i]));
    return c[3] > 0 ? [c[0] / c[3] * half[0], c[1] / c[3] * half[1]] : null;
  }
  function frame() {
    cam.updateMatrixWorld(true);
    cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    const out = [];
    b.drawn.forEach(node => {
      const mesh = node.mesh; if (!mesh || !mesh.visible) return;
      mesh.updateMatrixWorld(true);
      const mv = new T.Matrix4().multiplyMatrices(cam.matrixWorldInverse, mesh.matrixWorld);
      const pos = mesh.geometry.attributes.position, stride = Math.max(1, Math.floor(pos.count / 40));
      for (let i = 0; i < pos.count; i += stride) {
        const p = [pos.getX(i), pos.getY(i), pos.getZ(i)];
        const exact = place(mv, cam.projectionMatrix, p, false), gpu = place(mv, cam.projectionMatrix, p, true);
        out.push(exact && gpu && Math.abs(exact[0]) < half[0] * 1.2 && Math.abs(exact[1]) < half[1] * 1.2 ? [gpu[0] - exact[0], gpu[1] - exact[1]] : null);
      }
    });
    if (prev && prev.length === out.length) out.forEach((e, i) => {
      if (!e || !prev[i]) return;
      seen++; worst = Math.max(worst, Math.hypot(e[0], e[1]));
      jitter = Math.max(jitter, Math.hypot(e[0] - prev[i][0], e[1] - prev[i][1]));
    });
    prev = out;
    if (++n < frames) { _ae.az += turn; _ae.dirty = true; _aeKick(); requestAnimationFrame(() => requestAnimationFrame(frame)); }
    else resolve({ worst: worst, jitter: jitter, seen: seen, dist: _ae.dist, altKm: (_ae.dist - AE_TARGETS.mars.surface) * AE_EARTH_RADIUS_KM, tiles: b.drawn.length, levels: b.drawn.map(t => t.z) });
  }
  requestAnimationFrame(frame);
})"""


@pytest.fixture(scope="module")
def mars_view(tmp_path_factory):
    import threading  # noqa: F401

    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    import zimi.server as srv

    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    env.setitem(hd.LEVELS, "planets/mars", MARS_LEVEL)
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    httpd = hd._serve(pathlib.Path(tmp_path_factory.mktemp("mars")), "flavour")
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg, _ = hd._open_earth(br, "http://127.0.0.1:%d" % httpd.server_address[1], base="/w/zimi_almanac_")
        try:
            yield pg
        finally:
            ctx.close()
            br.close()
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
    env.undo()


def test_mars_tiles_stay_put_at_the_nearest_approach_while_the_view_turns(mars_view):
    pg = mars_view
    pg.evaluate("() => _aePreset('mars')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'mars'", timeout=hd.WAIT_MS, polling=250)
    pg.evaluate("() => { _ae.dist = AE_TARGETS.mars.min; _ae.dirty = true; _aeKick(); }")
    hd._settle(pg, "() => { const b = _ae.gl.hd && _ae.gl.hd.bodies.find(x => x.key === 'mars'); return b && b.drawn.length && b.drawn.every(n => n.z === " + str(MARS_LEVEL) + "); }")
    got = pg.evaluate(MEASURE, [FRAMES, TURN])
    assert got["seen"] > 100, "too few vertices were measured: %r" % got
    # The tiles are placed by the camera-relative matrix and nothing else: through a world position (thousands of Earth radii out, float32 steps of
    # kilometres) the surface would shake by whole pixels.
    shader = pg.evaluate("() => _ae.gl.hd.bodies.find(x => x.key === 'mars').drawn[0].mesh.material.vertexShader")
    assert "gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);" in shader
    assert "viewMatrix * w" not in shader
    assert got["worst"] < ERROR_PX, got
    assert got["jitter"] < JITTER_PX, got


