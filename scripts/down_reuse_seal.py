#!/usr/bin/env python3
"""Exclusive T140 seal. Only synthetic data are inputs; static ELF closure, no ldd."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal_gate_overlap import LAB,base,parse,emit,need
sys.path.insert(0,str(LAB/'probes/down_launch'))
import build

PREV=LAB/'.scratch/T104/launch.sha256'
SHA='ddf86b8163dcca8a4e11314183390ac3dd2ad0e1813ba1db5b077631fc964dc8'
OUT=build.OUT


def main():
    manifest=OUT/'launch.sha256'
    inputs=OUT/'case-inputs.sha256'
    need(OUT.resolve()==OUT and not any(p.exists() or p.is_symlink() for p in (manifest,inputs)), 'sealed or noncanonical')
    need(base.digest(PREV)==SHA,'unexpected T104 manifest')
    deps={PREV:SHA}
    # Retain expected digests via PREV; unrelated old fixture payloads and
    # model metadata are NOT inputs and must not be opened in this probe.
    inactive=0
    for p,digest in parse(PREV):
        if p.is_relative_to(LAB/'.scratch') and (p.suffix in ('.bf16','.bfp2','.bfp8','.f32') or
                'T049' in p.parts or p.name in ('fixture.log','manifest.json')):
            inactive+=1
            continue
        need(p.is_absolute() and p not in deps and base.digest(p)==digest,f'changed T104 dependency: {p}')
        deps[p]=digest
    need(inactive==74,'historical fixture set changed')
    def add(p):
        digest=base.digest(p)
        need(deps.get(p,digest)==digest,f'changed dependency {p}')
        deps[p]=digest
        return digest
    case=build.pins()
    need((OUT/'pins.inc').read_text()==build.include(case),'pin mismatch')
    binary=build.BIN
    need(binary.is_file() and binary.resolve()==binary and base.x86_elf(binary),'missing physical ELF')
    case[binary]=add(binary)
    need(len(case)==13,'wrong case inputs')
    for p,digest in case.items():need(add(p)==digest,'case changed')
    for p in (*base.dynamic_closure({binary}),*sorted((LAB/'scripts').glob('*down_reuse*')),
              *base.tree(LAB/'probes/down_launch',{'__pycache__'}),*base.tree(LAB/'probes/down_handoff',{'__pycache__'}),
              *base.tree(LAB/'probes/down_reuse',{'__pycache__'}),OUT/'pins.inc',OUT/'build.log',OUT/'tests.log',
              LAB/'.scratch/T121/fixture.sha256',LAB/'.scratch/T136/build.log',LAB/'.scratch/T136/down_handoff.log',
              LAB/'.scratch/T136/trisc1.txt',LAB/'.scratch/T136/trisc2.txt',
              *(LAB/'.scratch/T136/kernel_objects').glob('*/chlkc_descriptors.h'),
              *(LAB/'.scratch/T136/kernel_objects').glob('*/*.o')):
        add(p)
    for role in ('compute','reader','writer'):
        desc=LAB/f'.scratch/T136/kernel_objects/{role}/chlkc_descriptors.h'
        expected=('0540f2eaf56f665222f810dfaeaf5fb661ea70ccc9b436c3bca36f15d3c655dc' if role=='compute' else
                  'dac9ad54f29d0e0d6c7e81e01dabe0155db98a952a7939c8d2a3eda93c119584')
        need(deps[desc]==expected,'wrong reference descriptor')
    emit(inputs,case);add(inputs);emit(manifest,deps)
    print(f'{len(deps)} paths; {len(case)} namespace inputs; binary {deps[binary]}; launch.sha256 {base.digest(manifest)}')

if __name__=='__main__':main()
