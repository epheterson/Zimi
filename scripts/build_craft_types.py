#!/usr/bin/env python3
"""The type models: one small procedural mesh per kind of craft, shared by every craft of that kind.

python3 scripts/build_craft_types.py     writes zimi/static/earth/craft-type-<type>-v1.bin (ZCR2, see scripts/craftmesh.py)

A craft with no model of its own (earth/craft-types-v1.json names its type, its real span in metres and its colours) is drawn
from its type's mesh, scaled to that span and given its colours when it loads (almanac-craft-types.js). The mesh is built
in metres of a nominal craft; the span the table gives is what the viewer scales it to. Parts carry a role, not a colour:
the palette entry a part uses is what the table's colours replace.

Axes: a spacecraft's dish (aim) is +x and its panels run along y; a lander or rover stands on z (aim +z, across +x).
"""

import math
import os

import numpy as np

import craftmesh as cm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARTH_DIR = os.path.join(ROOT, "zimi", "static", "earth")

# Roles: the palette entries the viewer recolours (ROLES in almanac-craft-types.js says the same, in the same order).
BUS, PANEL, DISH, METAL, DARK, ACCENT = range(6)
LOOKS = [  # rgb (linear), roughness, metalness, flags, kind: the defaults, before a craft's own colours
    ((0.8, 0.8, 0.8), 0.6, 0.0, cm.MAT_DOUBLE_SIDED, cm.KIND_QUILT),
    (cm.SOLAR_BLUE, 0.25, 0.2, cm.MAT_DOUBLE_SIDED | cm.MAT_AMBER_BACK, cm.KIND_CELLS),
    ((0.85, 0.85, 0.85), 0.45, 0.2, cm.MAT_DOUBLE_SIDED, cm.KIND_NONE),
    (cm.SILVER, 0.38, 0.55, cm.MAT_DOUBLE_SIDED, cm.KIND_METAL),
    ((0.04, 0.04, 0.045), 0.5, 0.2, cm.MAT_DOUBLE_SIDED, cm.KIND_NONE),
    (cm.GOLD, 0.3, 1.0, cm.MAT_DOUBLE_SIDED, cm.KIND_FOIL),
]


class Mesh:
    """Vertices with their own normals and a role each, built part by part."""

    def __init__(self):
        self.v, self.n, self.c, self.f = [], [], [], []

    def _add(self, v, n, f, role):
        base = sum(len(x) for x in self.v)
        self.v.append(np.asarray(v, float))
        self.n.append(np.asarray(n, float))
        self.c.append(np.full(len(v), role))
        self.f.append(np.asarray(f) + base)

    def box(self, c, size, role, rot=None):
        """An axis-aligned box about c (rot: a 3x3 turning it about c); each face its own flat vertices."""
        hx, hy, hz = np.asarray(size, float) / 2
        faces = [
            ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
            ((-1, 0, 0), [(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)]),
            ((0, 1, 0), [(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)]),
            ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
            ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
            ((0, 0, -1), [(-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz), (-hx, -hy, -hz)]),
        ]
        r = np.eye(3) if rot is None else np.asarray(rot, float)
        for nrm, quad in faces:
            q = np.asarray(quad) @ r.T + c
            self._add(q, [r @ nrm] * 4, [(0, 1, 2), (0, 2, 3)], role)

    def frustum(self, p0, p1, r0, r1, role, n=14, caps=(True, True)):
        """A cylinder or cone from p0 to p1 (radii r0, r1), smooth round, flat caps."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        ax = p1 - p0
        length = np.linalg.norm(ax)
        ax /= length
        u = np.cross(ax, (0, 0, 1) if abs(ax[2]) < 0.9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        w = np.cross(ax, u)
        ring = [math.cos(2 * math.pi * i / n) * u + math.sin(2 * math.pi * i / n) * w for i in range(n)]
        slope = (r0 - r1) / length
        v, nr, f = [], [], []
        for i in range(n):
            for p, r in ((p0, r0), (p1, r1)):
                v.append(p + ring[i] * r)
                nr.append((ring[i] + ax * slope) / math.hypot(1, slope))
        for i in range(n):
            j = (i + 1) % n
            f += [(2 * i, 2 * j, 2 * j + 1), (2 * i, 2 * j + 1, 2 * i + 1)]
        self._add(v, nr, f, role)
        for p, r, sign, on in ((p0, r0, -1, caps[0]), (p1, r1, 1, caps[1])):
            if on and r > 1e-6:
                cv = [p] + [p + ring[i] * r for i in range(n)]
                cf = [(0, 1 + i, 1 + (i + 1) % n) if sign > 0 else (0, 1 + (i + 1) % n, 1 + i) for i in range(n)]
                self._add(cv, [ax * sign] * len(cv), cf, role)

    def dish(self, c, axis, radius, depth, role, n=18, rings=3):
        """A shallow paraboloid bowl with its rim at c, opening toward axis (double sided), and its back."""
        ax = np.asarray(axis, float)
        ax /= np.linalg.norm(ax)
        u = np.cross(ax, (0, 0, 1) if abs(ax[2]) < 0.9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        w = np.cross(ax, u)
        v, nr, f = [np.asarray(c) - ax * depth], [ax], []
        for k in range(1, rings + 1):
            t = k / rings
            for i in range(n):
                a = 2 * math.pi * i / n
                d = math.cos(a) * u + math.sin(a) * w
                v.append(np.asarray(c) - ax * depth * (1 - t * t) + d * radius * t)
                nr.append(ax * radius + d * 2 * depth * t)
                nr[-1] = nr[-1] / np.linalg.norm(nr[-1])
        for i in range(n):
            f.append((0, 1 + i, 1 + (i + 1) % n))
        for k in range(1, rings):
            a0, a1 = 1 + (k - 1) * n, 1 + k * n
            for i in range(n):
                j = (i + 1) % n
                f += [(a0 + i, a1 + i, a1 + j), (a0 + i, a1 + j, a0 + j)]
        self._add(v, nr, f, role)

    def sphere(self, c, r, role, n=12):
        v, nr, f = [], [], []
        for a in range(n + 1):
            lat = math.pi * a / n - math.pi / 2
            for b in range(n * 2):
                lon = math.pi * b / n
                d = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])
                v.append(np.asarray(c) + d * r)
                nr.append(d)
        for a in range(n):
            for b in range(n * 2):
                p, q = a * n * 2 + b, a * n * 2 + (b + 1) % (n * 2)
                f += [(p, q, p + n * 2), (q, q + n * 2, p + n * 2)]
        self._add(v, nr, f, role)

    def pack(self, aim, across, name):
        v, n, c = np.vstack(self.v), np.vstack(self.n), np.concatenate(self.c)
        f = np.vstack(self.f)
        lo, hi = v.min(0), v.max(0)
        entries = [(rgb, rough, metal, fl, -1, -1, -1, kind) for rgb, rough, metal, fl, kind in LOOKS]
        data = cm.pack(1.0, lo, hi, aim, across, entries, v, n, c, f)
        print("  %-9s %4d triangles, %5d bytes, %.2f m across" % (name, len(f), len(data), max(hi - lo)))
        return data


def panels(m, y0, y1, w, length, thick=0.04, x=0.0, z=0.0, role=PANEL):
    """A pair of wings out along +y and -y from y0 to y1 (width w along x, length of the wing along y)."""
    for s in (1, -1):
        m.box((x, s * (y0 + y1) / 2, z), (w, abs(y1 - y0), thick), role)


def telescope():
    """A long tube with an open aperture, two wings and a small dish: Hubble, Chandra, TESS, Fermi."""
    m = Mesh()
    m.frustum((-2.5, 0, 0), (2.0, 0, 0), 1.0, 1.0, BUS, n=16)  # the tube, aperture at +x
    m.frustum((2.0, 0, 0), (3.2, 0, 0), 1.0, 1.25, DARK, n=16, caps=(False, False))  # the baffle, open
    m.frustum((-2.5, 0, 0), (-3.1, 0, 0), 1.0, 0.8, METAL, n=16)  # the aft bulkhead
    panels(m, 1.0, 5.2, 2.6, 4.2, x=-1.0)
    for s in (1, -1):
        m.box((-1.0, s * 1.1, 0), (0.3, 0.2, 0.3), METAL)  # the wing roots
    m.dish((-1.6, 0, 1.2), (0, 0, 1), 0.7, 0.25, DISH, n=14)
    m.frustum((-1.6, 0, 1.0), (-1.6, 0, 1.2), 0.08, 0.08, METAL, n=6)
    return m.pack((1, 0, 0), (0, 1, 0), "telescope")


def probe():
    """A deep-space probe: a high-gain dish on a drum bus, a boom with a power source and an instrument boom."""
    m = Mesh()
    m.frustum((-0.6, 0, 0), (0.7, 0, 0), 1.0, 1.0, BUS, n=10)  # the bus, an octagon-ish drum
    m.dish((0.7, 0, 0), (1, 0, 0), 1.8, 0.6, DISH, n=20)  # the dish, facing +x
    m.frustum((0.7, 0, 0), (1.45, 0, 0), 0.08, 0.08, METAL, n=6, caps=(False, False))  # the feed
    m.frustum((-0.6, 1.0, 0.2), (-0.6, 3.6, 0.2), 0.12, 0.12, METAL, n=6)  # the power boom
    m.frustum((-0.6, 3.6, 0.2), (-0.6, 4.4, 0.2), 0.3, 0.3, DARK, n=8)  # the source's fins
    m.frustum((-0.6, -1.0, 0.1), (-0.6, -3.2, 0.1), 0.07, 0.07, METAL, n=6)  # the instrument boom
    m.box((-0.6, -3.5, 0.1), (0.4, 0.6, 0.4), DARK)
    m.box((-0.6, 0, 1.1), (0.9, 0.9, 0.3), ACCENT)  # a sensor deck on top
    return m.pack((1, 0, 0), (0, 1, 0), "probe")


def orbiter():
    """A bus with two long solar wings, a dish on the side and a nozzle: the orbiters round a world."""
    m = Mesh()
    m.box((0, 0, 0), (2.0, 1.6, 1.6), BUS)
    m.box((0, 0, 0.9), (2.1, 1.7, 0.2), ACCENT)  # the blanket's top cap
    panels(m, 0.8, 5.6, 2.2, 4.8)
    for s in (1, -1):
        m.box((0, s * 0.95, 0), (0.2, 0.3, 0.2), METAL)
    m.dish((0.9, 0, 0.7), (1, 0, 0), 1.1, 0.35, DISH, n=18)  # the dish on the +x face
    m.frustum((-1.0, 0, 0), (-1.8, 0, 0), 0.25, 0.5, DARK, n=10)  # the main engine's bell
    m.frustum((0, 0, 0.8), (0, 0, 1.6), 0.05, 0.05, METAL, n=6)  # a whip antenna
    return m.pack((1, 0, 0), (0, 1, 0), "orbiter")


def lander():
    """A body on four legs with an engine below and a panel or two: Surveyor, Luna, Chang'e, Vikram, Venera's cousins."""
    m = Mesh()
    m.box((0, 0, 1.3), (1.8, 1.8, 1.0), BUS)
    m.frustum((0, 0, 0.8), (0, 0, 0.3), 0.7, 0.35, DARK, n=10)  # the engine bell under it
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        foot = (sx * 2.1, sy * 2.1, 0.0)
        m.frustum((sx * 0.7, sy * 0.7, 1.0), (foot[0], foot[1], 0.1), 0.06, 0.06, METAL, n=6, caps=(False, False))
        m.frustum((foot[0], foot[1], 0.1), (foot[0], foot[1], 0.0), 0.35, 0.35, METAL, n=8)
    m.box((0, 1.8, 1.9), (1.6, 1.4, 0.04), PANEL)  # a panel on a hinge
    m.box((0, -1.8, 1.9), (1.6, 1.4, 0.04), PANEL)
    m.dish((0.5, 0, 1.8), (0, 0, 1), 0.5, 0.15, DISH, n=12)
    m.frustum((-0.6, 0, 1.8), (-0.6, 0, 2.8), 0.04, 0.04, METAL, n=6)  # a mast
    return m.pack((0, 0, 1), (1, 0, 0), "lander")


def rover():
    """A chassis on six wheels with a mast and a panel on top: Lunokhod, Curiosity, Zhurong, Pragyan."""
    m = Mesh()
    m.box((0, 0, 0.9), (2.4, 1.5, 0.6), BUS)
    m.box((0, 0, 1.25), (2.0, 1.3, 0.06), PANEL)
    for x in (-1.0, 0.0, 1.0):
        for s in (1, -1):
            m.frustum((x, s * 0.95, 0.35), (x, s * 1.2, 0.35), 0.35, 0.35, DARK, n=12)
            m.frustum((x, s * 0.75, 0.35), (x, s * 0.95, 0.35), 0.06, 0.06, METAL, n=6)
    m.frustum((0.8, 0.0, 1.3), (0.8, 0.0, 2.2), 0.04, 0.04, METAL, n=6)
    m.box((0.8, 0, 2.3), (0.3, 0.4, 0.2), ACCENT)  # the camera head
    m.dish((-0.6, 0, 1.45), (0, 0, 1), 0.35, 0.1, DISH, n=12)
    return m.pack((0, 0, 1), (1, 0, 0), "rover")


def station():
    """A long core with modules across and four big panels: Mir, Salyut, Tiangong; Skylab's workshop as well."""
    m = Mesh()
    m.frustum((-5, 0, 0), (5, 0, 0), 1.6, 1.6, BUS, n=14)  # the core
    m.frustum((5, 0, 0), (6.2, 0, 0), 1.0, 0.5, METAL, n=10)  # the docking cone
    m.frustum((-5, 0, 0), (-6.0, 0, 0), 1.2, 1.0, DARK, n=10)
    m.frustum((0, 1.6, 0), (0, 3.6, 0), 1.0, 1.0, ACCENT, n=12)  # a module each side
    m.frustum((0, -1.6, 0), (0, -3.6, 0), 1.0, 1.0, ACCENT, n=12)
    for x in (-3.0, 3.0):
        for s in (1, -1):
            m.box((x, s * 5.6, 0), (2.4, 3.6, 0.06), PANEL)  # the panels, off the ends of the modules' trusses
            m.frustum((x, s * 1.5, 0), (x, s * 3.8, 0), 0.06, 0.06, METAL, n=6, caps=(False, False))
    m.dish((0, 0, 1.6), (0, 0, 1), 0.8, 0.2, DISH, n=14)
    return m.pack((1, 0, 0), (0, 1, 0), "station")


def impactor():
    """A body with a nose and a pair of small panels: the Rangers, Lunas that struck, LCROSS' stage, Explorer 1."""
    m = Mesh()
    m.frustum((-1.5, 0, 0), (1.0, 0, 0), 0.8, 0.8, BUS, n=12)
    m.frustum((1.0, 0, 0), (2.2, 0, 0), 0.8, 0.12, METAL, n=12)  # the nose
    panels(m, 0.8, 3.0, 1.2, 2.2, x=-0.5)
    m.dish((-1.5, 0, 0.0), (-1, 0, 0), 0.9, 0.3, DISH, n=14)
    m.frustum((-1.5, 0, 0), (-2.0, 0, 0), 0.15, 0.3, DARK, n=8)
    return m.pack((1, 0, 0), (0, 1, 0), "impactor")


def ball():
    """A small sphere with four trailing antennas: Sputnik 1, Vanguard 1."""
    m = Mesh()
    m.sphere((0, 0, 0), 0.5, BUS)
    for s in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        d = np.array([-1.0, s[0] * 0.35, s[1] * 0.35])
        m.frustum(d * 0.45, d * 3.2, 0.015, 0.012, METAL, n=5, caps=(False, False))
    return m.pack((1, 0, 0), (0, 1, 0), "ball")


TYPES = {"telescope": telescope, "probe": probe, "orbiter": orbiter, "lander": lander, "rover": rover,
         "station": station, "impactor": impactor, "ball": ball}


def main():
    for name, build in TYPES.items():
        with open(os.path.join(EARTH_DIR, "craft-type-%s-v1.bin" % name), "wb") as fh:
            fh.write(build())


if __name__ == "__main__":
    main()
