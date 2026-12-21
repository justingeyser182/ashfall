#!/usr/bin/env python3
"""Download one Overture Maps layer inside the map's box (OpenStreetMap and other open data).

Overture keeps its layers as GeoParquet on a public S3 bucket. This reads only the row groups whose box
touches ours, with HTTP range requests, and writes them to one Parquet file.

    pip install pyarrow
    python3 tools/fetch_overture.py transportation/segment /tmp/roads.parquet    # for build_roads.py
    python3 tools/fetch_overture.py base/land_cover /tmp/land_cover.parquet       # for build_terrain.py
    python3 tools/fetch_overture.py base/water /tmp/water.parquet                 # for build_terrain.py

Add a release (e.g. 2026-12-16.0) as a third argument to pin one. The outputs are not committed: the build
tools turn them into the files that are.
"""
import io
import os
import re
import ssl
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

BASE = 'https://overturemaps-us-west-2.s3.amazonaws.com/'
W, S, E, N = 0.05, 51.85, 1.85, 53.05  # same box as map.json
WANT = ['id', 'class', 'subclass', 'names', 'connectors', 'geometry', 'bbox', 'subtype', 'cartography', 'is_salt',
        'is_intermittent']
CTX = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or None)


def get(url, rng=None):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={'Range': rng} if rng else {})
            return urllib.request.urlopen(req, context=CTX, timeout=120).read()
        except OSError:
            if attempt == 4:
                raise


class RangeFile(io.RawIOBase):
    """A read-only file over HTTP range requests, enough for pyarrow."""
    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        data = get(self.url, f'bytes={self.pos}-{self.pos + n - 1}')
        buf[:len(data)] = data
        self.pos += len(data)
        return len(data)


def latest_release():
    x = get(BASE + '?list-type=2&prefix=release/&delimiter=/').decode()
    return sorted(re.findall(r'<Prefix>release/([^<]+)/', x))[-1]


def files(release, layer):
    theme, typ = layer.split('/')
    pfx = f'release/{release}/theme={theme}/type={typ}/'
    x = get(BASE + '?list-type=2&prefix=' + pfx).decode()
    return list(zip(re.findall('<Key>([^<]*)', x), map(int, re.findall('<Size>([^<]*)', x))))


def open_pq(key, size):
    return pq.ParquetFile(io.BufferedReader(RangeFile(BASE + key, size), buffer_size=1 << 20))


def row_groups(item):
    key, size = item
    md = open_pq(key, size).metadata
    idx = {md.row_group(0).column(i).path_in_schema: i for i in range(md.num_columns)}
    hits = []
    for r in range(md.num_row_groups):
        g = md.row_group(r)
        st = lambda p: g.column(idx[p]).statistics
        if st('bbox.xmin').min > E or st('bbox.xmax').max < W or st('bbox.ymin').min > N or st('bbox.ymax').max < S:
            continue
        hits.append(r)
    return key, size, hits


def grab(job):
    key, size, r, road = job
    f = open_pq(key, size)
    t = f.read_row_group(r, columns=[c for c in WANT if c in f.schema_arrow.names])
    b = t['bbox']
    f = lambda k: pc.struct_field(b, k)
    keep = pc.and_(pc.and_(pc.less_equal(f('xmin'), E), pc.greater_equal(f('xmax'), W)),
                   pc.and_(pc.less_equal(f('ymin'), N), pc.greater_equal(f('ymax'), S)))
    t = t.filter(keep)
    return t.filter(pc.equal(t['subtype'], 'road')) if road else t


def main():
    layer = sys.argv[1] if len(sys.argv) > 1 else 'transportation/segment'
    out = sys.argv[2] if len(sys.argv) > 2 else layer.split('/')[1] + '.parquet'
    release = sys.argv[3] if len(sys.argv) > 3 else latest_release()
    print('Overture release', release, layer)
    with ThreadPoolExecutor(16) as ex:
        found = [r for r in ex.map(row_groups, files(release, layer)) if r[2]]
    road = layer == 'transportation/segment'
    jobs = [(k, s, r, road) for k, s, rs in found for r in rs]
    print(len(jobs), 'row groups touch the box')
    with ThreadPoolExecutor(8) as ex:
        t = pa.concat_tables(list(ex.map(grab, jobs)))
    t = t.replace_schema_metadata({**(t.schema.metadata or {}), b'overture_release': release.encode()})
    pq.write_table(t, out)
    print(t.num_rows, 'segments ->', out)


if __name__ == '__main__':
    main()
