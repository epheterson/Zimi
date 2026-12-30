"""Judge an update feed as the installed apps will, against the file it offers:

    python .github/ci/check_feed.py <appcast.xml> <the file it offers> <version>

The signature must be the file's, by the public key the apps carry; the length
and the version must match; and the address must answer with that many bytes.
Needs the cryptography package.
"""

import base64
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPARKLE = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"


def app_key():
    spec = (ROOT / "packaging" / "desktop" / "zimi_desktop.spec").read_text(encoding="utf-8")
    return base64.b64decode(re.search(r"'SUPublicEDKey':\s*'([^']+)'", spec).group(1))


def check(feed, offered, version):
    items = ET.parse(feed).getroot().findall("./channel/item")
    assert len(items) == 1, "%d updates in the feed" % len(items)
    enclosure = items[0].find("enclosure")
    data = pathlib.Path(offered).read_bytes()
    assert items[0].findtext(SPARKLE + "version") == version, items[0].findtext(SPARKLE + "version")
    assert int(enclosure.get("length")) == len(data), "the feed's length is not the file's"
    url = enclosure.get("url")
    assert url.endswith("/v%s/%s" % (version, pathlib.Path(offered).name)), url
    signature = base64.b64decode(enclosure.get(SPARKLE + "edSignature"))
    Ed25519PublicKey.from_public_bytes(app_key()).verify(signature, data)  # raises when it is not the file's
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as answer:
        assert int(answer.headers["Content-Length"]) == len(data), "the address answers with another file"
    print("%s: the signature, length and address are those of %s" % (feed, offered))


if __name__ == "__main__":
    check(*sys.argv[1:4])
