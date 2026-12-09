#!/usr/bin/env python3
"""Build zimi/static/earth/launches-v1.json: every orbital launch, and the launches off the Moon, from Jonathan McDowell's catalogue.

Source: the General Catalog of Artificial Space Objects (GCAT), https://planet4589.org/space/gcat/ , by Jonathan McDowell, used with
credit. Three tab-separated files are read (one fetch each, at build time only; the shipped JSON is the snapshot and nothing is
fetched while the Almanac runs):
  tsv/launch/launch.tsv   one row per launch: lift-off, vehicle, site and pad, the mission, the orbit released into
  tsv/cat/satcat.tsv      one row per object: the payloads of each launch, with their first orbit
  tsv/tables/sites.tsv    the launch sites' places (longitude, latitude; the Moon's sites are selenographic)

A row is kept when the launch's code (LaunchCode) starts with O (an orbital attempt, failures included) or with X from a site on the
Moon (an ascent stage lifting off: the Apollo Lunar Modules, Luna 16, 20 and 24, Chang'e 5 and 6). Starlink launches take their
orbit from build_starlink_launches.py (the satellites' own first orbit, with the announced heights for the 2019-2020 missions); the
rest take the launch file's perigee, apogee and inclination, else the median of their payloads' first orbit made within a day of
lift-off. A launch whose orbit neither gives is left without one (null): no train is modelled for it.

Usage: build_launches.py [--launch FILE --satcat FILE --sites FILE] [--out FILE]
Without files it fetches them from planet4589.org.
"""
import argparse
import collections
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_starlink_launches as sl  # noqa: E402

SITES_URL = sl.BASE + 'tables/sites.tsv'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'zimi', 'static', 'earth', 'launches-v1.json')
COLS = ['id', 'name', 't', 'veh', 'site', 'n', 'incDeg', 'perKm', 'apoKm', 'orbit', 'flags']   # orbit as in the Starlink builder; null when none is known
FLAG_FAILED, FLAG_TIME_ESTIMATED, FLAG_MOON = 1, 2, 4   # the launch failed; only its date is known (00:00 UTC stands in); lifted off from the Moon
SOURCE = ("Jonathan McDowell's General Catalog of Artificial Space Objects (planet4589.org/space/gcat), used with credit: every orbital "
          "launch to the catalogue's date (failures included) and the ascents off the Moon, with lift-off to the second where it is known, "
          "the vehicle, the site, the number of payloads and the orbit they were released into. Nothing here is a measured orbit after "
          "release: the satellites of a release are modelled from the launch (almanac-moments.js).")
OBSCURE = ('-', '')


def clean(v):
    return None if v in OBSCURE else v


def payloads(satcat_src):
    """Tag -> the payload rows of a launch (satcat rows whose Type starts with P), and the column index."""
    sx, srows, _ = sl.read_tsv(satcat_src)
    by = collections.defaultdict(list)
    for r in srows:
        if len(r) > sx['Inc'] and r[sx['Type']].startswith('P'):
            by[r[sx['Launch_Tag']]].append(r)
    return sx, by


def site_places(sites_src):
    ix, rows, _ = sl.read_tsv(sites_src)
    out = {}
    for r in rows:
        if len(r) > ix['Latitude']:
            lat, lon = sl.num(r[ix['Latitude']]), sl.num(r[ix['Longitude']])
            moon = r[ix['StateCode']] == 'LUNA'
            name = r[ix['ShortName']] if r[ix['ShortName']] not in OBSCURE else r[ix['Name']]
            if moon:   # the short name is a catalogue code ("LIT  LM12-DS"); the full name's second part is the place ("Taurus-Littrow Base")
                parts = [p.strip() for p in r[ix['Name']].split(',')]
                name = parts[1] if len(parts) > 1 else parts[0]
            out[r[ix['Site']]] = {'name': name, 'lat': lat, 'lon': lon, 'moon': moon}
    return out


def first_orbit(mine, sx, day0):
    early = []
    for x in mine:
        try:
            lag = (sl.day_of(x[sx['ODate']]) - day0).days
        except (ValueError, IndexError):
            continue
        if 0 <= lag <= sl.MAX_ORBIT_LAG_DAYS and sl.num(x[sx['Perigee']]) and sl.num(x[sx['Apogee']]):
            early.append((float(x[sx['Perigee']]), float(x[sx['Apogee']]), sl.num(x[sx['Inc']])))
    if not early:
        return None
    incs = [e[2] for e in early if e[2] is not None]
    return statistics.median(e[0] for e in early), statistics.median(e[1] for e in early), statistics.median(incs) if incs else None


def build(launch_src, satcat_src, sites_src):
    lx, lrows, _ = sl.read_tsv(launch_src)
    starlink, stamp = sl.build(launch_src, satcat_src)
    by_tag = {r['tag']: r for r in starlink}
    sx, pay = payloads(satcat_src)
    places = site_places(sites_src)
    vehicles, vindex, sites, sindex, out = [], {}, [], {}, []

    def index(table, key, make, store):
        if key not in store:
            store[key] = len(table)
            table.append(make())
        return store[key]

    for r in lrows:
        if len(r) <= lx['LaunchCode']:
            continue
        code, site, pad = r[lx['LaunchCode']], r[lx['Launch_Site']], r[lx['Launch_Pad']]
        place = places.get(site)
        moon = code.startswith('X') and bool(place and place['moon'])
        if not (code.startswith('O') or moon):
            continue
        tag = r[lx['Launch_Tag']]
        when = r[lx['Launch_Date']]
        mine = pay.get(tag, [])
        flags = (FLAG_FAILED if clean(r[lx['FailCode']]) else 0) | (FLAG_TIME_ESTIMATED if len(when.replace('?', '').split()) < 4 else 0) | (FLAG_MOON if moon else 0)
        s = by_tag.get(tag)
        if s:
            rec_id, name, n, inc, per, apo, orbit = s['id'], s['name'], s['n'], s['inc'], s['per'], s['apo'], s['orbit']
            pk = sl.PADS.get((site, pad))
            site_key, site_make = ('pad', pk[0]), (lambda pk=pk: {'name': pk[1], 'lat': pk[2], 'lon': pk[3], 'moon': False})
        else:
            rec_id = tag
            name = clean(r[lx['Flight']]) or clean(r[lx['Mission']]) or (mine and clean(mine[0][sx['PLName']])) or ''
            per, apo, inc = sl.num(r[lx['Perigee']]), sl.num(r[lx['Apogee']]), sl.num(r[lx['Inc']])
            orbit = 1
            if not (per and apo and per > 0 and inc):
                fo = first_orbit(mine, sx, sl.day_of(when))
                if fo:
                    per, apo, inc = fo[0], fo[1], fo[2] or inc
                    orbit = 0
                else:
                    per = apo = None
                    orbit = None
            n = len(mine)
            site_key, site_make = ('site', site), (lambda: places.get(site) or {'name': site, 'lat': None, 'lon': None, 'moon': False})
            if not (place and place['lat'] is not None):
                site_key, site_make = ('site', site), (lambda: {'name': (place or {}).get('name') or site, 'lat': None, 'lon': None, 'moon': False})
        veh = index(vehicles, r[lx['LV_Type']], lambda: r[lx['LV_Type']], vindex)
        si = index(sites, site_key, site_make, sindex)
        out.append([rec_id, name, sl.lift_off(when), veh, si, n, None if inc is None else round(inc, 2),
                    None if per is None else round(per), None if apo is None else round(apo), orbit, flags])
    out.sort(key=lambda row: row[2])
    return out, vehicles, sites, stamp


def write(rows, vehicles, sites, stamp, path):
    doc = {'source': SOURCE, 'catalogue': stamp.lstrip('# ').strip(), 'vehicles': vehicles,
           'sites': [{'name': s['name'], 'lat': s['lat'], 'lon': s['lon'], 'body': 'moon' if s['moon'] else 'earth'} for s in sites],
           'cols': COLS, 'rows': rows}
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n')
    return len(rows)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--launch', default=sl.LAUNCH_URL)
    ap.add_argument('--satcat', default=sl.SATCAT_URL)
    ap.add_argument('--sites', default=SITES_URL)
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    rows, vehicles, sites, stamp = build(a.launch, a.satcat, a.sites)
    print(write(rows, vehicles, sites, stamp, a.out), 'launches;', sum(1 for r in rows if r[10] & FLAG_MOON), 'off the Moon;',
          sum(1 for r in rows if r[9] is None), 'without an orbit;', sum(1 for r in rows if sites[r[4]]['lat'] is None), 'without a place', file=sys.stderr)
