"""Shared by the modules that build on offline truth live: what they take from it lives here, so no test module imports another."""

import os
import socket
import subprocess
import sys
import time
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """The real server as a process, so stopping it really takes it away."""

    def __init__(self, zims, data, port):
        self.zims, self.data, self.port = zims, data, port
        self.proc = None
        self.base = "http://127.0.0.1:%d" % port

    def start(self):
        env = dict(
            os.environ,
            ZIM_DIR=self.zims,
            ZIMI_DATA_DIR=self.data,
            ZIMI_OFFLINE="1",
            ZIMI_TORRENT="0",
            ZIMI_AUTO_UPDATE="0",
            ZIMI_PEER_DISCOVERY="0",
            PYTHONUNBUFFERED="1",
        )
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "zimi",
                "serve",
                "--port",
                str(self.port),
                "--host",
                "127.0.0.1",
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 40
        while time.time() < deadline:
            try:
                urllib.request.urlopen(self.base + "/health", timeout=2).read()
                return
            except Exception:
                time.sleep(0.3)
        self.stop()
        raise RuntimeError("server did not start")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=3)
            self.proc = None


def poll(pg, js, timeout_s=60, arg=None):
    """Ask an async page function until it says yes (wait_for_function does not
    await the promise an async function returns: it is truthy at once)."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if pg.evaluate(js, arg):
            return
        pg.wait_for_timeout(250)
    raise AssertionError("never became true: " + js[:80])
