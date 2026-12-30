#!/usr/bin/env python3
"""Exclusive T074 seal extending T069 with both expert arms and supervisor."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal_gate_overlap import LAB, base, emit, need, parse

OUT=LAB/'.scratch/T074'
PREV=LAB/'.scratch/T069/launch.sha256'
SHA='1169cb9b394732f7ccb3f16f73a448fdc4bbc3be69d57119320dd454a2455db7'


def main():
    manifest=OUT/'launch.sha256'
    inputs=OUT/'case-inputs.sha256'
    need(OUT.resolve()==OUT and not any(p.exists() or p.is_symlink() for p in (manifest,inputs)),'sealed or noncanonical scratch')
    need(base.digest(PREV)==SHA,'T069 manifest changed')
    deps={PREV:SHA}
    for p,digest in parse(PREV):
        need(p.is_absolute() and p not in deps and base.digest(p)==digest,f'changed baseline: {p}')
        deps[p]=digest
    def add(p):
        digest=base.digest(p)
        need(deps.get(p,digest)==digest,f'changed dependency {p}')
        deps[p]=digest
        return digest
    case={}
    for p in base.tree(LAB/'probes/expert_m8/kernels'):
        case[p]=add(p)
    need(len(case)==9,'wrong M8 kernel count')
    for p in base.tree(LAB/'probes/expert_host/kernels'):
        case[p]=deps[p]
    names=['gate.bfp2','up.bfp2','down.bfp2']
    for rows in (1,8,2,4):
        names.extend(f'{name}-r{rows}.bf16' for name in ('input','gate-packed','up-packed','hidden-packed','output-packed'))
    for name in names:
        p=base.FIXTURE/name
        case[p]=deps[p]
    binary=OUT/'expert_m8_physical'
    need(binary.is_file() and not binary.is_symlink() and base.x86_elf(binary),'bad ELF')
    case[binary]=add(binary)
    need(len(case)==38,'wrong case input count')
    for item in (*base.dynamic_closure({binary,OUT/'expert_m8_offline'}), *base.tree(LAB/'probes/expert_m8',{'__pycache__'}),
                 *sorted((LAB/'scripts').glob('*expert_m8*')), *sorted((OUT/'kernel_objects').rglob('*.o'))):
        add(item)
    for rel in ['reader/ncrisck.o']+[f'kt160/trisc{i}.o' for i in range(3)]:
        add(LAB/'.scratch/T069/kernel_objects/g8d8'/rel)
    bench=LAB/'.scratch/expert-bench-launch/authorized-benchmark'
    for rows in (1,8,2,4):
        add(bench/f'r{rows}/device.log')
    for root,kinds in [(bench/'r1',('activation_reader','activation_compute','compute')),
                       (LAB/'.scratch/T069/authorized-gate-overlap/k5120-r1',('compute_g8d8',))]:
        for role in kinds:
            for p in (root/'cache/tt-metal').glob(f'*/kernels/{role}/*/chlkc_descriptors.h'):
                add(p)
    emit(inputs,case)
    add(inputs)
    emit(manifest,deps)
    print(f'{len(deps)} sealed paths; {len(case)} case inputs; launch.sha256 digest {base.digest(manifest)}')


if __name__=='__main__':
    main()
