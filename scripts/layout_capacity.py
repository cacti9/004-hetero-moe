#!/usr/bin/env python3
"""Offline deterministic T020 layout experiment; Markdown to stdout."""
from pathlib import Path
from fractions import Fraction
from math import ceil
import hashlib
import random

G = 1 << 30
M = 1 << 20
SRC = 7741440
TOTAL = 15360
# Same fixed budgets as T005, with combined-runtime overhead.
HOST_ROOM = 77284040 * 1024 - 2604698 * 1024 - Fraction(7, 2) * G
TT_ROOM = 34178731008 - (G // 4 + G + 600 * M)
DENSE = Fraction(1221, 10) * G - TOTAL * SRC
CUDA_BASE = 30466310144 - Fraction(5, 1) * G
LAYOUT = Path('.scratch/T014/experts.layout')


def load():
    data = LAYOUT.read_bytes()
    rows = {}
    for line in data.decode().splitlines():
        parts = line.split()
        if parts and parts[0] == 'e':
            assert len(parts) == 7
            layer, expert, size = int(parts[1]), int(parts[2]), int(parts[6])
            assert (layer, expert) not in rows and size > 0
            rows[layer, expert] = size
    assert set(rows) == {(l, e) for l in range(40) for e in range(384)}
    assert sum(rows.values()) == 119592714240
    return data, rows


def plan(rows, tier, order, requests, padding=0, trunk=0):
    payload = 11520 * sum(320 if x == '2' else 576 for x in tier)
    stride = ceil(Fraction(payload * (100 + padding), 100 * 256)) * 256
    slots = min(384, int(TT_ROOM // stride // 20))
    rng = random.Random(42)
    chosen = set()
    for layer in range(40):
        ids = list(range(384))
        if order == 'largest':
            ids.sort(key=lambda e: (-rows[layer, e], e))
        elif order == 'smallest':
            ids.sort(key=lambda e: (rows[layer, e], e))
        else:
            rng.shuffle(ids)
        chosen.update((layer, e) for e in ids[:slots])
    displaced = sum(rows[k] for k in chosen)
    remaining = [(k, size) for k, size in sorted(rows.items()) if k not in chosen]
    kv = requests * (262144 * 920 + 32 * M)
    index = requests * (262144 + 1) * 72
    room = CUDA_BASE - DENSE - trunk * G - kv - index
    assert room >= 0
    cuda = 0
    host = 0
    count = 0
    # CUDA-first, stable layer/expert order, skip blobs that cannot fit.
    for _, size in remaining:
        if cuda + size <= room:
            cuda += size
            count += 1
        else:
            host += size
    assert displaced + cuda + host == sum(rows.values())
    return slots, stride, displaced, HOST_ROOM - host, room - cuda, count, TT_ROOM - 20 * slots * stride


def old(tier, n):
    payload = 11520 * sum(320 if x == '2' else 576 for x in tier)
    slots = int(TT_ROOM // payload // 20)
    room = CUDA_BASE - DENSE - n * (262144 * 920 + 32 * M) - n * (262144 + 1) * 72
    c = min(TOTAL - slots * 40, int(room // SRC))
    return HOST_ROOM - (TOTAL - slots * 40 - c) * SRC


def main():
    raw, rows = load()
    print('Layout SHA256:', hashlib.sha256(raw).hexdigest())
    print('Rows:', len(rows), 'bytes:', sum(rows.values()), 'min/max:', min(rows.values()), max(rows.values()))
    print('Old routed:', TOTAL * SRC, 'delta:', sum(rows.values()) - TOTAL * SRC, 'dense GiB:', float(DENSE/G))
    print('\n| Tier | slots/layer | mean old 1/8 GiB | Selection | Displaced bytes | Host margin 1/8 GiB | CUDA slack 1/8 MiB | TT slack MiB/card |')
    print('|---|---:|---:|---|---:|---:|---:|---:|')
    for tier in ('222','224','244','444'):
        for order in ('largest','smallest','random'):
            a = plan(rows, tier, order, 1); b = plan(rows, tier, order, 8)
            print(f'| {tier} | {a[0]} | {float(old(tier,1)/G):+.3f} / {float(old(tier,8)/G):+.3f} | {order} | {a[2]:,} | {float(a[3]/G):+.3f} / {float(b[3]/G):+.3f} | {float(a[4]/M):.3f} / {float(b[4]/M):.3f} | {float(a[6]/M):.3f} |')
    print('\nSensitivity: +1 GiB CUDA trunk, or +5% TT padding; random seed 42.')
    print('| Tier | Contexts | base slots/margin GiB | trunk +1 slots/margin | padding 5% slots/margin |')
    print('|---|---:|---:|---:|---:|')
    for tier in ('222','224','244','444'):
        for n in (1,8):
            cases = [plan(rows,tier,'random',n),plan(rows,tier,'random',n,trunk=1),plan(rows,tier,'random',n,padding=5)]
            print(f'| {tier} | {n} | ' + ' | '.join(f'{x[0]} / {float(x[3]/G):+.3f}' for x in cases) + ' |')
    assert [round(float(old(t,1)/G),3) for t in ('222','224','244','444')] == [10.532,1.592,-4.176,-8.214]
    assert [round(float(old(t,8)/G),3) for t in ('222','224','244','444')] == [8.621,-.319,-6.087,-10.124]


if __name__ == '__main__':
    main()
