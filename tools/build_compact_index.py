"""Reproduce the approved compact v1 table from a local review catalog.

Only the fixed-width binary table ships. The input JSON Lines and the trial
cache are offline verification data. An existing output is never overwritten.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import texturequest_compact as compact


def build(catalog):
    records = {}
    with catalog.open('rb') as stream:
        for line in stream:
            row = json.loads(line)
            mode = row['mode']
            if mode == 0:
                continue
            src, dst = bytes.fromhex(row['src']), bytes.fromhex(row['dst'])
            if mode not in (2, 3, 4) or src in records or len(src) != 32 or len(dst) != 32:
                raise ValueError('Invalid or duplicate compact source')
            layout = row['layout']
            records[src] = compact.RECORD.pack(src, dst, mode, layout[0], row['pixel_bytes'],
                                               layout[7], row['bytes'])
    data = b''.join(records[key] for key in sorted(records))
    if len(records) != compact.COUNT or hashlib.sha256(data).hexdigest() != compact.INDEX_SHA256:
        raise ValueError('The catalog differs from the approved compact v1 selection')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path, help='Reviewed catalog.jsonl')
    parser.add_argument('--output', type=Path, help='New binary path. Omit to check the bundled table.')
    args = parser.parse_args()
    data = build(args.catalog)
    if args.output is None:
        if data != compact._index():
            raise ValueError('Bundled table differs')
    else:
        with args.output.open('xb') as stream:
            stream.write(data)
    print(compact.COUNT, 'verified compact entries', compact.INDEX_SHA256)


if __name__ == '__main__':
    main()
