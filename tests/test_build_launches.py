# scripts/build_launches.py: the catalogue's three files into the table of every orbital launch, from a small fixture of their format.
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build_launches as bl  # noqa: E402

ALL_HEAD = ["Launch_Tag", "Launch_Date", "LV_Type", "Flight", "Mission", "FlightCode", "Launch_Site", "Launch_Pad", "Perigee", "Apogee", "Inc", "LaunchCode", "FailCode"]
SAT_HEAD = ["Satcat", "Launch_Tag", "PLName", "LDate", "ODate", "Bus", "Perigee", "Apogee", "Inc", "Type"]
SITE_HEAD = ["Site", "Code", "UCode", "Type", "StateCode", "TStart", "TStop", "ShortName", "Name", "Location", "Longitude", "Latitude"]


def _row(head, **kw):
    row = dict.fromkeys(head, "-")
    row.update(kw)
    return "\t".join(row[h] for h in head)


def _files(tmp_path):
    launch = "#" + "\t".join(ALL_HEAD) + "\n# Updated 2026 Nov 26 0105:07\n" + "\n".join([
        _row(ALL_HEAD, Launch_Tag="2021-006", Launch_Date="2021 Jan 24 1500", LV_Type="Falcon 9", Flight="Transporter-1", Launch_Site="CC", Launch_Pad="LC40", Perigee="525", Apogee="535", Inc="97.5", LaunchCode="OS"),
        _row(ALL_HEAD, Launch_Tag="2021-F01", Launch_Date="2021 Feb  2", LV_Type="Kuaizhou", Flight="Lost One", Launch_Site="JQ", Launch_Pad="LC43", LaunchCode="OF", FailCode="S2"),
        _row(ALL_HEAD, Launch_Tag="1971-U02", Launch_Date="1971 Aug  2 1711:23", LV_Type="LM AS", Flight="Apollo 15", Launch_Site="HAD", Launch_Pad="LM10-DS", LaunchCode="XS"),
        _row(ALL_HEAD, Launch_Tag="1966-S171", Launch_Date="1966 Mar 17", LV_Type="Polaris A2", Launch_Site="ETR", Launch_Pad="SLBM", Apogee="1000", LaunchCode="MU"),
    ]) + "\n"
    sats = "#" + "\t".join(SAT_HEAD) + "\n# Updated 2026 Nov 26 0106:24\n" + "\n".join(
        ["\t".join(["S1", "2021-006", "Payload %d" % k, "2021 Jan 24", "2021 Jan 24", "-", "525", "535", "97.5", "P"]) for k in range(5)]) + "\n"
    sites = "#" + "\t".join(SITE_HEAD) + "\n# Updated 2026 Nov 26 0104:31\n" + "\n".join([
        _row(SITE_HEAD, Site="CC", StateCode="US", ShortName="Canaveral", Name="Cape Canaveral", Longitude="-80.5400", Latitude="28.4600"),
        _row(SITE_HEAD, Site="JQ", StateCode="CN", ShortName="Jiuquan", Name="Jiuquan", Longitude="100.3100", Latitude="41.3100"),
        _row(SITE_HEAD, Site="HAD", StateCode="LUNA", ShortName="HAD LM10-DS", Name="LM 10 Descent Stage, Hadley Base, Montes Apenninus", Longitude="3.6600", Latitude="26.0800"),
        _row(SITE_HEAD, Site="ETR", StateCode="US", ShortName="ETR", Name="Eastern Test Range", Longitude="-80.5", Latitude="28.4"),
    ]) + "\n"
    for n, text in (("launch.tsv", launch), ("satcat.tsv", sats), ("sites.tsv", sites)):
        (tmp_path / n).write_text(text, encoding="utf-8")
    return [str(tmp_path / n) for n in ("launch.tsv", "satcat.tsv", "sites.tsv")]


def test_every_orbital_launch_and_each_ascent_off_the_moon_is_kept_and_a_missile_test_is_not(tmp_path):
    rows, vehicles, sites, stamp = bl.build(*_files(tmp_path))
    by_id = {r[0]: dict(zip(bl.COLS, r)) for r in rows}
    assert sorted(by_id) == ["1971-U02", "2021-006", "2021-F01"], "a missile test (code M) is left out; the failure and the Moon's ascent stay"
    t1 = by_id["2021-006"]
    assert (t1["name"], t1["n"], t1["incDeg"], t1["perKm"], t1["apoKm"], t1["flags"]) == ("Transporter-1", 5, 97.5, 525, 535, 0)
    assert vehicles[t1["veh"]] == "Falcon 9" and sites[t1["site"]]["name"] == "Canaveral" and sites[t1["site"]]["lat"] == 28.46
    assert by_id["2021-F01"]["flags"] & bl.FLAG_FAILED and by_id["2021-F01"]["orbit"] is None, "a failed launch is marked, and has no orbit"
    moon = by_id["1971-U02"]
    assert moon["flags"] & bl.FLAG_MOON and sites[moon["site"]]["moon"] and sites[moon["site"]]["name"] == "Hadley Base"
    assert stamp.startswith("# Updated")


def test_the_launch_table_is_compact_and_credits_the_source(tmp_path):
    rows, vehicles, sites, stamp = bl.build(*_files(tmp_path))
    out = tmp_path / "t.json"
    assert bl.write(rows, vehicles, sites, stamp, str(out)) == 3
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert "McDowell" in doc["source"] and "planet4589.org" in doc["source"]
    assert doc["cols"] == bl.COLS and all(len(r) == len(bl.COLS) for r in doc["rows"])
    assert {s["body"] for s in doc["sites"]} == {"earth", "moon"}
