#!/usr/bin/env python3
"""Build unlinked variants against the actual frozen T061 M8 descriptors."""
import importlib.util
from pathlib import Path
import re

LAB = Path(__file__).resolve().parents[2]
SRC = LAB/'probes/gate_reader/kernels'
OUT = LAB/'.scratch/T063/kernel_objects'
CAP = LAB/'.scratch/T061/authorized-gate-m8/k5120-r1/cache/tt-metal'
spec = importlib.util.spec_from_file_location('t059_cross', LAB/'probes/gate_m8/cross_compile.py')
cross = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cross)
cross.OUT = OUT


def captured(role):
    matched = []
    for p in sorted(CAP.glob(f'*/kernels/{role}/*/chlkc_descriptors.h')):
        s = p.read_text()
        sizes = cross.values(re.search(r'unpack_tile_size\[64\] = \{([^}]+)\}', s)[1])
        if [sizes[i] for i in (0,1,16)] == [512,320,512]:
            matched.append((p,s))
    if len(matched) != 1:
        raise ValueError(f'expected one actual T061 M8 {role} descriptor')
    print(f'{role} base descriptor: {matched[0][0]}', flush=True)
    return matched[0][1]


def data(role, risc, cpu, ctas, d, desc):
    d.mkdir(parents=True, exist_ok=True)
    (d/'chlkc_descriptors.h').write_text(desc)
    (d/'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{SRC/(role+".cpp")}"\n')
    cross.compile_obj(d, risc+'k.o', risc+'k.cc', ['-mcpu=tt-bh','-fno-tree-loop-distribute-patterns',
        f'-DPROCESSOR_INDEX={cpu}',f'-DCOMPILE_FOR_{risc.upper()}',f'-DNOC_INDEX={cpu}',f'-DKERNEL_COMPILE_TIME_ARGS={ctas}'])


def main():
    reader, writer, compute = map(captured, ('reader','writer','compute'))
    data('writer','brisc',0,'2,512',OUT/'writer',writer)
    for arm in (0,1,2):
        data('reader','ncrisc',1,f'2,512,2,320,{arm}',OUT/f'arm{arm}/reader',reader)
        for kt in (8,160):
            d = OUT/f'arm{arm}/kt{kt}'
            d.mkdir(parents=True,exist_ok=True)
            (d/'chlkc_descriptors.h').write_text(compute)
            (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
            for cpu, stage in enumerate(('UNPACK','MATH','PACK')):
                wrapper=d/f'chlkc_{stage.lower()}.cpp'
                wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{SRC/"compute.cpp"}"\n')
                cross.compile_obj(d, f'trisc{cpu}.o','trisck.cc',['-mcpu=tt-bh-tensix', f'-DPROCESSOR_INDEX={cpu}',
                    f'-DCOMPILE_FOR_TRISC={cpu}', f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',
                    f'-DKERNEL_COMPILE_TIME_ARGS={kt},{arm}',f'-DCHLKC_KERNEL_PATH="{wrapper}"'])
    print('22 unlinked Blackhole objects built against archived T061 M8 geometry',flush=True)


if __name__ == '__main__':
    main()
