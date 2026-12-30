"""Strict T090 reader. CLI returns aggregate counts only. No NumPy/CUDA dependency."""
import math
import os
import stat
import struct
import sys
import zlib
from typing import NamedTuple

NAME = 'ista-anchors-v1.bin'
LAYERS = (0, 4, 14, 21, 31, 36)
WINDOWS, N, K = 12, 5120, 6
COUNT = len(LAYERS) * WINDOWS
HEADER = struct.Struct('<8s4I')
META = struct.Struct('<4I6i6f')
SIZE = META.size + 4*N*(K+1)
TOTAL = HEADER.size + COUNT*SIZE + 8


class Anchor(NamedTuple):
    window: int
    layer: int
    width: int
    gpu_mask: int
    ids: tuple
    weights: tuple
    x: memoryview
    y: tuple  # six FP32 memoryviews, same order as ids and weights


def require(condition, what):
    if not condition:
        raise ValueError(what)


def _read(path):
    parts = os.fspath(path).split('/')
    require(parts[0] == '' and parts[-1] == NAME and
            all(p not in ('', '.', '..') for p in parts[1:]), 'absolute canonical path required')
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_PATH
    d = os.open('/', flags)
    try:
        for part in parts[1:-1]:
            child = os.open(part, flags, dir_fd=d)
            os.close(d)
            d = child
        ds = os.fstat(d)
        require(ds.st_uid == os.geteuid() and stat.S_IMODE(ds.st_mode) == 0o700, 'unsafe directory')
        fd = os.open(NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
    finally:
        os.close(d)
    with os.fdopen(fd, 'rb', buffering=0) as file:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and st.st_nlink == 1 and
                stat.S_IMODE(st.st_mode) == 0o600 and st.st_size == TOTAL, 'unsafe file or length')
        data = file.read(TOTAL)
        require(not file.read(1), 'trailing bytes')
    return data


def _parse(data):
    require(sys.byteorder == 'little' and len(data) == TOTAL, 'endian or length')
    magic, size, count, check, reserved = HEADER.unpack_from(data)
    require((magic, size, count, reserved) == (b'ISTA090\0', SIZE, COUNT, 0), 'header')
    body = memoryview(data)[HEADER.size:-8]
    require(data[-8:] == b'END090\r\n' and zlib.adler32(body) == check, 'incomplete or damaged')
    result = []
    for i in range(COUNT):
        off = i*SIZE
        m = META.unpack_from(body, off)
        window, layer, width, mask = m[:4]
        ids, weights = m[4:10], m[10:]
        require((window, layer) == (i//len(LAYERS)+1, LAYERS[i % len(LAYERS)]), 'window/layer')
        require(1 <= width <= 8 and (layer == 0 or result[-1].width == width), 'width')
        require(mask < 1 << K, 'owner mask')
        require(len(set(ids)) == K and min(ids) >= 0 and max(ids) < 384, 'ids')
        require(all(0 < w <= 1.5 for w in weights) and abs(sum(weights)-1.5) <= 1e-5, 'weights')
        values = body[off+META.size:off+SIZE].cast('f')
        vectors = tuple(values[j*N:(j+1)*N] for j in range(K+1))
        require(all(all(map(math.isfinite, v)) and any(v) for v in vectors), 'invalid FP32 row')
        result.append(Anchor(window, layer, width, mask, ids, weights, vectors[0], vectors[1:]))
    return tuple(result)


def load(path):
    """Return all 72 anchors only after fully validating the private file."""
    return _parse(_read(path))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: decode.py /absolute/private/' + NAME)
    try:
        rows = load(sys.argv[1])
    except (ValueError, OSError) as exc:
        raise SystemExit('capture rejected: ' + (str(exc) if isinstance(exc, ValueError) else 'open/read failure'))
    gpu = sum(r.gpu_mask.bit_count() for r in rows)
    print(f'validated {len(rows)} anchors, {COUNT*K-gpu} CPU and {gpu} GPU expert rows')
