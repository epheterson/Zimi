#!/usr/bin/env python3
"""Regenerate zimi/addon_wheels.py: the wheels a frozen desktop app unpacks for the Browser and Video add-ons (it has no
pip). Reads PyPI's JSON for the pinned versions and writes each wheel's URL, sha256 and size; nothing is downloaded.

    python3 scripts/pin_addon_wheels.py > zimi/addon_wheels.py
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

PLAYWRIGHT = "1.64.1"
GREENLET = "3.5.6"
UNIVERSAL = (("pyee", "14.0.0"), ("typing_extensions", "4.16.0"), ("yt-dlp", "2026.10.26"))
ABIS = ("cp312", "cp313")  # the Pythons the desktop builds use (desktop-release.yml, build_local.sh)
# The standard-library modules the unpacked packages import (yt-dlp, Playwright, pyee, greenlet) that the app itself
# might not use, so PyInstaller would leave them out of a frozen app (yt-dlp died on `optparse`). Found by reading
# the wheels' imports against sys.stdlib_module_names; both desktop specs add them as hidden imports.
FROZEN_STDLIB = (
    "optparse", "fileinput", "netrc", "pty", "quopri", "getpass", "sqlite3", "secrets", "mimetypes", "calendar",
    "bisect", "heapq", "tokenize", "textwrap", "shlex", "sysconfig", "uuid", "hmac", "zipimport", "annotationlib",
    "doctest", "faulthandler", "keyword", "unittest", "http.cookiejar", "http.cookies", "http.server", "html.parser",
    "html.entities", "xml.etree.ElementTree", "concurrent.futures", "importlib.resources", "importlib.metadata",
    "email.header", "email.message", "email.utils", "asyncio", "ctypes", "ssl", "zlib",
)
# target -> (playwright wheel tag, greenlet wheel tag)
TARGET_TAGS = {
    "x64": ("manylinux1_x86_64", "manylinux_2_24_x86_64.manylinux_2_28_x86_64"),
    "arm64": ("manylinux_2_17_aarch64", "manylinux_2_24_aarch64.manylinux_2_28_aarch64"),
    "mac-x64": ("macosx_10_13_x86_64", "macosx_11_0_universal2"),
    "mac-arm64": ("macosx_11_0_arm64", "macosx_11_0_universal2"),
    "win-x64": ("win_amd64", "win_amd64"),
}


# The OCR add-on's runtime: RapidOCR and onnxruntime with everything they need (about twenty wheels per platform), as
# pip resolves them for each platform's tags. The versions are the add-on's own (addons.py). A platform onnxruntime
# publishes no wheel for at this version (macOS on Intel) is left out and the add-on is hidden there.
OCR_PLATFORMS = {
    "x64": ("manylinux_2_28_x86_64", "manylinux_2_27_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"),
    "arm64": ("manylinux_2_28_aarch64", "manylinux_2_27_aarch64", "manylinux_2_17_aarch64", "manylinux2014_aarch64"),
    "mac-x64": ("macosx_14_0_x86_64", "macosx_13_0_x86_64", "macosx_11_0_x86_64", "macosx_10_15_x86_64", "macosx_10_13_x86_64"),
    "mac-arm64": ("macosx_14_0_arm64", "macosx_13_0_arm64", "macosx_12_0_arm64", "macosx_11_0_arm64"),
    "win-x64": ("win_amd64",),
}


def addon_pin(name):
    """The version addons.py pins for ``name`` (RAPIDOCR, ONNXRUNTIME)."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "zimi", "addons.py"), encoding="utf-8") as f:
        return re.search(r'^%s = "([^"]+)"' % name, f.read(), re.M).group(1)


def resolve_wheels(requirements, python, tags):
    """[(name, version, filename)] pip would install for a CPython ``python`` ("3.12") on a platform with ``tags``."""
    with tempfile.TemporaryDirectory() as tmp:
        report = os.path.join(tmp, "report.json")
        cmd = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet", "--report", report,
               "--only-binary=:all:", "--implementation", "cp", "--python-version", python, "--target", os.path.join(tmp, "t")]
        for t in tags:
            cmd += ["--platform", t]
        if subprocess.run(cmd + list(requirements), capture_output=True, check=False).returncode:
            return None
        with open(report, encoding="utf-8") as f:
            return [(i["metadata"]["name"], i["metadata"]["version"], i["download_info"]["url"].rsplit("/", 1)[1])
                    for i in json.load(f)["install"]]


def ocr_wheels():
    """{(abi, target): ((url, sha256, bytes), ...)} for the targets and Pythons the OCR runtime has wheels for."""
    reqs = ("rapidocr==" + addon_pin("RAPIDOCR"), "onnxruntime==" + addon_pin("ONNXRUNTIME"))
    files, out = {}, {}

    def pin(name, ver, filename):
        if (name, ver) not in files:
            files[(name, ver)] = {f["filename"]: f for f in urls(name, ver)}
        f = files[(name, ver)][filename]
        return (f["url"], f["digests"]["sha256"], f["size"])

    for target, tags in OCR_PLATFORMS.items():
        for abi in ABIS:
            got = resolve_wheels(reqs, "%s.%s" % (abi[2], abi[3:]), tags)
            if got is None:
                print("no OCR wheels for %s %s" % (target, abi), file=sys.stderr)
                continue
            out[(abi, target)] = tuple(pin(*g) for g in got)
    return out


def urls(pkg, ver):
    with urllib.request.urlopen("https://pypi.org/pypi/%s/%s/json" % (pkg, ver), timeout=60) as r:
        return json.load(r)["urls"]


def pick(files, *needles):
    for f in files:
        if f["filename"].endswith(".whl") and all(n in f["filename"] for n in needles):
            return (f["url"], f["digests"]["sha256"], f["size"])
    raise SystemExit("no wheel for %s" % (needles,))


def main():
    pw, gl = urls("playwright", PLAYWRIGHT), urls("greenlet", GREENLET)
    out = {"playwright": {}, "greenlet": {}, "universal": []}
    for target, (pw_tag, gl_tag) in TARGET_TAGS.items():
        out["playwright"][target] = pick(pw, pw_tag)
        for abi in ABIS:
            out["greenlet"][(abi, target)] = pick(gl, "-%s-%s-" % (abi, abi), gl_tag)
    for pkg, ver in UNIVERSAL:
        out["universal"].append(pick(urls(pkg, ver), "py3-none-any"))
    print('"""Generated by scripts/pin_addon_wheels.py: the wheels a frozen app unpacks for its add-ons (url, sha256, bytes)."""\n')
    print("PLAYWRIGHT = %r\nGREENLET = %r\nABIS = %r\nFROZEN_STDLIB = %r\n" % (PLAYWRIGHT, GREENLET, ABIS, FROZEN_STDLIB))
    print("PLAYWRIGHT_WHEELS = {")
    for k, v in out["playwright"].items():
        print("    %r: %r," % (k, v))
    print("}\nGREENLET_WHEELS = {")
    for k, v in out["greenlet"].items():
        print("    %r: %r," % (k, v))
    print("}\n#: py3-none-any: pyee and typing_extensions (Playwright's), yt-dlp.\nUNIVERSAL_WHEELS = {")
    for (pkg, _ver), v in zip(UNIVERSAL, out["universal"]):
        print("    %r: %r," % (pkg, v))
    print("}\n#: The OCR add-on's runtime, every wheel of it, for the targets and Pythons it has them for.\nOCR_WHEELS = {")
    for k, v in ocr_wheels().items():
        print("    %r: (" % (k,))
        for pin in v:
            print("        %r," % (pin,))
        print("    ),")
    print("}")


if __name__ == "__main__":
    main()
