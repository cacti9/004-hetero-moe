#!/usr/bin/env python3
"""Exclusive T087 seal extending T086 with both expert arms and supervisor."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal_gate_overlap import LAB, base, emit, need, parse

OUT=LAB/'.scratch/T087'
PREV=LAB/'.scratch/T086/launch.sha256'
SHA='a9eb8d4c7a87a5ac0263423aa2554c935e0e40e665503534958c9ddc4444897d'


def main():
    manifest=OUT/'launch.sha256'
    inputs=OUT/'case-inputs.sha256'
    need(OUT.resolve()==OUT and not any(p.exists() or p.is_symlink() for p in (manifest,inputs)),'sealed or noncanonical scratch')
    need(base.digest(PREV)==SHA,'T086 manifest changed')
    deps={PREV:SHA}
    for p,digest in parse(PREV):
        need(p.is_absolute() and p not in deps and base.digest(p)==digest,f'changed baseline: {p}')
        deps[p]=digest
    def add(p):
        digest=base.digest(p)
        need(deps.get(p,digest)==digest,f'changed dependency {p}')
        deps[p]=digest
        return digest
    case={p:sha for p,sha in parse(LAB/'.scratch/T074/case-inputs.sha256') if p.name!='expert_m8_physical'}
    need(len(case)==37 and all(deps[p]==sha for p,sha in case.items()),'wrong inherited namespace inputs')
    binary=OUT/'expert_staged_physical'
    need(binary.is_file() and not binary.is_symlink() and base.x86_elf(binary),'bad ELF')
    case[binary]=add(binary)
    need(len(case)==38,'wrong case input count')
    for item in (*base.dynamic_closure({binary,OUT/'expert_staged_offline'}), *base.tree(LAB/'probes/expert_staged',{'__pycache__'}),
                 *sorted((LAB/'scripts').glob('*expert_staged*'))):
        add(item)
    bench=LAB/'.scratch/T086/authorized-expert-m8'
    for rows in (1,8,2,4):
        add(bench/f'r{rows}/device.log')
    for p in sorted((bench/'r1').glob('*-m8-*.bf16')):
        add(p)
    for role in ('activation_compute','compute_g8d8','reader_g8d8','writer8','bridge_reader','bridge_writer'):
        for p in base.tree(next((bench/'r1/cache/tt-metal').glob(f'*/kernels/{role}'))):
            add(p)
    emit(inputs,case)
    add(inputs)
    emit(manifest,deps)
    print(f'{len(deps)} sealed paths; {len(case)} case inputs; launch.sha256 digest {base.digest(manifest)}')


if __name__=='__main__':
    main()
