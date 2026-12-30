#!/usr/bin/env python3
"""Create an exclusive T069 manifest extending the frozen T063/T068 successful seal."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_expert_smoke_seal as base

LAB = base.LAB
OUT = LAB / '.scratch/T069'
T022 = LAB / '.scratch/T022'
T059 = LAB / '.scratch/T059'
PRIOR = {
    LAB / '.scratch/T063/launch.sha256': '8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0',
}
PIN_NOTES = {
    T022 / 'manifest.json': 'e5984b3ef08dc168d0bc7c921deb11b86fb7ed9145c8ed455a14031639dc119e',
    T059 / 'build-inputs-and-objects.sha256': '87997855c10d1ca721979485df8ef6093809704982d286f3f1648cc6afa5c37e',
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def parse(log):
    for line in log.read_text().splitlines():
        digest, name = line.split('  ', 1)
        need(re.fullmatch('[0-9a-f]{64}', digest) and '\n' not in name, 'invalid baseline record')
        yield Path(name), digest


def emit(path, records):
    with path.open('x') as file:
        for p, digest in sorted(records.items()):
            file.write(f'{digest}  {p}\n')


def main():
    need(OUT.resolve() == OUT and not (OUT/'launch.sha256').exists() and not (OUT/'case-inputs.sha256').exists(),
         'noncanonical scratch or existing seal (never overwrite)')
    deps = dict(PRIOR)
    deps.update(PIN_NOTES)
    for path, sha in deps.items():
        need(base.digest(path) == sha, f'pinned provenance changed: {path}')
    for path in PRIOR:
        for item, sha in parse(path):
            need(item.is_absolute() and deps.get(item, sha) == sha, f'conflicting baseline: {item}')
            deps[item] = sha
    for item in sorted(deps):
        need(base.digest(item) == deps[item], f'changed frozen dependency: {item}')
    sources = set(base.tree(LAB / 'probes/gate_m8', {'__pycache__'}))
    frozen_sources = {p: sha for p, sha in parse(T059 / 'build-inputs-and-objects.sha256') if p in sources}
    need(sources == set(frozen_sources), 'T059 source set changed')
    for path, sha in frozen_sources.items():
        need(base.digest(path) == sha, f'T059 source changed: {path}')
        deps[path] = sha

    case = {p: base.digest(p) for p in base.tree(LAB/'probes/gate_overlap/kernels')}
    need(len(case) == 10, 'wrong T069 kernel/header count')
    cap = LAB/'.scratch/T063/authorized-gate-reader/k5120-r1/cache/tt-metal'
    for rel in ('reader/ncrisck.o','kt160/trisc0.o','kt160/trisc1.o','kt160/trisc2.o'):
        ref = LAB/'.scratch/T063/kernel_objects/arm2'/rel
        deps[ref] = base.digest(ref)
    audit = LAB/'.scratch/T063/authorized-gate-reader/k5120-r1/jit-audit.json'
    deps[audit] = base.digest(audit)
    for name in ('compute','reader','writer'):
        for p in sorted(cap.glob(f'*/kernels/{name}/*/chlkc_descriptors.h')):
            deps[p] = base.digest(p)
    table = json.loads((T022/'manifest.json').read_text())['files']
    names = ['gate.bfp2'] + [s for rows in (1,8) for s in (f'input-r{rows}.bf16', f'oracle-packed-r{rows}.f32')]
    for name in names:
        p = T022 / name
        digest = base.digest(p)
        need(p.stat().st_size == table[name]['bytes'] and digest == table[name]['sha256'], f'fixture changed: {name}')
        case[p] = digest
    binary = OUT / 'gate_overlap_physical'
    need(binary.is_file() and not binary.is_symlink() and base.x86_elf(binary), 'missing physical host ELF')
    case[binary] = base.digest(binary)
    deps.update(case)
    for item in (*base.dynamic_closure({binary, OUT/'gate_overlap_offline'}), *base.tree(LAB/'probes/gate_overlap', {'__pycache__'}),
                 *sorted((LAB/'scripts').glob('*gate_overlap*')), LAB/'probes/expert_host/lifecycle.hpp'):
        digest = base.digest(item)
        need(deps.get(item, digest) == digest, f'changed dependency: {item}')
        deps[item] = digest
    case_manifest = OUT / 'case-inputs.sha256'
    emit(case_manifest, case)
    deps[case_manifest] = base.digest(case_manifest)
    manifest = OUT / 'launch.sha256'
    emit(manifest, deps)
    print(f'{len(deps)} sealed paths; {len(case)} case inputs; launch.sha256 digest {base.digest(manifest)}')


if __name__ == '__main__':
    main()
