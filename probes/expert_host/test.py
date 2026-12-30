#!/usr/bin/env python3
"""Independently recompute packed CPU stages, then test the real offline ELF only."""
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '.scratch/expert-host'
T030 = ROOT / '.scratch/full-expert'
KERNELS = ROOT / 'probes/expert_host/kernels'
ELF = OUT / 'expert_host_offline'
ROWS = (1, 2, 4, 8, 32)


def fp32(x):
    return (x.astype('<u4') << 16).view('<f4')


def bf16(x):
    bits = x.astype('<f4', copy=False).view('<u4')
    return ((bits + 32767 + ((bits >> 16) & 1)) >> 16).astype('<u2')


def unpack(name, k, n):
    p = np.fromfile(T030 / (name + '.bfp2'), dtype=np.uint8).reshape(-1, 320)
    codes = np.repeat(p[:, 64:], 4, axis=1) >> np.tile([0, 2, 4, 6], 256).astype(np.uint8)
    codes &= 3
    assert not np.any(codes == 2)
    exp = np.repeat(p[:, :64], 16, axis=1).astype('<u2')
    bits = np.where(codes == 0, 0, (exp << 7) | np.where(codes == 3, 0x8000, 0)).astype('<u2')
    tiles = np.empty((len(p), 32, 32), dtype='<u2')
    for quadrant, (r, c) in enumerate(((0, 0), (0, 16), (16, 0), (16, 16))):
        tiles[:, r:r+16, c:c+16] = bits[:, quadrant*256:(quadrant+1)*256].reshape(-1, 16, 16)
    return fp32(tiles.reshape(k//32, n//32, 32, 32).swapaxes(1, 2).reshape(k, n))


def activate(gate, up):
    g, u = np.minimum(gate, np.float32(10)), np.clip(up, -10, 10)
    return g / (1 + np.exp(np.clip(-g, -80, 80))) * u


def check_activation_contract():
    g = np.array([11, 10, -10, -11, -100, 0, 2, -2], dtype=np.float32)
    u = np.array([-11, -10, 11, 10, 11, -11, 12, -12], dtype=np.float32)
    y = activate(g, u)
    assert np.isfinite(y).all() and -100 < y[0] == y[1] < -99
    assert y[2] < y[3] < y[4] <= 0 and y[5] == 0 and y[6] > y[7] > 0
    print('PASS: CPU-only clamp, sign and extreme-negative activation vectors', flush=True)


def face_pages(a):
    # Direct quadrant slicing, independent of the host's element-index mapping.
    return b''.join(a[r:r+16, col+c:col+c+16].astype('<u2').tobytes()
                    for col in range(0, a.shape[1], 32)
                    for r, c in ((0, 0), (0, 16), (16, 0), (16, 16)))


def run(args, rc=0, contains=''):
    res = subprocess.run([str(ELF), *map(str, args)], cwd=OUT, text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=30)
    print(res.stdout, end='', flush=True)
    assert res.returncode == rc and contains in res.stdout, (args, rc, contains, res.returncode)
    assert 'begin physical discovery' not in res.stdout


def main():
    if any(Path('/dev', n).exists() for n in ('tenstorrent', 'dri', 'kfd', 'nvidia0')):
        raise SystemExit('device-free sandbox required')
    assert Path(os.environ['TMPDIR']).resolve() == OUT / 'tmp'
    run(['--self-test'], contains='lifecycle fault injection')
    check_activation_contract()
    with tempfile.TemporaryDirectory(dir=OUT / 'tmp', prefix='test-') as temp:
        temp = Path(temp)
        reads = temp / 'readbacks'
        reads.mkdir()
        gw, uw, dw = (unpack('gate', 5120, 2304), unpack('up', 5120, 2304), unpack('down', 2304, 5120))
        for r in ROWS:
            x = fp32(np.fromfile(T030 / f'input-r{r}.bf16', dtype='<u2').reshape(160, 32, 32)
                     .swapaxes(0, 1).reshape(32, 5120))
            gate, up = bf16(x @ gw), bf16(x @ uw)
            h = bf16(activate(fp32(gate), fp32(up)))
            y = bf16(fp32(h) @ dw)
            for name, data in zip(('gate', 'up', 'hidden', 'output'), (gate, up, h, y)):
                gold = np.fromfile(T030 / f'{name}-packed-r{r}.bf16', dtype='<u2').reshape(data.shape)
                d = fp32(gold) - fp32(data)
                # Offline oracle agrees to a much smaller bound than the hardware smoke,
                # allowing only BF16-rounding ties across BLAS builds.
                assert np.linalg.norm(d) / np.linalg.norm(fp32(gold)) < 0.0001, (name, r)
                print(f'CPU {name} r{r}: {np.count_nonzero(data != gold)} BF16 word differences', flush=True)
                (reads / f'{name}-r{r}.face').write_bytes(face_pages(data))
            run([r, T030, KERNELS, '11x10', '--offline', reads], contains='passed rows=')

        def args(fixtures=T030, kernels=KERNELS):
            return [1, fixtures, kernels, '11x10', '--offline', reads]

        run([1, T030, KERNELS, '11x10', '--physical-authorized'], 2, 'physical execution disabled')
        run([3, *args()[1:]], 1, 'unsupported row count')
        run([*args()[:3], '10x11', *args()[4:]], 1, 'requires approved grid')
        run([1, '.', *args()[2:]], 1, 'paths must be absolute')
        bad = temp / 'bad-fixtures'
        bad.mkdir()
        run(args(fixtures=bad), 1, 'missing or nonregular file')
        x = (T030 / 'input-r1.bf16').read_bytes()
        (bad / 'input-r1.bf16').write_bytes(x[:-1])
        run(args(fixtures=bad), 1, 'wrong file size')
        (bad / 'input-r1.bf16').write_bytes(bytes([x[0] ^ 1]) + x[1:])
        run(args(fixtures=bad), 1, 'SHA-256 mismatch')
        bad_k = temp / 'bad-kernels'
        bad_k.mkdir()
        k = (KERNELS / 'reader.cpp').read_bytes()
        (bad_k / 'reader.cpp').write_bytes(bytes([k[0] ^ 1]) + k[1:])
        run(args(kernels=bad_k), 1, 'SHA-256 mismatch')

        out = reads / 'output-r1.face'
        original = out.read_bytes()
        out.write_bytes(original[:-2])
        run(args(), 1, 'wrong offline readback size')
        fault = bytearray(original)
        # Down wave-1 first output tile (110), active row then inactive row in its first face.
        first_wave1 = 110 * 2048
        fault[first_wave1:first_wave1+2] = b'\x80\x7f'
        fault[first_wave1+32:first_wave1+34] = b'\x80\x3f'
        out.write_bytes(fault)
        run(args(), 1, 'nonfinite=1 nonzero_padding=1 pass=0')
        stq = np.fromfile(T030 / 'output-stq-r1.bf16', dtype='<u2').reshape(32, 5120)
        out.write_bytes(face_pages(stq))
        run(args(), 1, 'failed rows=1')
        out.write_bytes(original)
        hidden = reads / 'hidden-r1.face'
        hidden.write_bytes(bytes(hidden.stat().st_size))
        run(args(), 1, 'failed rows=1')
    print('PASS: all five packed CPU rows, intermediate/final layout, and negative cases')


if __name__ == '__main__':
    main()
