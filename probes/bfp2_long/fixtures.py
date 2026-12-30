#!/usr/bin/env python3
"""Generate exact signed T015 fixtures and run CPU-only fault-sensitivity tests."""
import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
OUT = LAB / '.scratch/T015'
SIZES = (72, 160)
EDGE, ELEMENTS, BF16_BYTES, BFP2_BYTES = 32, 1024, 2048, 320
NAMES = ('activation.bf16', 'weights.bfp2', 'control.bf16', 'expected.bf16')

# Only import the pure reference/decoder, never T007's executable entry point.
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('t007', LAB / 'probes/bfp2_host/run.py')
t007 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t007)


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def signed_tile(operand, tile, per_octet):
    result = [0] * ELEMENTS
    for row in range(EDGE):
        # Fixed SHAKE byte stream keeps the fixture stable without a Python PRNG dependency.
        data = hashlib.shake_256(f'T015/v1/{operand}/{tile}/{row}'.encode('ascii')).digest(36)
        signs = int.from_bytes(data[32:], 'little')
        for start in range(0, EDGE, 8):
            columns = sorted(range(start, start + 8), key=lambda col: (data[col], col))
            for col in columns[:per_octet]:
                result[row * EDGE + col] = -1 if (signs >> col) & 1 else 1
    require(set(result) == {-1, 0, 1}, f'{operand}[{tile}] missing signed values')
    require(any(result[r*EDGE+c] != result[c*EDGE+r] for r in range(EDGE) for c in range(r)),
            f'{operand}[{tile}] symmetric')
    return result


def bf16(values):
    raw = bytearray()
    for x in values:
        word, = struct.unpack('<I', struct.pack('<f', x))
        require(word & 0xffff == 0, f'not exact BF16: {x}')
        raw += struct.pack('<H', word >> 16)
    return bytes(raw)


def integers(raw):
    vals = [struct.unpack('<f', struct.pack('<I', x << 16))[0]
            for (x,) in struct.iter_unpack('<H', raw)]
    require(all(v.is_integer() for v in vals), 'non-integer BF16 fixture')
    return list(map(int, vals))


def tiles(raw, page):
    require(len(raw) % page == 0, f'bad file length for {page}-byte pages')
    return [raw[i:i+page] for i in range(0, len(raw), page)]


def sparse_a(a):
    return [(i // EDGE * EDGE, i % EDGE, x) for i, x in enumerate(a) if x]


def sparse_b(b):
    return [[(c, b[k*EDGE+c]) for c in range(EDGE) if b[k*EDGE+c]] for k in range(EDGE)]


def scatter(a, b, dst, sign=1, absolute=None):
    for row, k, x in a:
        for col, y in b[k]:
            dst[row + col] += sign * x * y
            if absolute is not None:
                absolute[row + col] += 1  # Every visited product has magnitude one.


def mismatches(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def generate():
    activation, source, packed = [], [], []
    for t in range(max(SIZES)):
        a = signed_tile('A', t, 2)
        b = signed_tile('B', t, 1)
        p, predicted = t007.reference(b, align=True)
        require(len(p) == BFP2_BYTES and set(p[:64]) == {127}, f'wrong B exponent: tile {t}')
        require(predicted == b and t007.decode(p) == bf16(b), f'BFP2 quantization loss: tile {t}')
        activation.append(bf16(a))
        source.append(bf16(b))
        packed.append(p)
    require(all(len(set(seq)) == max(SIZES) for seq in (activation, source, packed)),
            'repeated tile bytes')
    return activation, source, packed


def verify(kt, directory, source):
    # Read files back; use an independent BFP2 decoder, not the encoder's predictions.
    a_bytes, packed_bytes, b_bytes = [(directory / name).read_bytes() for name in NAMES[:3]]
    a = list(map(integers, tiles(a_bytes, BF16_BYTES)))
    packed = tiles(packed_bytes, BFP2_BYTES)
    decoded = [t007.decode(p) for p in packed]
    require(len(a) == len(packed) == len(source) == kt, 'wrong K tile count')
    require(b_bytes == b''.join(decoded) == b''.join(source), 'packed decode differs from BF16 control')
    aa, bb = list(map(sparse_a, a)), [sparse_b(integers(raw)) for raw in decoded]
    require(all(len(tile) == 256 for tile in aa) and
            all(len(row) == 4 for tile in bb for row in tile), 'unexpected input sparsity')
    partials, prefix, absolute = [], [0]*ELEMENTS, [0]*ELEMENTS
    max_prefix = 0
    for x, y in zip(aa, bb, strict=True):
        dst = [0]*ELEMENTS
        scatter(x, y, dst, absolute=absolute)
        partials.append(dst)
        prefix = [u + v for u, v in zip(prefix, dst, strict=True)]
        max_prefix = max(max_prefix, max(map(abs, prefix)))
    max_absolute = max(absolute)
    require(max_absolute <= 256, f'not all possible scalar partial sums are exact: {max_absolute}')

    # Independent dense row·column oracle in full logical matrix order on BF16 control bytes.
    b = list(map(integers, tiles(b_bytes, BF16_BYTES)))
    a_rows = [[x for tile in a for x in tile[r*EDGE:(r+1)*EDGE]] for r in range(EDGE)]
    b_columns = [[x for tile in b for x in tile[c::EDGE]] for c in range(EDGE)]
    dense = [sum(x*y for x, y in zip(row, col, strict=True)) for row in a_rows for col in b_columns]
    require(prefix == dense, 'decoded sparse and logical dense references disagree')
    (directory / 'expected.bf16').write_bytes(bf16(dense))
    require(integers((directory / 'expected.bf16').read_bytes()) == dense, 'output readback mismatch')
    print(f'K={kt*EDGE}: output [{min(dense)}, {max(dense)}], '
          f'nonzero={sum(x != 0 for x in dense)}/{ELEMENTS}; '
          f'max |tile prefix|={max_prefix}, max sum |scalar products|={max_absolute}')

    # An omission uses the contribution of the omitted pair as its output delta.
    zero = [0]*ELEMENTS
    drops = [mismatches(part, zero) for part in partials]
    suffix = zero
    truncations = []
    for part in reversed(partials):
        suffix = [u + v for u, v in zip(suffix, part, strict=True)]
        truncations.append(mismatches(suffix, zero))
    print_stats('single pair omission (zero B page)', drops)
    print_stats('proper K prefix only (including empty prefix)', truncations)

    # Every standalone B transposition, keeping A fixed. Unchanged pairs cancel in the delta.
    swaps = []
    for i in range(kt):
        for j in range(i+1, kt):
            delta = [-(x+y) for x, y in zip(partials[i], partials[j], strict=True)]
            scatter(aa[i], bb[j], delta)
            scatter(aa[j], bb[i], delta)
            swaps.append(mismatches(delta, zero))
    print_stats('single B transposition', swaps)

    # Model one skipped B-page read that instead reuses an adjacent page.
    for offset in (-1, 1):
        replacements = []
        for i in range(kt):
            j = i + offset
            if 0 <= j < kt:
                delta = [-x for x in partials[i]]
                scatter(aa[i], bb[j], delta)
                replacements.append(mismatches(delta, zero))
        print_stats(f'single B page replaced by neighbor ({offset:+d})', replacements)

    identity = list(range(kt))
    for label, order in [('reverse B', identity[::-1]), ('rotate B +1', identity[-1:] + identity[:-1]),
                         ('rotate B -1', identity[1:] + identity[:1])]:
        wrong = [0]*ELEMENTS
        for i, j in enumerate(order):
            scatter(aa[i], bb[j], wrong)
        print_stats(label, [mismatches(dense, wrong)])


def print_stats(label, counts):
    require(min(counts) > 0, f'undetected fault: {label}')
    print(f'  {label}: {len(counts)}/{len(counts)} detected, '
          f'{min(counts)}..{max(counts)}/{ELEMENTS} wrong outputs')


def main():
    require(OUT.resolve() == OUT and OUT.is_dir(), 'requires canonical .scratch/T015')
    activation, source, packed = generate()
    for kt in SIZES:
        directory = OUT / f'k{kt*EDGE}'
        require(directory.resolve() == directory, f'refusing symlink: {directory}')
        directory.mkdir(exist_ok=True)
        for name in NAMES:
            require(not (directory / name).is_symlink(), f'refusing symlink: {directory / name}')
        for name, pieces in zip(NAMES[:3], (activation, packed, source), strict=True):
            (directory / name).write_bytes(b''.join(pieces[:kt]))
        verify(kt, directory, source[:kt])
        for name in NAMES:
            path = directory / name
            data = path.read_bytes()
            print(f'{path.relative_to(LAB)} {len(data)} bytes sha256={hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
