"""Gaia's solar cells are on the sunshield's Sun-facing side (-z, the axis the view turns toward the Sun), not on the payload's."""

import os
import sys

import pytest

np = pytest.importorskip("numpy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def test_gaia_cells_face_the_sun_side_of_the_shield():
    import build_sent_models as bsm

    m = bsm.gaia()
    v = np.vstack(m.v)
    cls = np.concatenate(m.c)
    cells = v[cls == bsm.CELLS]
    frame = v[cls == bsm.ALU]
    assert len(cells), "the shield carries cells"
    assert bsm.STOCK["gaia"] == (0, 0, -1), "the view turns -z toward the Sun"
    assert cells[:, 2].mean() < -0.6 - 0.01, "the cells lie on the -z (Sun) face of their panels"
    assert cells[:, 2].max() < -0.6, "no cell on the payload side"
    assert frame[:, 2].min() < cells[:, 2].min() + 0.1
