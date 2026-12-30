#!/usr/bin/env python3
"""Create a new task-local seal via file reads and static ELF inspection; no ELF is started."""
import ctypes  # Used by the sealed tmpfile proof; include its extension closure.
import dataclasses  # Used by the recovery policy.
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]
OUT = LAB / '.scratch/expert-smoke'
TT = Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
FIXTURE = LAB / '.scratch/full-expert'
BINARY = LAB / '.scratch/expert-host/expert_host_physical'
GATE_SEAL = LAB / '.scratch/gate-launch/rev2/launch.sha256'
SFPI = TT / 'runtime/sfpi/compiler'
T031_ELF = '9be8c0755413ce4ace8ec5e03f078c62a81fc89ed7c8f871ceb7cd3502f979c0'
T030_FIXTURE = '2cf340f70d0f6d3ba33914675a0e9665c8ca7fc4bf34b799de3ab24a326ac19c'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked_output(*args):
    return subprocess.check_output(list(args), text=True, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})


def tree(root, exclude=()):
    if not root.is_dir():
        raise ValueError(f'missing dependency root: {root}')
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in exclude and d != '.git']
        for name in files:
            path = Path(folder) / name
            if name != '.git' and path.is_file():
                yield path


def x86_elf(path):
    with path.open('rb') as stream:
        head = stream.read(20)
    return head[:6] == b'\x7fELF\x02\x01' and head[18:20] == b'\x3e\x00'


def dynamic_closure(roots):
    # Static host PT_DYNAMIC inspection, not ldd, loader startup or a device probe.
    cache = {}
    for line in checked_output('/usr/bin/ldconfig', '-p').splitlines():
        if m := re.fullmatch(r'\s*(\S+) \([^)]*x86-64[^)]*\) => (.+)', line):
            cache.setdefault(m[1], Path(m[2]))
    todo = [(path, ()) for path in roots]
    seen = set()
    while todo:
        path, inherited = todo.pop()
        real = path.resolve(strict=True)
        if (real, inherited) in seen:
            continue
        seen.add((real, inherited))
        yield path
        if not x86_elf(real):
            continue
        meta = checked_output('/usr/bin/readelf', '-dW', str(real))
        def dirs(tag):
            # An empty SDK RUNPATH component denotes the new, empty per-run cwd at startup.
            return tuple(Path(d.replace('${ORIGIN}', str(real.parent)).replace('$ORIGIN', str(real.parent)))
                         for payload in re.findall(rf'\({tag}\).*?\[(.*?)\]', meta) for d in payload.split(':') if d)
        rpath = dirs('RPATH')
        runpath = dirs('RUNPATH')
        search = inherited + (runpath or rpath)
        if any(not d.is_absolute() or '$' in str(d) for d in search):
            raise ValueError(f'cannot statically resolve loader search path for {real}: {search}')
        for name in re.findall(r'\(NEEDED\).*?\[([^\]]+)\]', meta):
            dependency = next((d / name for d in search if (d / name).is_file()), cache.get(name))
            if dependency is None:
                raise ValueError(f'unresolved host ELF dependency {name} of {real}')
            todo.append((dependency, inherited + tuple(d for d in rpath if d not in inherited) if not runpath else inherited))


def main():
    if OUT.resolve(strict=True) != OUT or not OUT.is_dir():
        raise ValueError('noncanonical seal output root')
    if digest(BINARY) != T031_ELF or digest(FIXTURE / 'manifest.json') != T030_FIXTURE:
        raise ValueError('T031 physical ELF or T030 fixture manifest drift')
    prior = {}
    for line in GATE_SEAL.read_text().splitlines():
        sha, path = line.split('  ', 1)
        p = Path(path)
        if p.is_relative_to(TT) or not p.is_relative_to(LAB):
            prior[p] = sha  # Reuse the successful gate campaign's external pins.
    fixtures = ['gate.bfp2', 'up.bfp2', 'down.bfp2', 'input-r1.bf16',
                *(f'{stage}-packed-r1.bf16' for stage in ('gate', 'up', 'hidden', 'output'))]
    entries = json.loads((FIXTURE / 'manifest.json').read_text())['files']
    for name in fixtures:
        file = FIXTURE / name
        if file.stat().st_size != entries[name]['bytes'] or digest(file) != entries[name]['sha256']:
            raise ValueError(f'T030 fixture drift: {name}')
    paths = {BINARY, GATE_SEAL, FIXTURE / 'manifest.json', *(FIXTURE / f for f in fixtures),
             LAB / '.scratch/expert-host/binaries.sha256', LAB / '.scratch/expert-host/pins.inc',
             LAB / '.scratch/T028/recovery.json', LAB / '.scratch/T010/tmpfile-host-repro.py',
             Path('/etc/ld.so.cache'), Path('/etc/nsswitch.conf'), Path('/usr/bin/sh'),
             Path('/usr/bin/readelf'), Path('/usr/bin/ldconfig'), Path('/usr/bin/env')}
    paths.update(LAB / 'scripts' / name for name in ('run_expert_smoke.sh', 'check_expert_smoke_mount.sh',
                 'expert_smoke_launch.py', 'generate_expert_smoke_seal.py', 'test_expert_smoke_launch.py',
                 'gate_bench_launch.py', 'gate_health_t028.py', 'gate_reconnect_t027.py', 'gate_policy_t026.py'))
    paths.update(tree(LAB / 'probes/expert_host', {'__pycache__'}))
    python = list(tree(Path('/usr/lib/python3.14'), {'site-packages'}))
    paths.update(python)
    sdk = set(tree(SFPI))
    for folder in ('runtime/hw', 'runtime/sfpi/include', 'tt_metal/hw', 'tt_metal/tt-llk', 'tt_metal/llrt',
                   'tt_metal/core_descriptors', 'tt_metal/soc_descriptors', 'tt_metal/hostdevcommon', 'tt_metal/api',
                   'tt_metal/impl/dispatch', 'tt_metal/jit_build', 'ttnn/cpp'):
        paths.update(tree(TT / folder))
    paths.update(sdk)
    paths.update(prior)
    imported_extensions = {Path(m.__file__) for m in tuple(sys.modules.values())
                           if (getattr(m, '__file__', None) or '').endswith('.so')}
    roots = {BINARY, Path('/usr/bin/sh'), Path('/usr/bin/env'), *(p for p in prior if p.parent == Path('/usr/bin')),
             *imported_extensions, *(p for p in sdk if x86_elf(p))}
    paths.update(dynamic_closure(roots))
    # Keep system credentials, current /dev,/sys and journal records out of the static seal.
    lines = []
    for path in sorted(paths):
        sha = digest(path)
        if path in prior and sha != prior[path]:
            raise ValueError(f'prior gate SDK/host dependency drift: {path}')
        if '\n' in str(path) or '\\' in str(path):
            raise ValueError(f'unexpected dependency filename: {path}')
        lines.append(f'{sha}  {path}\n')
    manifest = OUT / 'launch.sha256'
    with manifest.open('x') as stream:
        stream.writelines(lines)
    print(f'{len(lines)} dependency hashes; {digest(manifest)}  {manifest}')


if __name__ == '__main__':
    main()
