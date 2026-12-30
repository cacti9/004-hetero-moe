#!/usr/bin/env python3
"""Compile unlinked T069 kernel objects and compare their code sections."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess

LAB = Path(__file__).resolve().parents[2]
SRC = LAB/'probes/gate_overlap/kernels'
OUT = LAB/'.scratch/T069/kernel_objects'
CAP = LAB/'.scratch/T063/authorized-gate-reader/k5120-r1'
spec = importlib.util.spec_from_file_location('t059_cross', LAB/'probes/gate_m8/cross_compile.py')
cross = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cross)
cross.OUT = OUT
ARMS = ('g4d4','g4d8','g8d8')


def captured(role):
    from hashlib import sha256
    inv = json.loads((CAP/'jit-audit.json').read_text())['jit_sha256']
    hits = []
    for p in sorted((CAP/'cache/tt-metal').glob(f'*/kernels/{role}/*/chlkc_descriptors.h')):
        data = p.read_bytes()
        if sha256(data).hexdigest() != inv[str(p.relative_to(CAP))]:
            raise ValueError(f'archived T068 descriptor changed: {p}')
        text = data.decode()
        sizes = cross.values(re.search(r'unpack_tile_size\[64\] = \{([^}]+)\}', text)[1])
        if [sizes[i] for i in (0,1,16)] == [512,320,512]:
            hits.append((p,text))
    if not hits or len({s for _,s in hits}) != 1 or len(hits) != (1 if role == 'writer' else 3):
        raise ValueError(f'expected uniform audited T068 M8 descriptors for {role}')
    print(f'{role} base descriptor: {hits[0][0]}', flush=True)
    return hits[0][1]


def data(role, risc, cpu, ctas, d, desc):
    d.mkdir(parents=True, exist_ok=True)
    (d/'chlkc_descriptors.h').write_text(desc)
    (d/'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{SRC/(role+".cpp")}"\n')
    cross.compile_obj(d, risc+'k.o', risc+'k.cc', ['-mcpu=tt-bh','-fno-tree-loop-distribute-patterns',
        f'-DPROCESSOR_INDEX={cpu}',f'-DCOMPILE_FOR_{risc.upper()}',f'-DNOC_INDEX={cpu}',f'-DKERNEL_COMPILE_TIME_ARGS={ctas}'])


def code(path):
    """Compare bytes of .text with objdump; never write to the reference objects."""
    objdump = cross.TT/'runtime/sfpi/compiler/bin/riscv-tt-elf-objdump'
    s = subprocess.check_output([objdump,'-s','-j','.text',path],text=True)
    words = []
    for line in s.splitlines():
        m = re.match(r'^ +[0-9a-f]+ +((?:[0-9a-f]{8} ){0,3}[0-9a-f]{2,8})(?:  |$)', line)
        if m:
            words.append(bytes.fromhex(m[1]))
    if not words:
        raise ValueError(f'missing code bytes: {path}')
    return b''.join(words)


def main():
    reader, writer, compute = map(captured, ('reader','writer','compute'))
    data('writer','brisc',0,'2,512',OUT/'writer',writer)
    for arm, name in enumerate(ARMS):
        data(f'reader_{name}','ncrisc',1,f'2,512,2,320,{arm}',OUT/name/'reader',reader)
        for kt in (16,160):
            d=OUT/name/f'kt{kt}'
            d.mkdir(parents=True,exist_ok=True)
            (d/'chlkc_descriptors.h').write_text(compute)
            (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
            for cpu, stage in enumerate(('UNPACK','MATH','PACK')):
                wrapper=d/f'chlkc_{stage.lower()}.cpp'
                file=SRC/f'compute_{name}.cpp'
                wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{file}"\n')
                cross.compile_obj(d, f'trisc{cpu}.o','trisck.cc',['-mcpu=tt-bh-tensix', f'-DPROCESSOR_INDEX={cpu}',
                    f'-DCOMPILE_FOR_TRISC={cpu}', f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',
                    f'-DKERNEL_COMPILE_TIME_ARGS={kt},{arm}',f'-DCHLKC_KERNEL_PATH="{wrapper}"'])
    rels = ['reader/ncrisck.o'] + [f'kt160/trisc{cpu}.o' for cpu in range(3)]
    old = LAB/'.scratch/T063/kernel_objects/arm2'
    for rel in rels:
        baseline, dbl, g8 = (code(OUT/name/rel) for name in ARMS)
        if baseline != code(old/rel) or baseline != dbl:
            raise ValueError(f'code control differs in .text: {rel}')
        print(f'{rel}: T063 group4 == g4d4 == g4d8 code ({len(baseline)} B); g8d8 {"equal" if g8==baseline else "different"}',flush=True)
    for kt in (16,160):
        if code(OUT/f'g4d4/kt{kt}/trisc0.o')==code(OUT/f'g8d8/kt{kt}/trisc0.o'):
            raise ValueError('group8 unpack not differentiated at instruction level')
    print('22 unlinked Blackhole objects; matched depth-only controls and group8 unpack distinction',flush=True)


if __name__ == '__main__':
    main()
