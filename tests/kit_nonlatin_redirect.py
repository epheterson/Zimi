"""Shared by the modules that build on nonlatin redirect: what they take from it lives here, so no test module imports another."""

import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from conftest_zim import _Article  # noqa: E402
# The two titles from the report, and a Cyrillic one: this is about the
# alphabet, not about Arabic.
TARGET = "A/أسرة_لغات"
SOURCE = "A/العائلة_اللغوية"
CYRILLIC_TARGET = "A/Языковая_семья"
CYRILLIC_SOURCE = "A/Семья_языков"


def _build(path):
    from libzim.writer import Creator

    with Creator(path).config_indexing(True, "ara") as c:
        c.set_mainpath(TARGET)
        c.add_item(_Article(TARGET, "أسرة لغات", b"<html><body><h1>family</h1></body></html>"))
        c.add_item(_Article(CYRILLIC_TARGET, "Языковая семья", b"<html><body><h1>family</h1></body></html>"))
        c.add_redirection(SOURCE, "العائلة اللغوية", TARGET, {})
        c.add_redirection(CYRILLIC_SOURCE, "Семья языков", CYRILLIC_TARGET, {})
        c.add_metadata("Title", "Non-Latin fixture")
        c.add_metadata("Language", "ara")
        c.add_metadata("Description", "redirects whose targets are not Latin")
    return path


class TestNonLatinRedirect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer

        import zimi

        cls._tmp = tempfile.mkdtemp(prefix="zimi-nonlatin-")
        _build(os.path.join(cls._tmp, "nonlatin.zim"))
        os.environ["ZIM_DIR"] = cls._tmp
        zimi.ZIM_DIR = cls._tmp
        zimi.ZIMI_DATA_DIR = os.path.join(cls._tmp, ".zimi")
        os.makedirs(zimi.ZIMI_DATA_DIR, exist_ok=True)
        zimi.load_cache()
        cls._srv = ThreadingHTTPServer(("127.0.0.1", 0), zimi.ZimHandler)
        threading.Thread(target=cls._srv.serve_forever, daemon=True).start()
        cls._base = "http://127.0.0.1:%d" % cls._srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls._srv.shutdown()
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def _no_redirect_get(self, path):
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None

        opener = urllib.request.build_opener(_NoRedirect)
        try:
            resp = opener.open(self._base + path)
            return resp.status, resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.headers

    def _redirect_to(self, source, target):
        status, headers = self._no_redirect_get(
            "/w/nonlatin/" + urllib.parse.quote(source, safe="/")
        )
        self.assertEqual(status, 302)
        location = headers.get("Location")
        self.assertIsNotNone(location, "a redirect with no Location is the bug")
        # Latin-1 is what a header is written in: the point of the encoding.
        location.encode("latin-1")
        self.assertEqual(
            urllib.parse.unquote(location), "/w/nonlatin/" + target
        )
        return location

    def test_an_arabic_redirect_names_its_target(self):
        self._redirect_to(SOURCE, TARGET)

    def test_a_cyrillic_redirect_names_its_target(self):
        self._redirect_to(CYRILLIC_SOURCE, CYRILLIC_TARGET)

    def test_a_section_of_a_non_latin_page_is_a_redirect_too(self):
        # A title-index suggestion can name a section ("page#section"); the
        # entry is the page, and the section rides along as the fragment.
        section = "قسم"
        status, headers = self._no_redirect_get(
            "/w/nonlatin/" + urllib.parse.quote(TARGET + "#" + section, safe="/")
        )
        self.assertEqual(status, 302)
        location = headers.get("Location")
        location.encode("latin-1")
        self.assertEqual(
            urllib.parse.unquote(location), "/w/nonlatin/%s#%s" % (TARGET, section)
        )

    def test_the_target_is_reachable_at_the_address_given(self):
        location = self._redirect_to(SOURCE, TARGET)
        with urllib.request.urlopen(self._base + location) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn(b"family", resp.read())
