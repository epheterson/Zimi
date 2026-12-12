"""Pack staged Almanac HD tiles as the tile source book: the build step before scripts/data_release.py.

    python scripts/pack_almanac_tiles.py --stage DIR [--out DIR]

The tiles are built from NASA's and USGS's sources on a big machine (scripts/build_almanac_hd.py --no-zim: about 60 GB
of sources and 24 GB of memory, more than a GitHub runner has), into a staged folder. This packs that folder as one ZIM
and prints the next step. Naming, the chunks under GitHub's 2 GiB, the checks, the upload and the pin are
scripts/data_release.py's: ``data_release.py plan tiles --file <book>``, then ``publish tiles --file <book> --yes``.
"""

import argparse
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]

import build_almanac_hd as hd  # noqa: E402

NAME_FMT = "zimi_almanac_tiles_%s.zim"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, help="the staged tiles (build_almanac_hd.py --no-zim)")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "almanac-tiles"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    book = os.path.join(a.out, NAME_FMT % datetime.date.today().strftime("%Y-%m"))
    if not os.path.exists(book):
        hd.pack_zim(a.stage, book)
    print("packed %s\nnext: python3 scripts/data_release.py plan tiles --file %s" % (book, book))
    return 0


if __name__ == "__main__":
    sys.exit(main())
