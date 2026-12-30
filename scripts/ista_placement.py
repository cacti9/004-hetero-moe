#!/usr/bin/env python3
"""Offline T052 capacity model; reads only the saved T049 layout and T050 engine log."""
import argparse
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / '.scratch/T049/experts.layout'
ENGINE = ROOT / '.scratch/T050/ista1/.cache/basalt/8a03640ef3154ea5/engine.log'
MiB, GiB = 1 << 20, 1 << 30
FREE = 34_178_731_008  # T004 observed post-init allocator room on each P150a
RESERVE = 256 * MiB + GiB + 600 * MiB  # T005 staging, workspace, idle floor
RANGES = (slice(0, 20), slice(20, 40))
IQ_BLOCK = {16: 66, 17: 74, 19: 50, 22: 82, 29: 56}
FORMATS = ('native', '222', '224', '244', '444')


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Layer:
    gu: int
    down: int
    size: int


def parse_layout(data):
    header, *rows = data.decode('ascii').splitlines()
    match = re.fullmatch(r'# experts v5: layer gu_type d_type offset blob_bytes '
                         r'\(n_expert (\d+), total (\d+)\)', header)
    require(match is not None and len(rows) == 40, 'unexpected v5 layout or layer count')
    count, total = map(int, match.groups())
    require(count == 384, 'unexpected number of experts per layer')
    layers = []
    pos = 0
    for idx, row in enumerate(rows):
        layer, gu, down, offset, size = map(int, row.split())
        require(layer == idx and offset == pos, f'non-contiguous layout at layer {idx}')
        require(gu in IQ_BLOCK and down in IQ_BLOCK, f'unsupported IQ block at layer {idx}')
        require(size == 5120 * 2304 // 256 * (2 * IQ_BLOCK[gu] + IQ_BLOCK[down]),
                f'wrong blob size at layer {idx}')
        pos += count * size
        layers.append(Layer(gu, down, size))
    require(pos == total, 'wrong routed section length')
    return tuple(layers)


@dataclass(frozen=True)
class Baseline:
    primary: int
    copies: int
    ram: int
    file: int


def only(pattern, log):
    matches = re.findall(pattern, log, re.MULTILINE)
    require(len(matches) == 1, f'missing/ambiguous T050 log record: {pattern}')
    return matches[0]


def parse_baseline(log, stride):
    primary, ram, file = map(int, only(
        r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies 0', log))
    gpu, seed_primary = map(int, only(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)', log))
    filled, slots, seed_ram = map(int, only(r'VRAM expert tier seed: (\d+) of (\d+) copy slots filled from the (\d+) experts a layer held in RAM', log))
    require(primary + ram + file == 384 and primary == seed_primary and ram == seed_ram,
            'T050 log homes/attach mismatch')
    b = Baseline(primary, gpu - primary, ram, file)
    require(b == Baseline(31, 25, 213, 140) and slots == filled == 40 * b.copies and b.copies <= b.ram,
            'unexpected T050 baseline or duplicate GPU count')
    for name, count, precision, record in (
        ('GPU homes', b.primary, 2, only(r'VRAM expert tier ([\d.]+) GiB, 31 of 384', log)),
        ('RAM homes', b.ram, 1, only(r'RAM expert tier ([\d.]+) GiB \(213 of 384', log)),
        ('file homes', b.file, 1, only(r'5600 experts on SSD \(([\d.]+) GiB\)', log)),
    ):
        require(f'{count * stride / GiB:.{precision}f}' == record, f'T050 {name} byte check failed')
    require(int(only(r'load: share ram 0 (\d+)$', log)) == b.ram * stride, 'T050 RAM load bytes differ')
    return b


def align(size, factor):
    return -(-size // factor) * factor


def target_size(layer, fmt, padding_pct=0):
    source = layer.size if fmt == 'native' else (5120 // 32) * (2304 // 32) * sum(
        {'2': 320, '4': 576}[digit] for digit in fmt)
    return align(-(-source * (100 + padding_pct) // 100), 256)


def capacity(target, budget):
    """Max equal slots in each card's own range, then max uniform across model."""
    costs = tuple(sum(target[r]) for r in RANGES)
    limits = tuple(min(384, budget // cost) for cost in costs)
    for cost, count in zip(costs, limits):
        require(count * cost <= budget and (count == 384 or (count + 1) * cost > budget),
                'invalid card capacity')
    return costs, limits, min(limits)


def ram_span(layers, per_layer):
    # v5 fixed-width spans with one extra slot when RAM exists, padded separately per layer.
    return sum(align((count + 1) * layer.size, 2 * MiB)
               for layer, count in zip(layers, per_layer, strict=True) if count)


def placement(base, layers, peer, file_first=True):
    """Keep primary homes fixed; place peer homes exclusively; copies occupy no home."""
    homes = []
    for layer, k in zip(layers, peer, strict=True):
        require(0 <= k <= base.file + base.ram, 'peer selection overlaps main GPU homes')
        f = max(0, base.file - k) if file_first else min(base.file, base.file + base.ram - k)
        r = base.file + base.ram - k - f
        require(base.primary + k + r + f == 384 and 0 <= r <= base.ram and 0 <= f <= base.file,
                'home conservation failed')
        homes.append((r, f))
    source_bytes = sum(384 * layer.size for layer in layers)
    old_gpu_ram_file = sum((base.primary + base.ram + base.file) * layer.size for layer in layers)
    new_gpu_ram_file = sum((base.primary + r + f) * layer.size
                           for layer, (r, f) in zip(layers, homes, strict=True))
    peer_source = sum(k * layer.size for layer, k in zip(layers, peer, strict=True))
    require(source_bytes == old_gpu_ram_file == new_gpu_ram_file + peer_source,
            'source-byte conservation failed')
    return tuple(homes)


def planner(peer, base, room, cap):
    """Illustrate stock plan_homes logic; no actual TT support or recalculated RAM room."""
    left = 384 - peer
    main = min(left, base.primary)
    if room >= left and (cap < 0 or cap >= left + main):
        main = 0
    ram = min(left - main, room)
    return main, ram, left - main - ram


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--layers', action='store_true', help='also show exact per-layer native geometry and placement')
    args = parser.parse_args()
    data = LAYOUT.read_bytes()
    layers = parse_layout(data)
    sizes = tuple(layer.size for layer in layers)
    stride = sum(sizes)
    b = parse_baseline(ENGINE.read_text(), stride)
    budget = FREE - RESERVE
    baseline_span = ram_span(layers, (b.ram,) * 40)
    require(budget == 32_207_408_128, 'unexpected post-reserve P150 budget')
    require([target_size(layers[0], fmt) for fmt in FORMATS[1:]] == [11_059_200, 14_008_320, 16_957_440, 19_906_560],
            'BFP tile size regression')
    print(f'T049 layout SHA256 {hashlib.sha256(data).hexdigest()}')
    print(f'{len(layers)} x 384 experts; routed {384 * stride:,} B; {min(sizes):,}..{max(sizes):,} B/expert;')
    print(f'one per layer {stride:,} B; card subtotals {sum(sizes[:20]):,} / {sum(sizes[20:]):,} B.')
    print(f'T050 ({b.primary}, {b.copies}, {b.ram}, {b.file}) primary/copies/RAM/file; exact home payloads (B):')
    print(f'GPU {b.primary * stride:,}; RAM {b.ram * stride:,}; file {b.file * stride:,}; extra GPU copies (source-equivalent) {b.copies * stride:,}.')
    print(f'RAM spans with spares: {(b.ram + 1) * stride:,} B unpadded, {baseline_span:,} B ({baseline_span / GiB:.3f} GiB) with per-layer 2 MiB rounding.')
    print(f'P150 budget {budget:,} B/card ({budget / GiB:.3f} GiB).')
    print('format  cap A/B  uniform  slack A/B(MiB)   file-first: RAM/file per layer; file homes total; RAM saved GiB [spans GiB]')
    targets = {fmt: tuple(target_size(layer, fmt) for layer in layers) for fmt in FORMATS}
    capacities = {fmt: capacity(target, budget) for fmt, target in targets.items()}
    for fmt, (costs, limits, k) in capacities.items():
        home = placement(b, layers, (k,) * 40)
        r, f = home[0]
        slack = '/'.join(f'{(budget - k * cost) / MiB:.1f}' for cost in costs)
        print(f'{fmt:6} {limits[0]:3}/{limits[1]:3}  {k:7}  {slack:>14}   {r:3}/{f:3}; {f * 40:4}; '
              f'{(b.ram-r)*stride/GiB:.3f} [{(baseline_span-ram_span(layers,(r,)*40))/GiB:.3f}]')
    _, native_limits, native_k = capacities['native']
    require(native_k > b.file, 'expected native capacity above file threshold')
    alternatives = [('native card-local', (native_limits[0],) * 20 + (native_limits[1],) * 20, True)]
    alternatives.extend((f'{fmt} RAM-first', (k,) * 40, False) for fmt, (_, _, k) in capacities.items())
    for label, counts, ff in alternatives:
        home = placement(b, layers, counts, ff)
        ram, file = zip(*home)
        saved = sum((b.ram - r) * layer.size for r, layer in zip(ram, layers, strict=True))
        print(f'{label}: RAM {ram[0]}/{ram[-1]} per layer A/B, file {sum(file)} total, RAM payload saved {saved/GiB:.3f} GiB')
    print('format  required each for 140 A/B(GiB)  uniform base / +1GiB reserve / +5% size / both')
    for fmt, target in targets.items():
        bigger = tuple(target_size(l, fmt, 5) for l in layers)
        costs, _, k = capacities[fmt]
        print(f'{fmt:6} {140*costs[0]/GiB:.3f}/{140*costs[1]/GiB:.3f}  '
              f'{k}/{capacity(target,budget-GiB)[2]}/{capacity(bigger,budget)[2]}/{capacity(bigger,budget-GiB)[2]}')
    print(f'Frozen-room stock-like policy (room=cap={b.ram}; main/RAM/file):')
    for fmt, (_, _, k) in capacities.items():
        print(f'{fmt:6} {planner(k, b, b.ram, b.ram)}')
    require(planner(0, b, b.ram, b.ram) == (b.primary, b.ram, b.file), 'planner baseline mismatch')
    if args.layers:
        print('layer card gate/up down native_B exclusive uniform/card-local RAM card-local file card-local')
        for idx, layer in enumerate(layers):
            card = idx // 20
            k = native_limits[card]
            r, f = placement(b, (layer,), (k,))[0]
            print(idx, 'AB'[card], layer.gu, layer.down, layer.size, f'{native_k}/{k}', r, f)
    print('PASS: layout, T050 homes and bytes, source conservation, placement, card bounds, BFP geometry, planner baseline')


if __name__ == '__main__':
    main()
