"""Shared by the modules that build on big entries: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from libzim.writer import Creator, Hint, Item, StringProvider  # noqa: E402
MB = 1 << 20
PAD = 52 * MB  # past the 50 MB cap


def big_pdf(pad=PAD, pages=3):
    """A valid PDF of ``pages`` pages of text, padded with an unreferenced
    stream of ``pad`` random bytes. Offsets in the xref are exact."""
    objs = []
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(pages))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    for i in range(pages):
        text = f"BT /F1 36 Tf 72 700 Td (Page {i + 1}) Tj ET".encode()
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {3 + 2 * pages} 0 R >> >> >>".encode()
        )
        objs.append(b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    padding = os.urandom(pad)
    objs.append(b"<< /Length %d >>\nstream\n" % len(padding) + padding + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1,
        xref,
    )
    return bytes(out)


class _Doc(Item):
    def __init__(self, path, mime, data, compress):
        super().__init__()
        self.p, self.m, self.d, self.c = path, mime, data, compress

    def get_path(self):
        return self.p

    def get_title(self):
        return os.path.basename(self.p)

    def get_mimetype(self):
        return self.m

    def get_contentprovider(self):
        return StringProvider(self.d)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: False, Hint.COMPRESS: self.c}


def build_library(folder):
    """Two ZIMs holding the same big PDF: ``plain`` uncompressed, ``packed``
    compressed. Returns the PDF's bytes."""
    pdf = big_pdf()
    for name, compress in (("plain", False), ("packed", True)):
        with Creator(
            os.path.join(folder, f"{name}_en_all_2026-01.zim")
        ).config_indexing(False, "eng") as c:
            c.set_mainpath("A/Index")
            c.add_item(
                _Doc("A/Index", "text/html", b"<html><body>docs</body></html>", True)
            )
            c.add_item(_Doc("files/manual.pdf", "application/pdf", pdf, compress))
            c.add_metadata("Title", name)
    return pdf
