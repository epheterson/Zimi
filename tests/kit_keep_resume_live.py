"""Shared by the modules that build on keep resume live: what they take from it lives here, so no test module imports another."""

import http.client
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.expanduser("~/Zimi/zimgit-medicine_en_2024-08.zim")
NAME = "zimgit-medicine"
CHUNK = 64 * 1024
PAUSE_S = 0.012  # per chunk: about 5 MB/s, a 70 MB ZIM takes ~14 s


class SlowProxy:
    """Forwards to the real server; /keep/ bodies are sent slowly."""

    def __init__(self, upstream_port, port):
        outer = self
        self.up = upstream_port
        self.slow = True

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                conn = http.client.HTTPConnection("127.0.0.1", outer.up, timeout=30)
                headers = {
                    k: v
                    for k, v in self.headers.items()
                    if k.lower() not in ("host", "connection")
                }
                try:
                    conn.request("GET", self.path, headers=headers)
                    r = conn.getresponse()
                    self.send_response(r.status)
                    for k, v in r.getheaders():
                        if k.lower() not in ("transfer-encoding", "connection"):
                            self.send_header(k, v)
                    self.end_headers()
                    slow = outer.slow and self.path.startswith("/keep/")
                    while True:
                        chunk = r.read(CHUNK)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        if slow:
                            time.sleep(PAUSE_S)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception:
                    try:
                        self.send_error(502)
                    except Exception:
                        pass
                finally:
                    conn.close()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % port

    def stop(self):
        if getattr(self, "stopped", False):
            return
        self.stopped = True
        self.httpd.shutdown()
        self.httpd.server_close()
