#!/usr/bin/env python3
"""Fetch what the 3D view's minor bodies are placed by, and write it into zimi/static/almanac-minor.js.

    python3 scripts/build_minor_bodies.py            # needs the internet (JPL Horizons and the Small-Body Database)
    python3 scripts/build_minor_bodies.py --check    # fetch and compare with the file; exit 1 when it is stale

Nothing here runs in the browser: the numbers are baked into the AMN_FIT block of almanac-minor.js between its
BEGIN and END marks, and the view reads them offline.

* The dwarf planets (Eris, Haumea, Makemake, Sedna): JPL Small-Body Database osculating elements at the epoch the
  database states (J2000 ecliptic, two-body motion from there).
* The moons on a mean circular orbit in the planet's equator (Deimos, Amalthea, Miranda, Ariel, Umbriel, Titania,
  Oberon, Proteus, Nix, Hydra, Hyperion): the same fit as scripts/fit_moon_orbits.py, against Horizons 1990-2060.
* The moons whose orbit is too eccentric or too tilted for a circle (Phoebe, Nereid): mean Keplerian
  elements with a steady drift of the node and the periapsis (a, e, i, node, periapsis, mean anomaly, mean motion,
  node rate, periapsis rate), fitted to Horizons vectors 1990-2060 in the J2000 ecliptic, relative to the planet.
"""

import json
import math
import os
import re
import sys
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_space_tracks import horizons  # noqa: E402
from fit_moon_orbits import fit as fit_circle  # noqa: E402

TARGET = os.path.join(os.path.dirname(HERE), "zimi", "static", "almanac-minor.js")
BEGIN, END = "/* AMN_FIT_BEGIN */", "/* AMN_FIT_END */"
AU_KM = 149597870.7
J2000 = 2451545.0
SBDB = "https://ssd-api.jpl.nasa.gov/sbdb.api?sstr=%s&full-prec=1"
DWARFS = {"eris": "136199", "haumea": "136108", "makemake": "136472", "sedna": "90377"}
# (name, Horizons id, planet centre id, planet, published mean motion deg/day to unwrap the angle)
CIRCLES = [
    ("Deimos", "402", "499", "Mars", 285.1618),
    ("Amalthea", "505", "599", "Jupiter", 722.6314),
    ("Miranda", "705", "799", "Uranus", -254.6906),
    ("Ariel", "701", "799", "Uranus", -142.8357),
    ("Umbriel", "702", "799", "Uranus", -86.8689),
    ("Titania", "703", "799", "Uranus", -41.3513),
    ("Oberon", "704", "799", "Uranus", -26.7394),
    ("Proteus", "808", "899", "Neptune", 320.7676),
    ("Nix", "902", "999", "Pluto", 14.4836),
    ("Hydra", "903", "999", "Pluto", 9.4237),
    ("Hyperion", "607", "699", "Saturn", 16.9199),
]
# (name, Horizons id, planet centre id, period in days to start the fit from)
KEPLERS = [
    ("Phoebe", "609", "699", 550.56),
    ("Nereid", "802", "899", 360.1362),
]
STEP = {"Phoebe": "5d", "Nereid": "5d"}
GM = {"699": 37931206.23, "899": 6835099.97}   # Saturn's and Neptune's, km^3/s^2, to start the fit from


def sbdb(des):
    with urllib.request.urlopen(SBDB % des, timeout=60) as r:
        d = json.load(r)
    el = {e["name"]: float(e["value"]) for e in d["orbit"]["elements"]}
    return {
        "epoch": float(d["orbit"]["epoch"]),
        "a": el["a"], "e": el["e"], "i": el["i"], "om": el["om"], "w": el["w"], "ma": el["ma"], "n": el["n"],
    }


def solve_kepler(M, e):
    E = M + e * np.sin(M)
    for _ in range(60):
        E = E - (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    return E


def kepler_model(p, t):
    """Planet-relative position (km, J2000 ecliptic) at t days from J2000 for [a, e, i, node, peri, M0, n, dnode, dperi]."""
    a, e, i, om, w, m0, n, dom, dw = p
    om = om + dom * t
    w = w + dw * t
    E = solve_kepler(m0 + n * t, e)
    xp = a * (np.cos(E) - e)
    yp = a * math.sqrt(1 - e * e) * np.sin(E)
    cw, sw, co, so, ci, si = np.cos(w), np.sin(w), np.cos(om), np.sin(om), math.cos(i), math.sin(i)
    x = (cw * co - sw * so * ci) * xp + (-sw * co - cw * so * ci) * yp
    y = (cw * so + sw * co * ci) * xp + (-sw * so + cw * co * ci) * yp
    z = (sw * si) * xp + (cw * si) * yp
    return np.stack([x, y, z], axis=1)


def elements_of(pos, vel, gm):
    """Osculating [a, e, i, node, peri, M] (radians, km) from a state, to start the fit from."""
    r = np.linalg.norm(pos)
    h = np.cross(pos, vel)
    ev = np.cross(vel, h) / gm - pos / r
    e = np.linalg.norm(ev)
    a = 1 / (2 / r - vel.dot(vel) / gm)
    i = math.acos(h[2] / np.linalg.norm(h))
    node = np.cross([0, 0, 1], h)
    om = math.atan2(node[1], node[0])
    nn = node / np.linalg.norm(node)
    w = math.acos(max(-1, min(1, nn.dot(ev) / e)))
    if ev[2] < 0:
        w = 2 * math.pi - w
    nu = math.acos(max(-1, min(1, ev.dot(pos) / (e * r))))
    if pos.dot(vel) < 0:
        nu = 2 * math.pi - nu
    E = 2 * math.atan2(math.sqrt(1 - e) * math.sin(nu / 2), math.sqrt(1 + e) * math.cos(nu / 2))
    return a, e, i, om, w, E - e * math.sin(E)


def fit_kepler(name, cmd, centre, period):
    rows = np.array(horizons(cmd, "1990-01-01", "2060-01-01", STEP[name], center="500@" + centre))
    t = rows[:, 0] - J2000
    pos = rows[:, 1:4] * AU_KM
    vel = rows[0, 4:7] * AU_KM / 86400
    a, e, i, om, w, m0 = elements_of(pos[0], vel, GM[centre])
    n = 2 * math.pi / period
    p = np.array([a, e, i, om, w, m0 - n * t[0], n, 0.0, 0.0])   # the start carried back to J2000
    scale = np.array([a, 1, 1, 1, 1, 1, n, n * 1e-3, n * 1e-3])
    lam = 1e-3

    def resid(q):
        return (kepler_model(q, t) - pos).ravel() / a

    r0 = resid(p)
    for _ in range(200):
        J = np.empty((len(r0), len(p)))
        for k in range(len(p)):
            d = np.zeros(len(p))
            d[k] = scale[k] * 1e-6
            J[:, k] = (resid(p + d) - r0) / d[k]
        A, g = J.T @ J, J.T @ r0
        moved = False
        while lam < 1e9:
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            p2 = p + step
            p2[1] = min(max(p2[1], 0.0), 0.95)
            r2 = resid(p2)
            if r2 @ r2 < r0 @ r0:
                moved = np.linalg.norm(step / scale) > 1e-10
                p, r0, lam = p2, r2, max(lam / 3, 1e-9)
                break
            lam *= 4
        if not moved:
            break
    m = kepler_model(p, t)
    cos = (m * pos).sum(1) / np.linalg.norm(m, axis=1) / np.linalg.norm(pos, axis=1)
    deg = np.degrees
    return {
        "a": round(p[0]), "e": round(p[1], 5), "i": round(deg(p[2]) % 360, 4), "om": round(deg(p[3]) % 360, 4),
        "w": round(deg(p[4]) % 360, 4), "m0": round(deg(p[5]) % 360, 4), "n": round(deg(p[6]), 7),
        "dom": round(deg(p[7]), 8), "dw": round(deg(p[8]), 8),
        "miss_deg": round(float(deg(np.arccos(np.clip(cos, -1, 1))).max()), 1),
        "miss_km": round(float(np.linalg.norm(m - pos, axis=1).max())),
    }


def build():
    fit = {"dwarfs": {}, "circles": {}, "kepler": {}}
    for key, des in DWARFS.items():
        d = sbdb(des)
        fit["dwarfs"][key] = {k: (v if k == "epoch" else round(v, 9 if k == "n" else 7)) for k, v in d.items()}
    for name, cmd, centre, planet, seed in CIRCLES:
        f = fit_circle(name, cmd, centre, planet, seed)
        fit["circles"][name.lower()] = [round(f["a_km"]), round(f["lam0"], 3), round(f["deg_per_day"], 6), round(f["worst_deg"], 1)]
    for name, cmd, centre, period in KEPLERS:
        fit["kepler"][name.lower()] = fit_kepler(name, cmd, centre, period)
    return fit


def block(fit):
    return BEGIN + "\nvar AMN_FIT = " + json.dumps(fit, indent=1, sort_keys=True) + ";\n" + END


def main():
    fit = build()
    with open(TARGET, encoding="utf-8") as fh:
        src = fh.read()
    new = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda m: block(fit), src, flags=re.S)
    if "--check" in sys.argv:
        sys.exit(0 if new == src else 1)
    with open(TARGET, "w", encoding="utf-8") as fh:
        fh.write(new)
    print(json.dumps(fit, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
