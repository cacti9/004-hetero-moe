#!/usr/bin/env python3
"""Strict post-exit reader for the proposed T348 GSQ recorder format.

This checks framing and numerical invariants, not the origin or alignment of x.
Do not use this as evidence of recorder correctness or process success.
"""
import argparse
import math
import struct
import zlib
from pathlib import Path

HEADER = struct.Struct('<8s4I')
RECORD = struct.Struct('<I6i6f5120f')
MAGIC = b'GSQ348v1'
TRAILER = b'END348\r\n'
COUNT = 128
SIZE = HEADER.size + COUNT * RECORD.size + len(TRAILER)


def validate(data: bytes, expected_case: int | None = None) -> int:
    if len(data) != SIZE:
        raise ValueError('incorrect file length')
    magic, case, count, record_size, checksum = HEADER.unpack_from(data)
    if (magic != MAGIC or case > 7 or count != COUNT or record_size != RECORD.size
            or (expected_case is not None and case != expected_case)):
        raise ValueError('invalid header')
    body = data[HEADER.size:-len(TRAILER)]
    if data[-len(TRAILER):] != TRAILER or zlib.adler32(body) != checksum:
        raise ValueError('invalid trailer or checksum')
    for pos in range(COUNT):
        row = RECORD.unpack_from(body, pos * RECORD.size)
        ids, weights, x = row[1:7], row[7:13], row[13:]
        if row[0] != pos or len(set(ids)) != 6 or any(i < 0 or i >= 384 for i in ids):
            raise ValueError('invalid position or route')
        if any(not math.isfinite(w) or w <= 0 for w in weights) or abs(sum(weights) - 1.5) > 1e-5:
            raise ValueError('invalid weights')
        if any(not math.isfinite(v) for v in x) or not any(v != 0 for v in x):
            raise ValueError('invalid x')
    return case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--case', type=int, choices=range(8), required=True)
    args = parser.parse_args()
    # Bounded read rejects oversized files without loading an arbitrary amount.
    with args.file.open('rb') as f:
        data = f.read(SIZE + 1)
    validate(data, args.case)
    print('valid')


if __name__ == '__main__':
    main()
