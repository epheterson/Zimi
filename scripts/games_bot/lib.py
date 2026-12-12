import functools, http.server, os, threading, sys, json
from playwright.sync_api import sync_playwright

GAMES = os.path.abspath(os.environ.get("GAMES_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "zimi", "builtin", "games"))
SHOTS = os.path.expanduser(os.environ.get("SHOTS_DIR", "/tmp/zimi-games-bot-shots"))
os.makedirs(SHOTS, exist_ok=True)


sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
# The shared stylesheets games.css imports: staged beside the games in the ZIM (almanacstage.copy_shared),
# served here from their one source so the source folder renders with them.
from zimi.almanacstage import KIT as SHARED, STATIC  # noqa: E402


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

        def translate_path(self, path):
            name = path.split("?", 1)[0].split("#", 1)[0].lstrip("/")
            if name in SHARED and not os.path.exists(os.path.join(GAMES, name)):
                return os.path.abspath(os.path.join(STATIC, name))
            return super().translate_path(path)

    h = functools.partial(Quiet, directory=GAMES)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d/" % srv.server_address[1]


class Run:
    def __init__(self):
        self.srv, self.site = serve()
        self.p = sync_playwright().start()
        self.b = self.p.chromium.launch()

    def ctx(self, w=390, h=844, dark=False, locale="en-US"):
        c = self.b.new_context(
            viewport={"width": w, "height": h},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            color_scheme="dark" if dark else "light",
            locale=locale,
        )
        pg = c.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        return c, pg

    def close(self):
        self.b.close()
        self.p.stop()
        self.srv.shutdown()


def settle(pg, ms=1800):
    pg.wait_for_timeout(ms)
