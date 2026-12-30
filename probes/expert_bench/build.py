#!/usr/bin/env python3
"""Compile both T031 ELFs using the pinned T025 toolchain; never execute them."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '.scratch/expert-bench'
FIXTURE = ROOT / '.scratch/full-expert/manifest.json'
FIXTURE_SHA = '2cf340f70d0f6d3ba33914675a0e9665c8ca7fc4bf34b799de3ab24a326ac19c'
KERNELS = {
    'activation_compute.cpp': (735, 'afcbc417485ffeded1f040d1959d69a73fd691a322f26580ee6ea6383b94e113'),
    'activation_reader.cpp': (627, 'aebb213686bdd2e779e75bb3a9acfe09c794026c724994c19f6be820a69d541d'),
    'compute.cpp': (3921, 'b62d9f174d0d0db5847f39a1518cbbe520b6f4ac92b79aea0e07023f998e66a7'),
    'reader.cpp': (830, '74974696c2a5af2210948ca45d8aea0575e72370dbc08dcf3859ecdb74f30c49'),
    'writer.cpp': (502, 'df3a7056b912b0c7d69f9f401a42c64204b27190932805a0c774d15935e84679'),
}


def main():
    if OUT.resolve() != OUT or not OUT.is_dir():
        raise SystemExit('requires canonical existing .scratch/expert-bench directory')
    if any(Path('/dev', name).exists() for name in ('tenstorrent', 'dri', 'nvidia0', 'kfd')):
        raise SystemExit('refusing build with accelerator nodes exposed')
    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA:
        raise SystemExit('T030 fixture manifest hash mismatch')
    files = json.loads(raw)['files']
    pins = [(name, metadata['bytes'], metadata['sha256']) for name, metadata in sorted(files.items())
            if name.endswith('.bfp2') or name.startswith('input-r') or '-packed-r' in name]
    if len(pins) != 28:
        raise SystemExit('unexpected T030 fixture set')
    for name, (size, digest) in KERNELS.items():
        raw = (ROOT / 'probes/expert_host/kernels' / name).read_bytes()
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise SystemExit(f'T031 kernel mismatch: {name}')
    pins += [(name, size, digest) for name, (size, digest) in KERNELS.items()]
    header = OUT / 'pins.inc'
    for name in ('pins.inc', 'expert_bench_offline', 'expert_bench_physical'):
        if (OUT / name).is_symlink():
            raise SystemExit(f'refusing output symlink: {name}')
    header.write_text(''.join(f'{{"{name}", {size}u, "{digest}"}},\n' for name, size, digest in pins))
    base = shlex.split((ROOT / '.scratch/T025/build-offline.log').read_text().splitlines()[0])
    old = str(ROOT / 'probes/gate_multicore/metal_host_t025.cpp')
    base[base.index(old)] = str(ROOT / 'probes/expert_bench/bench.cpp')
    for mode in ('offline', 'physical'):
        cmd = base.copy()
        cmd[cmd.index('-o')+1] = str(OUT / f'expert_bench_{mode}')
        cmd.extend(['-I', str(OUT), '-lcrypto'])
        if mode == 'physical':
            cmd.append('-DEXPERT_ENABLE_PHYSICAL=1')
        print(shlex.join(cmd), flush=True)
        subprocess.run(cmd, cwd=OUT, check=True)
    print('PASS: compiled and linked offline and physical-gated expert hosts (not run)')


if __name__ == '__main__':
    main()
