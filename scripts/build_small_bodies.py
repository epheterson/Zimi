"""Build the small-body data of the 3D view: three point clouds and the comets' elements.

    python scripts/build_small_bodies.py [--comets-only] [--clouds-only]

Clouds, from NASA/JPL's Small-Body Database (the SBDB Query API: public domain), each as six osculating elements at one
epoch, quantized to 16 bits like asteroids-v1.bin and moved along its ellipse by the view (almanac-small.js):

  small-neo-v1.bin      near-Earth asteroids brighter than H 20 (a under 6 AU)
  small-trojans-v1.bin  Jupiter Trojans (both swarms, L4 and L5) brighter than H 14.5
  small-kuiper-v1.bin   trans-Neptunian objects with a between 30.1 and 50 AU (the classical belt and the resonant
                        plutinos and twotinos) brighter than H 8

Format, little-endian: float64 epoch (JD TT), uint32 count, float32 span (AU), then per body six uint16: a (0..span AU),
e (0..1), i (0..180 deg), node, perihelion argument, mean anomaly (0..360 deg).

Comets: the elements of the handful the view flies to, osculating at the clouds' epoch from JPL Horizons,
written between the SMALL_COMETS markers of zimi/static/almanac-small.js. Kepler's laws alone from there: a comet's
orbit is shifted by planetary pull and by the gas it blows off, so the elements are good to a fraction of a degree for
some years either side of their epoch.
"""

import argparse
import json
import math
import os
import re
import struct
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH = os.path.join(ROOT, "zimi", "static", "earth")
SMALL_JS = os.path.join(ROOT, "zimi", "static", "almanac-small.js")
QUERY_API = "https://ssd-api.jpl.nasa.gov/sbdb_query.api"
HORIZONS_API = "https://ssd.jpl.nasa.gov/api/horizons.api"
EPOCH = 2461200.5  # JD (TDB): the epoch the clouds are brought to
SCALE = 65535.0
GAUSS_K = 0.01720209895  # Gauss's constant: mean motion n = k / a^1.5 radians a day

CLOUDS = {
    "neo": {"file": "small-neo-v1.bin", "span": 6.0, "where": {"sb-group": "neo", "sb-kind": "a"}, "h_max": 20.0},
    "trojans": {"file": "small-trojans-v1.bin", "span": 6.0, "where": {"sb-class": "TJN"}, "h_max": 14.5},
    "kuiper": {"file": "small-kuiper-v1.bin", "span": 50.0, "where": {"sb-class": "TNO"}, "h_max": 8.0, "a_range": (30.1, 50.0)},
}

# The view's key, the SBDB designation, and the order the Go to list shows them.
COMETS = [
    ("halley", "1P"),
    ("encke", "2P"),
    ("tempel1", "9P"),
    ("borrelly", "19P"),
    ("wirtanen", "46P"),
    ("churyumov", "67P"),
    ("hartley2", "103P"),
]


def get(url, params):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "Zimi-build/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def fetch_cloud(c):
    cond = ["H|LT|%g" % c["h_max"]]
    if "a_range" in c:
        cond.append("a|RG|%g|%g" % c["a_range"])
    q = {"fields": "a,e,i,om,w,ma,epoch", "sb-cdata": json.dumps({"AND": cond})}
    q.update(c["where"])
    return get(QUERY_API, q)["data"]


def build_cloud(name, c):
    rows = fetch_cloud(c)
    epochs = {}
    for r in rows:
        epochs[r[6]] = epochs.get(r[6], 0) + 1
    epoch = float(max(epochs, key=epochs.get))
    out = []
    for a, e, i, om, w, ma, ep in rows:
        try:
            a, e, i, om, w, ma, ep = map(float, (a, e, i, om, w, ma, ep))
        except (TypeError, ValueError):
            continue
        if not (0 < a < c["span"] and 0 <= e < 1):
            continue
        # Each brought to the common epoch along its own orbit.
        ma = (ma + (epoch - ep) * GAUSS_K / a**1.5 * 180 / math.pi) % 360
        out.append((a / c["span"], e, i / 180, om / 360, w / 360, ma / 360))
    path = os.path.join(EARTH, c["file"])
    with open(path, "wb") as f:
        f.write(struct.pack("<dIf", epoch, len(out), c["span"]))
        for rec in out:
            f.write(struct.pack("<6H", *(min(65535, max(0, int(round(v * SCALE)))) for v in rec)))
    print("%s: %d bodies, epoch JD %.1f, %d bytes" % (path, len(out), epoch, os.path.getsize(path)))


def comet_elements(des):
    """The comet's osculating elements at EPOCH (J2000 ecliptic, heliocentric) from Horizons, and its published radius."""
    q = {
        "format": "text", "COMMAND": "'DES=%s;CAP'" % des, "EPHEM_TYPE": "ELEMENTS", "CENTER": "'500@10'",
        "TLIST": "'%s'" % EPOCH, "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "ICRF", "OUT_UNITS": "AU-D",
    }
    req = urllib.request.Request(HORIZONS_API + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "Zimi-build/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        text = r.read().decode()
    body = text.split("$$SOE")[1].split("$$EOE")[0]
    v = {k: float(x) for k, x in re.findall(r"\b(EC|QR|IN|OM|W|Tp)\s*=\s*([-+0-9.E]+)", body)}
    name = re.search(r"Target body name: (.+?)\s+\{", text).group(1).strip()
    e, qq = v["EC"], v["QR"]
    return {
        "des": name, "epoch": EPOCH, "q": round(qq, 9), "e": round(e, 9), "i": round(v["IN"], 7), "om": round(v["OM"], 7),
        "w": round(v["W"], 7), "tp": round(v["Tp"], 6), "a": round(qq / (1 - e), 6),
    }


def write_comets():
    block = {key: comet_elements(des) for key, des in COMETS}
    text = "/* SMALL_COMETS_BEGIN */\nvar SMC_FIT = " + json.dumps(block, indent=1, sort_keys=True) + ";\n/* SMALL_COMETS_END */"
    src = open(SMALL_JS, encoding="utf-8").read()
    new = re.sub(r"/\* SMALL_COMETS_BEGIN \*/.*?/\* SMALL_COMETS_END \*/", lambda m: text, src, flags=re.S)
    if new == src and text not in src:
        raise SystemExit("no SMALL_COMETS markers in " + SMALL_JS)
    open(SMALL_JS, "w", encoding="utf-8").write(new)
    print("comets: " + ", ".join("%s %s" % (k, block[k]["des"]) for k in block))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--comets-only", action="store_true")
    ap.add_argument("--clouds-only", action="store_true")
    a = ap.parse_args(argv)
    if not a.comets_only:
        for name, c in CLOUDS.items():
            build_cloud(name, c)
    if not a.clouds_only:
        write_comets()
    return 0


if __name__ == "__main__":
    sys.exit(main())
