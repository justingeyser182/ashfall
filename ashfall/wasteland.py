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


# ---- back roads and new ground ----------------------------------------------------------------------
# The map's roads are Natural Earth's major roads (A roads and motorways), so "back roads" means more than
# BACKROAD_M from any of them: lanes, tracks and footpaths. Rewards follow novelty, never distance: each
# run's back-road and new-ground caps are capped, so a longer run past the cap pays nothing more.
BACKROAD_M = 300
STEP_M = 50                 # routes are sampled every 50 m
GROUND_LAT, GROUND_LON = 0.0025, 0.004   # a new-ground cell, about 280 m square here
BACKROAD_CAPS_PER_KM, BACKROAD_CAP = 2, 15
NEW_GROUND_CAPS_PER_KM, NEW_GROUND_CAP = 3, 15


def _road_index(m):
    if '_roads' in m:
        return m['_roads']
    idx = {}
    for r in m.get('roads') or []:
        line = [(lat, lon) for lon, lat in r['line']]
        for a, b in zip(line, line[1:]):
            # a segment goes in every cell its bounding box touches
            for i in range(int(math.floor(min(a[0], b[0]) / CELL)), int(math.floor(max(a[0], b[0]) / CELL)) + 1):
                for j in range(int(math.floor(min(a[1], b[1]) / CELL)), int(math.floor(max(a[1], b[1]) / CELL)) + 1):
                    idx.setdefault((i, j), []).append((a, b))
    m['_roads'] = idx
    return idx


def road_dist_m(m, pt, cap=2000.0):
    """Metres from a point to the nearest major road, up to cap."""
    idx = _road_index(m)
    c = cell(*pt)
    best = cap
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            for a, b in idx.get((c[0] + di, c[1] + dj), ()):
                d = seg_dist_m(pt, a, b)
                if d < best:
                    best = d
    return best


def ground_cell(lat, lon):
    return '%d:%d' % (int(math.floor(lat / GROUND_LAT)), int(math.floor(lon / GROUND_LON)))


def sample(pts, step=STEP_M):
    """The route as points about step metres apart."""
    if not pts:
        return []
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        d = dist_m(a, b)
        n = int(d // step)
        for k in range(1, n + 1):
            t = k * step / d
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if out[-1] != b:
            out.append(b)
    return out


def route_stats(m, pts, seen):
    """km, back-road km and new-ground km of a route, the cells it newly covers, and its most remote point."""
    s = sample(pts)
    km = back = new = 0.0
    cells, far, far_d = set(), (s[0] if s else None), -1.0
    for a, b in zip(s, s[1:]):
        d = dist_m(a, b) / 1000.0
        km += d
        rd = road_dist_m(m, b)
        if rd > BACKROAD_M:
            back += d
        if rd > far_d:
            far, far_d = b, rd
        g = ground_cell(*b)
        if g not in seen and g not in cells:
            cells.add(g)
            new += d
        elif g in cells:
            new += d  # still inside a cell this run opened
    return {'km': round(km, 2), 'backroad_km': round(back, 2), 'new_km': round(new, 2), 'cells': cells,
            'far': far, 'far_road_m': int(far_d)}


def ground_caps(stats):
    b = min(BACKROAD_CAP, int(round(stats['backroad_km'] * BACKROAD_CAPS_PER_KM)))
    n = min(NEW_GROUND_CAP, int(round(stats['new_km'] * NEW_GROUND_CAPS_PER_KM)))
    return b, n


def region_of(m, pt):
    """The region of the nearest place (regions are drawn as each place's nearest centre, weighted)."""
    c = cell(*pt)
    best, reg = float('inf'), None
    for r in (1, 2, 4):
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                for p in m['grid'].get((c[0] + di, c[1] + dj), ()):
                    d = dist_m(pt, (p['lat'], p['lon']))
                    if d < best:
                        best, reg = d, p['region']
        if reg is not None:
            return reg
    return 0


# ---- weekly things: treasure caches, the bounty, the raid -----------------------------------------------
CACHES_PER_WEEK = 3
CACHE_FIND_M = 150          # a route within this of the cache finds it
CACHE_HINT_R = 400          # the map shows a circle this big, with the cache somewhere inside
CACHE_MIN_ROAD_M = 500      # caches sit at least this far from a major road
CACHE_RING_KM = (2, 12)     # and this far from home (the middle of your runs)
CACHE_CAPS = 30
CACHE_CARD = (('legendary', 5), ('relic', 30), ('rare', 60), ('salvage', 5))
LANDMARK_SALVAGE_CAPS = 5   # a found landmark passed again in a later week
LANDMARK_SALVAGE_MAX = 3    # landmarks paid per run
TOWN_DISCOUNT_PCT, TOWN_DISCOUNT_MAX = 2, 20


def week_key(day):
    y, w, _ = day.isocalendar()
    return '%d-W%02d' % (y, w)


def home_of(points):
    """The middle of your runs: the median start point. None without runs."""
    if not points:
        return None
    lats = sorted(p[0] for p in points)
    lons = sorted(p[1] for p in points)
    return lats[len(lats) // 2], lons[len(lons) // 2]


def ring_places(m, home, km, kinds=None, min_road=0):
    lo, hi = km[0] * 1000, km[1] * 1000
    out = []
    for p in m['place_list']:
        if kinds and p['kind'] not in kinds:
            continue
        d = dist_m(home, (p['lat'], p['lon']))
        if lo <= d <= hi and (not min_road or road_dist_m(m, (p['lat'], p['lon'])) >= min_road):
            out.append(p)
    return out


def weekly_caches(m, home, rng):
    """CACHES_PER_WEEK caches at quiet places, each with a hint circle that holds it."""
    cand = [p for p in ring_places(m, home, CACHE_RING_KM, min_road=CACHE_MIN_ROAD_M) if p['kind'] != 'town']
    if not cand:
        return []
    rng.shuffle(cand)
    picked = []
    for p in cand:
        if all(dist_m((p['lat'], p['lon']), (q['lat'], q['lon'])) > 2500 for q in picked):
            picked.append(p)
        if len(picked) == CACHES_PER_WEEK:
            break
    out = []
    for i, p in enumerate(picked):
        a, r = rng.random() * 2 * math.pi, rng.random() * (CACHE_HINT_R - CACHE_FIND_M)
        hlat = p['lat'] + r * math.sin(a) / 110570.0
        hlon = p['lon'] + r * math.cos(a) / (111320.0 * math.cos(math.radians(p['lat'])))
        out.append({'n': i, 'lat': p['lat'], 'lon': p['lon'], 'near': p['name'], 'region': p['region'],
                    'hint': [round(hlat, 5), round(hlon, 5)], 'r': CACHE_HINT_R})
    return out


def roll_rarity(table, rng):
    x, acc = rng.random() * 100, 0
    for r, pct in table:
        acc += pct
        if x < acc:
            return r
    return table[-1][0]


# Bounties: one a week, picked from these. target is km or places; 'pass' names a village to pass through.
BOUNTIES = [
    {'kind': 'backroad', 'target': 10, 'caps': 75, 'txt': 'Cover {t} km of back roads this week'},
    {'kind': 'newground', 'target': 8, 'caps': 75, 'txt': 'Run {t} km of new ground this week'},
    {'kind': 'places', 'target': 3, 'caps': 60, 'txt': 'Find {t} new places this week'},
    {'kind': 'pass', 'target': 1, 'caps': 60, 'txt': 'Pass through {place} this week'},
]


# ---- encounters, region bosses and raids ---------------------------------------------------------------
MILESTONES = ((10, 50, None), (25, 100, 'rare'), (50, 250, 'relic'), (100, 500, 'legendary'))
ENCOUNTER_DAYS = 3          # an encounter waits this long
ENCOUNTERS_MAX = 3          # open at once; the oldest goes first
ENCOUNTER_FOES = {1: ['raiders', 'dogs', 'scavvers'], 2: ['raiders', 'dogs', 'scavvers', 'drones'],
                  3: ['dogs', 'drones', 'wardens', 'scavvers'], 4: ['drones', 'wardens', 'dogs', 'raiders']}
ENCOUNTER_OFFROAD_CARD = 0.4  # a run at least this share on back roads makes its encounter carry a card


def encounter_mods(tier):
    mods = {'bonusHp': (tier - 1) * 2}
    if tier >= 4:
        mods['armor'] = 2
    return mods


def encounter_caps(tier):
    return 15 + 5 * tier


# Region bosses: the foe id (cards.js foes), boss rules, and what renown unlocks them.
BOSSES = {
    0: ('ironbishop', {'bonusHp': 9, 'armor': 3}),
    1: ('hytersprites', {'bonusHp': 9, 'armor': 4}),
    2: ('lanternman', {'bonusHp': 8, 'armor': 3}),
    3: ('hollowreeve', {'bonusHp': 5, 'armor': 2}),
    4: ('blackshuck', {'bonusHp': 14, 'armor': 4}),
    5: ('warrenbeast', {'bonusHp': 7, 'armor': 3}),
    6: ('greenchildren', {'bonusHp': 16, 'armor': 5}),
    7: ('fentiger', {'bonusHp': 12, 'armor': 4, 'ironWill': True}),
    8: ('wildman', {'bonusHp': 16, 'armor': 5, 'ironWill': True}),
    9: ('docksideking', {'bonusHp': 11, 'armor': 4}),
}


def renown_need(tier):
    return 10 + 5 * tier


def boss_reward(tier):
    """caps and card rarity for beating a region boss."""
    return 100 + 50 * tier, ('legendary' if tier >= 3 else 'relic')


RAID_BOSSES = ['scrapking', 'motherrust', 'warmonger']
RACE_BOSS = 'gauntlet'
RAID_RECRUIT_WINS = 3    # beat the same raid boss this many weeks and it joins you
RAID_HP, RACE_HP = 200, 300
RAID_DUEL_HP = 40           # the most HP the boss brings to one duel
RAID_FLOOR = 10             # training alone can't take the boss below this: the last blow is a duel
RAID_MINIONS = {'scrapking': 'patchdrone', 'motherrust': 'scrapkid', 'warmonger': 'runt', 'gauntlet': 'cadet'}
STRONGHOLD_KM = (3, 15)
STRONGHOLD_NEAR_M = 1000
STRONGHOLD_CAPS = 50
# Training items hit the boss. Game items (finds, duels, chests) and bonus items (badges, tiers) don't.
NOT_TRAINING = {'discovery', 'duel', 'fight', 'cache', 'bounty', 'raid', 'region', 'boss', 'salvage', 'refund',
                'badge', 'hyrox-tier', 'gym-drop', 'venue-card'}
RAID_HIT, RAID_REST_HIT, RAID_EVENT_HIT = 25, 10, 80
RAID_HITS_PER_DAY = 2


def raid_phase(hp, max_hp):
    f = hp / float(max_hp)
    return 1 if f > 2 / 3.0 else 2 if f > 1 / 3.0 else 3


def raid_mods(boss, phase, hp):
    mods = {'bonusHp': 15, 'hpNow': min(hp, RAID_DUEL_HP)}
    minion = RAID_MINIONS.get(boss, 'raider')
    if phase >= 2:
        mods['armor'] = 3
    if phase >= 3:
        mods['startBoard'] = [minion]
        mods['ironWill'] = True
    return mods


def raid_chest(days_in):
    """Caps for beating the raid boss: more the earlier in the week."""
    return max(80, 200 - 20 * days_in)


def training_hit(e):
    """Damage one ledger entry deals the raid boss (0 for game items)."""
    k = e.get('kind') or ''
    if k in NOT_TRAINING:
        return 0
    if k == 'event':
        return RAID_EVENT_HIT
    if k == 'well-rested' or (k == 'rested' and (e.get('caps') or 0) > 0):
        return RAID_REST_HIT
    if k == 'rested':
        return 0
    return RAID_HIT if (e.get('caps') or 0) > 0 or e.get('points') else 0


# ---- the km wallet: real roads you walk your scout along --------------------------------------------------
# Every real kilometre you run goes in the wallet. Spend it to send your scout along real roads and paths
# (OpenStreetMap, built by tools/build_roads.py) to anywhere on the map: places, caches and the stronghold
# on the way are claimed as if you had run there. Back-road and new-ground caps stay real-run only.
TRAVEL_SNAP_M = 1500        # a tap further than this from any road or path is refused
TRAVEL_MAX_KM = 60          # one trip at most (the router gives up past this)
TRAVEL_MIN_KM = 0.05


class RoadGraph:
    """The routing graph from tools/build_roads.py: compact arrays, about 70 MB in memory."""

    def __init__(self, path):
        import gzip
        from array import array
        import sys
        with gzip.open(path, 'rb') as f:
            head = json.loads(f.readline())
            raw = f.read()
        n, e = head['nodes'], head['edges']
        self.credit, self.classes = head['credit'], head['classes']
        o = 0

        def take(code, count):
            nonlocal o
            a = array(code)
            size = a.itemsize * count
            a.frombytes(raw[o:o + size])
            if sys.byteorder != 'little':
                a.byteswap()
            o += size
            return a
        self.nodes = take('i', 2 * n)
        self.eu, self.ev = take('i', e), take('i', e)
        self.elen = take('f', e)
        self.ecls = take('b', e)
        self.goff = take('i', e + 1)
        self.start = take('i', n + 1)     # node x's edges are adj[start[x]:start[x + 1]]
        self.adj = take('i', 2 * e)
        nc = head['cells']
        ci, cj, coff = take('i', nc), take('i', nc), take('i', nc + 1)
        self.geo = raw[o:o + head['geo']]
        self.n, self.e, self.GRID = n, e, head['grid']
        self.grid = {(ci[k], cj[k]): range(coff[k], coff[k + 1]) for k in range(nc)}

    def ll(self, x):
        return self.nodes[2 * x] * 1e-5, self.nodes[2 * x + 1] * 1e-5

    def nearest(self, lat, lon, cap=TRAVEL_SNAP_M):
        """(node, metres) of the closest graph node, or (None, inf) if none within cap."""
        g = self.GRID
        ci, cj = int(lat // g), int(lon // g)
        best, bd = None, float('inf')
        reach = int(cap / 700) + 1  # a cell is about 1.1 km by 0.68 km here
        for ring in range(reach + 1):
            for di in range(-ring, ring + 1):
                for dj in range(-ring, ring + 1):
                    if max(abs(di), abs(dj)) != ring:
                        continue
                    for x in self.grid.get((ci + di, cj + dj), ()):
                        d = dist_m((lat, lon), self.ll(x))
                        if d < bd:
                            best, bd = x, d
            if best is not None and bd < ring * 680:
                break
        return (best, bd) if bd <= cap else (None, float('inf'))

    def route(self, a, b, max_m=TRAVEL_MAX_KM * 1000):
        """Shortest walk from node a to node b by A*: (metres, [edge, ...] in order with directions) or None."""
        import heapq
        if a == b:
            return 0.0, []
        blat, blon = self.ll(b)
        kx = 111320.0 * math.cos(math.radians(blat))
        nodes = self.nodes

        def h(x):
            return math.hypot((nodes[2 * x + 1] * 1e-5 - blon) * kx, (nodes[2 * x] * 1e-5 - blat) * 110570.0)
        dist = {a: 0.0}
        back = {}
        heap = [(h(a), 0.0, a)]
        done = set()
        eu, ev, elen, adj, start = self.eu, self.ev, self.elen, self.adj, self.start
        while heap:
            f, d, x = heapq.heappop(heap)
            if x in done:
                continue
            if x == b:
                break
            if f > max_m:
                return None
            done.add(x)
            for i in range(start[x], start[x + 1]):
                k = adj[i]
                y = ev[k] if eu[k] == x else eu[k]
                nd = d + elen[k]
                if nd < dist.get(y, float('inf')):
                    dist[y] = nd
                    back[y] = (x, k)
                    heapq.heappush(heap, (nd + h(y), nd, y))
        if b not in back:
            return None
        path, x = [], b
        while x != a:
            px, k = back[x]
            path.append((k, eu[k] == px))  # True: walked u -> v
            x = px
        path.reverse()
        return dist[b], path

    def edge_pts(self, k, forward=True):
        pts = decode_polyline(self.geo[self.goff[k]:self.goff[k + 1]].decode('ascii'))
        return pts if forward else pts[::-1]

    def path_pts(self, path):
        out = []
        for k, fwd in path:
            pts = self.edge_pts(k, fwd)
            out.extend(pts[1:] if out else pts)
        return out

    def trip(self, frm, to):
        """Route between two (lat, lon) points along the roads. Returns a dict, or raises ValueError."""
        a, da = self.nearest(*frm)
        b, db = self.nearest(*to)
        if a is None:
            raise ValueError('Your scout is too far from any road')
        if b is None:
            raise ValueError('No road or path within %.1f km of there' % (TRAVEL_SNAP_M / 1000))
        r = self.route(a, b)
        if r is None:
            raise ValueError('No way there along the roads within %d km' % TRAVEL_MAX_KM)
        metres, path = r
        pts = self.path_pts(path) or [self.ll(a)]
        cls = {}
        for k, _ in path:
            c = self.classes[self.ecls[k]]
            cls[c] = cls.get(c, 0.0) + self.elen[k]
        return {'m': metres, 'pts': pts, 'to': self.ll(b), 'snap_m': db, 'classes': cls}


_GRAPH = {}


def road_graph(path):
    """The routing graph, loaded on first use (None if this build has none)."""
    if path not in _GRAPH:
        _GRAPH[path] = RoadGraph(path) if os.path.isfile(path) else None
    return _GRAPH[path]
