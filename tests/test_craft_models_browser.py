"""The spacecraft in the 3D view, in a real browser: every stock craft builds and draws with its own shader, the Almanac
HD tier takes over when its ZIM has the craft and leaves the stock mesh when it does not.

Webb's mirror shows its hexagonal segments (a lattice the surface shader joins in, which a string joined before its `var` ran silently drops).

Software GL (swiftshader), so nothing here times a frame. Run: pytest tests/test_craft_models_browser.py -v
"""

import base64
import io
import json
import os
import re
import sys
import threading

import pytest

np = pytest.importorskip("numpy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.append(os.path.join(ROOT, "scripts"))
import craftmesh as cm  # noqa: E402

from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS
STATIC_DIR = os.path.join(ROOT, "zimi", "static")
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 240_000
STOCK = ["iss", "voyager", "pioneer", "juno", "parker", "webb", "galileo", "cassini", "kepler", "newhorizons", "clipper", "osirisrex", "psyche", "lucy", "hubble", "chandra", "gaia", "mro", "odyssey", "maven", "messenger", "magellan", "dawn", "rosetta", "ulysses", "stardust", "deepimpact", "dart", "bepicolombo", "hera"]
HD_PATH = "/w/zimi_almanac_hd/craft/"

# Build every craft, draw once, and report the GL error, every program's diagnostics, and what the craft is made of.
BUILD_ALL = """async (keys) => {
  var S = _ae.gl, gl = S.renderer.getContext(), out = {};
  for (var key of keys) {
    _aeCraftLoad(key);
    for (var i = 0; i < 400 && !_aeCraftData(key); i++) await new Promise(function (r) { setTimeout(r, 50); });
    var d = _aeCraftData(key);
    if (!d) { out[key] = { loaded: false }; continue; }
    var I = _aeCraftBuild(S, key);
    I.root.visible = true;
    S.renderer.render(S.scene, S.camera);
    out[key] = { loaded: true, normals: !!d.nrm, tris: d.idx.length / 3, parts: I.parts.length, palette: d.look.length };
    S.scene.remove(I.root);
  }
  out.glError = gl.getError();
  out.failed = S.renderer.info.programs.filter(function (p) { return p.diagnostics; }).length;
  return out;
}"""

# A craft asked to take its HD model: the index, the model and its texture fetched, then its meshes built.
HD_SWAP = """async (key) => {
  var S = _ae.gl, d = _aeCraftData(key);
  var I = _aeCraftBuild(S, key);
  I.root.visible = true;
  AE_CRAFT_HD_PX = 0;
  for (var i = 0; i < 200 && I.hd === undefined; i++) { _aeCraftHdRequest(I, [0, 0, 0]); await new Promise(function (r) { setTimeout(r, 50); }); }
  S.renderer.render(S.scene, S.camera);
  var gl = S.renderer.getContext();
  return { hd: I.hd, stockShown: I.stock.some(function (p) { return p.mesh.visible; }), parts: I.parts.length,
    mapped: I.parts.some(function (p) { return p.mesh.material.defines.CRAFT_MAP === 1; }),
    metalRough: I.parts.some(function (p) { return p.mesh.material.defines.CRAFT_MR === 1; }),
    normalMapped: I.parts.some(function (p) { return p.mesh.material.defines.CRAFT_NMAP === 1; }), glError: gl.getError(),
    failed: S.renderer.info.programs.filter(function (p) { return p.diagnostics; }).length };
}"""


def _hd_assets():
    """A one-cube HD craft with a texture, as the builder writes it."""
    from PIL import Image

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
    v, f, n = cm.creased(v, np.array(f))
    uv = v[:, :2]
    entries = [((1, 1, 1), 0.5, 0.0, cm.MAT_DOUBLE_SIDED, 0, 1, 2)]   # colour, normal and metal-rough maps
    data = cm.pack(
        1.0,
        v.min(0),
        v.max(0),
        (0, 0, 1),
        (1, 0, 0),
        entries,
        v,
        n,
        np.zeros(len(v), np.uint8),
        f,
        uv=uv,
        textures=["t.webp", "n.webp", "m.webp"],
    )
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 120, 40)).save(buf, "WEBP")
    nbuf = io.BytesIO()
    Image.new("RGB", (4, 4), (160, 128, 255)).save(nbuf, "WEBP")   # a tilted normal in tangent space
    mbuf = io.BytesIO()
    Image.new("RGB", (4, 4), (255, 128, 200)).save(mbuf, "WEBP")
    index = {
        "models": {
            "voyager": {
                "file": "voyager.zcr2",
                "tris": len(f),
                "bytes": len(data),
                "credit": "test",
            }
        }
    }
    return {
        "index.json": (json.dumps(index).encode(), "application/json"),
        "voyager.zcr2": (data, "application/octet-stream"),
        "t.webp": (buf.getvalue(), "image/webp"),
        "n.webp": (nbuf.getvalue(), "image/webp"),
        "m.webp": (mbuf.getvalue(), "image/webp"),
    }


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("craftview")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


def _open(br, served, hd=None):
    ctx = br.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        % (PLACE, PLACE)
    )
    if hd is not None:

        def serve(route):
            name = route.request.url.split(HD_PATH)[1].split("?")[0]
            if name in hd:
                body, mime = hd[name]
                route.fulfill(body=body, content_type=mime)
            else:
                route.fulfill(status=404, body="")

        ctx.route("**" + HD_PATH + "**", serve)
        # The HD set counts as installed only when the server says so (_ae.hdInstalled) and its hd.json lists craft: say both.
        ctx.route(
            "**/w/zimi_almanac_hd/hd.json",
            lambda route: route.fulfill(body=json.dumps({"layers": {}, "craft": True}), content_type="application/json"),
        )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on(
        "console",
        lambda m: (
            errors.append(m.text) if m.type == "error" and "404" not in m.text else None
        ),
    )
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
        timeout=120_000,
    )
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
        timeout=READY_MS,
        polling=200,
    )
    if hd is not None:
        pg.evaluate("() => { _ae.hdInstalled = true; _ae.hdSt = { base: '/w/zimi_almanac_hd/' }; }")
    return ctx, pg, errors


@pytest.fixture(scope="module")
def browser(served):  # after served: its availability probe runs its own Playwright
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        yield br
        br.close()


def test_every_stock_craft_builds_and_draws(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        out = pg.evaluate(BUILD_ALL, STOCK)
        for key in STOCK:
            assert out[key]["loaded"], key
            assert out[key]["normals"], "%s is shaded flat: no normals" % key
            assert 1 <= out[key]["palette"] <= 12
        assert out["iss"]["parts"] == 2, "the station's arrays turn on their own mesh"
        assert out["glError"] == 0
        assert out["failed"] == 0, "a craft shader did not compile"
        assert errors == []
    finally:
        ctx.close()


def test_hd_craft_replaces_the_stock_mesh(browser, served):
    ctx, pg, errors = _open(browser, served, hd=_hd_assets())
    try:
        pg.evaluate("() => _aeCraftLoad('voyager')")
        pg.wait_for_function("() => !!_aeCraftData('voyager')", timeout=60_000)
        out = pg.evaluate(HD_SWAP, "voyager")
        assert out["hd"] is True
        assert out["stockShown"] is False and out["mapped"] is True
        assert out["normalMapped"] is True and out["metalRough"] is True, out   # the pack's PBR maps reach the shader
        assert out["glError"] == 0 and out["failed"] == 0
        assert errors == []
    finally:
        ctx.close()


def test_craft_without_hd_stays_stock(browser, served):
    for hd in (
        {},
        {"index.json": (json.dumps({"models": {}}).encode(), "application/json")},
    ):
        ctx, pg, errors = _open(browser, served, hd=hd)
        try:
            pg.evaluate("() => _aeCraftLoad('voyager')")
            pg.wait_for_function("() => !!_aeCraftData('voyager')", timeout=60_000)
            out = pg.evaluate(HD_SWAP, "voyager")
            assert out["hd"] is None and out["stockShown"] is True
            assert out["glError"] == 0
            assert errors == []
        finally:
            ctx.close()


# A site model's clone asks for its HD model: the clone keeps its stock meshes, hidden, and gets the full one.
SITE_HD = """async (key) => {
  var S = _ae.gl, I = _aeCraftBuild(S, key), root = I.root.clone();
  _aeCraftSiteHd(I, root);
  for (var i = 0; i < 200 && !(I.siteHd && I.siteHd.state >= 2); i++) await new Promise(function (r) { setTimeout(r, 50); });
  S.scene.add(root); root.visible = true;
  S.renderer.render(S.scene, S.camera);
  var meshes = root.children.filter(function (c) { return c.isMesh || c.isGroup; });
  return { state: I.siteHd.state, stockHidden: root.children.filter(function (c) { return c.isMesh; }).every(function (c) { return !c.visible; }),
    added: root.children.some(function (c) { return c.isGroup && c.children.length > 0; }), glError: S.renderer.getContext().getError() };
}"""


def test_site_model_clone_takes_the_hd_model(browser, served):
    ctx, pg, errors = _open(browser, served, hd=_hd_assets())
    try:
        pg.evaluate("() => _aeCraftLoad('voyager')")
        pg.wait_for_function("() => !!_aeCraftData('voyager')", timeout=60_000)
        out = pg.evaluate(SITE_HD, "voyager")
        assert out["state"] == 3 and out["stockHidden"] and out["added"] and out["glError"] == 0
        assert errors == []
    finally:
        ctx.close()


def test_site_model_clone_without_hd_is_untouched(browser, served):
    ctx, pg, errors = _open(browser, served, hd={})
    try:
        pg.evaluate("() => _aeCraftLoad('voyager')")
        pg.wait_for_function("() => !!_aeCraftData('voyager')", timeout=60_000)
        out = pg.evaluate(SITE_HD, "voyager")
        assert out["state"] == 2 and not out["stockHidden"] and not out["added"]
    finally:
        ctx.close()


# A probe whose model only the HD pack carries (the Sent chooser's craft, hd/craft/<key>.zcr2): it takes the pack's model once the
# craft index lists it, and stays a dot without the pack.
HD_ONLY_JOIN = """async (installed) => {
  _ae.hdInstalled = installed; _ae.hdSt = { base: '/w/zimi_almanac_hd/' };
  for (var i = 0; i < 100; i++) { _aeCraftHdOnlyJoin(); if (AE_CRAFT_MODEL.juice || (_aeCraftHd.index !== undefined)) break; await new Promise(function (r) { setTimeout(r, 50); }); }
  _aeCraftHdOnlyJoin();
  var joined = AE_CRAFT_MODEL.juice || null, loaded = false;
  if (joined) {
    _aeCraftLoad(joined);
    for (var j = 0; j < 100 && !_aeCraftData(joined); j++) await new Promise(function (r) { setTimeout(r, 50); });
    loaded = !!_aeCraftData(joined);
  }
  return { joined: joined, loaded: loaded, failed: !!(_aeCraft.juice && _aeCraft.juice.failed) };
}"""


def _hd_only_assets():
    assets = _hd_assets()
    index = json.loads(assets["index.json"][0])
    index["models"] = {"juice": dict(index["models"]["voyager"], file="juice.zcr2")}
    return {
        "index.json": (json.dumps(index).encode(), "application/json"),
        "juice.zcr2": assets["voyager.zcr2"],
        "t.webp": assets["t.webp"],
    }


def _route_manifest(ctx, craft=True):
    ctx.route(
        "**/w/zimi_almanac_hd/hd.json",
        lambda route: route.fulfill(body=json.dumps({"layers": {}, "craft": craft}), content_type="application/json"),
    )


def test_a_probe_takes_the_hd_packs_model_when_the_pack_has_it(browser, served):
    ctx, pg, errors = _open(browser, served, hd=_hd_only_assets())
    try:
        _route_manifest(ctx)
        out = pg.evaluate(HD_ONLY_JOIN, True)
        assert out["joined"] == "juice" and out["loaded"] is True and out["failed"] is False, out
        assert errors == []
    finally:
        ctx.close()


def test_a_probe_stays_a_dot_without_the_hd_pack_or_its_model(browser, served):
    for installed, hd, craft in ((False, _hd_only_assets(), True), (True, {}, False), (True, {"index.json": (json.dumps({"models": {}}).encode(), "application/json")}, True)):
        ctx, pg, errors = _open(browser, served, hd=hd)
        try:
            _route_manifest(ctx, craft)
            out = pg.evaluate(HD_ONLY_JOIN, installed)
            assert out["joined"] is None and out["failed"] is False, (installed, out)
            assert errors == []
        finally:
            ctx.close()


RETIRED = """async () => {
  _aeTracksLoad();
  for (var i = 0; i < 200 && !(_aeTracks && _aeSent && _aeSent.objects); i++) await new Promise(function (r) { setTimeout(r, 50); });
  var jd = Date.now() / MS_PER_DAY + JD_UNIX_EPOCH, out = {};
  ['spitzer', 'kepler', 'gaia'].forEach(function (k) {
    var t = _aeTracks.tracks[k], o = _aeSent.objects.filter(function (x) { return x.id === k; })[0], now = _aeSentNow(o);
    out[k] = { held: !!_aeTrackAt(t, jd), strict: _aeTrackAt(t, jd, true), word: now.word, go: now.go, section: _aeSentSection(now).key,
      placed: _aeTrackAt(t, t.jd1 + 5000).join() === _aeTrackAt(t, t.jd1).join() };
  });
  return out;
}"""


def test_a_retired_craft_is_held_at_its_last_known_place(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        pg.evaluate("() => _aeSentStart()")
        pg.wait_for_function("() => typeof _aeSentLoad === 'function' && !!_aeSent && !!_aeSent.objects", timeout=60_000)
        out = pg.evaluate(RETIRED)
        for k in ("spitzer", "kepler", "gaia"):
            assert out[k] == {"held": True, "strict": None, "word": "sent_retired", "go": "craft", "section": "sent_h_retired", "placed": True}, (k, out[k])
        pg.evaluate("async () => { for (const k of ['spitzer', 'gaia']) { _aePreset(k); await new Promise(function (r) { setTimeout(r, 2500); }); } }")
        assert errors == []
    finally:
        ctx.close()


# One craft in the dark (no Sun on it, no world's glow) before the camera, drawn alone in each light mode: how much light it gives back.
DARK_SIDE = """async (key) => {
  var S = _ae.gl, THREE = S.THREE, d = _aeCraftData(key), I = _aeCraftBuild(S, key), cam = S.camera, out = {};
  I.root.visible = true;
  var spanRe = d.span * d.metres / 1000 / AE_EARTH_RADIUS_KM;
  I.root.position.copy(cam.position.clone().addScaledVector(new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion), spanRe * 3));
  I.root.updateMatrixWorld(true);
  var keep = [];
  S.scene.children.forEach(function (c) { if (c !== I.root) { keep.push([c, c.visible]); c.visible = false; } });
  var near = cam.near, far = cam.far;
  cam.near = spanRe * 0.05; cam.far = spanRe * 20; cam.updateProjectionMatrix(); cam.updateMatrixWorld(true);
  I.uni.lit.value = 0; I.uni.earthLight.value = 0; I.uni.fade.value = 1; I.uni.shadowOn.value = 0;
  I.uni.sunView.value.set(0.3, 0.2, 0.9).normalize();
  S.renderer.setClearColor(0x000000, 1);
  var gl = S.renderer.getContext();
  AE_CRAFT_LIGHT_MODES.forEach(function (mode) {
    _aeCraftSetLightMode(mode);
    _aeCraftApplyLight(I.uni, key);
    S.renderer.render(S.scene, cam);
    var W = gl.drawingBufferWidth, H = gl.drawingBufferHeight, buf = new Uint8Array(W * H * 4), sum = 0;
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, buf);
    for (var p = 0; p < buf.length; p += 4) sum += buf[p] + buf[p + 1] + buf[p + 2];
    out[mode] = sum;
  });
  keep.forEach(function (k) { k[0].visible = k[1]; });
  cam.near = near; cam.far = far; cam.updateProjectionMatrix();
  S.scene.remove(I.root);
  out.glError = gl.getError();
  return out;
}"""


@pytest.mark.parametrize("key", ["voyager", "hubble", "mro"])
def test_the_light_modes_brighten_the_dark_side_in_order(browser, served, key):
    ctx, pg, errors = _open(browser, served)
    try:
        pg.evaluate("(k) => _aeCraftLoad(k)", key)
        pg.wait_for_function("(k) => !!_aeCraftData(k)", arg=key, timeout=60_000)
        out = pg.evaluate(DARK_SIDE, key)
        assert out["glError"] == 0
        assert out["true"] < out["balanced"] < out["flood"], out
        assert out["balanced"] > out["true"] * 1.15 and out["flood"] > out["balanced"] * 1.1, ("the steps are seen, not rounding", out)
        assert errors == []
    finally:
        ctx.close()


def test_balanced_is_the_default_and_the_choice_persists(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        assert pg.evaluate("() => _aeCraftLightMode()") == "balanced"
        assert pg.evaluate("() => localStorage.getItem('zimi_ae_craft_light')") is None
        pg.evaluate("() => _aeCraftSetLightMode('true')")
        assert pg.evaluate("() => localStorage.getItem('zimi_ae_craft_light')") == "true"
        pg.evaluate("() => _aeCraftSetLightMode('nonsense')")
        assert pg.evaluate("() => _aeCraftLightMode()") == "true"   # an unknown mode is not taken
        pg.reload(wait_until="load")
        pg.wait_for_function("() => typeof _aeCraftLightMode === 'function' || typeof openAlmanacEarth === 'function'", timeout=120_000)
        pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
        pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
        assert pg.evaluate("() => _aeCraftLightMode()") == "true"
        pg.evaluate("() => _aeCraftSetLightMode('balanced')")
        assert pg.evaluate("() => localStorage.getItem('zimi_ae_craft_light')") is None   # the default is no stored value
        assert errors == []
    finally:
        ctx.close()


def test_the_settings_sheet_has_the_three_choices(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        pg.evaluate("() => _aeShowSettings(true)")
        pg.wait_for_selector('input[name="ae-craft-light"]', state="attached", timeout=20_000)
        assert pg.eval_on_selector_all('input[name="ae-craft-light"]', "els => els.map(e => e.value)") == ["true", "balanced", "flood"]
        assert pg.eval_on_selector('input[name="ae-craft-light"]:checked', "e => e.value") == "balanced"
        pg.check('input[name="ae-craft-light"][value="flood"]', force=True)
        assert pg.evaluate("() => _aeCraftLightMode()") == "flood"
        assert pg.evaluate("() => localStorage.getItem('zimi_ae_craft_light')") == "flood"
        assert errors == []
    finally:
        ctx.close()


# Webb's mirror seen face on, drawn alone; the same frame again with the lattice switched off (mirrorHex.z = 0). The segments are
# the only difference between the two, so the pixels that changed are the lattice.
MIRROR_FACE_ON = """async (wantPng) => {
  var S = _ae.gl, THREE = S.THREE, key = 'webb';
  _aeCraftLoad(key);
  for (var i = 0; i < 400 && !_aeCraftData(key); i++) await new Promise(function (r) { setTimeout(r, 50); });
  var d = _aeCraftData(key), I = _aeCraftBuild(S, key), cam = S.camera, gl = S.renderer.getContext();
  I.root.visible = true;
  var spanRe = d.span * d.metres / 1000 / AE_EARTH_RADIUS_KM, m = AE_CRAFT_MIRROR.webb;
  var keep = [];
  S.scene.children.forEach(function (c) { if (c !== I.root) { keep.push([c, c.visible]); c.visible = false; } });
  var near = cam.near, far = cam.far;
  cam.near = spanRe * 0.02; cam.far = spanRe * 20; cam.updateProjectionMatrix(); cam.updateMatrixWorld(true);
  I.root.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0.3, 0.2).normalize(), new THREE.Vector3(0, 0, 1)).premultiply(cam.quaternion);   // the mirror faces the model's +x (a little up and across): turn that to the camera
  var mid = new THREE.Vector3(0, m.c[0], m.c[1]).multiplyScalar(I.root.scale.x).applyQuaternion(I.root.quaternion);   // the mirror's middle (model y, z) turned like the craft
  var back = spanRe * 1.3;
  I.root.position.copy(cam.position).addScaledVector(new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion), back).sub(mid);
  I.root.updateMatrixWorld(true);
  I.uni.sunView.value.set(0.25, 0.2, 0.95).normalize();
  I.uni.lit.value = 1; I.uni.earthLight.value = 0; I.uni.fade.value = 1; I.uni.shadowOn.value = 0;
  S.renderer.setClearColor(0x000000, 1);
  var W = gl.drawingBufferWidth, H = gl.drawingBufferHeight;
  function shot() { S.renderer.render(S.scene, cam); var b = new Uint8Array(W * H * 4); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, b); return b; }
  var on = shot(), z = I.uni.mirrorHex.value.z; I.uni.mirrorHex.value.z = 0; var off = shot(); I.uni.mirrorHex.value.z = z;
  var changed = 0, drawn = 0;
  for (var p = 0; p < on.length; p += 4) {
    if (on[p] + on[p + 1] + on[p + 2] > 6) drawn++;
    if (Math.abs(on[p] - off[p]) + Math.abs(on[p + 1] - off[p + 1]) + Math.abs(on[p + 2] - off[p + 2]) > 24) changed++;
  }
  keep.forEach(function (k) { k[0].visible = k[1]; });
  cam.near = near; cam.far = far; cam.updateProjectionMatrix();
  S.scene.remove(I.root);
  var png = null;
  if (wantPng) { var cv = document.createElement("canvas"); cv.width = W; cv.height = H; var cx = cv.getContext("2d"), im = cx.createImageData(W, H); for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) for (var c = 0; c < 4; c++) im.data[(y * W + x) * 4 + c] = on[((H - 1 - y) * W + x) * 4 + c]; cx.putImageData(im, 0, 0); png = cv.toDataURL(); }
  return { png: png, z: z, changed: changed, drawn: drawn, px: W * H, src: I.parts[0].mesh.material.fragmentShader.indexOf('mirrorHex.z > 0.0') > -1, glError: gl.getError(), W: W, H: H };
}"""


def test_webbs_mirror_draws_its_hexagonal_segments(browser, served):
    ctx, pg, errors = _open(browser, served)
    try:
        shots = os.environ.get("ALM_SHOT_DIR")
        out = pg.evaluate(MIRROR_FACE_ON, bool(shots))
        if shots:
            with open(os.path.join(shots, "webb-mirror.png"), "wb") as f:
                f.write(base64.b64decode(out["png"].split(",")[1]))
        assert out["z"] > 0, "Webb carries a segment size"
        assert out["src"], "the mirror's lattice is in the compiled fragment shader"
        assert out["glError"] == 0
        assert out["drawn"] > out["px"] * 0.05, out
        assert out["changed"] > out["drawn"] * 0.03, "the lattice changes the mirror's pixels: %r" % out
        assert errors == []
    finally:
        ctx.close()


def _first_use_precedes_definition(path):
    """Names of `var X` strings that an earlier line of the same file already reads (joined as undefined)."""
    lines = open(path, encoding="utf-8").read().split("\n")
    defined, bad = {}, []
    for i, line in enumerate(lines):
        m = re.match(r"var (\w*GLSL\w*)\s*=", line)
        if m:
            defined[m.group(1)] = i
    for name, at in defined.items():
        for i, line in enumerate(lines[:at]):
            if re.search(r"(?<![\w'])%s(?![\w'])" % name, line) and not line.lstrip().startswith("//"):
                bad.append((name, i + 1, at + 1))
    return bad


def test_no_shader_string_is_joined_before_it_is_defined():
    bad = []
    for f in sorted(os.listdir(STATIC_DIR)):
        if f.endswith(".js"):
            bad += [(f,) + b for b in _first_use_precedes_definition(os.path.join(STATIC_DIR, f))]
    assert bad == []
