"""Shared by the modules that build on transmission: what they take from it lives here, so no test module imports another."""

import base64
import http.server
import json
import os
import re
import sys
import threading
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zimi import btclient, library, p2p  # noqa: E402
from zimi import transmission as tr  # noqa: E402
REMOTE_DL = "/downloads/complete"
SESSION = "sess-1"


class FakeTransmission:
    def __init__(self, disk, auth=None, rpc_version=17):
        self.disk = disk
        self.auth = auth  # (user, password) or None
        self.rpc_version = rpc_version
        self.torrents = {}
        self.calls = []
        self.refuse = set()  # methods this fake answers with a failure
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, headers=()):
                body = json.dumps(body).encode() if isinstance(body, dict) else body
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                if self.path != "/transmission/rpc":
                    return self._send(404, b"not here")
                if fake.auth:
                    want = (
                        "Basic "
                        + base64.b64encode(":".join(fake.auth).encode()).decode()
                    )
                    if self.headers.get("Authorization") != want:
                        return self._send(401, b"Unauthorized")
                if self.headers.get(tr.SESSION_HEADER) != SESSION:
                    return self._send(409, b"Conflict", [(tr.SESSION_HEADER, SESSION)])
                req = json.loads(raw)
                fake.calls.append(req["method"])
                return self._send(
                    200, fake.handle(req["method"], req.get("arguments") or {})
                )

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def local(self, remote):
        for r, l in self.disk.items():
            if remote == r or remote.startswith(r + "/"):
                root = os.path.normpath(l)
                path = os.path.normpath(l + remote[len(r) :])
                if path == root or path.startswith(root + os.sep):
                    return path
        raise AssertionError(f"fake Transmission cannot see {remote}")

    def _pick(self, args):
        ids = args.get("ids")
        return [t for h, t in self.torrents.items() if ids is None or h in ids]

    def handle(self, method, args):
        if method in self.refuse:
            return {"result": "refused by the test"}
        ok = {"result": "success", "arguments": {}}
        if method == "session-get":
            ok["arguments"] = {
                "version": "4.0.6 (38c164933e)",
                "rpc-version": self.rpc_version,
                "download-dir": REMOTE_DL,
            }
        elif method == "torrent-get":
            ok["arguments"] = {
                "torrents": [
                    {k: t[k] for k in args["fields"] if k in t}
                    for t in self._pick(args)
                ]
            }
        elif method == "torrent-add":
            data = base64.b64decode(args["metainfo"])
            tid = library._torrent_info_hash(data)
            m = re.search(rb"4:name(\d+):", data)
            name = data[m.end() : m.end() + int(m.group(1))].decode()
            if tid in self.torrents:
                ok["arguments"] = {"torrent-duplicate": {"hashString": tid}}
                return ok
            self.torrents[tid] = {
                "hashString": tid,
                "name": name,
                "status": 4,
                "percentDone": 0.0,
                "sizeWhenDone": 11,
                "leftUntilDone": 11,
                "rateDownload": 0,
                "rateUpload": 0,
                "peersConnected": 1,
                "peersSendingToUs": 1,
                "uploadRatio": -1,
                "uploadedEver": 0,
                "downloadDir": args.get("download-dir") or REMOTE_DL,
                "labels": [],
                "error": 0,
                "errorString": "",
            }
            ok["arguments"] = {"torrent-added": {"hashString": tid}}
        elif method == "torrent-set":
            for t in self._pick(args):
                for k in ("labels", "seedRatioMode", "seedIdleMode"):
                    if k in args:
                        t[k] = args[k]
        elif method in ("torrent-stop", "torrent-start"):
            for t in self._pick(args):
                t["status"] = (
                    0
                    if method == "torrent-stop"
                    else (6 if t["percentDone"] >= 1 else 4)
                )
        elif method == "torrent-verify":
            self._pick(args)  # a check of the file where it lies
        elif method == "torrent-remove":
            for t in self._pick(args):
                del self.torrents[t["hashString"]]
                if args.get("delete-local-data"):
                    path = self.local(t["downloadDir"] + "/" + t["name"])
                    if os.path.exists(path):
                        os.remove(path)
        elif method == "torrent-set-location":
            for t in self._pick(args):
                src = self.local(t["downloadDir"] + "/" + t["name"])
                dst = self.local(args["location"] + "/" + t["name"])

                # Transmission moves on its own thread and only then names
                # the new folder.
                def move(t=t, src=src, dst=dst):
                    time.sleep(0.2)
                    os.replace(src, dst)
                    t["downloadDir"] = args["location"]

                threading.Thread(target=move).start()
        else:
            ok = {"result": f"method name not recognized: {method}"}
        return ok

    def finish(self, tid, payload=b"hello world"):
        t = self.torrents[tid]
        path = self.local(t["downloadDir"] + "/" + t["name"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(payload)
        t.update(status=6, percentDone=1.0, leftUntilDone=0)

    def close(self):
        self.server.shutdown()
