"""Open a running Zimi in a real browser and wait for its home view:

    python .github/ci/render_home.py <http://host:port> [--own-zims]

The headless installs' counterpart of ZIMI_DESKTOP_SMOKE=app, asking the page
the same question (zimi/desktop.py's _SMOKE_APP_RENDERED_JS). With --own-zims
the Games and Almanac ZIMs that ship inside Zimi are opened too. Needs
playwright and its chromium.
"""

import ast
import json
import pathlib
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
WAIT_MS = 60_000


def rendered_js():
    tree = ast.parse((ROOT / "zimi" / "desktop.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "_SMOKE_APP_RENDERED_JS":
            return node.value.value.strip()
    raise SystemExit("zimi/desktop.py no longer says what a rendered home view is")


def main(base, own_zims):
    ask = rendered_js()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "/")
        try:
            page.wait_for_function(
                "() => { const s = JSON.parse(%s); return s.box && s.home && s.chars > 100; }" % ask.rstrip(";"),
                timeout=WAIT_MS,
            )
        except Exception as e:
            print("last state: %s; page errors: %s" % (page.evaluate(ask), errors))
            raise SystemExit("::error::the home view did not render: %s" % str(e).splitlines()[0])
        print("home view rendered: %s" % page.evaluate(ask))
        if own_zims:
            for name in json.loads((ROOT / "zimi" / "builtin" / "pins.json").read_text(encoding="utf-8")):
                page.goto("%s/w/%s/index.html" % (base, name))
                # In the reader's frame, inside the app.
                text = page.frame_locator("#reader-frame").locator("body")
                deadline = time.monotonic() + WAIT_MS / 1000
                while len(text.inner_text(timeout=WAIT_MS).strip()) < 100:
                    if time.monotonic() > deadline:
                        raise SystemExit("::error::%s opened with nothing on it" % name)
                    page.wait_for_timeout(500)
                if page.frame_locator("#reader-frame").locator("body[data-zimi-uncaptured]").count():
                    raise SystemExit("::error::%s is not in the library" % name)
                print("%s opens: %r" % (name, text.inner_text().split("\n")[0]))
        if errors:
            raise SystemExit("::error::errors on the page: %s" % errors)
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), "--own-zims" in sys.argv[2:])
