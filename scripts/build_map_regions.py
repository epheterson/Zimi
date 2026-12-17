#!/usr/bin/env python3
"""Build zimi/assets/map-regions.json: what ground each catalog map covers.

The catalog knows a map by name and size, not by where it is. The map's own
config (its true bounds) is inside the ZIM, unreadable until downloaded. So
for the question "which maps in the catalog cover the spot on screen?" Zimi
ships a table of approximate boxes, [W, S, E, N], one per catalog map:

- Kiwix's maps2zim regions (maps_en_<region>) are countries, matched by title
  against Natural Earth's admin-0 boundaries (public domain), through the
  datasets/geo-countries GeoJSON. Multi-country regions (Balkans, Nordics,
  Gulf States...) are the union of their countries; continents and a few
  oddities are boxes written by hand below.
- StreetZim's regions are written by hand: many are not places a geocoder
  knows ("central-us", "korea-mongolia"), and the ones that are came back
  from Nominatim as a bistro in Brno for "southeast-asia". Approximate on
  purpose: the box decides which maps to offer, and the map's own config is
  the truth once it is installed.

A box with W > E crosses the antimeridian (Russia, the Pacific).

Usage: python3 scripts/build_map_regions.py [countries.geojson]
  Downloads the GeoJSON (14 MB) when no path is given. Prints every catalog
  map it could not place; add an alias or a box and run again.
"""

import datetime
import glob
import gzip
import json
import os
import re
import sys
import unicodedata
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "zimi", "assets")
OUT = os.path.join(ASSETS, "map-regions.json")
GEOJSON_URL = "https://raw.githubusercontent.com/datasets/geo-countries/master/data/countries.geojson"

WORLD = [-180.0, -90.0, 180.0, 90.0]

# Kiwix titles that are not a Natural Earth country name: a country under
# another name, a list of countries (their union), or a box.
KIWIX_ALIASES = {
    "maps_en_all": WORLD,
    "maps_en_myanmar-burma": "Myanmar",
    "maps_en_czech-republic": "Czechia",
    "maps_en_australia-oceania": [110.0, -50.0, -130.0, 22.0],
    "maps_en_congo-democratic-republic-kinshasa": "Democratic Republic of the Congo",
    "maps_en_congo-republic-brazzaville": "Republic of the Congo",
    "maps_en_north-america": [-170.0, 5.0, -50.0, 84.0],
    "maps_en_tanzania": "United Republic of Tanzania",
    "maps_en_south-america": [-92.0, -56.5, -34.0, 13.5],
    "maps_en_africa": [-18.0, -35.0, 52.0, 38.0],
    # Across the antimeridian a min/max box spans the planet: these are W > E boxes.
    "maps_en_fiji": [176.8, -20.7, -178.2, -12.4],
    "maps_en_kiribati": [172.5, -11.5, -150.0, 4.8],
    "maps_en_new-zealand": [166.0, -52.6, -171.0, -8.5],
    "maps_en_russia": [19.6, 41.2, -169.0, 81.9],
    "maps_en_united-states-of-america": [172.4, 18.9, -66.9, 71.4],
    "maps_en_swaziland": "eSwatini",
    "maps_en_guernsey-and-jersey": ["Guernsey", "Jersey"],
    "maps_en_bahamas": "The Bahamas",
    "maps_en_israel-and-palestine": ["Israel", "Palestine"],
    "maps_en_macedonia": "North Macedonia",
    "maps_en_malaysia-singapore-and-brunei": ["Malaysia", "Singapore", "Brunei"],
    "maps_en_balkans": ["Albania", "Bosnia and Herzegovina", "Bulgaria", "Croatia", "Kosovo", "Montenegro",
                        "North Macedonia", "Republic of Serbia", "Slovenia", "Greece", "Romania"],
    "maps_en_micronesia": "Federated States of Micronesia",
    "maps_en_nordics": ["Norway", "Sweden", "Finland", "Denmark", "Iceland"],
    "maps_en_east-africa": ["Kenya", "Uganda", "United Republic of Tanzania", "Rwanda", "Burundi", "Ethiopia",
                            "Somalia", "Djibouti", "Eritrea", "South Sudan"],
    "maps_en_haiti-and-dominican-republic": ["Haiti", "Dominican Republic"],
    "maps_en_tokelau": [-172.6, -9.5, -171.1, -8.5],
    "maps_en_senegal-and-gambia": ["Senegal", "Gambia"],
    "maps_en_europe": [-25.0, 34.0, 45.0, 72.0],
    "maps_en_southeast-asia": [92.0, -11.5, 141.5, 28.5],
    "maps_en_wallis-et-futuna": "Wallis and Futuna",
    "maps_en_cape-verde": "Cabo Verde",
    "maps_en_canary-islands": [-18.3, 27.6, -13.3, 29.5],
    "maps_en_bosnia-herzegovina": "Bosnia and Herzegovina",
    "maps_en_serbia": "Republic of Serbia",
    "maps_en_central-america": [-92.5, 7.0, -77.0, 18.5],
    "maps_en_azores": [-31.4, 36.9, -24.9, 39.8],
    "maps_en_indonesia-with-east-timor": ["Indonesia", "East Timor"],
    "maps_en_southern-africa": [10.0, -35.5, 41.0, -8.0],  # titled "East Africa" in the catalog; it is not
    "maps_en_south-atlantic": [-62.0, -60.0, -5.0, -7.0],
    "maps_en_andes": ["Colombia", "Ecuador", "Peru", "Bolivia", "Chile", "Venezuela"],
    "maps_en_comores": "Comoros",
    "maps_en_gcc-states": ["Saudi Arabia", "United Arab Emirates", "Qatar", "Bahrain", "Kuwait", "Oman"],
    "maps_en_asia": [25.0, -11.0, 180.0, 82.0],
}

# StreetZim's regions (the `osm-` names), by hand. [W, S, E, N].
STREETZIM = {
    # Added with the 2026-10-28 catalog refresh. [W, S, E, N].
    "osm-africa-light": [-18.0, -35.0, 52.0, 38.0],
    "osm-austria-czech": [9.5, 46.3, 18.9, 51.1],
    "osm-bahrain": [50.3, 25.8, 50.8, 26.3],
    "osm-balkans": [13.3, 39.6, 23.1, 46.9],
    "osm-benelux": [2.5, 49.4, 7.3, 53.6],
    "osm-britain-ireland": [-10.7, 49.8, 1.8, 60.9],
    "osm-california-langproto": [-124.5, 32.5, -114.1, 42.0],
    "osm-canada": [-141.0, 41.7, -52.6, 83.1],
    "osm-carpathians": [16.8, 43.6, 30.0, 49.9],
    "osm-central-africa": [8.5, -13.5, 31.5, 23.5],
    "osm-east-polynesia": [-160.0, -28.0, -134.0, -7.0],
    "osm-france": [-5.2, 41.3, 9.6, 51.1],
    "osm-germany": [5.9, 47.3, 15.0, 55.1],
    "osm-greece": [19.4, 34.8, 29.7, 41.8],
    "osm-horn-of-africa": [33.0, -1.7, 51.5, 18.0],
    "osm-iberia": [-9.6, 35.9, 4.4, 43.8],
    "osm-italy": [6.6, 35.5, 18.6, 47.1],
    "osm-nordics": [4.5, 54.5, 31.6, 71.2],
    "osm-north-africa": [-17.1, 19.5, 37.0, 37.6],
    "osm-poland": [14.1, 49.0, 24.2, 54.9],
    "osm-switzerland-border-de-ultralight": [5.9, 45.8, 10.5, 48.0],
    "osm-switzerland-de": [5.9, 45.8, 10.5, 47.8],
    "osm-switzerland-de-ultralight": [5.9, 45.8, 10.5, 47.8],
    "osm-switzerland-light": [5.9, 45.8, 10.5, 47.8],
    "osm-taiwan": [119.3, 21.8, 122.1, 25.4],
    "osm-turkey": [25.6, 35.8, 44.8, 42.2],
    "osm-west-coast-us": [-125.0, 32.5, -114.1, 49.0],
    "osm-africa": [-18.0, -35.0, 52.0, 38.0],
    "osm-alaska": [-170.0, 51.0, -129.0, 72.0],
    "osm-argentina": [-73.6, -55.2, -53.6, -21.8],
    "osm-australia-nz": [112.0, -48.0, 180.0, -9.0],
    "osm-baltics": [20.5, 53.8, 28.3, 59.8],
    "osm-brazil": [-74.0, -33.9, -28.6, 5.3],
    "osm-california": [-124.5, 32.5, -114.1, 42.0],
    "osm-carolinas": [-84.4, 32.0, -75.4, 36.6],
    "osm-caucasus": [38.5, 38.3, 50.5, 44.0],
    "osm-central-america-caribbean": [-92.5, 7.0, -59.0, 27.5],
    "osm-central-asia": [46.5, 35.0, 87.5, 55.5],
    "osm-central-us": [-104.1, 25.8, -89.0, 49.0],
    "osm-chicago-metro": [-88.9, 41.0, -87.0, 42.5],
    "osm-china": [73.5, 18.0, 134.8, 53.6],
    "osm-colorado": [-109.1, 37.0, -102.0, 41.0],
    "osm-east-africa": [28.0, -12.0, 52.0, 18.0],
    "osm-east-coast-us": [-83.5, 24.5, -66.9, 47.5],
    "osm-egypt": [24.6, 22.0, 37.2, 31.9],
    "osm-europe": [-25.0, 34.0, 45.0, 72.0],
    "osm-florida": [-87.7, 24.4, -79.9, 31.0],
    "osm-greater-la": [-119.0, 33.3, -116.9, 34.9],
    "osm-hawaii": [-178.5, 18.5, -154.5, 28.5],
    "osm-himalayas": [72.0, 26.0, 98.0, 37.0],
    "osm-hispaniola": [-74.5, 17.5, -68.3, 20.1],
    "osm-iceland": [-25.0, 63.0, -12.8, 67.4],
    "osm-indian-subcontinent": [60.0, 5.0, 98.0, 37.5],
    "osm-iran": [44.0, 24.8, 63.4, 39.8],
    "osm-japan": [122.7, 24.0, 146.0, 45.8],
    "osm-korea-mongolia": [87.5, 33.0, 131.0, 52.2],
    "osm-mexico": [-118.6, 14.4, -86.5, 32.8],
    "osm-midwest-us": [-104.1, 36.0, -80.5, 49.4],
    "osm-nyc-metro": [-75.4, 40.2, -72.7, 41.6],
    "osm-new-york-state": [-79.8, 40.5, -71.8, 45.1],
    "osm-pacific-islands": [130.0, -30.0, -130.0, 25.0],
    "osm-russia": [19.6, 41.2, -169.0, 82.1],
    "osm-silicon-valley": [-122.6, 36.9, -121.5, 37.8],
    "osm-south-america": [-92.0, -56.5, -34.0, 13.5],
    "osm-south-korea": [124.4, 32.9, 132.1, 38.7],
    "osm-southeast-asia": [92.0, -11.5, 141.5, 28.5],
    "osm-southern-africa": [10.0, -35.5, 41.0, -8.0],
    "osm-switzerland": [5.9, 45.8, 10.5, 47.9],
    "osm-texas": [-106.7, 25.8, -93.5, 36.6],
    "osm-ukraine": [22.1, 44.2, 40.3, 52.4],
    "osm-united-states": [-125.0, 24.4, -66.9, 49.4],
    "osm-washington-dc": [-77.6, 38.6, -76.6, 39.2],
    "osm-west-africa": [-18.0, 4.0, 16.0, 28.0],
    "osm-west-asia": [25.0, 12.0, 63.5, 42.5],
    # Added with the 2026-11-13 catalog refresh.
    "osm-athens": [23.4, 37.8, 24.1, 38.2],
    "osm-cairo": [30.9, 29.8, 31.6, 30.3],
    "osm-india-central": [73.5, 17.5, 84.5, 26.9],
    "osm-india-central-light": [73.5, 17.5, 84.5, 26.9],
    "osm-india-east": [83.0, 17.8, 89.9, 27.3],
    "osm-india-east-light": [83.0, 17.8, 89.9, 27.3],
    "osm-india-northeast": [89.6, 21.9, 97.5, 29.5],
    "osm-india-northeast-light": [89.6, 21.9, 97.5, 29.5],
    "osm-india-northwest": [68.1, 23.9, 81.1, 37.1],
    "osm-india-northwest-light": [68.1, 23.9, 81.1, 37.1],
    "osm-india-south-light": [74.0, 8.0, 85.0, 19.9],
    "osm-india-west": [68.1, 15.6, 80.9, 24.7],
    "osm-india-west-light": [68.1, 15.6, 80.9, 24.7],
    "osm-kyiv": [30.2, 50.2, 30.9, 50.6],
    "osm-moscow": [36.8, 55.1, 38.0, 56.0],
    "osm-osaka": [135.1, 34.4, 135.8, 34.9],
    "osm-seoul": [126.7, 37.4, 127.2, 37.7],
    "osm-south-central-us": [-109.1, 25.8, -88.8, 37.0],
    "osm-taipei": [121.3, 24.9, 121.7, 25.2],
    "osm-tehran": [51.1, 35.5, 51.7, 35.9],
    "osm-thailand": [97.3, 5.6, 105.7, 20.5],
    # Added with the 2026-11 catalog refresh.
    "osm-antarctica": [-180.0, -90.0, 180.0, -60.0],
    "osm-antarctica-polar": [-180.0, -90.0, 180.0, -60.0],
    "osm-atlantic-canada": [-67.8, 43.4, -52.6, 60.4],
    "osm-australia": [112.9, -43.7, 153.7, -10.4],
    "osm-bangladesh": [88.0, 20.7, 92.7, 26.6],
    "osm-belarus": [23.2, 51.2, 32.8, 56.2],
    "osm-bermuda": [-65.0, 32.2, -64.6, 32.45],
    "osm-bolivia": [-69.7, -22.9, -57.4, -9.6],
    "osm-british-columbia": [-139.1, 48.3, -114.0, 60.0],
    "osm-cabo-verde": [-25.4, 14.8, -22.6, 17.2],
    "osm-cambodia-laos": [100.0, 10.4, 107.7, 22.5],
    "osm-canadian-prairies": [-120.0, 49.0, -88.9, 60.0],
    "osm-channel-islands": [-2.7, 49.1, -2.0, 49.8],
    "osm-chile": [-75.7, -56.0, -66.4, -17.5],
    "osm-colombia": [-79.0, -4.3, -66.8, 12.5],
    "osm-ecuador": [-92.1, -5.0, -75.2, 1.5],
    "osm-falklands": [-61.4, -52.5, -57.7, -51.0],
    "osm-faroe-islands": [-7.7, 61.3, -6.2, 62.4],
    "osm-greenland": [-73.5, 59.7, -11.3, 83.7],
    "osm-guianas": [-61.4, 1.2, -51.6, 8.6],
    "osm-hong-kong-macau": [113.5, 22.1, 114.5, 22.6],
    "osm-india-south": [74.0, 8.0, 85.0, 19.9],
    "osm-indonesia": [95.0, -11.1, 141.0, 6.1],
    "osm-madagascar-islands": [43.0, -26.0, 57.9, -11.3],
    "osm-malaysia-singapore-brunei": [99.6, 0.8, 119.3, 7.4],
    "osm-malta": [14.1, 35.8, 14.6, 36.1],
    "osm-mariana-islands": [144.6, 13.2, 146.1, 20.6],
    "osm-myanmar": [92.2, 9.6, 101.2, 28.6],
    "osm-new-zealand": [166.0, -47.5, -176.0, -34.0],   # the main islands and the Chathams, not the Kiwix map's Pacific reach
    "osm-northern-canada": [-141.0, 60.0, -61.0, 83.2],
    "osm-ontario": [-95.2, 41.7, -74.3, 56.9],
    "osm-paraguay-uruguay": [-62.7, -35.0, -53.1, -19.3],
    "osm-peru": [-81.4, -18.4, -68.6, 0.0],
    "osm-philippines": [116.9, 4.6, 126.7, 21.2],
    "osm-quebec": [-79.8, 44.9, -57.1, 62.6],
    "osm-saint-helena": [-14.5, -16.1, -5.6, -7.8],
    "osm-sao-tome-principe": [6.4, -0.1, 7.5, 1.8],
    "osm-sri-lanka-maldives": [72.6, -0.8, 81.9, 9.9],
    "osm-sudan": [21.8, 8.7, 38.6, 22.2],
    "osm-svalbard": [10.0, 74.3, 34.0, 81.0],
    "osm-venezuela": [-73.4, 0.6, -59.8, 12.3],
    "osm-vietnam": [102.1, 8.4, 109.5, 23.4],
    "osm-west-polynesia": [176.0, -23.0, -169.0, -5.0],
}


def _norm(s):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


def _bbox(geom):
    box = [180.0, 90.0, -180.0, -90.0]

    def walk(c):
        if isinstance(c[0], (int, float)):
            box[0] = min(box[0], c[0])
            box[2] = max(box[2], c[0])
            box[1] = min(box[1], c[1])
            box[3] = max(box[3], c[1])
        else:
            for k in c:
                walk(k)

    walk(geom["coordinates"])
    return [round(v, 3) for v in box]


def _union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def load_countries(path):
    if path:
        with open(path, encoding="utf-8") as f:
            gj = json.load(f)
    else:
        print(f"Downloading {GEOJSON_URL} ...", flush=True)
        with urllib.request.urlopen(GEOJSON_URL, timeout=120) as r:
            gj = json.load(r)
    out = {}
    for feat in gj["features"]:
        p = feat["properties"]
        name = p.get("ADMIN") or p.get("name")
        if name:
            out[name] = _bbox(feat["geometry"])
    return out


def _snapshot_items(pattern):
    paths = sorted(glob.glob(os.path.join(ASSETS, pattern)))
    if not paths:
        return []
    with gzip.open(paths[-1], "rt", encoding="utf-8") as f:
        payload = json.load(f)
    return payload.get("items") or payload.get("entries") or []


def resolve(name, title, countries, by_norm):
    alias = KIWIX_ALIASES.get(name)
    if isinstance(alias, list) and alias and isinstance(alias[0], (int, float)):
        return alias
    names = alias if isinstance(alias, list) else [alias or title]
    boxes = []
    for n in names:
        key = by_norm.get(_norm(n))
        if key is None:
            return None
        boxes.append(countries[key])
    return _union(boxes)


def main():
    countries = load_countries(sys.argv[1] if len(sys.argv) > 1 else None)
    by_norm = {_norm(k): k for k in countries}
    kiwix = {}
    missing = []
    for it in _snapshot_items("catalog-snapshot*.json.gz"):
        name = str(it.get("name") or "")
        if not name.startswith("maps_"):
            continue
        box = resolve(name, it.get("title") or "", countries, by_norm)
        if box is None:
            missing.append((name, it.get("title")))
        else:
            kiwix[name] = [round(float(v), 3) for v in box]
    streetzim = {}
    for it in _snapshot_items("streetzim-snapshot.json.gz"):
        name = str(it.get("name") or "")
        if name in STREETZIM:
            streetzim[name] = STREETZIM[name]
        else:
            missing.append((name, it.get("title")))
    payload = {
        "built_at": datetime.date.today().isoformat(),
        "note": "Approximate [W, S, E, N] per catalog map. Kiwix from Natural Earth admin-0 (public domain); StreetZim by hand. W > E crosses the antimeridian.",
        "kiwix": dict(sorted(kiwix.items())),
        "streetzim": dict(sorted(streetzim.items())),
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), sort_keys=True)
        f.write("\n")
    print(f"Wrote {OUT}: {len(kiwix)} Kiwix, {len(streetzim)} StreetZim ({os.path.getsize(OUT)} bytes)")
    if missing:
        print("NOT PLACED (add an alias or a box):", file=sys.stderr)
        for m in missing:
            print("  ", m, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
