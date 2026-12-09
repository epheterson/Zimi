"""Apollo 11's vehicles, phases and events as the mission player's data (see almanac-missions.js for the format)."""

import json
import math
import os

import numpy as np

import mission_apollo11_build as B
import mission_apollo11_descent as desc
import mission_apollo11_entry as ent
import mission_apollo11_lm as lm
import mission_apollo11_lunar as lunar
import mission_apollo11_orbit as orbit
import mission_apollo11_path as path
import mission_apollo11_return as ret
import mission_physics as mp
from mission_apollo11 import EVENTS as E, ZERO_JD
from mission_apollo11_build import (
    EXTRA,
    T_START,
    eci,
    fallen,
    geo_rows,
    get,
    moon_fixed_rows,
    part,
    shifted,
)
from mission_atmo import fall
from mission_flight import Burn
from mission_physics import CACHE
from mission_tables import pack, thin

CSMLM_OFFSET_M = 102.6  # where the docked pair's lunar module feet were when it was pulled out of the adapter, along the stack's axis
CSM_IN_PAIR_M = 20.3  # and the service module's base above them
CSM_ENGINE_FLAME = dict(at=[0.0, -2.8, 0.0], len=9.0, r=1.1)


def rows_between(fl, y0, t0, t1, step, burns=(), tol=0.05, max_gap=None):
    t, Y = fl.run(y0, t0, t1, burns, step=step)
    return Y[-1].copy(), geo_rows(t, Y)


def assemble(verbose=False):
    import mission_apollo11_chain as chain

    t_asc0, y_asc0 = path.load_ascent()
    out = chain.run(verbose=verbose, y_park_start=y_asc0[-1], t_park_start=t_asc0[-1])
    fl = out["fl"]
    t_asc, y_asc, asc_rows = B.build_launch_to_orbit(fl, None)
    res = dict(t_park=out["park"][:, 0], y_park=out["park"][:, 1:], y_ign=out["y_ign"], tli_burn=out["tli_burn"])
    V = []

    # ── The stack: the climb, the parking orbit, the translunar burn and the coast to ejection from the adapter ──
    legs = [
        {"frame": "ecef", "ref": "earth", "s": pack(thin(asc_rows, 0.01, 20.0), 4, 6)}
    ]
    legs.append(eci(geo_rows(res["t_park"], res["y_park"]), 0.02, max_gap=120.0))
    tli_from, tli_to = res["tli_burn"].t0, res["tli_burn"].t1   # the fitted burn's own times: EVENTS may have moved since
    y, rows = rows_between(fl, res["y_ign"], tli_from, tli_to, 2.0, (res["tli_burn"],))
    legs.append(eci(rows, 0.02, max_gap=20.0))
    y_cut_tli = y
    from mission_fit import _resample

    tl = out["translunar"]
    y_eject = _resample(tl[:, 0], tl[:, 1:], np.array([E["eject"]]))[0]   # the coast's state at the ejection itself, shared by both sides of it
    ej = np.concatenate([[E["eject"]], y_eject])
    rows = np.vstack([tl[tl[:, 0] < E["eject"]], ej])
    legs.append(eci(rows[:, 0:7], 0.05, max_gap=120.0))
    lm_anim = [
        {"t": E["csm_siv_sep"], "at": [0, B.Y_LM_IN_SLA, 0], "rx": -90},
        {"t": E["eject"] - 100, "at": [0, B.Y_LM_IN_SLA, 0], "rx": -90},
        {"t": E["eject"], "at": [0, B.Y_LM_IN_SLA + 14.0, 0], "rx": -90},
    ]
    csm_anim = [
        {"t": E["csm_siv_sep"], "at": [0, B.Y_CSM, 0], "rx": 0},
        {"t": E["csm_siv_sep"] + 40, "at": [0, B.Y_CSM + 4.0, 0], "rx": 0},
        {"t": E["csm_siv_sep"] + 130, "at": [7.0, B.Y_CSM + 24.0, 3.0], "rx": 0},
        {"t": E["csm_siv_sep"] + 250, "at": [11.0, B.Y_CSM + 32.0, 3.0], "rx": 100},
        {"t": E["csm_siv_sep"] + 340, "at": [5.0, B.Y_CSM + 24.0, 1.0], "rx": 165},
        {
            "t": E["dock2"] if False else E["dock"],
            "at": [0, B.Y_LM_IN_SLA + 8.0 + 12.4, 0],
            "rx": 180,
        },
        {"t": E["eject"] - 100, "at": [0, B.Y_LM_IN_SLA + 8.0 + 12.4, 0], "rx": 180},
        {"t": E["eject"], "at": [0, B.Y_LM_IN_SLA + 22.0 + 12.4, 0], "rx": 180},
    ]
    lm_parts = [
        part("site-lm", rx=-90, **{"from": E["csm_siv_sep"], "to": E["eject"]}),
        part("site-lm-ascent", rx=-90, **{"from": E["csm_siv_sep"], "to": E["eject"]}),
    ]
    # the lunar module parts ride the keyframes of lm_anim, the ascent stage a little above the descent stage
    lm_parts[0]["anim"] = lm_anim
    lm_parts[1]["anim"] = [
        dict(k, at=[k["at"][0], k["at"][1] + B.LM_ASC_Z, k["at"][2]]) for k in lm_anim
    ]
    V.append(
        {
            "id": "stack",
            "on": T_START,
            "off": E["eject"],
            "legs": legs,
            "parts": [
                part("ms-sic", 0.0, to=E["oeco"]),
                part("ms-sii", B.Y_SII, to=E["sii_cut"]),
                part("ms-sivb", B.Y_SIVB),
                part("ms-sla", B.Y_SLA, to=E["csm_siv_sep"]),
                part("ms-sla-open", B.Y_SLA, **{"from": E["csm_siv_sep"]}),
                part("ms-csm", B.Y_CSM, anim=csm_anim),
                part("ms-let", B.Y_CSM + 7.5 + 2.8, to=E["let"]),
            ]
            + lm_parts,
            "flames": [
                {
                    "from": -6.5,
                    "to": E["oeco"],
                    "at": [0, -3.5, 0],
                    "len": 60,
                    "r": 6,
                    "vac": 2.5,
                    "vacAlt": 100,
                },
                {
                    "from": E["sii_ign"] + 4,
                    "to": E["sii_cut"],
                    "at": [0, B.Y_SII - 1.4, 0],
                    "len": 28,
                    "r": 3.4,
                    "vac": 0.6,
                    "vacAlt": 100,
                },
                {
                    "from": E["siv_ign"],
                    "to": E["siv_cut"],
                    "at": [0, B.Y_SIVB - 2.2, 0],
                    "len": 18,
                    "r": 1.5,
                    "vac": 0.3,
                    "vacAlt": 100,
                },
                {
                    "from": tli_from,
                    "to": tli_to,
                    "at": [0, B.Y_SIVB - 2.2, 0],
                    "len": 22,
                    "r": 1.7,
                    "vac": 0.0,
                    "vacAlt": 100,
                },
            ],
        }
    )
    # the spent stages fall on their own
    V.append(
        fallen(
            fl,
            t_asc,
            y_asc,
            E["oeco"] + 0.1,
            265000.0,
            0.8,
            80.0,
            [part("ms-sic", 0.0)],
            "sic",
        )
    )
    V.append(
        fallen(
            fl,
            t_asc,
            y_asc,
            E["sii_cut"] + 1.0,
            50000.0,
            0.8,
            80.0,
            [part("ms-sii", B.Y_SII)],
            "sii",
        )
    )
    # the third stage, left behind
    stack_rows = np.vstack([r["s"] for r in []]) if False else None
    t_a, Ya = fl.run(y_eject, E["eject"], E["eject"] + 3 * 3600, (), step=60.0)
    sivb_rows = geo_rows(t_a, Ya)
    V.append(
        {
            "id": "sivb",
            "on": E["eject"],
            "off": E["eject"] + 3 * 3600,
            "legs": [eci(sivb_rows, 0.1, max_gap=300.0)],
            "parts": [part("ms-sivb", B.Y_SIVB), part("ms-sla-open", B.Y_SLA)],
            "flames": [],
            "dot": True,
        }
    )

    # ── The command and service modules with the lunar module, to the Moon: the chain's coasts and burns, each landing on the report ──
    tl = out["translunar"]
    rows_pair = [np.vstack([ej, tl[tl[:, 0] > E["eject"]]])[:, 0:7], np.array([np.concatenate([[E["mcc2"] + 1.0], out["y_mcc_after"][0:6]])])]
    rows_pair.append(out["to_moon"][1:, 0:7])
    tb1, Yb1 = fl.run(out["y_loi1_ign"], E["loi1"], E["loi1"] + orbit.LOI1_S, (out["loi1"],), step=2.0)
    rows_pair.append(geo_rows(tb1[1:], Yb1[1:]))
    rows_pair.append(out["lunar1"][1:, 0:7])
    tb2, Yb2 = fl.run(out["y_loi2_ign"], E["loi2"], E["loi2"] + orbit.LOI2_S, (out["loi2"],), step=1.0)
    rows_pair.append(geo_rows(tb2[1:], Yb2[1:]))
    rows_pair.append(out["lunar2"][:, 0:7])
    pair = np.vstack(rows_pair)
    pair = pair[np.argsort(pair[:, 0], kind="stable")]
    keep = np.concatenate([[True], np.diff(pair[:, 0]) > 1e-6])
    pair = pair[keep]
    pair = shifted(pair, lambda t: CSMLM_OFFSET_M)
    pair_leg = eci(pair, 0.03, ref="moon", max_gap=300.0)
    # the LOI burns' flames are in the pair's frame: the bell at the far end, firing forward
    V.append(
        {
            "id": "csmlm",
            "on": E["eject"],
            "off": E["undock"],
            "legs": [pair_leg],
            "parts": [
                part("site-lm", rx=-90),
                part("site-lm-ascent", B.LM_ASC_Z, rx=-90),
                part("ms-csm", 8.0 + 12.4, rx=180),
            ],
            "flames": [
                {
                    "from": E["loi1"],
                    "to": E["loi1"] + orbit.LOI1_S,
                    "at": [0, 8.0 + 12.4 + 2.8 + 7.5, 0],
                    "len": 9,
                    "r": 1.1,
                    "rx": 180,
                },
                {
                    "from": E["loi2"],
                    "to": E["loi2"] + orbit.LOI2_S,
                    "at": [0, 8.0 + 12.4 + 2.8 + 7.5, 0],
                    "len": 9,
                    "r": 1.1,
                    "rx": 180,
                },
            ],
        }
    )
    V += lunar_and_return(fl, out, V)
    return dict(out=out, fl=fl, V=V, pair=pair)


def thrust_up(rows_m, mass_unused=None):
    """Up vectors (the lunar module's own z: where its engine pushes) for Moon-fixed rows [t, r (m), v (m/s)] from the acceleration the path needs."""
    w = np.array([0.0, 0.0, desc.OMEGA_MOON])
    t = rows_m[:, 0]
    out = []
    a = np.gradient(rows_m[:, 4:7], t, axis=0)
    for i in range(len(t)):
        r, v = rows_m[i, 1:4], rows_m[i, 4:7]
        g = -mp.MU_MOON * 1e9 * r / np.linalg.norm(r) ** 3
        thr = a[i] - g + 2 * np.cross(w, v) + np.cross(w, np.cross(w, r))
        out.append(thr / (np.linalg.norm(thr) + 1e-9))
    return np.array(out)


def lunar_and_return(fl, out, V):
    res = []
    # ── Columbia alone: the chain's orbit (the separation manoeuvre, the docking, the burn for home), each coast on the report's next state ──
    tei_b = out["tei"]
    tb, Yb = fl.run(out["y_tei_ign"], E["tei"], E["tei"] + ret.TEI_S, (tei_b,), step=2.0)
    col_rows = np.vstack([out["columbia_sep"][:, 0:7], out["columbia_orbit"][:, 0:7], out["columbia_to_tei"][:, 0:7], geo_rows(tb[1:], Yb[1:]), out["home"][1:, 0:7]])
    col_rows = col_rows[np.argsort(col_rows[:, 0], kind="stable")]
    col_rows = col_rows[np.concatenate([[True], np.diff(col_rows[:, 0]) > 1e-6])]
    t_c, Y_c = col_rows[:, 0], np.hstack([col_rows[:, 1:7], np.full((len(col_rows), 1), ret.TEI_MASS_KG)])
    t0 = E["tei"]
    Yd = out["to_entry"][:, 1:]
    col_rows = shifted(col_rows, lambda tt: CSM_IN_PAIR_M)
    columbia = {"id": "columbia", "on": E["undock"], "off": E["cm_sm_sep"],
                "legs": [dict(eci(col_rows[col_rows[:, 0] <= col_rows[col_rows[:, 0] >= E["tei"] - 400][0, 0]], 0.03, ref="moon", max_gap=300.0), att="retro", turn=[E["tei"] - 400, E["tei"] - 120]),
                         eci(col_rows[col_rows[:, 0] >= E["tei"] - 400], 0.05, ref="earth", max_gap=900.0)],
                "parts": [part("ms-csm", 0.0)] + [dict(part("site-lm", 0.0), **{"from": 1e12})],
                "flames": [{"from": t0, "to": t0 + ret.TEI_S, "at": [0, -2.8, 0], "len": 9, "r": 1.1}]}
    columbia["parts"] = [part("ms-csm", 0.0), part("site-lm-ascent", 12.4 + 2.2, rx=90, **{"from": B.EXTRA["dock2"], "to": B.EXTRA["jettison"]})]
    res.append(columbia)
    # ── Eagle ──
    tdb, Ydb = fl.run(out["y_doi_ign"], E["doi"], E["doi"] + orbit.DOI_S, (out["doi"],), step=2.0)
    lm_rows = np.vstack([out["eagle_orbit"][:, 0:7], geo_rows(tdb[1:], Ydb[1:]), out["descent_orbit"][1:, 0:7]])
    lm_rows = lm_rows[np.argsort(lm_rows[:, 0], kind="stable")]
    lm_rows = lm_rows[np.concatenate([[True], np.diff(lm_rows[:, 0]) > 1e-6])]
    t_d, y_d = out["descent"]
    rows_m = np.hstack([t_d[:, None], y_d[:, 0:6]])
    up = thrust_up(rows_m)
    km = np.hstack([t_d[:, None], y_d[:, 0:3] / 1000.0, y_d[:, 3:6] / 1000.0, up])
    leg_eci = eci(lm_rows, 0.03, ref="moon", max_gap=120.0)
    leg_desc = {"frame": "mcmf", "ref": "moon", "att": "level", "s": pack(thin(km[:, 0:7], 0.003, 20.0), 4, 6), "sd": 150}
    leg_desc["s"] = _with_up(km, leg_desc["s"])
    res.append({"id": "eagle", "on": E["undock"], "off": E["landing"], "legs": [leg_eci, leg_desc],
                "parts": [part("site-lm"), dict(part("site-lm-ascent"), at=[0.0, 0.0, B.LM_ASC_Z])],
                "flames": [{"from": E["doi"], "to": E["doi"] + lm.DOI_S, "at": [0, 0, 1.0], "len": 3.0, "r": 0.4, "rx": 90},
                           {"from": E["pdi"], "to": E["landing"], "at": [0, 0, 1.0], "len": 7.0, "r": 0.7, "rx": 90}]})
    site = km[-1]
    stay = {"frame": "mcmf", "ref": "moon", "att": "level", "s": [[E["landing"], *[round(float(v), 5) for v in site[1:4]], 0, 0, 0], [E["liftoff_moon"] + 5.0, *[round(float(v), 5) for v in site[1:4]], 0, 0, 0]]}
    res.append({"id": "eagle_surface", "on": E["landing"], "off": E["liftoff_moon"], "legs": [stay], "parts": [part("site-lm"), dict(part("site-lm-ascent"), at=[0.0, 0.0, B.LM_ASC_Z])], "flames": [], "dot": False})
    stay2 = dict(stay, s=[[E["liftoff_moon"], *[round(float(v), 5) for v in site[1:4]], 0, 0, 0], [E["splash"] + 120.0, *[round(float(v), 5) for v in site[1:4]], 0, 0, 0]])
    res.append({"id": "eagle_base", "on": E["liftoff_moon"], "off": E["splash"] + 120.0, "legs": [stay2], "parts": [part("site-lm")], "flames": [], "dot": False})
    # ── Eagle's ascent stage: the climb, the coast, and the arc of the terminal phase to Columbia ──
    res.append(ascent_vehicle(fl, t_c, Y_c))
    # ── Back to Earth: the service module lets go; the command module enters ──

    sm_rows = shifted(col_rows[col_rows[:, 0] >= E["cm_sm_sep"] - 600], lambda tt: -0.6 * max(0.0, tt - E["cm_sm_sep"]))
    tE, YE = out["to_entry"][:, 0], out["to_entry"][:, 1:]   # the chain's coast from the separation to the entry interface
    pre = geo_rows(tE, YE)
    sm_leg = eci(shifted(pre, lambda tt: -0.6 * (tt - E["cm_sm_sep"])), 0.1, max_gap=60.0)
    res.append({"id": "sm", "on": E["cm_sm_sep"], "off": E["entry"] + 120.0, "legs": [sm_leg], "parts": [part("ms-sm", 0.0)], "flames": [], "dot": True})
    ent_rows = entry_profile()
    cm_leg1 = eci(pre, 0.02, att="retro", max_gap=30.0)
    cm_leg2 = {"frame": "ecef", "ref": "earth", "att": "retro", "s": pack(ent_rows, 4, 6), "sd": 30}
    p0 = ent_rows[-1]
    drogue_t, splash_t = ent_rows[-1, 0], E["splash"]
    main_t = splash_t - 353.0
    lat0 = math_lat_lon_alt(p0[1:4])
    from_alt, to_alt = lat0[2], 0.0
    chute_rows = []
    for tt in np.linspace(drogue_t, splash_t, 40):
        if tt < main_t:
            f = (tt - drogue_t) / (main_t - drogue_t)
            alt = from_alt + (3.0 - from_alt) * (1 - (1 - f) ** 2)
        else:
            alt = 3.0 * (1 - (tt - main_t) / (splash_t - main_t))
        chute_rows.append((tt, alt))
    base_dir = p0[1:4] / np.linalg.norm(p0[1:4])
    lat_d, lon_d = lat0[0], lat0[1]
    prows = []
    for tt, alt in chute_rows:
        lon = lon_d + math.degrees(CHUTE_DRIFT_KMS * (tt - drogue_t) / (mp.R_EARTH * math.cos(math.radians(lat_d))))
        prows.append(np.concatenate([[tt], mp.geodetic_to_ecef(lat_d, lon, alt)]))
    prows = np.array(prows)
    prows = np.hstack([prows, np.gradient(prows[:, 1:4], prows[:, 0], axis=0)])
    cm_leg3 = {"frame": "ecef", "ref": "earth", "att": "level", "s": pack(prows, 4, 6), "sd": 8}
    hang = dict(rx=90, **{"from": drogue_t})
    apex = [0.0, 0.0, 3.2]
    cm_parts = [
        part("ms-cm", 0.0, to=drogue_t),
        part("ms-cm", 0.0, **hang),
        dict(part("ms-apollo-drogues"), at=apex, rx=90, **{"from": drogue_t, "to": main_t}),
        dict(part("ms-apollo-mains"), at=apex, rx=90, **{"from": main_t}),
    ]
    plasma = {"from": E["entry"] + 20.0, "to": E["entry"] + 20.0 + PLASMA_S, "at": [0, 3.4, 0], "len": 30.0, "r": 1.7, "rx": 180}
    res.append({"id": "cm", "on": E["cm_sm_sep"], "off": E["splash"] + 90.0, "legs": [cm_leg1, cm_leg2, cm_leg3], "parts": cm_parts, "flames": [plasma], "dot": True})
    return res


def ascent_vehicle(fl, t_c, Y_c):
    """The lunar module's ascent stage from the surface to the docking, as one vehicle."""
    import mission_apollo11_ascent as asc
    from mission_apollo11_moon import sel
    from mission_lambert import lambert

    tl = E["liftoff_moon"]
    k = int(np.argmin(abs(t_c - tl)))
    ycsm = fl.run(Y_c[k], t_c[k], tl, (), step=None)[1][-1] if abs(t_c[k] - tl) > 0.5 else Y_c[k]
    r, v = sel(fl, tl, ycsm)
    plane = np.cross(r, v)
    plane /= np.linalg.norm(plane)
    x = asc.fit_climb(fl, plane, verbose=False)
    tt, yy = asc.climb(fl, plane, x)
    alt_end = float(np.linalg.norm(yy[-1, 0:3])) - 1737.4
    print('ascent climb x', x, 'end alt %.1f km, min alt %.1f km, plane.up0 %.3f' % (alt_end, float(np.linalg.norm(yy[:, 0:3], axis=1).min()) - 1737.4, float(np.dot(plane, yy[0, 0:3]) / np.linalg.norm(yy[0, 0:3]))))
    rows_fixed = []
    for ti, yi in zip(tt, yy):
        F = moon_fixed_matrix(ti)
        rf = F @ yi[0:3]
        rows_fixed.append(np.concatenate([[ti], rf, F @ yi[3:6] - np.cross([0.0, 0.0, desc.OMEGA_MOON], rf)]))
    rows_fixed = np.array(rows_fixed)
    leg1 = {"frame": "mcmf", "ref": "moon", "att": "level", "s": pack(thin(rows_fixed, 0.003, 20.0), 4, 6), "sd": 30}
    pm, vm = fl.moon.state(tt[-1])
    yg = np.concatenate([yy[-1, 0:3] + pm, yy[-1, 3:6] + vm, [yy[-1, 6]]])
    # The rendezvous: this lunar module coasts in its own orbit, and its offset from Columbia (whose phase is not the report's) is closed smoothly to
    # nothing at the docking, so the two meet exactly without a transfer arc that would climb hundreds of kilometres.
    from scipy.interpolate import CubicHermiteSpline

    dock = B.EXTRA["dock2"]
    t_i = tt[-1]
    ta, Ya = fl.run(yg, t_i, dock, (), step=10.0)
    sel_c = (t_c >= t_i - 60) & (t_c <= dock + 60)
    spl = CubicHermiteSpline(t_c[sel_c], Y_c[sel_c][:, 0:3], Y_c[sel_c][:, 3:6])
    dspl = spl.derivative()
    t0b = t_i + 300.0
    out = []
    for ti, yi in zip(ta, Ya):
        off = yi[0:3] - spl(ti)
        offv = yi[3:6] - dspl(ti)
        u = min(1.0, max(0.0, (ti - t0b) / (dock - t0b)))
        sm = u * u * (3 - 2 * u)
        dsm = 6 * u * (1 - u) / (dock - t0b) if 0 < u < 1 else 0.0
        out.append(np.concatenate([[ti], yi[0:3] - off * sm, yi[3:6] - offv * sm - off * dsm]))
    rows = np.array(out)
    return {"id": "eagle_asc", "on": tl, "off": dock, "legs": [leg1, eci(rows, 0.03, ref="moon", max_gap=120.0, sd=120)],
            "parts": [part("site-lm-ascent", 0.0)],
            # the ascent engine's nozzle: the bottom of the ascent stage's model, which stands on the descent stage (its middle 5 m up, 4.5 m tall)
            "flames": [{"from": tl, "to": tl + asc.BURN_S, "at": [0, 0, 2.8], "len": 3.0, "r": 0.35, "rx": 90}]}


def moon_fixed_matrix(t):
    from mission_apollo11_moon import fixed_matrix

    return fixed_matrix(t)


EI_CLIMB_KMS = -1.245  # the report's interface state (MR table 7-VII) over the turning Earth: 10.675 km/s, falling 1.245 km/s
CHUTE_DRIFT_KMS = 0.008  # the wind carries the capsule along the surface a little: its attitude needs a horizontal heading
PLASMA_S = 330.0  # the entry heating: from about 20 s after the interface to the end of the high-speed run (the blackout lasted about 3.5 minutes)


def entry_profile():
    """The entry from the entry interface to the drogue parachutes as a smooth profile through the mission report's published points (MR table 7-VII:
    400,000 ft at 36,194 ft/s and -6.48 degrees at 195:03:05.7, peak deceleration about 6.5 g, drogues at 195:12:06.9 at 13.30 N 169.15 W): altitude and speed
    against time as monotone splines, the way along the great circle from the interface to the drogue point. It follows the report's entry events;
    it is not a simulated guidance law. Rows are Earth-fixed [t, x, y, z, vx, vy, vz] (km, km/s)."""
    from scipy.interpolate import PchipInterpolator

    t0, t1 = E["entry"], ent.DROGUE["t"]
    T = t1 - t0
    # The rows are Earth-fixed: speeds over the turning Earth. At the interface that is 10.68 km/s (the report's 36,194 ft/s space-fixed at
    # 50.18 degrees, less the ground's 0.464 km/s eastward there), falling at 1.25 km/s (the -6.48 degree space-fixed path is -6.75 over the ground).
    k_t = np.array([0, 10, 50, 100, 150, 200, 280, 360, 440, T])
    k_alt = np.array([121.92, 109.6, 90.0, 62.0, 50.0, 45.0, 40.0, 33.0, 20.0, ent.DROGUE["alt_km"]])
    k_v = np.array([10.675, 10.70, 10.6, 9.5, 6.5, 4.6, 2.9, 1.5, 0.6, 0.15])
    from scipy.interpolate import CubicHermiteSpline

    slopes = PchipInterpolator(k_t, k_alt).derivative()(k_t)
    slopes[0] = EI_CLIMB_KMS   # the interface's own rate of fall over the ground, not the knots' guess at it
    alt = CubicHermiteSpline(k_t, k_alt, slopes)
    sp = PchipInterpolator(k_t, k_v)
    ts = np.arange(0.0, T + 1e-9, 2.0)
    p0 = mp.geodetic_to_ecef(ret.EI["lat"], ret.EI["lon"], 0.0)
    p1 = mp.geodetic_to_ecef(ent.DROGUE["lat"], ent.DROGUE["lon"], 0.0)
    u0, u1 = p0 / np.linalg.norm(p0), p1 / np.linalg.norm(p1)
    ang = math.acos(float(np.dot(u0, u1)))
    # The knots' speeds integrate to less ground than lies between the interface and the drogues (the entry flew a lifting, rolled path whose
    # middle is faster than the knots): the speed is raised in the middle (a sin^2 bump, nothing at either end) until the two agree, so the
    # capsule is drawn at its own speed and never jumps (it was drawn 2.4 km/s too fast from the interface).
    from scipy.optimize import brentq

    trap = lambda f: np.concatenate([[0.0], np.cumsum(0.5 * (f[1:] + f[:-1]) * 2.0)])
    base, bump = sp(ts), sp(ts) * np.sin(math.pi * ts / T) ** 2
    climb = alt.derivative()(ts)

    def turned(k):   # the angle round the Earth the path covers: its speed over the ground at its own radius
        v = base + k * bump
        return trap(np.sqrt(np.maximum(v * v - climb * climb, 0.0)) / (mp.R_EARTH + alt(ts)))

    k = brentq(lambda kk: turned(kk)[-1] - ang, -0.9, 5.0)
    frac = turned(k) / ang
    rows = []
    for f, tt in zip(frac, ts):
        w = (math.sin((1 - f) * ang) * u0 + math.sin(f * ang) * u1) / math.sin(ang)
        lat = math.degrees(math.asin(w[2]))
        lon = math.degrees(math.atan2(w[1], w[0]))
        rows.append([t0 + tt] + list(mp.geodetic_to_ecef(lat, lon, float(alt(tt)))))
    rows = np.array(rows)
    vel = np.gradient(rows[:, 1:4], rows[:, 0], axis=0, edge_order=2)
    return np.hstack([rows, vel])


def math_lat_lon_alt(p):
    lat, lon, alt = mp.ecef_to_geodetic(p)
    return lat, lon, alt


def _with_up(km, packed):
    """The packed rows of a leg with the up vectors of the kept times added."""
    by_t = {round(float(r[0]), 2): r for r in km}
    out = []
    for row in packed:
        src = by_t.get(round(row[0], 2))
        if src is None:
            i = int(np.argmin(abs(km[:, 0] - row[0])))
            src = km[i]
        out.append(list(row[0:7]) + [round(float(v), 4) for v in src[7:10]])
    return out


if __name__ == "__main__":
    r = assemble(verbose=True)
    print(len(r["V"]), "vehicles")
