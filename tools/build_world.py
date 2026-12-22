#!/usr/bin/env python3
"""Build The Ashlands: the open world your scout explores, 12 x 12 km, made up from a fixed seed.

    pip install numpy pillow
    python3 tools/build_world.py [seed]

Ten regions (one per region boss), snow peaks, canyons, deep forest, a lake district, a fen, sea cliffs and a
harbour city, all joined by old paths with bridges over the rivers. Writes, in ashfall/www:

  map.json        places, regions, paths and rivers (the same schema the App always read, plus 3D extras)
  world.png       the land for the screen: R, G = height ((h + 100) * 10, high and low byte), B = class * 16 + water depth (half metres),
                  A = 255 (the sea is everything below 0)
  terrain.bin.gz  the land for the App: one class byte per cell, then a coarse 4 x 4 effort grid
  terrain.json    the box, cell size, class names and what each class costs to walk

The world sits in made-up coordinates in the middle of the Atlantic, so no real run ever touches it: real
runs fill the km wallet, and the wallet walks you here.
"""
import gzip
import heapq
import json
import math
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
WWW = os.path.join(ROOT, 'ashfall', 'www')
N = 1024                     # cells a side
SIZE = 12000.0               # metres a side
CELL = SIZE / N              # about 11.7 m
LAT0, LON0 = 52.45, -30.0    # the centre: far out at sea, at the latitude the game's projection uses
MY = 110570.0
MX = 111320.0 * math.cos(math.radians(LAT0))
DLAT, DLON = CELL / MY, CELL / MX
NORTH, WEST = LAT0 + SIZE / 2 / MY, LON0 - SIZE / 2 / MX
COARSE = 4

# classes: name, wallet km per km (0 = no way through), colour on the parchment map
CLASSES = [
    ('sea', 0, '#2d4a52'), ('grass', 1.0, '#a8b46a'), ('ruins', 1.15, '#9a8470'), ('heath', 1.2, '#b89a6a'),
    ('forest', 1.4, '#5f7d3c'), ('marsh', 1.7, '#6f9078'), ('shallows', 2.0, '#78acc4'), ('deep water', 0, '#3a6a8a'),
    ('sand', 1.3, '#e0c48a'), ('rock', 1.8, '#8a8378'), ('snow', 2.2, '#eef0f2'), ('cliff', 0, '#5a524a'),
    ('path', 0.9, '#d8c49a'),
]
SEA, GRASS, RUINS, HEATH, FOREST, MARSH, SHALLOWS, DEEP, SAND, ROCK, SNOW, CLIFF, PATH = range(13)

# x, y in km from the south-west corner; tier; colour; the boss slot is the index
REGIONS = [
    ('Cinder Hollow', 6.0, 3.2, 1, '#c8743a', 'The Iron Bishop', 'ash'),
    ('Thornmeadow', 8.5, 2.3, 1, '#9aa63a', 'The Hytersprites', 'meadow'),
    ('The Drowned Mere', 8.0, 6.0, 2, '#3a9aa6', 'The Lantern Man', 'mere'),
    ('Hollow Downs', 5.5, 7.0, 2, '#b89a3a', 'The Hollow Reeve', 'downs'),
    ('Shuck Coast', 7.9, 9.9, 3, '#5a6ab8', 'Black Shuck', 'coast'),
    ('The Warrens', 2.3, 2.5, 3, '#a65a3a', 'The Warren Beast', 'canyon'),
    ('Greenwood Deep', 2.9, 6.1, 3, '#6aa65a', 'The Green Children', 'forest'),
    ('Tigermarsh Fen', 10.2, 6.9, 4, '#7a6a9a', 'The Fen Tiger', 'fen'),
    ('Saltspire Peaks', 2.6, 9.9, 4, '#7aa0c8', 'The Wild Man', 'peaks'),
    ('Rustport', 10.4, 3.5, 4, '#a63a5a', 'The Dockside King', 'port'),
]
WEIGHT = [0.9, 0.9, 1.0, 1.0, 1.0, 1.1, 1.1, 0.9, 1.25, 0.8]

rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 1879)
R = __import__('random').Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1879)


# ---- fields ----------------------------------------------------------------------------------------------
ys, xs = np.mgrid[0:N, 0:N].astype(np.float32)
X = (xs + 0.5) * CELL / 1000.0                # km east
Y = (N - ys - 0.5) * CELL / 1000.0            # km north


def noise(scale_km, seed_shift=0):
    """Smooth value noise in -1..1 with features about scale_km across."""
    n = max(2, int(SIZE / 1000.0 / scale_km) + 3)
    g = rng.random((n, n)).astype(np.float32)
    img = Image.fromarray((g * 255).astype(np.uint8)).resize((N + N // (n - 2), N + N // (n - 2)), Image.BICUBIC)
    a = np.asarray(img, dtype=np.float32)[:N, :N] / 127.5 - 1.0
    return a


def fbm(scale_km, octaves=5, gain=0.5):
    out, amp, tot = np.zeros((N, N), np.float32), 1.0, 0.0
    for o in range(octaves):
        out += noise(scale_km / (2 ** o)) * amp
        tot += amp
        amp *= gain
    return out / tot


def bump(cx, cy, r):
    d2 = ((X - cx) ** 2 + (Y - cy) ** 2) / (r * r)
    return np.exp(-d2)


def blur(a, r):
    """Gaussian blur, r in cells (separable, edges held)."""
    k = int(math.ceil(r * 3))
    w = np.exp(-(np.arange(-k, k + 1) ** 2) / (2 * r * r)).astype(np.float32)
    w /= w.sum()
    p = np.pad(a, k, mode='edge')
    t = sum(w[i] * p[:, i:i + a.shape[1]] for i in range(2 * k + 1))
    return sum(w[i] * t[i:i + a.shape[0], :] for i in range(2 * k + 1))


print('shaping the land')
# the island: a coast about 5.8 km from the middle, ragged
d = np.hypot((X - 6.1) / 5.9, (Y - 6.0) / 5.7) + fbm(3.0, 4) * 0.16 + fbm(0.8, 4) * 0.06
land = np.clip((1.0 - d) * 6.0, -1, 1)
h = land * 40.0 + fbm(2.0, 6) * 22.0
# regional shapes
rough = 1.0 - np.abs(fbm(0.7, 5))                                             # ridged: sharp crests
for (px, py, pr, ph) in [(1.6, 10.6, 1.0, 820), (2.7, 10.2, 1.2, 900), (3.8, 10.7, 0.9, 700), (2.0, 9.1, 0.9, 620),
                         (3.3, 9.0, 0.8, 560), (1.0, 9.6, 0.7, 520), (4.4, 9.7, 0.7, 420)]:
    h += bump(px, py, pr) * ph * (0.5 + 0.38 * rough)                                 # Saltspire Peaks
h += bump(1.4, 8.2, 1.2) * 260.0                                              # their southern shoulder
ridge = 1.0 - np.abs(fbm(1.3, 4))
h += bump(5.5, 7.1, 2.0) * (90.0 + 70.0 * ridge)                              # Hollow Downs
plateau = bump(2.3, 2.5, 2.1)
canyon = np.clip(1.0 - np.abs(fbm(1.1, 3)) * 7.0, 0, 1)                       # narrow winding cuts
h += plateau * (130.0 - 110.0 * canyon)                                       # The Warrens
h += bump(2.9, 6.1, 1.8) * 55.0                                               # Greenwood Deep, a low rise
h += bump(8.0, 10.2, 1.6) * 70.0                                              # Shuck Coast cliffs
fen = bump(10.2, 6.9, 1.7)
h = h * (1 - fen * 0.85) + fen * (1.2 + fbm(0.4, 3) * 2.6)                    # Tigermarsh Fen, flat and wet
mere = bump(8.0, 6.0, 1.6)
h = h * (1 - mere * 0.6) + mere * 6.0
for (lx, ly, lr) in [(7.5, 6.3, 0.7), (8.7, 5.6, 0.55), (8.2, 7.0, 0.42), (7.1, 5.3, 0.38), (9.2, 6.4, 0.3)]:  # the meres
    h -= bump(lx, ly, lr) * 22.0
h -= bump(11.3, 3.4, 0.7) * 70.0 + bump(10.85, 3.3, 0.4) * 45.0                                             # Rustport's harbour bay
h += bump(6.0, 3.2, 1.4) * 8.0                                                # Cinder Hollow: a shallow bowl's rim
h -= bump(6.0, 3.2, 0.6) * 6.0
h = np.where(land < -0.6, np.minimum(h, -20.0), h)                            # open sea past the coast
h = blur(h, 1.0)

# ---- water: fill every hollow from the coast in (lakes), then let rain run downhill (rivers) -----------------
print('filling lakes and running rivers')


def cell_of(xk, yk):
    return int(N - yk * 1000 / CELL), int(xk * 1000 / CELL)


filled = h.copy()
seen = np.zeros((N, N), bool)
heap = []
for r in range(N):
    for c in (0, N - 1):
        heap.append((float(h[r, c]), r, c)); seen[r, c] = True
for c in range(1, N - 1):
    for r in (0, N - 1):
        heap.append((float(h[r, c]), r, c)); seen[r, c] = True
heapq.heapify(heap)
NB = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
fl = filled.tolist()
hl = h.tolist()
while heap:
    z, r, c = heapq.heappop(heap)
    for dr, dc in NB:
        rr, cc = r + dr, c + dc
        if 0 <= rr < N and 0 <= cc < N and not seen[rr, cc]:
            seen[rr, cc] = True
            v = hl[rr][cc]
            if v <= z + 1e-3:
                v = z + 1e-3
            fl[rr][cc] = v
            heapq.heappush(heap, (v, rr, cc))
filled = np.array(fl, np.float32)
# downhill neighbour of every cell, then rain gathered from upstream
pad = np.pad(filled, 1, constant_values=1e9)
best = np.full((N, N), 1e9, np.float32)
down = np.full((N, N), -1, np.int64)
idx = np.arange(N * N).reshape(N, N)
for dr, dc in NB:
    v = pad[1 + dr:1 + dr + N, 1 + dc:1 + dc + N]
    if dr and dc:
        v = filled + (v - filled) / 1.414
    better = v < best
    best = np.where(better, v, best)
    rr = np.clip(np.arange(N)[:, None] + dr, 0, N - 1)
    cc = np.clip(np.arange(N)[None, :] + dc, 0, N - 1)
    down = np.where(better, rr * N + cc, down)
down = np.where(best < filled, down, -1).ravel()
acc = np.ones(N * N, np.float64)
order = np.argsort(-filled.ravel(), kind='stable')
dl = down.tolist()
al = acc.tolist()
for i in order.tolist():
    j = dl[i]
    if j >= 0:
        al[j] += al[i]
acc = np.array(al).reshape(N, N)
A0 = 2600.0                                                                    # about a third of a square km of rain
depth = np.zeros((N, N), np.float32)                                           # water above the ground, not the sea
lake = (filled - h > 0.8) & (filled > 0.3)
depth[lake] = (filled - h)[lake]
river = (acc > A0) & (filled > 0.2) & ~lake
strength = np.log10(np.maximum(acc, 1) / A0 + 1.0)
rd = np.where(river, 0.6 + 0.9 * strength, 0)
wide = rd.copy()
for rad in (1, 2):
    m = river & (acc > A0 * (5 if rad == 1 else 30))
    for dr in range(-rad, rad + 1):
        for dc in range(-rad, rad + 1):
            if dr or dc:
                sh = np.roll(np.roll(np.where(m, rd * (1 - 0.25 * max(abs(dr), abs(dc))), 0), dr, 0), dc, 1)
                wide = np.maximum(wide, sh)
river = wide > 0
bed = filled.copy()
h = np.where(river & ~lake, np.minimum(h, filled - wide), h)
depth = np.where(river & ~lake, np.maximum(depth, (filled - h)), depth)
river_mask = river
print('lakes', int(lake.sum()), 'river cells', int(river.sum()))

# ---- slope and classes ------------------------------------------------------------------------------------
print('painting the ground')
gy, gx = np.gradient(h, CELL)
slope = np.hypot(gx, gy)
reg_d = np.stack([np.hypot(X - r[1], Y - r[2]) / WEIGHT[i] for i, r in enumerate(REGIONS)])
wx, wy = fbm(2.0, 4) * 0.9 + fbm(0.5, 3) * 0.25, fbm(2.0, 4) * 0.9 + fbm(0.5, 3) * 0.25
reg_d = np.stack([np.hypot(X + wx - r[1], Y + wy - r[2]) / WEIGHT[i] for i, r in enumerate(REGIONS)])
region = np.argmin(reg_d, axis=0)
cls = np.full((N, N), GRASS, np.uint8)
n1, n2, n3 = fbm(0.6, 4), fbm(0.35, 4), fbm(1.5, 3)
theme = np.array([r[6] for r in REGIONS])[region]
cls[(theme == 'ash') & (n1 > 0.05)] = HEATH
cls[(theme == 'ash') & (n2 > 0.35)] = RUINS                                   # old foundations in the ash
cls[(theme == 'meadow') & (n1 > 0.18)] = FOREST
cls[(theme == 'meadow') & (n2 < -0.3)] = HEATH
cls[(theme == 'downs') & (n1 > 0.1)] = HEATH
cls[(theme == 'downs') & (n2 > 0.4)] = FOREST
cls[(theme == 'coast') & (n1 > -0.15)] = HEATH
cls[(theme == 'canyon')] = SAND
cls[(theme == 'canyon') & (n1 > 0.25)] = HEATH
cls[(theme == 'forest') & (n1 > -0.45)] = FOREST
cls[(theme == 'fen') & (n1 > -0.2)] = MARSH
cls[(theme == 'mere') & (n1 > 0.15)] = FOREST
cls[(theme == 'mere') & (h < 3.0)] = MARSH
cls[(theme == 'port') & (n1 > 0.3)] = HEATH
cls[(theme == 'peaks') & (h < 380) & (n1 > -0.3)] = FOREST
cls[(theme == 'peaks') & (h >= 380)] = ROCK
cls[(h > 560 + n3 * 60)] = SNOW
cls[(slope > 0.42) & (cls != SNOW)] = ROCK
cls[(h > 0) & (h < 2.5) & (d > 0.85)] = SAND                                   # beaches
cls[slope > 0.95] = CLIFF
# water
wet = h < 0
sea = np.zeros((N, N), bool)                                                   # flood from the border
stack = [(0, c) for c in range(N)] + [(N - 1, c) for c in range(N)] + [(r, 0) for r in range(N)] + [(r, N - 1) for r in range(N)]
for r, c in stack:
    sea[r, c] = wet[r, c]
stack = [(r, c) for r, c in stack if wet[r, c]]
while stack:
    r, c = stack.pop()
    for rr, cc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
        if 0 <= rr < N and 0 <= cc < N and wet[rr, cc] and not sea[rr, cc]:
            sea[rr, cc] = True
            stack.append((rr, cc))
cls[wet] = SHALLOWS
cls[wet & (h < -2.2)] = DEEP
cls[sea & (h < -2.2)] = SEA
cls[depth > 0.05] = SHALLOWS                                                   # rivers and lakes above the sea
cls[depth > 2.0] = DEEP

# ---- places -----------------------------------------------------------------------------------------------
print('founding towns')
# how far each cell is from water, in cells (up to 40): towns keep well back from lakes, rivers and the sea
wet = np.isin(cls, (SEA, DEEP, SHALLOWS)) | (depth > 0.05)
dry = np.full((N, N), 40, np.int16)
front = wet.copy()
dry[front] = 0
for k in range(1, 40):
    g2 = front.copy()
    g2[1:, :] |= front[:-1, :]; g2[:-1, :] |= front[1:, :]; g2[:, 1:] |= front[:, :-1]; g2[:, :-1] |= front[:, 1:]
    dry[g2 & ~front] = k
    front = g2
FIRST = ['Ash', 'Cinder', 'Rust', 'Thorn', 'Brine', 'Gloam', 'Marrow', 'Wick', 'Bram', 'Cold', 'Dun', 'Ember',
         'Fallow', 'Grim', 'Hart', 'Iron', 'Kettle', 'Lark', 'Moss', 'Nettle', 'Oak', 'Pike', 'Raven', 'Salt',
         'Tallow', 'Umber', 'Wither', 'Yarrow', 'Bone', 'Copper', 'Drift', 'Flint', 'Gorse', 'Heron', 'Mire',
         'Scald', 'Slag', 'Soot', 'Tin', 'Cog', 'Grey', 'Hollow', 'Knap', 'Lantern', 'Murk', 'Pitch', 'Reed',
         'Sedge', 'Shale', 'Sorrow', 'Stoat', 'Tarn', 'Wren', 'Ember', 'Bracken', 'Chalk', 'Elder', 'Fern',
         'Glass', 'Hag', 'Jack', 'Lich', 'Mott', 'Rook', 'Sable', 'Sump', 'Teasel', 'Vetch', 'Weir', 'Badger']
LAST = ['ford', 'wick', 'stead', 'mere', 'holt', 'gate', 'by', 'ham', 'cross', 'well', 'moor', 'hythe', 'combe',
        'fell', 'ton', 'burn', 'reach', 'rest', 'hold', 'end', 'field', 'ley', 'den', 'thorpe', 'bridge', 'stow',
        'water', 'heath', 'marsh', 'scar', 'haven', 'worth']
ADJ = ['Broken', 'Silent', 'Sunken', 'Burnt', 'Howling', 'Crooked', 'Gilded', 'Rusted', 'Weeping', 'Hollow',
       'Shattered', 'Drowned', 'Blind', 'Bleak', 'Old', 'Last', 'Grey', 'Iron', 'Lost', 'Wailing']
NOUN = ['Crown', 'Anvil', 'Lantern', 'Bell', 'Spire', 'Throne', 'Gate', 'Hand', 'Eye', 'Antler', 'Engine',
        'Kettle', 'Statue', 'Pylon', 'Furnace', 'Idol', 'Barrow', 'Tooth', 'Well', 'Mast']
used = set()


def name(kind):
    for _ in range(200):
        if kind in ('town', 'village'):
            n = R.choice(FIRST) + R.choice(LAST)
        elif kind == 'fort':
            n = R.choice([f'{R.choice(FIRST)} Keep', f'Old {R.choice(FIRST)} Fort', f'{R.choice(ADJ)} Bastion',
                          f'{R.choice(FIRST)}watch Tower'])
        elif kind == 'beacon':
            n = f'{R.choice(FIRST)} Beacon' if R.random() < 0.6 else f'The {R.choice(ADJ)} Flame'
        elif kind == 'wild':
            n = R.choice([f'{R.choice(FIRST)} Stones', f'The {R.choice(ADJ)} Circle', f'{R.choice(FIRST)} Hollow Oak'])
        elif kind == 'air':
            n = f'Wreck of the {R.choice(FIRST)}{R.choice(["wing", "star", "gull", "hawk", "kite"])}'
        elif kind == 'rail':
            n = f'{R.choice(FIRST)} Halt'
        else:
            n = f'The {R.choice(ADJ)} {R.choice(NOUN)}'
        if n not in used:
            used.add(n)
            return n
    raise RuntimeError('out of names')


def buildable(r, c, steep=0.22, away=3):
    return (0 < r < N - 1 and 0 < c < N - 1 and cls[r, c] not in (SEA, DEEP, SHALLOWS, CLIFF) and slope[r, c] < steep and h[r, c] > 0.5
            and dry[r, c] >= away)


def to_ll(r, c):
    return round(NORTH - (r + 0.5) * DLAT, 6), round(WEST + (c + 0.5) * DLON, 6)


places, pid = [], 100001
spots = []                                                                     # (r, c) of every place so far


def spaced(r, c, gap_m):
    return all(math.hypot(r - a, c - b) * CELL > gap_m for a, b in spots)


def put(kind, r, c, reg, hidden=''):
    global pid
    lat, lon = to_ll(r, c)
    places.append([pid, name(kind), kind, lat, lon, int(reg), hidden])
    spots.append((r, c))
    pid += 1


VILLAGES = [9, 9, 7, 8, 7, 6, 6, 6, 5, 8]
LANDMARKS = {
    'ash': ['fort', 'fort', 'spot', 'wild', 'rail'], 'meadow': ['wild', 'wild', 'fort', 'spot'],
    'mere': ['spot', 'wild', 'fort', 'beacon'], 'downs': ['beacon', 'beacon', 'fort', 'wild', 'spot'],
    'coast': ['beacon', 'fort', 'fort', 'spot', 'air'], 'canyon': ['air', 'air', 'fort', 'spot', 'spot', 'rail'],
    'forest': ['wild', 'wild', 'wild', 'spot', 'fort'], 'fen': ['spot', 'wild', 'fort', 'air'],
    'peaks': ['beacon', 'beacon', 'beacon', 'fort', 'spot', 'wild'], 'port': ['fort', 'spot', 'rail', 'air'],
}
HIDDEN = (('legendary', 4), ('relic', 26), ('rare', 70))
for i, (rname, cx, cy, tier, col, boss, th) in enumerate(REGIONS):
    r0, c0 = cell_of(cx, cy)
    best = min(((r0 + dr, c0 + dc) for dr in range(-150, 151, 3) for dc in range(-150, 151, 3) if buildable(r0 + dr, c0 + dc, 0.2, 14)),
               key=lambda p: math.hypot(p[0] - r0, p[1] - c0))
    put('town', *best, i)
    mine = np.argwhere(region == i)
    order = rng.permutation(len(mine))
    want = VILLAGES[i]
    kinds = ['village'] * want + LANDMARKS[th]
    k = 0
    for j in order:
        if k >= len(kinds):
            break
        r, c = mine[j]
        kind = kinds[k]
        if kind == 'beacon':  # beacons go high: look for the highest point near here
            win = h[max(0, r - 25):r + 26, max(0, c - 25):c + 26]
            a = np.unravel_index(np.argmax(win), win.shape)
            r, c = max(0, r - 25) + a[0], max(0, c - 25) + a[1]
            ok = cls[r, c] not in (SEA, DEEP, SHALLOWS) and spaced(r, c, 700)
        else:
            ok = buildable(r, c, 0.3 if kind != 'village' else 0.2, 6 if kind == 'village' else 3) and spaced(r, c, 650 if kind == 'village' else 450)
        if not ok:
            continue
        hidden = ''
        if kind != 'town' and R.random() < 0.16:
            x, acc = R.random() * 100, 0
            for rar, w in HIDDEN:
                acc += w
                if x < acc:
                    hidden = rar
                    break
        put(kind, r, c, i, hidden)
        k += 1
print(len(places), 'places')

# settlements: ruins class around them
for p in places:
    r, c = int((NORTH - p[3]) / DLAT), int((p[4] - WEST) / DLON)
    rad = {'town': 13, 'village': 5}.get(p[2], 2)
    for dr in range(-rad, rad + 1):
        for dc in range(-rad, rad + 1):
            rr, cc = r + dr, c + dc
            if 0 <= rr < N and 0 <= cc < N and math.hypot(dr, dc) <= rad and cls[rr, cc] not in (SEA, DEEP, CLIFF, SHALLOWS):
                cls[rr, cc] = RUINS

# ---- paths: every settlement joined to the network, the easiest way -----------------------------------------
print('treading paths')
eff = np.array([c[1] for c in CLASSES], np.float32)
step_cost = eff[cls].copy()
step_cost[cls == SHALLOWS] = 2.6
step_cost[cls == DEEP] = 9.0                                                    # bridges: allowed, but dear
step_cost[cls == SEA] = 0
step_cost[cls == CLIFF] = 0
step_cost += np.clip(slope * 6.0, 0, 6)
C2 = 2
cw = N // C2
cc_cost = step_cost.reshape(cw, C2, cw, C2).max(axis=(1, 3))
cc_cost[(cls.reshape(cw, C2, cw, C2) == SEA).all(axis=(1, 3))] = 0


def astar(a, b):
    def hh(p):
        return math.hypot(p[0] - b[0], p[1] - b[1]) * 0.9
    dist, back, heap = {a: 0.0}, {}, [(hh(a), 0.0, a)]
    done = set()
    while heap:
        f, dd, p = heapq.heappop(heap)
        if p in done:
            continue
        if p == b:
            break
        done.add(p)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if not dr and not dc:
                    continue
                q = (p[0] + dr, p[1] + dc)
                if not (0 <= q[0] < cw and 0 <= q[1] < cw):
                    continue
                e = cc_cost[q]
                if e <= 0:
                    continue
                nd = dd + e * (1.414 if dr and dc else 1.0)
                if nd < dist.get(q, 1e18):
                    dist[q] = nd
                    back[q] = p
                    heapq.heappush(heap, (nd + hh(q), nd, q))
    if b not in back:
        return None
    out = [b]
    while out[-1] != a:
        out.append(back[out[-1]])
    return out[::-1]


sett = [p for p in places if p[2] in ('town', 'village')]
pc = [(int((NORTH - p[3]) / DLAT) // C2, int((p[4] - WEST) / DLON) // C2) for p in sett]
# minimum spanning tree over the settlements (straight-line), towns first
inn, edges = {0}, []
while len(inn) < len(sett):
    best = None
    for i in inn:
        for j in range(len(sett)):
            if j in inn:
                continue
            dd = math.hypot(pc[i][0] - pc[j][0], pc[i][1] - pc[j][1])
            if best is None or dd < best[0]:
                best = (dd, i, j)
    inn.add(best[2])
    edges.append((best[1], best[2]))
towns = [i for i, p in enumerate(sett) if p[2] == 'town']
for i in towns:  # a few extra roads between neighbouring towns, so it isn't all one long chain
    near = sorted((math.hypot(pc[i][0] - pc[j][0], pc[i][1] - pc[j][1]), j) for j in towns if j != i)[:2]
    for _, j in near:
        if (i, j) not in edges and (j, i) not in edges:
            edges.append((i, j))
roads = []
for i, j in edges:
    p = astar(pc[i], pc[j])
    if not p:
        continue
    line = []
    for (r, c) in p:
        fr, fc = r * C2 + C2 // 2, c * C2 + C2 // 2
        for dr in (-1, 0):
            for dc in (-1, 0):
                rr, cc2 = fr + dr, fc + dc
                if cls[rr, cc2] in (DEEP, SHALLOWS) or cls[rr, cc2] not in (SEA, CLIFF):
                    cls[rr, cc2] = PATH                                        # over water this is a bridge
        line.append(to_ll(fr, fc))
    # thin the polyline for drawing
    keep = [line[0]]
    for q in line[1:-1:3]:
        keep.append(q)
    keep.append(line[-1])
    big = sett[i][2] == 'town' and sett[j][2] == 'town'
    roads.append({'type': 'major' if big else 'path', 'line': [[lo, la] for la, lo in keep]})
print(len(roads), 'paths')


# ---- more places (added in 0.9.2) ----------------------------------------------------------------------------
# Everything above is left exactly as it was, so places already found keep their ids and spots. This phase adds
# a second town to each region, more villages, and mills, mines and wrecks, each joined to the paths.
print('second wave')
n_old = len(places)
MORE_VILLAGES = [5, 5, 4, 5, 4, 4, 4, 4, 3, 5]
MORE_LANDMARKS = {
    'ash': ['mine', 'mill'], 'meadow': ['mill', 'mill'], 'mere': ['mill', 'wreck'], 'downs': ['mill', 'mine'],
    'coast': ['wreck', 'wreck'], 'canyon': ['mine', 'mine'], 'forest': ['mill', 'mine'], 'fen': ['mill', 'wreck'],
    'peaks': ['mine', 'mine'], 'port': ['wreck', 'wreck'],
}
_name0 = name


def name(kind):  # the new kinds' names; the rest as before
    if kind not in ('mill', 'mine', 'wreck'):
        return _name0(kind)
    for _ in range(200):
        if kind == 'mill':
            n = R.choice([f'{R.choice(FIRST)} Mill', f'The {R.choice(ADJ)} Mill', f'{R.choice(FIRST)}wheel Mill'])
        elif kind == 'mine':
            n = R.choice([f'{R.choice(FIRST)} Pit', f'{R.choice(FIRST)} Deep Mine', f'The {R.choice(ADJ)} Shaft'])
        else:
            n = R.choice([f'Wreck of the {R.choice(FIRST)} {R.choice(["Maid", "Queen", "Gull", "Star", "Lady", "Rose"])}',
                          f'The {R.choice(ADJ)} Hull'])
        if n not in used:
            used.add(n)
            return n
    raise RuntimeError('out of names')


def near_coast(r, c, rad=6):
    win = cls[max(0, r - rad):r + rad + 1, max(0, c - rad):c + rad + 1]
    return bool(((win == SEA) | (win == DEEP) | (win == SHALLOWS)).any())


for i, (rname, cx, cy, tier, col, boss, th) in enumerate(REGIONS):
    mine = np.argwhere(region == i)
    order = rng.permutation(len(mine))
    t0 = places[[p[2] == 'town' and p[5] == i for p in places].index(True)]
    tr, tc = int((NORTH - t0[3]) / DLAT), int((t0[4] - WEST) / DLON)
    # the second town: the roomiest buildable spot in the region, well away from its first town
    best, room = None, 0
    for r, c in mine[::7]:
        if math.hypot(r - tr, c - tc) * CELL < 1800 or not buildable(r, c, 0.22, 8):
            continue
        d = min(math.hypot(r - a, c - b) for a, b in spots) * CELL
        if d > room:
            best, room = (r, c), d
    if best and room > 600:
        put('town', best[0], best[1], i)
    kinds = ['village'] * MORE_VILLAGES[i] + MORE_LANDMARKS[th]
    k, tries = 0, 0
    for j in order:
        if k >= len(kinds):
            break
        r, c = mine[j]
        kind = kinds[k]
        tries += 1
        if kind == 'town':
            ok = (buildable(r, c, 0.2, 12) and spaced(r, c, 900) and math.hypot(r - tr, c - tc) * CELL > 2200)
            if not ok and tries > 4000:   # no room for a second town here
                k += 1
            if not ok:
                continue
        elif kind == 'wreck':  # wrecks lie on a shore
            ok = cls[r, c] not in (SEA, DEEP, SHALLOWS, CLIFF) and h[r, c] > 0.3 and near_coast(r, c) and spaced(r, c, 450)
            if not ok and tries > 6000:
                kinds[k] = 'mill'
            if not ok:
                continue
        elif kind == 'mine':   # mines go into rising ground
            ok = buildable(r, c, 0.45, 3) and slope[r, c] > 0.05 and spaced(r, c, 450)
            if not ok and tries > 6000:
                kinds[k] = 'mill'
            if not ok:
                continue
        else:
            ok = buildable(r, c, 0.3 if kind != 'village' else 0.2, 6 if kind == 'village' else 3) and spaced(r, c, 600 if kind == 'village' else 450)
            if not ok:
                continue
        hidden = ''
        if kind != 'town' and R.random() < 0.16:
            x, acc = R.random() * 100, 0
            for rar, w in HIDDEN:
                acc += w
                if x < acc:
                    hidden = rar
                    break
        put(kind, r, c, i, hidden)
        k += 1
added = places[n_old:]
print(len(added), 'more places:', {kk: sum(1 for p in added if p[2] == kk) for kk in ('town', 'village', 'mill', 'mine', 'wreck')})
for p in added:
    r, c = int((NORTH - p[3]) / DLAT), int((p[4] - WEST) / DLON)
    rad = {'town': 13, 'village': 5}.get(p[2], 2)
    for dr in range(-rad, rad + 1):
        for dc in range(-rad, rad + 1):
            rr, cc = r + dr, c + dc
            if 0 <= rr < N and 0 <= cc < N and math.hypot(dr, dc) <= rad and cls[rr, cc] not in (SEA, DEEP, CLIFF, SHALLOWS, PATH):
                cls[rr, cc] = RUINS


def tread(a_rc, b_rc, major):
    pth = astar(a_rc, b_rc)
    if not pth:
        return
    line = []
    for (r, c) in pth:
        fr, fc = r * C2 + C2 // 2, c * C2 + C2 // 2
        for dr in (-1, 0):
            for dc in (-1, 0):
                rr, cc2 = fr + dr, fc + dc
                if cls[rr, cc2] not in (SEA, CLIFF):
                    cls[rr, cc2] = PATH
        line.append(to_ll(fr, fc))
    keep = [line[0]] + line[1:-1:3] + [line[-1]]
    roads.append({'type': 'major' if major else 'path', 'line': [[lo, la] for la, lo in keep]})


joined = [p for p in places[:n_old] if p[2] in ('town', 'village')]
rc = lambda p: (int((NORTH - p[3]) / DLAT) // C2, int((p[4] - WEST) / DLON) // C2)
for p in added:  # each new place walks a path to the nearest settlement already on the network
    if p[2] not in ('town', 'village'):
        continue
    a = rc(p)
    q = min(joined, key=lambda o: math.hypot(rc(o)[0] - a[0], rc(o)[1] - a[1]))
    tread(a, rc(q), False)
    if p[2] == 'town':  # and a road to the nearest old town
        t = min((o for o in joined if o[2] == 'town'), key=lambda o: math.hypot(rc(o)[0] - a[0], rc(o)[1] - a[1]))
        if t is not q:
            tread(a, rc(t), True)
    joined.append(p)
print(len(places), 'places,', len(roads), 'paths in all')

# ---- write -----------------------------------------------------------------------------------------------
print('writing')
regions = [{'name': r[0], 'lat': to_ll(*cell_of(r[1], r[2]))[0], 'lon': to_ll(*cell_of(r[1], r[2]))[1], 'tier': r[3],
            'weight': WEIGHT[i], 'colour': r[4], 'boss': r[5], 'theme': r[6]} for i, r in enumerate(REGIONS)]
start = next(p for p in places if p[2] == 'town' and p[5] == 0)
south, east = NORTH - N * DLAT, WEST + N * DLON
m = {'v': 2, 'world': 'ashlands-1', 'name': 'The Ashlands', 'credit': 'The Ashlands: an original world, made for Ashfall.',
     'bbox': [WEST, south, east, NORTH], 'size_m': SIZE, 'start': start[0], 'regions': regions, 'land': [],
     'roads': roads, 'places_fields': ['id', 'name', 'kind', 'lat', 'lon', 'region', 'hidden'],
     'places': places}
with open(os.path.join(WWW, 'map.json'), 'w') as f:
    json.dump(m, f, separators=(',', ':'))
hq = np.clip((h + 100.0) * 10.0, 0, 65535).astype(np.uint16)
# water depth in the low 4 bits of blue, half-metre steps: browsers premultiply alpha when they read a picture,
# which would spoil the height bytes under every lake, so alpha stays 255
dq = np.clip(np.round(depth * 2), 0, 15).astype(np.uint8)
rgb = np.stack([(hq >> 8).astype(np.uint8), (hq & 255).astype(np.uint8), (cls * 16 + dq).astype(np.uint8),
                np.full_like(dq, 255)], axis=-1)
Image.fromarray(rgb, 'RGBA').save(os.path.join(WWW, 'world.png'), optimize=True)
coarse_eff = eff[cls].reshape(N // COARSE, COARSE, N // COARSE, COARSE)
ok = (coarse_eff > 0).sum(axis=(1, 3))
mean = np.where(ok > 0, coarse_eff.sum(axis=(1, 3)) / np.maximum(ok, 1), 0)
coarse = np.where(ok * 2 > COARSE * COARSE, np.round(mean * 50), 0).astype(np.uint8)
head = json.dumps({'v': 2, 'cols': N, 'rows': N, 'coarse': COARSE, 'ccols': N // COARSE, 'crows': N // COARSE}).encode() + b'\n'
with gzip.open(os.path.join(WWW, 'terrain.bin.gz'), 'wb', compresslevel=9) as f:
    f.write(head + cls.tobytes() + coarse.tobytes())
with open(os.path.join(WWW, 'terrain.json'), 'w') as f:
    json.dump({'v': 2, 'world': 'ashlands-1', 'bbox': [WEST, south, east, NORTH], 'dlon': DLON, 'dlat': DLAT,
               'cols': N, 'rows': N, 'scale': 16, 'classes': [c[0] for c in CLASSES],
               'effort': [c[1] for c in CLASSES], 'colours': [c[2] for c in CLASSES],
               'height': {'offset': -100, 'step': 0.1}, 'water': 'blue & 15 = depth in half metres (rivers and lakes above the sea); class = blue >> 4', 'credit': m['credit']}, f)
counts = np.bincount(cls.ravel(), minlength=len(CLASSES))
print({CLASSES[i][0]: round(counts[i] / cls.size * 100, 1) for i in range(len(CLASSES))})
print('height', round(float(h.min()), 1), round(float(h.max()), 1),
      'world.png', round(os.path.getsize(os.path.join(WWW, 'world.png')) / 1e6, 2), 'MB')
