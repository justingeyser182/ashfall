# PROTOTYPE - NOT FOR PRODUCTION
"""The wasteland map: routes from Strava polylines, places found along them, and what each find pays.

Pure functions, no Home Assistant or database: server.py calls these.
"""
import json
import math
import os

# How close a route must pass to a place, in metres. GeoNames puts a village at its centre point, so a
# run through the village counts; landmarks get a tighter ring. The plan's 50 m is too tight for these
# points, which are often 50 to 100 m off the building.
RADIUS_M = {'village': 250, 'town': 400, 'fort': 120, 'rail': 120, 'air': 400, 'beacon': 120, 'wild': 300, 'spot': 120}
NEAR_MISS_M = 200      # a route this much further out can still be claimed with the claim button
PHONE_SLACK_M = 75     # claim by phone: place radius + max(this, the phone's own GPS accuracy)
FOG_RADIUS_M = 350     # fog clears this far either side of a route
SCOUTS_EYE = 1.10      # Scout's Eye: fog clears 10% wider

LANDMARK_KINDS = ('fort', 'rail', 'air', 'beacon', 'wild', 'spot')  # Explorer-stamp places
CAPS = {'village': 5, 'town': 15, 'landmark': 25, 'hidden': 25}
PATHFINDER_CAPS = 25    # Pathfinder: Explorer-stamp places pay +25 caps on first visit
VILLAGE_PARTS = 5       # Scrap Parts for each village or town
# A landmark's card: the rarity odds (percent). A hidden "?" place holds a card of its own rarity.
LANDMARK_CARD = (('legendary', 1), ('relic', 9), ('rare', 30), ('salvage', 60))
DEFAULT_SPORTS = ('Run', 'TrailRun', 'Walk', 'Hike')


def load_map(www):
    path = os.path.join(www, 'map.json')
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        m = json.load(f)
    keys = m['places_fields']
    m['place_list'] = [dict(zip(keys, p)) for p in m['places']]
    m['by_id'] = {p['id']: p for p in m['place_list']}
    m['grid'] = {}
    for p in m['place_list']:
        m['grid'].setdefault(cell(p['lat'], p['lon']), []).append(p)
    return m


CELL = 0.02  # degrees, about 2 km by 1.4 km here


def cell(lat, lon):
    return (int(math.floor(lat / CELL)), int(math.floor(lon / CELL)))


def decode_polyline(s):
    """Google's encoded polyline (Strava's summary_polyline) to [(lat, lon), ...]."""
    pts, i, lat, lon = [], 0, 0, 0
    while i < len(s):
        vals = []
        for _ in range(2):
            shift = result = 0
            while True:
                if i >= len(s):
                    return pts
                b = ord(s[i]) - 63
                i += 1
                result |= (b & 0x1f) << shift
                shift += 5
                if b < 0x20:
                    break
            vals.append(~(result >> 1) if result & 1 else result >> 1)
        lat += vals[0]
        lon += vals[1]
        pts.append((lat / 1e5, lon / 1e5))
    return pts


def encode_polyline(pts):
    out = []
    plat = plon = 0
    for lat, lon in pts:
        for v, prev in ((round(lat * 1e5), plat), (round(lon * 1e5), plon)):
            d = v - prev
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 0x20:
                out.append(chr((0x20 | (d & 0x1f)) + 63))
                d >>= 5
            out.append(chr(d + 63))
        plat, plon = round(lat * 1e5), round(lon * 1e5)
    return ''.join(out)


def _xy(lat, lon, lat0):
    return lon * 111320.0 * math.cos(math.radians(lat0)), lat * 110570.0


def seg_dist_m(p, a, b):
    """Metres from point p to segment a-b, all (lat, lon); fine at county scale."""
    lat0 = p[0]
    px, py = _xy(p[0], p[1], lat0)
    ax, ay = _xy(a[0], a[1], lat0)
    bx, by = _xy(b[0], b[1], lat0)
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def dist_m(a, b):
    return seg_dist_m(a, b, b)


def route_distance(m, pts, place):
    """Closest approach of a route to a place, in metres (inf for an empty route)."""
    if not pts:
        return float('inf')
    p = (place['lat'], place['lon'])
    if len(pts) == 1:
        return dist_m(p, pts[0])
    return min(seg_dist_m(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def places_near_route(m, pts, extra_m=0):
    """{place_id: closest metres} for every place within its radius (+ extra_m) of the route."""
    if not pts:
        return {}
    cand = {}
    reach = max(RADIUS_M.values()) + extra_m
    pad = int(math.ceil(reach / 1400.0)) + 1
    seen_cells = set()
    for lat, lon in pts:
        c = cell(lat, lon)
        for di in range(-pad, pad + 1):
            for dj in range(-pad, pad + 1):
                seen_cells.add((c[0] + di, c[1] + dj))
    for c in seen_cells:
        for p in m['grid'].get(c, ()):
            cand[p['id']] = p
    segs = list(zip(pts, pts[1:])) or [(pts[0], pts[0])]
    out = {}
    for pid, p in cand.items():
        pp = (p['lat'], p['lon'])
        lim = RADIUS_M[p['kind']] + extra_m
        best = float('inf')
        for a, b in segs:
            # cheap box test before the exact distance
            if (min(a[0], b[0]) - 0.006 > pp[0] or max(a[0], b[0]) + 0.006 < pp[0] or
                    min(a[1], b[1]) - 0.009 > pp[1] or max(a[1], b[1]) + 0.009 < pp[1]):
                continue
            d = seg_dist_m(pp, a, b)
            if d < best:
                best = d
        if best <= lim:
            out[pid] = best
    return out


def reward_for(place, pathfinder, rng):
    """(caps, ledger items) for finding one place for the first time."""
    kind = place['kind']
    items = []
    if place.get('hidden'):
        caps = CAPS['hidden']
        items.append({'type': 'card', 'id': '', 'rarity': place['hidden'], 'name': f"? at {place['name']}"})
    elif kind in LANDMARK_KINDS:
        caps = CAPS['landmark']
        x, acc = rng.random() * 100, 0
        rarity = 'salvage'
        for r, pct in LANDMARK_CARD:
            acc += pct
            if x < acc:
                rarity = r
                break
        items.append({'type': 'card', 'id': '', 'rarity': rarity})
    else:
        caps = CAPS['town'] if kind == 'town' else CAPS['village']
        items.append({'type': 'scrap', 'qty': VILLAGE_PARTS})
    if pathfinder and kind in LANDMARK_KINDS:
        caps += PATHFINDER_CAPS
    return caps, items
