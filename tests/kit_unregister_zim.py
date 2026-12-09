"""Shared by the modules that build on unregister zim: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
pytest.importorskip("libzim.writer")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.server as server  # noqa: E402


def _start_server(zim_dir):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    os.environ["ZIM_DIR"] = zim_dir
    os.environ["ZIMI_MANAGE"] = "1"
    server.ZIM_DIR = zim_dir
    server.ZIMI_DATA_DIR = os.path.join(zim_dir, ".zimi")
    os.makedirs(server.ZIMI_DATA_DIR, exist_ok=True)
    server.ZIMI_MANAGE = True
    server._zim_files_cache = None
    server._zim_list_cache = None
    server.load_cache(force=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]
