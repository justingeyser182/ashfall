#!/usr/bin/env python3
"""Turn the roads from fetch_roads.py into the real-roads map the game uses.

    python3 tools/build_roads.py /tmp/roads.parquet

Writes:
  ashfall/data/roads.bin.gz    the routing graph the App walks your scout along (every road and path
                               a runner can use: no motorways, driveways or car-park aisles)
  ashfall/www/roads/z0.json    main roads for the county view
  ashfall/www/roads/z1_*.json  minor roads and lanes, in 0.3 x 0.2 degree tiles
  ashfall/www/roads/z2_*.json  tracks, paths, footways and the rest, in 0.15 x 0.1 degree tiles

Lines are Google encoded polylines at 1e-5 degrees. Road data: OpenStreetMap contributors (ODbL), via Overture Maps.
"""
import gzip
import json
import math
import os
import struct
import sys

import pyarrow.parquet as pq

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
W, S, E, N = 0.05, 51.85, 1.85, 53.05
CLASSES = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential', 'living_street',
           'service', 'pedestrian', 'track', 'bridleway', 'cycleway', 'footway', 'path', 'steps', 'unknown']
CODE = {c: i for i, c in enumerate(CLASSES)}
NO_RUN = {'motorway'}
NO_RUN_SUB = {'driveway', 'parking_aisle'}
# drawing levels: z0 one file, z1 and z2 in tiles
Z0 = {'trunk', 'primary', 'secondary', 'motorway'}
Z1 = {'tertiary', 'unclassified', 'residential', 'living_street'}
TILE = {1: (0.3, 0.2), 2: (0.15, 0.1)}
TOL = {0: 60.0, 1: 10.0, 2: 4.0, 'graph': 3.0}  # Douglas-Peucker tolerance, metres
LAT0 = 52.45
GRID = 0.01  # degrees: the App's nearest-node cells
KX, KY = 111320 * math.cos(math.radians(LAT0)), 110570
CREDIT = 'Roads: OpenStreetMap contributors (ODbL), via Overture Maps'


def wkb_line(b):
    """Points [(lat, lon)] from a little- or big-endian WKB LineString (or the first line of a MultiLineString)."""
    end = '<' if b[0] == 1 else '>'
    typ = struct.unpack(end + 'I', b[1:5])[0] % 1000
    off = 5
    if typ == 5:  # MultiLineString: take each part
        n = struct.unpack(end + 'I', b[off:off + 4])[0]
        off += 4
        out = []
        for _ in range(n):
            pts, off = _line_at(b, off)
            out.extend(pts)
        return out
    if typ != 2:
        return []
    return _line_at(b, 0)[0]


def _line_at(b, off):
    end = '<' if b[off] == 1 else '>'
    off += 5
    n = struct.unpack(end + 'I', b[off:off + 4])[0]
    off += 4
    xy = struct.unpack(end + 'd' * (2 * n), b[off:off + 16 * n])
    return [(xy[i + 1], xy[i]) for i in range(0, 2 * n, 2)], off + 16 * n


def xy(p):
    return p[1] * KX, p[0] * KY


def seg_len(a, b):
    (ax, ay), (bx, by) = xy(a), xy(b)
    return math.hypot(bx - ax, by - ay)


def simplify(pts, tol):
    if len(pts) < 3:
        return list(pts)
    P = [xy(p) for p in pts]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = P[i], P[j]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        best, bk = -1.0, -1
        for k in range(i + 1, j):
            px, py = P[k]
            if L == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
                d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > best:
                best, bk = d, k
        if best > tol:
            keep[bk] = True
            stack += [(i, bk), (bk, j)]
    return [p for p, k in zip(pts, keep) if k]


def encode(pts):
    out, plat, plon = [], 0, 0
    for lat, lon in pts:
        ilat, ilon = round(lat * 1e5), round(lon * 1e5)
        for v in (ilat - plat, ilon - plon):
            v = ~(v << 1) if v < 0 else v << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1f)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        plat, plon = ilat, ilon
    return ''.join(out)


def cut(pts, fracs):
    """Split a line at fractions of its length. Returns len(fracs) - 1 pieces."""
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + seg_len(a, b))
    total = cum[-1] or 1.0

    def at(d):
        for k in range(1, len(cum)):
            if cum[k] >= d:
                s = (d - cum[k - 1]) / ((cum[k] - cum[k - 1]) or 1)
                a, b = pts[k - 1], pts[k]
                return k, (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
        return len(pts) - 1, pts[-1]

    pieces = []
    for f0, f1 in zip(fracs, fracs[1:]):
        k0, p0 = at(f0 * total)
        k1, p1 = at(f1 * total)
        mid = pts[k0:k1] if k1 > k0 else []
        pieces.append([p0] + [q for q in mid if q != p0 and q != p1] + [p1])
    return pieces


def write_graph(path, nodes, edges):
    """Binary graph: a JSON header line, then little-endian arrays, ready to use without rebuilding
    (see wasteland.RoadGraph). Nodes are sorted by grid cell so the App finds the nearest one fast."""
    from array import array
    n = len(nodes) // 2
    g = GRID
    cellof = [(int(nodes[2 * x] * 1e-5 // g), int(nodes[2 * x + 1] * 1e-5 // g)) for x in range(n)]
    order = sorted(range(n), key=lambda x: cellof[x])
    new = [0] * n
    for i, x in enumerate(order):
        new[x] = i
    nn = array('i')
    for x in order:
        nn += array('i', nodes[2 * x:2 * x + 2])
    ci, cj, coff = array('i'), array('i'), array('i')
    for i, x in enumerate(order):
        if not ci or (ci[-1], cj[-1]) != cellof[x]:
            ci.append(cellof[x][0])
            cj.append(cellof[x][1])
            coff.append(i)
    coff.append(n)
    eu = array('i', [new[e[0]] for e in edges])
    ev = array('i', [new[e[1]] for e in edges])
    deg = [0] * (n + 1)
    for k in range(len(edges)):
        deg[eu[k] + 1] += 1
        deg[ev[k] + 1] += 1
    for x in range(n):
        deg[x + 1] += deg[x]
    start = array('i', deg)
    fill = list(deg[:n])
    adj = array('i', [0]) * (2 * len(edges))
    for k in range(len(edges)):
        for x in (eu[k], ev[k]):
            adj[fill[x]] = k
            fill[x] += 1
    geo = ''.join(e[4] for e in edges).encode('ascii')
    off, o = array('i', [0]), 0
    for e in edges:
        o += len(e[4])
        off.append(o)
    head = json.dumps({'v': 2, 'credit': CREDIT, 'classes': CLASSES, 'grid': g, 'nodes': n, 'edges': len(edges),
                       'cells': len(ci), 'geo': len(geo)}).encode() + b'\n'
    parts = [nn, eu, ev, array('f', [e[2] for e in edges]), array('b', [e[3] for e in edges]), off,
             start, adj, ci, cj, coff]
    if sys.byteorder != 'little':
        for a in parts:
            a.byteswap()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, 'wb', compresslevel=9) as f:
        f.write(head)
        for a in parts:
            f.write(a.tobytes())
        f.write(geo)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else 'roads.parquet'
    t = pq.read_table(src, columns=['class', 'subclass', 'connectors', 'geometry'])
    cls_col, sub_col = t['class'].to_pylist(), t['subclass'].to_pylist()
    con_col, geo_col = t['connectors'].to_pylist(), t['geometry'].to_pylist()
    draw = {0: [], 1: {}, 2: {}}
    nid, nodes = {}, []          # connector id -> node index; node index -> (lat, lon)
    edges = []                   # [u, v, pts, cls]
    for cls, sub, cons, geo in zip(cls_col, sub_col, con_col, geo_col):
        cls = cls if cls in CODE else 'unknown'
        pts = wkb_line(geo)
        if len(pts) < 2:
            continue
        # drawing: whole segments, by level
        lvl = 0 if cls in Z0 else 1 if cls in Z1 else 2
        line = simplify(pts, TOL[lvl])
        mlat, mlon = line[len(line) // 2]
        if not (W <= mlon < E and S <= mlat < N):
            pass  # drawn by nobody: it belongs to the land outside the box
        elif lvl == 0:
            draw[0].append((CODE[cls], line))
        else:
            tw, th = TILE[lvl]
            key = (int((mlon - W) // tw), int((mlat - S) // th))
            draw[lvl].setdefault(key, []).append((CODE[cls], line))
        # routing
        if cls in NO_RUN or sub in NO_RUN_SUB or not cons:
            continue
        cons = sorted(cons, key=lambda c: c['at'])
        fr = [c['at'] for c in cons]
        if fr[0] > 0:
            fr, cons = [0.0] + fr, [{'connector_id': None, 'at': 0.0}] + cons
        if fr[-1] < 1:
            fr, cons = fr + [1.0], cons + [{'connector_id': None, 'at': 1.0}]
        ends = []
        for c, f in zip(cons, fr):
            key = c['connector_id'] or ('end', round(pts[0 if f == 0 else -1][0], 6), round(pts[0 if f == 0 else -1][1], 6))
            if key not in nid:
                nid[key] = len(nodes)
                p = pts[0] if f == 0 else pts[-1] if f == 1 else None
                nodes.append(p)
            ends.append(nid[key])
        for (u, v), piece in zip(zip(ends, ends[1:]), cut(pts, fr)):
            if nodes[u] is None:
                nodes[u] = piece[0]
            if nodes[v] is None:
                nodes[v] = piece[-1]
            if u != v:
                edges.append([u, v, piece, CODE[cls]])
    print(len(nodes), 'nodes,', len(edges), 'edges before merging')

    # merge chains through nodes that join exactly two edges of the same class
    adj = [[] for _ in nodes]
    for i, (u, v, _, _) in enumerate(edges):
        adj[u].append(i)
        adj[v].append(i)
    dead = [False] * len(edges)
    for n in range(len(nodes)):
        if len(adj[n]) != 2:
            continue
        a, b = adj[n]
        if a == b or dead[a] or dead[b] or edges[a][3] != edges[b][3]:
            continue
        ea, eb = edges[a], edges[b]
        pa = ea[2] if ea[1] == n else ea[2][::-1]
        ua = ea[0] if ea[1] == n else ea[1]
        pb = eb[2] if eb[0] == n else eb[2][::-1]
        vb = eb[1] if eb[0] == n else eb[0]
        if ua == vb:
            continue  # would make a loop edge
        ea[0], ea[1], ea[2] = ua, vb, pa + pb[1:]
        dead[b] = True
        adj[n] = []
        adj[vb] = [a if x == b else x for x in adj[vb]]
    edges = [e for e, d in zip(edges, dead) if not d]

    # biggest connected piece only: islands you could never walk to are dropped
    adj = [[] for _ in nodes]
    for i, (u, v, _, _) in enumerate(edges):
        adj[u].append(v)
        adj[v].append(u)
    comp, best = [-1] * len(nodes), (0, -1)
    for s in range(len(nodes)):
        if comp[s] >= 0 or not adj[s]:
            continue
        stack, comp[s], size = [s], s, 0
        while stack:
            x = stack.pop()
            size += 1
            for y in adj[x]:
                if comp[y] < 0:
                    comp[y] = s
                    stack.append(y)
        best = max(best, (size, s))
    edges = [e for e in edges if comp[e[0]] == best[1]]
    used = sorted({e[0] for e in edges} | {e[1] for e in edges})
    remap = {o: i for i, o in enumerate(used)}
    out_nodes = []
    for o in used:
        lat, lon = nodes[o]
        out_nodes += [round(lat * 1e5), round(lon * 1e5)]
    out_edges = []
    for u, v, pts, c in edges:
        length = sum(seg_len(a, b) for a, b in zip(pts, pts[1:]))
        out_edges.append([remap[u], remap[v], round(length, 1), c, encode(simplify(pts, TOL['graph']))])
    print(len(used), 'nodes,', len(out_edges), 'edges in the routing graph')
    write_graph(os.path.join(ROOT, 'ashfall', 'data', 'roads.bin.gz'), out_nodes, out_edges)

    wdir = os.path.join(ROOT, 'ashfall', 'www', 'roads')
    os.makedirs(wdir, exist_ok=True)
    for old in os.listdir(wdir):
        os.remove(os.path.join(wdir, old))

    def pack(lines):
        by = {}
        for c, line in lines:
            by.setdefault(c, []).append(encode(line))
        return {'c': {str(c): v for c, v in sorted(by.items())}}

    def write(name, obj):
        with open(os.path.join(wdir, name), 'w') as f:
            json.dump(obj, f, separators=(',', ':'))

    write('z0.json', {'v': 1, 'credit': CREDIT, 'classes': CLASSES, 'bbox': [W, S, E, N],
                      'tiles': {str(z): {'w': TILE[z][0], 'h': TILE[z][1],
                                         'keys': sorted(f'{i}_{j}' for i, j in draw[z])} for z in (1, 2)},
                      **pack(draw[0])})
    for z in (1, 2):
        for (i, j), lines in draw[z].items():
            write(f'z{z}_{i}_{j}.json', pack(lines))
    tot = sum(os.path.getsize(os.path.join(wdir, f)) for f in os.listdir(wdir))
    print(len(os.listdir(wdir)), 'tile files,', round(tot / 1e6, 1), 'MB;',
          'graph', round(os.path.getsize(os.path.join(ROOT, 'ashfall', 'data', 'roads.bin.gz')) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
