"""Shared by the modules that build on create finish: what they take from it lives here, so no test module imports another."""

import http.server
import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _chain_page(i):
    return (
        f"<html><head><title>Page {i}</title></head>"
        f'<body><h1>Page {i}</h1><a href="/p{i + 1}.html">onward</a></body></html>'
    ).encode()


@pytest.fixture
def mini_site():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/robots.txt" or not (
                self.path == "/" or self.path.startswith("/p")
            ):
                self.send_error(404)
                return
            i = 0 if self.path == "/" else int(self.path[2:].split(".")[0])
            body = _chain_page(i)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
