"""StreetZim's photo search (the sign reader) works through Zimi's map reader.

Photo search in a StreetZim map is text recognition on the device: the viewer fetches an engine script, a WebAssembly
runtime and two ONNX models out of the ZIM's own ``ocr/`` folder, runs the engine in a Worker started from a ``blob:``
URL, compiles the runtime from the fetched bytes, and searches the map's places for each line it read. Nothing leaves
the ZIM, so the reader only has to let a page do those four things. This test builds a small StreetZim-shaped ZIM
whose page does exactly them (the real models are tens of megabytes) and opens it in Zimi's reader:

  - an entry of the ZIM can be fetched as bytes by the page;
  - a Worker can be started from a blob: URL, and importScripts reads a blob: URL inside it;
  - WebAssembly compiles from bytes the page fetched.

If Zimi's page policy were tightened past any of these, the real viewer's photo button would quietly stop working.

Run: pytest tests/test_streetzim_sign_reader_browser.py -v
"""

import os
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

# The smallest valid WebAssembly module: magic and version, nothing else.
EMPTY_WASM = bytes([0, 0x61, 0x73, 0x6D, 1, 0, 0, 0])
PAGE = b"""<!doctype html><html><head><title>Sign reader</title></head><body><div id="out">pending</div><script>
var out = document.getElementById('out');
var done = {};
function report(k, v) { done[k] = v; out.textContent = JSON.stringify(done); }
fetch('ocr/ort-wasm.wasm').then(function(r) { return r.arrayBuffer(); }).then(function(bytes) {
  report('bytes', bytes.byteLength);
  return WebAssembly.compile(bytes).then(function() { report('wasm', 'ok'); });
}).catch(function(e) { report('wasm', 'FAIL ' + e); });
var src = "self.onmessage = function(e) {" +
  " var u = URL.createObjectURL(new Blob(['self.engine = 7;'], {type: 'application/javascript'}));" +
  " importScripts(u); self.postMessage(self.engine + e.data); };";
try {
  var url = URL.createObjectURL(new Blob([src], {type: 'application/javascript'}));
  var w = new Worker(url);
  w.onmessage = function(e) { report('worker', e.data); };
  w.onerror = function(e) { report('worker', 'FAIL ' + e.message); };
  w.postMessage(1);
} catch (e) { report('worker', 'FAIL ' + e); }
</script></body></html>"""


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from libzim.writer import Creator

    import zimi.server as srv
    from conftest_zim import _Article, _File
    from zimi.http import ZimHandler

    env = pytest.MonkeyPatch()
    env.setenv("ZIMI_TORRENT", "0")
    env.setenv("ZIMI_OFFLINE", "1")
    root = tmp_path_factory.mktemp("sign_reader")
    zdir = root / "zims"
    zdir.mkdir()
    (root / "data").mkdir()
    path = str(zdir / "osm-signs_2026-11.zim")
    with Creator(path).config_indexing(True, "eng") as creator:
        creator.set_mainpath("index.html")
        creator.add_item(_Article("index.html", "Signs", PAGE))
        creator.add_item(_File("ocr/ort-wasm.wasm", EMPTY_WASM))
        for key, value in {
            "Title": "OSM - Signs",
            "Language": "eng",
            "Description": "a sign reader fixture",
            "Scraper": "streetzim/1.0",
            "Tags": "maps;osm;offline",
        }.items():
            creator.add_metadata(key, value)
    saved = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(zdir), str(root / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = saved
    env.undo()


def test_the_reader_lets_a_map_run_a_blob_worker_and_compile_wasm(reader):
    from playwright.sync_api import sync_playwright

    import zimi.server as srv

    name = next(z["name"] for z in srv.list_zims() if z.get("map_source") == "StreetZim")
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        ctx = br.new_context(service_workers="block")
        pg = ctx.new_page()
        pg.goto(f"{reader}/?a={name}%2Findex.html", wait_until="load")
        frame = None
        for _ in range(60):
            frame = next((f for f in pg.frames if f.url.endswith(f"/w/{name}/index.html")), None)
            if frame:
                break
            pg.wait_for_timeout(250)
        assert frame, [f.url for f in pg.frames]
        frame.wait_for_function(
            "() => { var o = document.getElementById('out').textContent;"
            " return o.indexOf('\"wasm\"') > 0 && o.indexOf('\"worker\"') > 0; }",
            timeout=20_000,
        )
        text = frame.evaluate("document.getElementById('out').textContent")
        br.close()
    assert '"wasm":"ok"' in text and '"bytes":8' in text, text
    assert '"worker":8' in text, text
