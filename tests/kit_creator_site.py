"""Shared by the modules that build on creator site: what they take from it lives here, so no test module imports another."""

import gzip
import http.server
import os
import sys
import threading
import time
from typing import List, Optional
import pytest
pytest.importorskip("libzim.writer")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
from tests.ports import held_server  # noqa: E402
import zimi.crawler as crawler  # noqa: E402
import zimi.server as _srv  # noqa: E402
from zimi.libzimcompat import entry_by_id
HOST = "127.0.0.1"
_BOUND = held_server(HOST)  # this module's port, kept from import on (see tests/ports.py)
PORT = _BOUND.server_address[1]
BASE = f"http://{HOST}:{PORT}"
DEFAULT_ROBOTS = "User-agent: *\nDisallow: /private/\n"
# Every request the fixture site served, so a test can assert what the crawl
# did NOT fetch — the interesting half of a bounded crawler's behavior.
REQUESTS = []
# The same requests with the host they were made to: 127.0.0.1 and localhost
# are one server and two sites, which is how the scope tests leave a site.
HOSTED = []
ROBOTS: List[Optional[str]] = [DEFAULT_ROBOTS]
# The User-Agent of every request, in order, for the identity tests.
AGENTS: List[Optional[str]] = []
# Host, path and Cookie header of every request, for the cookie tests.
COOKIES: List[tuple] = []


def _page(body, *, css=True):
    head = '<link rel="stylesheet" href="/static/site.css">' if css else ""
    return (
        f"<html><head><title>Fixture</title>{head}</head><body>"
        "<p>A paragraph of server-rendered prose, which is the whole point of "
        "the builtin engine: it exists in the HTML before any script runs.</p>"
        f"{body}</body></html>"
    ).encode()


INDEX = _page(
    '<h1>Home</h1><img src="/img/logo.png">'
    '<a href="/docs/intro.html">intro</a>'
    '<a href="/chain/0.html">chain</a>'
    '<a href="/private/secret.html">private</a>'
    '<a href="/trap?sid=1">trap</a>'
    '<a href="/list">list</a>'
    '<a href="/list?page=2">list page 2</a>'
    '<a href="/data.bin">a download</a>'
    '<a href="/img/logo.png">the logo itself</a>'
    '<a href="https://elsewhere.invalid/x">off site</a>'
    '<a href="mailto:x@y.z">mail</a>'
    '<a href="#top">top</a>'
)
INTRO = _page(
    '<h1>Intro</h1><img src="/img/logo.png">'
    '<a href="/">home</a><a href="/docs/next.html">next</a>'
    '<a href="/#top">home anchor</a>'
)
SPA = b"""<html><head><title>App</title></head>
<body><div id="root"></div><script src="/bundle.js"></script></body></html>"""
ROUTES = {
    "/": ("text/html; charset=utf-8", INDEX),
    "/docs/intro.html": ("text/html; charset=utf-8", INTRO),
    "/docs/next.html": ("text/html; charset=utf-8", _page("<h1>Next</h1>")),
    "/private/secret.html": ("text/html; charset=utf-8", _page("<h1>Secret</h1>")),
    "/trap": (
        "text/html; charset=utf-8",
        _page(
            '<a href="/trap?sid=2">a</a><a href="/trap?sid=3">b</a>'
            '<a href="/trap?sort=desc">c</a>'
        ),
    ),
    "/list": ("text/html; charset=utf-8", _page("<h1>List page 1</h1>")),
    "/list?page=2": ("text/html; charset=utf-8", _page("<h1>List page 2</h1>")),
    "/spa.html": ("text/html; charset=utf-8", SPA),
    "/data.bin": ("application/octet-stream", b"\x00\x01\x02"),
    "/img/logo.png": ("image/png", b"LOGOBYTES"),
    "/static/site.css": ("text/css", b"body{background:url('bg.png')}"),
    "/static/bg.png": ("image/png", b"BGBYTES"),
    "/away": ("redirect", b"https://elsewhere.invalid/gone"),
    "/moved": ("redirect", b"/docs/next.html"),
}
# Path-scope shapes. A section whose pages live under its own address (gov.uk's
# /foreign-travel-advice, discussion #93); a wiki page whose siblings sit beside
# it; a section the site moved; and a folder with nothing else in it.
ROUTES.update(
    {
        "/travel-advice": (
            "text/html; charset=utf-8",
            _page(
                '<a href="/travel-advice/france">France</a>'
                '<a href="/travel-advice/spain">Spain</a>'
                '<a href="/news.html">news</a>'
            ),
        ),
        "/travel-advice/france": ("text/html; charset=utf-8", _page("<h1>France</h1>")),
        "/travel-advice/spain": ("text/html; charset=utf-8", _page("<h1>Spain</h1>")),
        "/news.html": ("text/html; charset=utf-8", _page("<h1>News</h1>")),
        "/wiki/Main_Page": (
            "text/html; charset=utf-8",
            _page(
                '<a href="/wiki/Tea">Tea</a><a href="/wiki/Coffee">Coffee</a>'
                '<a href="/news.html">news</a>'
            ),
        ),
        "/wiki/Tea": ("text/html; charset=utf-8", _page("<h1>Tea</h1>")),
        "/wiki/Coffee": ("text/html; charset=utf-8", _page("<h1>Coffee</h1>")),
        "/manual": ("redirect", b"/en/manual/"),
        "/en/manual/": (
            "text/html; charset=utf-8",
            _page('<a href="/en/manual/start.html">start</a><a href="/news.html">news</a>'),
        ),
        "/en/manual/start.html": ("text/html; charset=utf-8", _page("<h1>Start</h1>")),
        "/lonely/": (
            "text/html; charset=utf-8",
            _page('<a href="/news.html">news</a><a href="/">home</a>'),
        ),
    }
)
# Scope shapes: a section, the rest of the site, and another site (localhost is
# this server under another name). The Kiwix forum case is /deep/start.html:
# the whole host from a deep page, a set number of links deep.
OTHER = f"http://localhost:{PORT}"
ROUTES.update(
    {
        "/deep/start.html": (
            "text/html; charset=utf-8",
            _page(
                '<a href="/deep/b.html">b</a><a href="/other/a.html">a</a>'
                f'<a href="{OTHER}/far.html">far</a>'
            ),
        ),
        "/deep/b.html": ("text/html; charset=utf-8", _page("<h1>B</h1>")),
        "/other/a.html": ("text/html; charset=utf-8", _page('<a href="/other/a2.html">a2</a>')),
        "/other/a2.html": ("text/html; charset=utf-8", _page("<h1>A2</h1>")),
        "/far.html": (
            "text/html; charset=utf-8",
            _page(
                f'<a href="{OTHER}/farther.html">farther</a>'
                f'<a href="{OTHER}/private/secret.html">secret</a>'
                '<a href="/deep/b.html">back in scope?</a>'
            ),
        ),
        "/farther.html": ("text/html; charset=utf-8", _page("<h1>Farther</h1>")),
    }
)
# Sitemaps. /orphan.html and /archive/old.html are linked from nowhere, so only a
# sitemap reaches them; the rest of what a sitemap lists is something a crawl
# must refuse to be sent to (another site, a page robots.txt disallows).
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def _urlset(*locs):
    body = "".join(f"<url><loc>{loc}</loc></url>" for loc in locs)
    return f'<?xml version="1.0"?><urlset {_NS}>{body}</urlset>'.encode()


def _index(*locs):
    body = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f'<?xml version="1.0"?><sitemapindex {_NS}>{body}</sitemapindex>'.encode()


ROUTES.update(
    {
        "/orphan.html": ("text/html; charset=utf-8", _page("<h1>Orphan</h1>")),
        "/archive/old.html": ("text/html; charset=utf-8", _page("<h1>Old</h1>")),
        "/sitemap.xml": (
            "application/xml",
            _urlset(
                f"{BASE}/orphan.html",
                f"{BASE}/docs/intro.html",
                "https://elsewhere.invalid/x",
                f"{BASE}/private/secret.html",
            ),
        ),
        "/custom-map.xml": ("application/xml", _urlset(f"{BASE}/orphan.html")),
        "/index-map.xml": (
            "application/xml",
            _index(f"{BASE}/part-one.xml", f"{BASE}/part-two.xml.gz"),
        ),
        "/part-one.xml": ("application/xml", _urlset(f"{BASE}/orphan.html")),
        "/part-two.xml.gz": (
            "application/gzip",
            gzip.compress(_urlset(f"{BASE}/archive/old.html")),
        ),
        "/to-localhost": ("redirect", f"{OTHER}/far.html".encode()),
        "/viewport.html": (
            "text/html; charset=utf-8",
            b"<html><head><title>V</title><meta name=viewport content=\"width=device-width\">"
            b"</head><body><p id=v></p><script>"
            b"document.getElementById('v').textContent='width='+innerWidth+"
            b"' touch='+matchMedia('(pointer: coarse)').matches"
            b"</script></body></html>",
        ),
    }
)
# A link chain deep enough to exercise --max-depth without the seed's other
# links muddying the count.
for _i in range(7):
    ROUTES[f"/chain/{_i}.html"] = (
        "text/html; charset=utf-8",
        _page(f'<h1>Link {_i}</h1><a href="/chain/{_i + 1}.html">onward</a>'),
    )


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        REQUESTS.append(self.path)
        AGENTS.append(self.headers.get("User-Agent"))
        COOKIES.append(
            (
                self.headers.get("Host", "").split(":")[0],
                self.path,
                self.headers.get("Cookie"),
            )
        )
        if self.path == "/hang":
            time.sleep(4)
        HOSTED.append((self.headers.get("Host", "").split(":")[0], self.path))
        if self.path == "/robots.txt":
            body = ROBOTS[0]
            if body is None:
                self.send_error(404)
                return
            self._send("text/plain", body.encode())
            return
        route = ROUTES.get(self.path) or ROUTES.get(self.path.split("?", 1)[0])
        if route is None:
            self.send_error(404)
            return
        ctype, body = route
        if ctype == "redirect":
            self.send_response(302)
            self.send_header("Location", body.decode())
            self.end_headers()
            return
        self._send(ctype, body)

    def _send(self, ctype, body):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


# One server on one port for the whole run: other modules import this fixture
# (capture options, the private rule) and pytest makes each import its own
# instance, so the server is started once and shared. A daemon thread, so it
# ends with the process.
_SERVER = []


@pytest.fixture(scope="session")
def fixture_server():
    if not _SERVER:
        srv = _BOUND
        srv.RequestHandlerClass = _Handler
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _SERVER.append(srv)
    return BASE


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("ZIMI_OFFLINE", raising=False)
    REQUESTS.clear()
    HOSTED.clear()
    AGENTS.clear()
    COOKIES.clear()
    ROBOTS[0] = DEFAULT_ROBOTS
    yield


def _site(tmp_path, path="/", **kw):
    kw.setdefault("delay", 0)
    return crawler.create_site_zim(BASE + path, out_dir=str(tmp_path), **kw)


def _text(arc, path):
    return bytes(arc.get_entry_by_path(path).get_item().content).decode("utf-8")


def _paths(arc):
    return {entry_by_id(arc, i).path for i in range(arc.all_entry_count)}


@pytest.fixture
def zimit_docker(monkeypatch, tmp_path):
    """Docker present, daemon up, image local. Returns the recorder the tests
    inspect; no subprocess is ever spawned."""
    seen = {"runs": [], "probes": [], "flag_probes": [], "flag_supported": True}

    def probe(cmd):
        seen["probes"].append(cmd)
        return True

    def run(cmd, note, timeout=None):
        seen["runs"].append(cmd)
        note("crawl finished")
        # rsplit: the separator is the LAST colon. A Windows host path starts
        # "C:\\", and splitting on the first one leaves "C".
        out_dir = cmd[cmd.index("-v") + 1].rsplit(":", 1)[0]
        with open(os.path.join(out_dir, "whatever.zim"), "wb") as fh:
            fh.write(b"ZIMITOUTPUT")
        return 0, ["crawl finished"]

    def supports(docker, image, flag):
        seen["flag_probes"].append((image, flag))
        return seen["flag_supported"]

    monkeypatch.setattr(crawler, "_docker_cli", lambda: "/usr/local/bin/docker")
    monkeypatch.setattr(crawler, "_probe", probe)
    monkeypatch.setattr(crawler, "_run_streaming", run)
    # The flag probe starts a container of its own — a seam, or a machine with
    # a live daemon would pull zimit during the test suite.
    monkeypatch.setattr(crawler, "_image_supports_flag", supports)
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    return seen


def _fetched(host="127.0.0.1"):
    return {path for h, path in HOSTED if h == host and path.endswith(".html")}
