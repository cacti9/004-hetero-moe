#!/usr/bin/env python3
"""Exclusive T104 seal extending T087 with both expert arms and supervisor."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal_gate_overlap import LAB, base, emit, need, parse

OUT=LAB/'.scratch/T104'
PREV=LAB/'.scratch/T087/launch.sha256'
SHA='1b499d2a4f3e70497ab55c51efe15fe275c97f40165124062883cc8afbf5f58b'


def main():
    manifest=OUT/'launch.sha256'
    inputs=OUT/'case-inputs.sha256'
    need(OUT.resolve()==OUT and not any(p.exists() or p.is_symlink() for p in (manifest,inputs)),'sealed or noncanonical scratch')
    need(base.digest(PREV)==SHA,'T087 manifest changed')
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
    for directory,count in ((LAB/'probes/expert_host/kernels',5),(LAB/'probes/expert_bfp8/kernels',9),(OUT/'fixture',23)):
        paths=list(directory.iterdir())
        need(len(paths)==count and all(p.is_file() and not p.is_symlink() for p in paths),'unexpected case inputs')
        for p in paths:
            case[p]=add(p)
    pins=OUT/'pins.inc'
    need(add(pins)=='7b74076f59833691766c4b7ddbe71076741f3b98ef6663372479752d05050343','T104 pins changed')
    need(pins.read_text().splitlines()==['{"%s", %d, "%s"},'%(p.name,p.stat().st_size,case[p])
         for p in sorted((OUT/'fixture').iterdir())+sorted((LAB/'probes/expert_host/kernels').iterdir())],'pins vs case mismatch')
    binary=OUT/'expert_bfp8_physical'
    need(binary.is_file() and not binary.is_symlink() and base.x86_elf(binary),'bad ELF')
    case[binary]=add(binary)
    need(len(case)==38,'wrong case input count')
    for item in (*base.dynamic_closure({binary,OUT/'expert_bfp8_offline'}), *base.tree(LAB/'probes/expert_bfp8',{'__pycache__'}),
                 *sorted((LAB/'scripts').glob('*expert_bfp8*'))):
        add(item)
    tt=LAB.parent.parent/'FROM-GITHUB/tenstorrent/tt-metal'
    for p in [OUT/'convert.so',OUT/'fixture.log',LAB/'probes/ista_precision/convert.cpp',
              LAB/'probes/ista_qb2/run.py',LAB/'probes/ista_qb2/formats.py',
              LAB/'.scratch/T003/basalt/include/basalt/ggml/ggml_common.h',
              tt/'tt_metal/impl/data_format/bfp_simd.hpp',tt/'tt_metal/impl/data_format/bfp_tile_encode.hpp',
              *(LAB/'.scratch/T049'/n for n in ('header','meta','experts.layout')),
              *(OUT/'kernel_objects').rglob('*.o')]:
        add(p)
    emit(inputs,case)
    add(inputs)
    emit(manifest,deps)
    print(f'{len(deps)} sealed paths; {len(case)} case inputs; launch.sha256 digest {base.digest(manifest)}')


if __name__=='__main__':
    main()
