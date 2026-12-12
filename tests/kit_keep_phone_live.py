"""Shared by the modules that build on keep phone live: what they take from it lives here, so no test module imports another."""

import os
import sys
import time
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wiki_fixture as wf  # noqa: E402
from tests.kit_offline_truth_live import Server, _free_port, poll  # noqa: E402
SHOTS = os.environ.get("ZIMI_SHOTS", "")
ZIM = "wikipedia"


def shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


@pytest.fixture(scope="module")
def pw():
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        yield p


def _device(pw):
    return {
        k: v for k, v in pw.devices["iPhone 15"].items() if k != "default_browser_type"
    }


def keep_from_about(pg, zim=ZIM, timeout=90000):
    """One tap on Keep offline in the ZIM's About panel, and let it finish."""
    pg.evaluate("(z) => _openZimAbout(z)", zim)
    pg.wait_for_selector("#zi-keep .keep-btn", timeout=30000)
    shot(pg, "1-about-keep")
    size_label = pg.inner_text("#zi-keep .keep-size")
    pg.click("#zi-keep .keep-btn")
    t0 = time.time()
    pg.wait_for_function(
        "() => /On this device/.test(document.querySelector('#zi-keep .keep-line')?.innerText || '')",
        timeout=timeout,
    )
    shot(pg, "3-about-kept")
    return size_label, time.time() - t0


def wait_shell_kept(pg):
    """The worker is in charge and has kept the shell and, once the page has
    asked for them through it, the answers the next start cannot do without."""
    pg.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=30000)
    poll(
        pg,
        """async () => {
          for (const k of await caches.keys()) {
            const u = (await (await caches.open(k)).keys()).map(r => r.url);
            if (u.some(x => x.includes('/static/app.js')) && u.some(x => x.endsWith('/'))
                && u.some(x => x.includes('/list?layout=1')) && u.some(x => x.includes('/whoami')) && ['/fzstd.js', '/zimreader.js', '/keepstore.js', '/keepworker.js'].every(f => u.some(x => x.includes(f)))) return true;
          }
          return false;
        }""",
    )


PICTURE_LOADED = """() => {
  const f = document.querySelector('iframe');
  const i = f && f.contentDocument && f.contentDocument.querySelector('img');
  return !!(i && i.naturalWidth > 0);
}"""


def wait_article(pg, needle, timeout=30000):
    pg.wait_for_function(
        "(n) => { const f = document.querySelector('iframe'); try { return f && f.contentDocument.body.innerText.includes(n); } catch (e) { return false; } }",
        arg=needle,
        timeout=timeout,
    )
