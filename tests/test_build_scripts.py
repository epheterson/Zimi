"""The pure parts of the build scripts that need the network or the NAS to run whole (review findings on #141)."""

import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def test_the_moon_fit_prints_the_orbit_the_3d_view_stores():
    import fit_moon_orbits as fit

    row = fit.orbit_row(
        {
            "name": "Io",
            "a_km": 421769.4,
            "lam0": 40.3611,
            "deg_per_day": 203.488958,
            "worst_deg": 0.34,
        }
    )
    assert row.startswith("  orbit: [421769, 40.361, 203.488958],") and "io:" in row


def test_every_probe_has_reference_dates_and_only_names_a_real_track():
    import build_space_tracks as tracks

    assert set(tracks.PROBES) <= set(tracks.REF_PROBE_DATES), set(tracks.PROBES) - set(
        tracks.REF_PROBE_DATES
    )
    for key, dates in tracks.REF_PROBE_DATES.items():
        spec = tracks.PROBES[key]
        assert all(spec["start"] <= d <= spec["end"] for d in dates), (key, dates)
    assert "pioneer11" in tracks.track_names() and "jupiter" in tracks.track_names()
    done = subprocess.run(
        [
            sys.executable,
            os.path.join(SCRIPTS, "build_space_tracks.py"),
            "--only",
            "voyger1",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (
        done.returncode == 2 and "not a track" in done.stderr
    ), done.stderr  # before anything is fetched or written


def test_the_relief_smoothing_does_not_blend_one_pole_into_the_other(tmp_path):
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    image = pytest.importorskip("PIL.Image")
    import build_almanac_hd as hd

    width = 64
    dem = np.zeros((width // 2, width), dtype=np.uint16)
    dem[-1, :] = 60000  # a ridge along the south pole's last row
    image.fromarray(dem).save(str(tmp_path / "dem.tif"))
    out = hd.normals_map(str(tmp_path / "dem.tif"), str(tmp_path / "n.png"), width)
    north = np.asarray(image.open(out))[0, 5]
    assert tuple(north) == (
        128,
        128,
        128,
    ), north  # level: the south pole's ridge is not near it


def test_a_new_elevation_map_does_not_meet_the_last_ones_normals():
    with open(os.path.join(SCRIPTS, "build_almanac_hd.py"), encoding="utf-8") as f:
        src = f.read()
    # Read without the layout a formatter chooses (it split "if a.inserts and albedo" over three lines).
    flat = " ".join(src.replace("(", " ").replace(")", " ").split())
    assert 'moon-normals-v2-%d-%s.png" % width, source_sha[:12]' in flat
    assert 'albedo = manifest["layers"].get "moon/albedo"' in flat and "if a.inserts and albedo" in flat


def test_a_landmarks_query_is_cached_under_what_it_asks(monkeypatch, tmp_path):
    import build_landmarks as lm

    asked = []
    monkeypatch.setattr(lm, "_sparql", lambda q, cache, name: asked.append(name) or [])
    lm.qids_by_gazetteer_id(str(tmp_path), "moon", {"wd": "Q405"}, {"1", "2"})
    lm.qids_by_gazetteer_id(str(tmp_path), "moon", {"wd": "Q405"}, {"1", "3"})
    more = [n for n in asked if "qids-more" in n]
    assert len(more) == 2 and more[0] != more[1], asked  # other ids, another file: not the first run's answer
    assert "--refresh" in lm.__doc__


# ---- from test_build_child_priority.py ----
# A background index build's child runs at the lowest CPU priority, so it never slows a page someone opened.
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import search  # noqa: E402


def test_the_build_child_lowers_its_own_priority_first(monkeypatch, tmp_path):
    asked = []
    # The child's main sets the process's data dir to its argument, as a child process would: put the old one back afterwards.
    monkeypatch.setattr(search._srv, "ZIMI_DATA_DIR", search._srv.ZIMI_DATA_DIR)
    monkeypatch.setattr(search.os, "nice", lambda n: asked.append(n) or n, raising=False)  # Windows has no os.nice
    with pytest.raises(SystemExit):
        search._build_index_child_main("no-such-kind", str(tmp_path), "x", str(tmp_path / "x.zim"))
    assert asked == [19]


# ---- from test_build_starlink_launches.py ----
# scripts/build_starlink_launches.py: the catalogue's two files into the Moments launch table, from a small fixture of their format.
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build_starlink_launches as b  # noqa: E402

LAUNCH_HEAD = ["Launch_Tag", "Launch_JD", "Launch_Date", "LV_Type", "Variant", "Fairing", "Flight_ID", "Flight", "Mission", "FlightCode", "Platform", "Launch_Site", "Launch_Pad", "Ascent_Site", "Ascent_Pad", "Perigee", "Apogee", "Apoflag", "Inc"]
SAT_HEAD = ["Satcat", "Launch_Tag", "PLName", "LDate", "ODate", "Bus", "Perigee", "Apogee", "Inc"]


def _launch(tag, date, mission, code, site, pad, per="-", apo="-", inc="-"):
    row = dict.fromkeys(LAUNCH_HEAD, "-")
    row.update(Launch_Tag=tag, Launch_Date=date, Mission=mission, FlightCode=code, Launch_Site=site, Launch_Pad=pad, Perigee=per, Apogee=apo, Inc=inc)
    return "\t".join(row[h] for h in LAUNCH_HEAD)


def _sat(tag, name, ldate, odate, per, apo, inc):
    return "\t".join(["S1", tag, name, ldate, odate, "Starlink", per, apo, inc])


def _files(tmp_path):
    launch = "#" + "\t".join(LAUNCH_HEAD) + "\n# Updated 2026 Nov 25 0138:57\n" + "\n".join([
        _launch("2020-001", "2020 Jan  7 0219:21", "Starlink V1.0-L2", "L2  (60)", "CC", "LC40", apo="561"),
        _launch("2021-104", "2021 Nov 13 1218:56", "Starlink Group 4-1", "V1.5 4-1  (53 Ku)", "CC", "LC40", apo="544"),
        _launch("2026-246", "2026 Oct 31 0404:34", "Starlink Group 15-18", "V2MO 15-18 (27 Ku)", "VSFBS", "SLC4E", per="135", apo="271", inc="70.0"),
        _launch("2026-225", "2026 Sep 28 1248:59", "Ship 41", "-", "STB", "OLP2"),
        _launch("2021-006", "2021 Jan 24 1500", "Transporter-1", "-", "CC", "LC40"),
    ]) + "\n"
    sats = "#" + "\t".join(SAT_HEAD) + "\n# Updated 2026 Nov 25 0140:01\n" + "\n".join(
        [_sat("2020-001", "Starlink V1.0-L2-%02d" % k, "2020 Jan  7", "2020 Jan 11", "292", "297", "53.00") for k in range(60)]
        + [_sat("2021-104", "Starlink Group 4-1-%02d" % k, "2021 Nov 13", "2021 Nov 13", "223", "329", "53.22") for k in range(53)]
    ) + "\n"
    (tmp_path / "launch.tsv").write_text(launch, encoding="utf-8")
    (tmp_path / "satcat.tsv").write_text(sats, encoding="utf-8")
    return str(tmp_path / "launch.tsv"), str(tmp_path / "satcat.tsv")


def test_the_table_keeps_starlink_launches_only_with_time_to_the_second_and_each_rows_own_inclination(tmp_path):
    rows, stamp = b.build(*_files(tmp_path))
    assert [r["name"] for r in rows] == ["Starlink L2", "Starlink 4-1", "Starlink 15-18"], "no Starship test, no rideshare"
    l2, g41, g1518 = rows
    assert l2["t"] == 1578363561 and l2["n"] == 60 and l2["inc"] == 53.0 and l2["pad"] == "cape"
    assert g41["inc"] == 53.22 and g41["n"] == 53 and (g41["per"], g41["apo"], g41["orbit"]) == (223, 329, 0), "the satellites' first orbit, made the day of lift-off"
    assert g1518["inc"] == 70.0 and g1518["n"] == 27 and g1518["pad"] == "vandenberg" and g1518["orbit"] == 1, "the launch file's orbit and inclination where the satellites are not catalogued yet"
    assert l2["orbit"] == 3 and l2["per"] == l2["apo"] == b.ANNOUNCED_L_KM, "the 2019-2020 missions use the announced release height (their first catalogued orbit is days later)"
    assert stamp.startswith("# Updated")


def test_the_written_file_is_compact_and_credits_the_source(tmp_path):
    rows, stamp = b.build(*_files(tmp_path))
    out = tmp_path / "t.json"
    assert b.write(rows, stamp, str(out)) == 3
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert "McDowell" in doc["source"] and "planet4589.org" in doc["source"]
    assert doc["cols"] == b.COLS and len(doc["rows"]) == 3 and all(len(r) == len(b.COLS) for r in doc["rows"])
    assert "\n" not in out.read_text(encoding="utf-8").strip(), "one compact line"
