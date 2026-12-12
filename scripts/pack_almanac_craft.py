#!/usr/bin/env python3
"""Pack the Almanac HD craft folder as one archive: the build step before scripts/data_release.py.

    python3 scripts/pack_almanac_craft.py [--folder DIR] [--out DIR]

Builds the folder (scripts/build_almanac_maxi.py build_craft_folder: the stock craft at full detail, NASA's and the
reconstructed Sent craft) unless --folder names one, and writes almanac_craft_<month>.tar.gz beside it (a flat,
deterministic archive). It uploads and pins nothing: ``data_release.py plan craft --file <archive>`` chooses the
dated name and the release, ``publish craft --file <archive> --yes`` uploads and writes the pin. The archive is
reproducible for one zlib build; the pin is what a release checks, so pack once and keep the file.
"""

import argparse
import datetime
import gzip
import hashlib
import os
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_almanac_maxi as maxi  # noqa: E402


def pack(folder, out):
    """A reproducible .tar.gz of the folder's files (sorted, no owners, no times)."""
    with open(out, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as t:
            for name in sorted(os.listdir(folder)):
                info = t.gettarinfo(os.path.join(folder, name), arcname=name)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mtime = 0
                info.mode = 0o644   # not the file system's (umask-dependent)
                with open(os.path.join(folder, name), "rb") as f:
                    t.addfile(info, f)
    h = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", help="an HD craft folder already built (default: build one in --out/craft)")
    ap.add_argument("--out", default=os.path.join(maxi.ROOT, "dist"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    folder = a.folder or maxi.build_craft_folder(os.path.join(a.out, "craft"))
    path = os.path.join(a.out, "almanac_craft_%s.tar.gz" % datetime.date.today().strftime("%Y-%m"))
    sha = pack(folder, path)
    print("packed %s (%.1f MB, sha256 %s)\nnext: python3 scripts/data_release.py plan craft --file %s"
          % (path, os.path.getsize(path) / 1e6, sha, path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
