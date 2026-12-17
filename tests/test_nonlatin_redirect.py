"""A redirect whose target is not a Latin title (issue #86).

Arabic Wikipedia's العائلة_اللغوية is a redirect to أسرة لغات. Zimi answered
it with a Location header built from the raw entry path, and an HTTP header
is Latin-1: writing it raised inside the stdlib, the response went out with
no Location, and the reader was told the server had failed. The same link
opened in Kiwix, which percent-encodes it.

Run: pytest tests/test_nonlatin_redirect.py -v
"""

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
from tests.kit_nonlatin_redirect import CYRILLIC_TARGET, TARGET, TestNonLatinRedirect, _build  # noqa: E402,F401







class TestArticleOpenedOnItsOwn(TestNonLatinRedirect):
    """An article opened on its own over plain http reopens inside Zimi.

    Browsers send Sec-Fetch-Dest only to secure origins, so on
    http://knowledge.lan a bookmark to /w/... could not be told from the
    reader's iframe load and got the bare page. Such a page now carries a
    script that reopens it through the shell when it is not framed; where the
    header does arrive (https, localhost) nothing is added. Rides on the
    redirect suite's server and ZIM.
    """

    def _page(self, headers):
        req = urllib.request.Request(
            self._base + "/w/nonlatin/" + urllib.parse.quote(TARGET, safe="/"), headers=headers
        )
        with urllib.request.urlopen(req) as resp:
            return resp.read().decode("utf-8")

    def test_without_the_header_the_page_can_reopen_itself_in_zimi(self):
        body = self._page({"Accept": "text/html"})
        self.assertIn("window.top!==window.self", body)
        self.assertIn("family", body)

    def test_the_reader_frame_gets_the_page_as_it_is(self):
        body = self._page({"Accept": "text/html", "Sec-Fetch-Dest": "iframe"})
        self.assertNotIn("window.top!==window.self", body)

    # The inherited redirect tests run once, in their own class.
    test_an_arabic_redirect_names_its_target = None
    test_a_cyrillic_redirect_names_its_target = None
    test_a_section_of_a_non_latin_page_is_a_redirect_too = None
    test_the_target_is_reachable_at_the_address_given = None


if __name__ == "__main__":
    unittest.main()


class TestNonLatinAttachment(unittest.TestCase):
    """The same fault as the redirect, in the two places a file is offered
    by name: an EPUB inside a ZIM, and a ZIM served to a peer at /dl/.

    A name that is not Latin-1 cannot go in the header as written; RFC 6266
    carries it in filename* with an ASCII fallback beside it.
    """

    def _header(self, name):
        import zimi.http as http

        value = http.ZimHandler._attachment(name)
        # What the stdlib does when it writes the header. This is the test.
        ("Content-Disposition: %s\r\n" % value).encode("latin-1")
        return value

    def test_an_ascii_name_is_left_alone(self):
        self.assertEqual(self._header("book.epub"), 'attachment; filename="book.epub"')

    def test_an_arabic_name_is_carried_in_filename_star(self):
        value = self._header("كتاب.epub")
        self.assertIn("filename*=UTF-8''", value)
        self.assertIn(urllib.parse.quote("كتاب.epub", safe=""), value)

    def test_a_cyrillic_name_is_carried_in_filename_star(self):
        value = self._header("Языковая семья.zim")
        self.assertIn(urllib.parse.quote("Языковая семья.zim", safe=""), value)

    def test_a_quote_in_a_name_cannot_break_out_of_the_header(self):
        value = self._header('a"quote.zim')
        self.assertNotIn('"a"quote', value)
        self.assertTrue(value.startswith('attachment; filename="a_quote.zim"'))
