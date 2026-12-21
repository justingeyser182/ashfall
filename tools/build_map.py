# PROTOTYPE - NOT FOR PRODUCTION
"""Build ashfall/www/map.json: the Norfolk and Suffolk wasteland map.

Sources (downloaded by hand, not committed):
  GeoNames GB dump      https://download.geonames.org/export/dump/GB.zip  (CC BY 4.0)
  Natural Earth 10m     admin_1_states_provinces and roads geojson       (public domain)
    https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

python3 tools/build_map.py GB.txt ne_10m_admin_1_states_provinces.geojson ne_10m_roads.geojson
"""
import hashlib
import json
import math
import os
import sys

OUT = os.path.join(os.path.dirname(__file__), '..', 'ashfall', 'www', 'map.json')
BBOX = (0.05, 51.85, 1.85, 53.05)  # lon0, lat0, lon1, lat1
HOME_COUNTIES = ('Norfolk', 'Suffolk')
NEIGHBOURS = ('Cambridgeshire', 'Lincolnshire', 'Essex', 'Peterborough')

# Regions: nearest weighted centre. Tier is the fixed difficulty; the boss is that region's event.
REGIONS = [
    # name, lat, lon, tier, weight (bigger = wider), colour, boss
    ('Norwich Ruins', 52.630, 1.297, 1, 0.55, '#c8743a', 'The Iron Bishop'),
    ('Chet and Waveney', 52.470, 1.450, 1, 1.0, '#9aa63a', 'Hound of the Marsh'),
    ('The Broads', 52.700, 1.580, 2, 1.0, '#3a9aa6', 'The Lantern Man'),
    ('Mid Norfolk', 52.700, 0.980, 2, 1.0, '#b89a3a', 'The Hollow Reeve'),
    ('North Coast', 52.900, 1.150, 3, 1.0, '#5a6ab8', 'Black Shuck'),
    ('Breckland', 52.470, 0.780, 3, 1.0, '#a65a3a', 'The Warren Beast'),
    ('High Suffolk', 52.230, 1.050, 3, 1.0, '#6aa65a', 'The Green Children of Woolpit'),
    ('The Fens', 52.640, 0.430, 4, 1.0, '#7a6a9a', 'The Fen Tiger'),
    ('Suffolk Coast', 52.200, 1.520, 4, 1.0, '#3a6aa6', 'The Wild Man of Orford'),
    ('Ipswich and Stour', 52.010, 1.080, 4, 1.0, '#a63a5a', 'The Dockside King'),
]

SETTLEMENT = {'PPL', 'PPLL', 'PPLX', 'PPLA2', 'PPLA4', 'PPLQ'}
LANDMARK = {  # GeoNames feature code -> map kind
    'CSTL': 'fort', 'TOWR': 'fort', 'RUIN': 'fort', 'HSTS': 'fort', 'ANS': 'fort', 'MSTY': 'fort', 'EST': 'fort', 'HSE': 'fort',
    'RSTN': 'rail', 'RSTNQ': 'rail',
    'AIRF': 'air', 'AIRP': 'air', 'AIRB': 'air', 'AIRQ': 'air', 'INSM': 'air',
    'LTHSE': 'beacon', 'PIER': 'beacon', 'STNR': 'beacon', 'PS': 'beacon', 'MLWND': 'beacon',
    'PRK': 'wild', 'RESN': 'wild', 'RESW': 'wild', 'GDN': 'wild', 'FRST': 'wild', 'HTH': 'wild', 'CMN': 'wild',
    'LK': 'wild', 'LGN': 'wild', 'HLL': 'wild', 'CAPE': 'wild', 'PT': 'wild', 'BCH': 'wild', 'BAY': 'wild', 'MRSH': 'wild',
    'STDM': 'spot', 'THTR': 'spot', 'MUS': 'spot', 'UNIP': 'spot', 'MKT': 'spot', 'RECR': 'spot', 'CH': 'spot',
}
TOWN_POP = 5000
HIDDEN_PCT = 8  # share of places that start as a hidden "?" holding a card


def pip(lon, lat, ring):
    c = False
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[i - 1]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            c = not c
    return c


def km(lat1, lon1, lat2, lon2):
    x = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32
    y = (lat2 - lat1) * 110.57
    return math.hypot(x, y)


def region_of(lat, lon):
    return min(range(len(REGIONS)), key=lambda i: km(lat, lon, REGIONS[i][1], REGIONS[i][2]) / REGIONS[i][4])


def h(n, salt):
    return int(hashlib.sha1(f'{salt}:{n}'.encode()).hexdigest(), 16)


def rings(geom):
    polys = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
    return [poly[0] for poly in polys]


def rnd(pts):
    return [[round(x, 4), round(y, 4)] for x, y in pts]


def main(gb, admin, roads):
    land = []
    home_rings = []
    for f in json.load(open(admin))['features']:
        p = f['properties']
        if p.get('admin') != 'United Kingdom' or p.get('name') not in HOME_COUNTIES + NEIGHBOURS:
            continue
        for ring in rings(f['geometry']):
            land.append({'name': p['name'], 'home': p['name'] in HOME_COUNTIES, 'ring': rnd(ring)})
            if p['name'] in HOME_COUNTIES:
                home_rings.append(ring)

    road_lines = []
    for f in json.load(open(roads))['features']:
        g = f['geometry']
        if not g:
            continue
        lines = g['coordinates'] if g['type'] == 'MultiLineString' else [g['coordinates']]
        for line in lines:
            if any(BBOX[0] <= x <= BBOX[2] and BBOX[1] <= y <= BBOX[3] for x, y in line):
                road_lines.append({'type': f['properties'].get('type', ''), 'line': rnd(line)})

    places, towns = [], []
    for row in open(gb, encoding='utf-8'):
        r = row.rstrip('\n').split('\t')
        lat, lon = float(r[4]), float(r[5])
        if not (BBOX[1] < lat < BBOX[3] and BBOX[0] < lon < BBOX[2]):
            continue
        code = r[7]
        if code not in SETTLEMENT and code not in LANDMARK:
            continue
        if not any(pip(lon, lat, ring) for ring in home_rings):
            continue
        pop = int(r[14] or 0)
        kind = LANDMARK.get(code) or ('town' if pop >= TOWN_POP or code == 'PPLA2' else 'village')
        gid = int(r[0])
        hidden = ''
        if kind != 'town' and h(gid, 'hidden') % 100 < HIDDEN_PCT:
            x = h(gid, 'rarity') % 100
            hidden = 'legendary' if x < 5 else 'relic' if x < 30 else 'rare'
        name = r[1]
        places.append([gid, name, kind, round(lat, 5), round(lon, 5), region_of(lat, lon), hidden])
        if kind == 'town':
            towns.append(name)

    # one place per name and kind: GeoNames lists some villages twice
    seen, uniq = set(), []
    for p in sorted(places, key=lambda p: p[0]):
        key = (p[1], p[2], round(p[3], 2), round(p[4], 2))
        if key not in seen:
            seen.add(key)
            uniq.append(p)

    out = {
        'v': 1,
        'credit': 'Places: GeoNames (CC BY 4.0). Land and roads: Natural Earth.',
        'bbox': BBOX,
        'regions': [{'name': n, 'lat': la, 'lon': lo, 'tier': t, 'weight': w, 'colour': c, 'boss': b}
                for n, la, lo, t, w, c, b in REGIONS],
        'land': land,
        'roads': road_lines,
        'places_fields': ['id', 'name', 'kind', 'lat', 'lon', 'region', 'hidden'],
        'places': uniq,
    }
    with open(OUT, 'w') as fh:
        json.dump(out, fh, separators=(',', ':'))
    from collections import Counter
    print(len(uniq), 'places', Counter(p[2] for p in uniq), Counter(REGIONS[p[5]][0] for p in uniq),
          sum(1 for p in uniq if p[6]), 'hidden', os.path.getsize(OUT) // 1024, 'KB')


if __name__ == '__main__':
    main(*sys.argv[1:4])
