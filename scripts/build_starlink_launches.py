#!/usr/bin/env python3
"""The Starlink part of the launch table: the orbit each Starlink launch released its satellites into (scripts/build_launches.py builds
zimi/static/earth/launches-v1.json from this and the rest of Jonathan McDowell's public catalogue; run on its own this writes the Starlink rows alone).

Source: the General Catalog of Artificial Space Objects (GCAT), https://planet4589.org/space/gcat/ , by Jonathan McDowell,
used with credit. Two of its tab-separated files are read (one fetch each, at build time only; the shipped JSON is the snapshot
and nothing is fetched while the Almanac runs):
  tsv/launch/launch.tsv  one row per launch: lift-off to the second, pad, the mission (SpaceX's group name), FlightCode
                         (the satellites by kind, "V2MO 10-42 (29 Ku)"), and for some missions the orbit released into
  tsv/cat/satcat.tsv     one row per object: the satellites of each Starlink launch with their first orbit (perigee,
                         apogee, inclination), made within a day or two of release for most

For each launch of Starlink satellites (Starship test flights are left out: no train is released) the row keeps:
  id, name as SpaceX calls the group ("Starlink 4-31"; the 2019-2020 missions "Starlink V0.9" and "Starlink L1"),
  lift-off in UTC seconds, the pad, the number of satellites, the inclination, and the release orbit (perigee, apogee).
The inclination is the median of the launch's satellites in the satcat; a launch the satcat does not list yet takes it from
the launch file, else from the median of its group family. The release orbit is the first orbit of its satellites when the
satcat has one made within a day of lift-off, else the launch file's perigee and apogee when both are given, else the
median of the same kind of mission (marked, so the table says it is a stand-in). The 2019-2020 missions (V0.9 and L1 to L11)
use the heights SpaceX announced for the release: the catalogue's first orbits for them are made days later, already climbing.

Usage: build_starlink_launches.py [--launch FILE --satcat FILE] [--out FILE]
Without files it fetches the two from planet4589.org.
"""
import argparse
import collections
import datetime
import json
import os
import re
import statistics
import sys
import urllib.request

BASE = 'https://planet4589.org/space/gcat/tsv/'
LAUNCH_URL, SATCAT_URL = BASE + 'launch/launch.tsv', BASE + 'cat/satcat.tsv'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zimi', 'static', 'earth', 'starlink-launches-v1.json')
MAX_ORBIT_LAG_DAYS = 1         # a first orbit made later than this after lift-off has already climbed: it is not the release orbit
# GCAT's launch-site and pad codes to the table's pads (name, latitude, longitude, WGS 84 degrees)
PADS = {
    ('CC', 'LC40'): ('cape', 'Cape Canaveral SLC-40', 28.5618, -80.5772),
    ('KSC', 'LC39A'): ('ksc', 'Kennedy LC-39A', 28.6082, -80.6041),
    ('VSFBS', 'SLC4E'): ('vandenberg', 'Vandenberg SLC-4E', 34.632, -120.611),
}
SOURCE = ("Jonathan McDowell's General Catalog of Artificial Space Objects (planet4589.org/space/gcat), used with credit: every "
          "launch of Starlink satellites to the catalogue's date, with lift-off to the second, the pad, the number of satellites "
          "and the orbit they were released into. Nothing here is a measured orbit after release: the satellites are modelled "
          "from the launch (almanac-moments.js).")
# The 2019-2020 missions: the catalogue's first orbits for them are made days after release, already climbing, so the heights
# SpaceX announced for the releases are used (circular, km): the first batch, the first operational batch, then the later L missions
ANNOUNCED_KM = {'V0.9': 440, 'L1': 280}
ANNOUNCED_L_KM = 290
COLS = ['id', 'name', 't', 'pad', 'n', 'incDeg', 'perKm', 'apoKm', 'orbit']   # orbit: 0 the satellites' first orbit, 1 the launch file's, 2 a stand-in, 3 announced


def read_tsv(path_or_url):
    if path_or_url.startswith('http'):
        req = urllib.request.Request(path_or_url, headers={'User-Agent': 'zimi-build-starlink-launches'})
        text = urllib.request.urlopen(req, timeout=120).read().decode('utf-8', 'replace')
    else:
        text = open(path_or_url, encoding='utf-8', errors='replace').read()
    lines = text.split('\n')
    head = lines[0].lstrip('#').split('\t')
    ix = {h.strip(): i for i, h in enumerate(head)}
    rows = [[x.strip() for x in ln.split('\t')] for ln in lines[1:] if ln and not ln.startswith('#')]
    return ix, [r for r in rows if len(r) >= len(head) - 1], lines[1] if len(lines) > 1 else ''


def num(s):
    try:
        return float(s)
    except ValueError:
        return None


def lift_off(s):
    """'2020 Jan  7 0219:21' (seconds optional) to UTC epoch seconds."""
    p = s.replace('?', '').split()
    d = datetime.datetime.strptime(' '.join(p[:3]), '%Y %b %d')
    hm = p[3] if len(p) > 3 else '0000'
    sec = int(hm[5:7]) if len(hm) >= 7 else 0
    return int(d.replace(tzinfo=datetime.timezone.utc).timestamp()) + int(hm[:2]) * 3600 + int(hm[2:4]) * 60 + sec


def day_of(s):
    return datetime.datetime.strptime(' '.join(s.replace('?', '').split()[:3]), '%Y %b %d')


def group_key(mission):
    """('4', '4-31') for 'Starlink Group 4-31'; ('L', 'L1') for the 2019-2020 missions; ('V0.9', 'V0.9')."""
    m = re.search(r'Group (\d+)-(\d+)', mission)
    if m:
        return m.group(1), m.group(1) + '-' + m.group(2)
    m = re.search(r'V1\.0-(L\d+)', mission)
    if m:
        return 'L', m.group(1)
    m = re.search(r'V0\.9', mission)
    return ('V0.9', 'V0.9') if m else (None, None)


def sat_count(flight_code):
    return sum(int(x) for x in re.findall(r'(\d+) (?:Ku|DTC)', flight_code)) or sum(int(x) for x in re.findall(r'\((\d+)\)', flight_code))


def build(launch_src, satcat_src):
    lx, lrows, _ = read_tsv(launch_src)
    sx, srows, stamp = read_tsv(satcat_src)
    sats = collections.defaultdict(list)
    for r in srows:
        if len(r) > sx['Inc'] and r[sx['PLName']].startswith('Starlink') and r[sx['Bus']].startswith('Starlink'):
            sats[r[sx['Launch_Tag']]].append(r)
    out, fam = [], collections.defaultdict(lambda: {'inc': [], 'per': [], 'apo': []})
    for r in lrows:
        if len(r) <= lx['Mission'] or not r[lx['Mission']].startswith('Starlink'):
            continue
        fk, short = group_key(r[lx['Mission']])
        pad = PADS.get((r[lx['Launch_Site']], r[lx['Launch_Pad']]))
        if not fk or not pad:
            print('skipped', r[lx['Launch_Tag']], r[lx['Mission']], file=sys.stderr)
            continue
        tag, t = r[lx['Launch_Tag']], lift_off(r[lx['Launch_Date']])
        mine = sats.get(tag, [])
        # the catalogued satellites; the flight code's count when the catalogue has under half of them (a failed launch, or a batch not yet entered)
        coded = sat_count(r[lx['FlightCode']])
        n = len(mine) if len(mine) * 2 >= coded else coded
        inc = statistics.median([float(x[sx['Inc']]) for x in mine]) if mine else num(r[lx['Inc']])
        # the first orbit of the satellites, when made within MAX_ORBIT_LAG_DAYS of lift-off
        day0 = day_of(r[lx['Launch_Date']])
        early = []
        for x in mine:
            lag = (day_of(x[sx['ODate']]) - day0).days
            if 0 <= lag <= MAX_ORBIT_LAG_DAYS and num(x[sx['Perigee']]) and num(x[sx['Apogee']]):
                early.append((float(x[sx['Perigee']]), float(x[sx['Apogee']])))
        if early and fk != 'V0.9' and not (fk == 'L' and int(short[1:]) < 12):
            per, apo, how =statistics.median(e[0] for e in early), statistics.median(e[1] for e in early), 0
        elif short in ANNOUNCED_KM or fk == 'L':
            per = apo = ANNOUNCED_KM.get(short, ANNOUNCED_L_KM)
            how = 3
        elif num(r[lx['Perigee']]) is not None and num(r[lx['Apogee']]) and num(r[lx['Perigee']]) > 0:
            per, apo, how = num(r[lx['Perigee']]), num(r[lx['Apogee']]), 1
        else:
            per = apo = None
            how = 2
        name = 'Starlink ' + (short if fk in ('L', 'V0.9') or not short[0].isdigit() else short)
        if fk == 'V0.9':
            name = 'Starlink V0.9'
        rec = {'tag': tag, 'id': 'sl-' + short.lower(),'name': name, 't': t, 'pad': pad[0], 'n': n, 'inc': inc, 'per': per, 'apo': apo, 'orbit': how, 'fam': fk, 'fc': r[lx['FlightCode']]}
        out.append(rec)
        if inc:
            fam[fk]['inc'].append(inc)
        if how == 0:
            fam[fk]['per'].append(per); fam[fk]['apo'].append(apo)
    for rec in out:
        f = fam[rec['fam']]
        if rec['inc'] is None:
            rec['inc'] = statistics.median(f['inc'])
        if rec['orbit'] == 2:
            pool = f['per'] and f or fam_all_orbits(fam)
            rec['per'], rec['apo'] = statistics.median(pool['per']), statistics.median(pool['apo'])
    out.sort(key=lambda r: r['t'])
    return out, stamp


def fam_all_orbits(fam):
    """A stand-in orbit for a family with no first orbit anywhere: the most recent family that has one is not known here, so all."""
    return {'per': [p for f in fam.values() for p in f['per']], 'apo': [a for f in fam.values() for a in f['apo']]}


def write(out, stamp, path):
    pads = {v[0]: {'name': v[1], 'lat': v[2], 'lon': v[3]} for v in PADS.values()}
    rows = [[r['id'], r['name'], r['t'], r['pad'], r['n'], round(r['inc'], 2), round(r['per']), round(r['apo']), r['orbit']] for r in out]
    doc = {'source': SOURCE, 'catalogue': stamp.lstrip('# ').strip(), 'pads': pads, 'cols': COLS, 'rows': rows}
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n')
    return len(rows)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--launch', default=LAUNCH_URL)
    ap.add_argument('--satcat', default=SATCAT_URL)
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    launches, stamp = build(a.launch, a.satcat)
    print(write(launches, stamp, a.out), 'launches;', collections.Counter(r['orbit'] for r in launches), 'orbit sources', file=sys.stderr)
