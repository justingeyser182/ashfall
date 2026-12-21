#!/usr/bin/env python3
"""Download every road and path inside the map's box from Overture Maps (OpenStreetMap data, ODbL).

Overture keeps its transport layer as GeoParquet on a public S3 bucket. This reads only the row groups
whose box touches ours, with HTTP range requests, and writes them to one Parquet file for build_roads.py.

    pip install pyarrow
    python3 tools/fetch_roads.py /tmp/roads.parquet [release]

Needs about 300 MB of downloads. The output is not committed: build_roads.py turns it into the files that are.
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
COLS = ['id', 'class', 'subclass', 'names', 'connectors', 'geometry', 'bbox', 'subtype']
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


def files(release):
    pfx = f'release/{release}/theme=transportation/type=segment/'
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
    key, size, r = job
    t = open_pq(key, size).read_row_group(r, columns=COLS)
    b = t['bbox']
    f = lambda k: pc.struct_field(b, k)
    keep = pc.and_(pc.and_(pc.less_equal(f('xmin'), E), pc.greater_equal(f('xmax'), W)),
                   pc.and_(pc.less_equal(f('ymin'), N), pc.greater_equal(f('ymax'), S)))
    t = t.filter(keep)
    return t.filter(pc.equal(t['subtype'], 'road'))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'roads.parquet'
    release = sys.argv[2] if len(sys.argv) > 2 else latest_release()
    print('Overture release', release)
    with ThreadPoolExecutor(16) as ex:
        found = [r for r in ex.map(row_groups, files(release)) if r[2]]
    jobs = [(k, s, r) for k, s, rs in found for r in rs]
    print(len(jobs), 'row groups touch the box')
    with ThreadPoolExecutor(8) as ex:
        t = pa.concat_tables(list(ex.map(grab, jobs)))
    t = t.replace_schema_metadata({**(t.schema.metadata or {}), b'overture_release': release.encode()})
    pq.write_table(t, out)
    print(t.num_rows, 'segments ->', out)


if __name__ == '__main__':
    main()
