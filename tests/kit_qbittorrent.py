"""Shared by the modules that build on qbittorrent: what they take from it lives here, so no test module imports another."""

import http.server
import json
import os
import re
import sys
import threading
import urllib.parse
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zimi import library, p2p  # noqa: E402
from zimi import btclient  # noqa: E402
from zimi import qbittorrent as qbt  # noqa: E402
from zimi.metalink import bencode  # noqa: E402
REMOTE_DL = "/downloads"
REMOTE_LIB = "/zims"


def _torrent(name, length=11):
    info = {
        b"name": name.encode(),
        b"length": length,
        b"piece length": 16384,
        b"pieces": b"x" * 20,
    }
    data = bencode({b"announce": b"http://t.invalid/a", b"info": info})
    return data, library._torrent_info_hash(data)


class FakeQbt:
    """State plus a threaded HTTP server. ``disk`` maps a remote root to the
    local directory it really is."""

    def __init__(self, disk, password=None, v5=True, bare_login=False):
        # bare_login: qBittorrent after 5.1 answers a good login with no body and a bad one with 401 (#122).
        self.bare_login = bare_login
        self.disk = disk
        self.password = password
        self.v5 = v5
        self.torrents = {}
        self.calls = []  # adds, rechecks and starts, in order
        self.categories = set()
        self.logins = 0
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body=b"", ctype="text/plain"):
                if isinstance(body, (dict, list)):
                    body, ctype = json.dumps(body).encode(), "application/json"
                elif isinstance(body, str):
                    body = body.encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                if getattr(self, "_cookie", None):
                    self.send_header("Set-Cookie", self._cookie)
                self.end_headers()
                self.wfile.write(body)

            def _authed(self):
                return fake.password is None or "SID=good" in (
                    self.headers.get("Cookie") or ""
                )

            def _form(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                ctype = self.headers.get("Content-Type", "")
                if ctype.startswith("multipart/"):
                    boundary = ctype.split("boundary=")[1].encode()
                    out = {}
                    for part in raw.split(b"--" + boundary):
                        head, sep, body = part.partition(b"\r\n\r\n")
                        m = re.search(rb'name="([^"]+)"', head)
                        if sep and m:
                            out[m.group(1).decode()] = body[:-2] if body.endswith(b"\r\n") else body
                    return out
                return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}

            def do_GET(self):
                self._route("GET")

            def do_POST(self):
                self._route("POST")

            def _route(self, method):
                u = urllib.parse.urlsplit(self.path)
                path, q = u.path[len("/api/v2/") :], {
                    k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()
                }
                form = self._form() if method == "POST" else {}
                if path == "auth/login":
                    fake.logins += 1
                    if form.get("password") == fake.password:
                        self._cookie = "SID=good; path=/"
                        return self._send(200, "" if fake.bare_login else "Ok.")
                    return self._send(401, "Unauthorized") if fake.bare_login else self._send(200, "Fails.")
                if not self._authed():
                    return self._send(403, "Forbidden")
                return fake.handle(self, path, q, form)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def local(self, remote):
        for r, l in self.disk.items():
            if remote == r or remote.startswith(r + "/"):
                return l + remote[len(r) :]
        raise AssertionError(f"fake qBittorrent cannot see {remote}")

    def handle(self, h, path, q, form):
        if path == "app/version":
            return h._send(200, "v5.2.3" if self.v5 else "v4.6.7")
        if path == "app/webapiVersion":
            return h._send(200, "2.11.4" if self.v5 else "2.9.3")
        if path == "app/preferences":
            return h._send(200, {"save_path": REMOTE_DL + "/"})
        if path == "torrents/createCategory":
            if form["category"] in self.categories:
                return h._send(409, "exists")
            self.categories.add(form["category"])
            return h._send(200)
        if path == "torrents/add":
            data = form.pop("torrents")
            form = {k: v.decode() if isinstance(v, bytes) else v for k, v in form.items()}
            tid = library._torrent_info_hash(data)
            m = re.search(rb"4:name(\d+):", data)
            name = data[m.end(): m.end() + int(m.group(1))].decode()
            save = form.get("savepath") or f"{REMOTE_DL}/{form['category']}"
            self.torrents[tid] = {
                "hash": tid, "name": name, "category": form["category"],
                "save_path": save, "content_path": f"{save}/{name}", "state": "downloading",
                "progress": 0.0, "size": 11, "completed": 0, "uploaded": 0,
                "num_seeds": 1, "num_leechs": 0, "skip": form.get("skip_checking"),
            }
            if form.get("stopped") == "true" or form.get("paused") == "true":
                self.torrents[tid]["state"] = "stoppedDL" if self.v5 else "pausedDL"
            self.calls.append(("add", self.torrents[tid]["state"]))
            # 5.2 answers with counts; earlier versions with "Ok.".
            if self.v5:
                return h._send(200, {"added_torrent_ids": [tid], "failure_count": 0, "pending_count": 0, "success_count": 1})
            return h._send(200, "Ok.")
        if path == "torrents/info":
            rows = list(self.torrents.values())
            if "hashes" in q:
                rows = [t for t in rows if t["hash"] in q["hashes"].split("|")]
            if "category" in q:
                rows = [t for t in rows if t["category"] == q["category"]]
            return h._send(200, rows)
        if path == "torrents/delete":
            t = self.torrents.pop(form["hashes"])
            if form["deleteFiles"] == "true" and os.path.exists(self.local(t["content_path"])):
                os.remove(self.local(t["content_path"]))
            return h._send(200)
        if path == "torrents/setLocation":
            t = self.torrents[form["hashes"]]
            src = self.local(t["content_path"])
            t["save_path"] = form["location"]
            t["content_path"] = f"{form['location']}/{t['name']}"
            os.replace(src, self.local(t["content_path"]))
            return h._send(200)
        if path == "torrents/setShareLimits":
            # qBittorrent 5.2 refuses the call without these (a real 5.2.3
            # answered "Missing required parameters: shareLimitAction").
            missing = [k for k in ("inactiveSeedingTimeLimit", "shareLimitAction") if k not in form]
            if self.v5 and missing:
                return h._send(400, "Missing required parameters: " + ", ".join(missing))
            for x in form["hashes"].split("|"):
                self.torrents[x]["limits"] = (
                    form["ratioLimit"], form["seedingTimeLimit"], form.get("shareLimitAction")
                )
            return h._send(200)
        if path == "torrents/setAutoManagement":
            return h._send(200)
        if path == "torrents/setCategory":
            if form["category"] not in self.categories:
                return h._send(409, "no such category")
            for x in form["hashes"].split("|"):
                self.torrents[x]["category"] = form["category"]
            return h._send(200)
        if path in ("torrents/stop", "torrents/start") and not self.v5:
            return h._send(404)
        if path in ("torrents/stop", "torrents/pause"):
            self.torrents[form["hashes"]]["state"] = (
                "stoppedDL" if self.v5 else "pausedDL"
            )
            return h._send(200)
        if path in ("torrents/start", "torrents/resume"):
            self.torrents[form["hashes"]]["state"] = "downloading"
            self.calls.append(("start", form["hashes"]))
            return h._send(200)
        if path == "torrents/recheck":
            t = self.torrents[form["hashes"]]
            # What a recheck reads: the file in the save folder, as it is now.
            self.calls.append(("recheck", os.path.exists(self.local(t["content_path"]))))
            return h._send(200)
        return h._send(404)

    def finish(self, tid, payload=b"hello world"):
        t = self.torrents[tid]
        path = self.local(t["content_path"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(payload)
        t.update(state="stalledUP", progress=1.0, completed=t["size"])

    def close(self):
        self.server.shutdown()


@pytest.fixture
def world(tmp_path):
    dl_local = tmp_path / "qbt-downloads"
    lib_local = tmp_path / "library"
    staging = tmp_path / "staging"
    for d in (dl_local, lib_local, staging):
        d.mkdir()
    fake = FakeQbt({REMOTE_DL: str(dl_local), REMOTE_LIB: str(lib_local)})
    yield fake, dl_local, lib_local, staging
    fake.close()


def _backend(fake, lib_local, staging, paths):
    cfg = {
        "kind": "qbittorrent",
        "url": fake.url,
        "user": "",
        "password": "",
        "category": "zimi",
        "paths": btclient.parse_paths(paths),
    }
    b = qbt.QBittorrentBackend(
        cfg, library_dir=str(lib_local), staging_dir=str(staging)
    )
    assert b.available()
    return b
