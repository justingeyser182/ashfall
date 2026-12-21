#!/usr/bin/env python3
"""Build the open-world land grid from Overture Maps land cover and water (fetch_overture.py).

    pip install pyarrow pillow numpy
    python3 tools/build_terrain.py /tmp/land_cover.parquet /tmp/water.parquet

Writes ashfall/www/terrain.png (8-bit greyscale, one pixel about 50 m, value = terrain class * 32) for the
game screen, ashfall/www/terrain.json (its box and cell size), and ashfall/www/terrain.bin.gz for the App: the
same grid as raw bytes, then a coarse grid of 4 x 4 blocks for planning tap walks (byte = mean effort * 50 over
the walkable cells, 0 where half or more is blocked). Classes are wasteland.SEA ... WATER:
  0 sea (no way through)   1 open ground   2 ruins (built-up)   3 heath (shrub)   4 woods   5 marsh (wetland)
  6 shallow water (rivers and ponds narrower than about 150 m: you can wade)   7 deep water (no way through)
Land cover: ESA WorldCover via Overture. Water: OpenStreetMap contributors (ODbL), via Overture.
"""
import gzip
import json
import os
import struct
import sys

import numpy as np
import pyarrow.parquet as pq
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
W, S, E, N = 0.05, 51.85, 1.85, 53.05
DLON, DLAT = 0.00075, 0.00045          # about 51 m by 50 m here
COLS, ROWS = round((E - W) / DLON), round((N - S) / DLAT)
SEA, OPEN, RUINS, HEATH, WOOD, MARSH, FORD, WATER = range(8)
COVER = {'urban': RUINS, 'shrub': HEATH, 'forest': WOOD, 'wetland': MARSH, 'mangrove': MARSH, 'moss': MARSH,
         'barren': OPEN, 'crop': OPEN, 'grass': OPEN, 'snow': OPEN}
EFFORT = [0, 1.0, 1.15, 1.2, 1.4, 1.7, 2.0, 0]   # must match wasteland.EFFORT
COARSE = 4
SALT = {'ocean', 'sea', 'bay', 'tidal_channel', 'shoal', 'strait', 'lagoon'}
CREDIT = 'Land cover: ESA WorldCover via Overture Maps. Water: OpenStreetMap contributors (ODbL), via Overture Maps'


def polygons(b):
    """[[ring, ...], ...] from a WKB Polygon or MultiPolygon; each ring a list of (x, y) pixels."""
    out = []

    def poly(off):
        end = '<' if b[off] == 1 else '>'
        n = struct.unpack(end + 'I', b[off + 5:off + 9])[0]
        off += 9
        rings = []
        for _ in range(n):
            k = struct.unpack(end + 'I', b[off:off + 4])[0]
            off += 4
            xy = struct.unpack(end + 'd' * (2 * k), b[off:off + 16 * k])
            off += 16 * k
            rings.append([((xy[i] - W) / DLON, (N - xy[i + 1]) / DLAT) for i in range(0, 2 * k, 2)])
        return rings, off
    end = '<' if b[0] == 1 else '>'
    typ = struct.unpack(end + 'I', b[1:5])[0] % 1000
    if typ == 3:
        out.append(poly(0)[0])
    elif typ == 6:
        n = struct.unpack(end + 'I', b[5:9])[0]
        off = 9
        for _ in range(n):
            rings, off = poly(off)
            out.append(rings)
    return out


def mask(geoms):
    """A boolean grid: inside any of the polygons (holes left out)."""
    img = Image.new('1', (COLS, ROWS), 0)
    d = ImageDraw.Draw(img)
    for g in geoms:
        for rings in polygons(g):
            if len(rings[0]) >= 3:
                d.polygon(rings[0], fill=1)
            for hole in rings[1:]:
                if len(hole) >= 3:
                    d.polygon(hole, fill=0)
    return np.array(img, dtype=bool)


def main():
    lc = pq.read_table(sys.argv[1], columns=['subtype', 'geometry']).to_pylist()
    wa = pq.read_table(sys.argv[2], columns=['subtype', 'class', 'geometry', 'is_salt']).to_pylist()
    grid = np.full((ROWS, COLS), OPEN, dtype=np.uint8)
    for sub, cls in COVER.items():
        if cls == OPEN:
            continue
        geoms = [r['geometry'] for r in lc if r['subtype'] == sub]
        if geoms:
            grid[mask(geoms)] = cls
            print(sub, len(geoms))
    fresh = [r['geometry'] for r in wa if not (r['is_salt'] or r['class'] in SALT or r['subtype'] == 'ocean')]
    salt = [r['geometry'] for r in wa if r['is_salt'] or r['class'] in SALT or r['subtype'] == 'ocean']
    wet = mask(fresh)
    # deep water: only where water runs at least 3 cells (about 150 m) wide; narrower rivers and ponds you can wade
    deep = wet.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            deep &= np.roll(np.roll(wet, dy, 0), dx, 1)
    grid[wet] = FORD
    grid[deep] = WATER
    grid[mask(salt)] = SEA
    counts = np.bincount(grid.ravel(), minlength=8)
    print({n: round(c / grid.size * 100, 1) for n, c in zip(['sea', 'open', 'ruins', 'heath', 'woods', 'marsh', 'ford', 'water'], counts)})
    www = os.path.join(ROOT, 'ashfall', 'www')
    Image.fromarray(grid * 32, 'L').save(os.path.join(www, 'terrain.png'), optimize=True)
    with open(os.path.join(www, 'terrain.json'), 'w') as f:
        json.dump({'v': 1, 'bbox': [W, S, E, N], 'dlon': DLON, 'dlat': DLAT, 'cols': COLS, 'rows': ROWS,
                   'classes': ['sea', 'open ground', 'ruins', 'heath', 'woods', 'marsh', 'shallow water', 'deep water'],
                   'scale': 32, 'credit': CREDIT}, f)
    eff = np.array(EFFORT, dtype=np.float32)[grid]
    ph, pw = (-ROWS) % COARSE, (-COLS) % COARSE
    e = np.pad(eff, ((0, ph), (0, pw))).reshape((ROWS + ph) // COARSE, COARSE, (COLS + pw) // COARSE, COARSE)
    ok = (e > 0).sum(axis=(1, 3))
    mean = np.where(ok > 0, e.sum(axis=(1, 3)) / np.maximum(ok, 1), 0)
    coarse = np.where(ok * 2 > COARSE * COARSE, np.round(mean * 50), 0).astype(np.uint8)
    head = json.dumps({'v': 1, 'cols': COLS, 'rows': ROWS, 'coarse': COARSE, 'ccols': coarse.shape[1],
                       'crows': coarse.shape[0]}).encode() + b'\n'
    with gzip.open(os.path.join(www, 'terrain.bin.gz'), 'wb', compresslevel=9) as f:
        f.write(head + grid.tobytes() + coarse.tobytes())
    print(COLS, 'x', ROWS, round(os.path.getsize(os.path.join(www, 'terrain.png')) / 1e6, 2), 'MB')


if __name__ == '__main__':
    main()
