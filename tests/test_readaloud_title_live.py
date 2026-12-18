"""Read aloud on a Stack Exchange question page reads the question's title
first, and a selection that starts in the title reads from there (GitHub #195).

The page's main content is a box after the h1, so the title sits outside it.
"""

import os
import socket
import subprocess
import sys

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from games_wait import wait_for_server  # noqa: E402
import sotoki_fixture as fx  # noqa: E402

TITLE = "How can I chop onions without crying?"
# the question and answers in a role=main box that starts after the h1
PAGE = fx.QUESTION.replace(
    '<div class="question" data',
    '<div id="mainbar" role="main"><div class="question" data',
    1,
).replace("</div></body>", "</div></div></body>")

# the same page with a sidebar beside the main box, under the title's own wrapper
SIDEBAR = "Linked questions about slicing shallots."
SIDEBAR_PAGE = PAGE[: PAGE.rindex("</div></body>")] + "<div id='sidebar'>" + SIDEBAR + "</div></div></body>"

PLANS = """(html) => {
  const f = document.createElement('iframe');
  document.body.appendChild(f);
  const d = f.contentDocument;
  d.open(); d.write(html); d.close();
  const texts = p => p && p.chunks.map(c => c.text);
  const whole = texts(_ttsMakePlan(d));
  const r = d.createRange(); r.selectNodeContents(d.querySelector('h1'));
  const s = f.contentWindow.getSelection(); s.removeAllRanges(); s.addRange(r);
  return [whole, texts(_ttsMakePlan(d))];
}"""


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    base = tmp_path_factory.mktemp("titleread")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(
        os.environ,
        ZIMI_TORRENT="0",
        ZIMI_OFFLINE="1",
        ZIMI_RATE_LIMIT="1000000",
        ZIM_DIR=str(base),
        ZIMI_DATA_DIR=str(base / "data"),
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "zimi", "serve", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_for_server(port):
            pytest.skip("zimi did not start")
        yield "http://127.0.0.1:%d" % port
    finally:
        proc.terminate()
        proc.wait(timeout=20)


@pytest.mark.parametrize("html", [fx.QUESTION, PAGE, SIDEBAR_PAGE], ids=["plain", "main-box", "sidebar"])
def test_the_title_is_read_first(zimi, html):
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page()
            pg.goto(zimi + "/", wait_until="load")
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => _ttsLoad()"), "readaloud.js did not load"
            whole, picked = pg.evaluate(PLANS, html)
            assert whole[0] == TITLE, whole
            assert picked[0] == TITLE, picked
            assert "Chill the onion first." in " ".join(whole)
            assert SIDEBAR not in " ".join(whole + picked), "the sidebar is not read"
        finally:
            b.close()
