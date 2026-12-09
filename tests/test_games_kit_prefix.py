"""A shared kit's class prefix belongs to the kit: no game that does not load it may use it.

kidkit's `kid-` classes are drawn by kidkit.css and used by the pages that load kidkit.js. A game that picked the same two letters
for its own classes would collide the first time the two met on one page.
"""

import glob
import os
import re

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
KITS = {"kidkit": "kid-"}   # the kit's file stem and the prefix its classes carry


def _consumers(kit):
    stems = {kit}
    for page in glob.glob(os.path.join(GAMES, "*.html")):
        if "%s.js" % kit in open(page, encoding="utf-8").read():
            stems.add(os.path.basename(page)[:-5])
    return stems


def test_a_kits_prefix_is_used_only_by_the_kit_and_its_pages():
    for kit, prefix in KITS.items():
        own = _consumers(kit)
        use = re.compile(r"(?<![\w-])%s[a-z]" % re.escape(prefix))
        strays = []
        for path in sorted(glob.glob(os.path.join(GAMES, "*.*"))):
            name = os.path.basename(path)
            if not name.endswith((".css", ".js", ".html")) or name.split(".")[0] in own:
                continue
            if use.search(open(path, encoding="utf-8", errors="ignore").read()):
                strays.append(name)
        assert not strays, "%s uses the %s prefix of %s" % (strays, prefix, kit)
