"""Compile only, pinned T074 descriptor + modeled c_2 FP32 direct-unpack."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

src = Path(__file__).resolve().parent
lab = src.parents[1]
sys.path.insert(0, str(lab/'probes/gate_m8'))
import cross_compile as cc

cc.OUT = lab/'.scratch/T108'
cc.OUT.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR'] = str(cc.OUT)
assert subprocess.check_output(['git','-C',cc.TT,'rev-parse','HEAD'],text=True).strip() == 'cbd2992f8c73d2f440aa67626cb841eb1510b814'
base = (lab/'.scratch/T074/kernel_objects/kt72/chlkc_descriptors.h').read_bytes()
assert hashlib.sha256(base).hexdigest() == '2225b45cfbc7f52d50ba1eee175696ba708a4573d861c3520c5f2614a9246d15'

def side(m):
    v = cc.values(m[3])
    assert len(v) == 64
    if m[2].endswith('_format'):
        assert v[2] == 255
        v[2] = 0
    elif m[2].endswith('_tile_size'):
        v[2] = 4096
    else:
        v[2] = v[1] # same geometry as B
    return m[1] + ','.join(map(str,v)) + m[4]

desc = cc.ARRAY.sub(side, base.decode())
for kt in (160,72):
    for rows in (8,1):
        d = cc.OUT/f'kt{kt}r{rows}'
        d.mkdir(exist_ok=True)
        (d/'chlkc_descriptors.h').write_text(desc)
        (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
        for cpu,stage in enumerate(('UNPACK','MATH','PACK')):
            wrapper = d/f'chlkc_{stage.lower()}.cpp'
            wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{src}/compute.cpp"\n')
            obj = f'trisc{cpu}.o'
            cc.compile_obj(d,obj,'trisck.cc',['-mcpu=tt-bh-tensix',f'-DPROCESSOR_INDEX={cpu}',
                f'-DCOMPILE_FOR_TRISC={cpu}',f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',
                f'-DKERNEL_COMPILE_TIME_ARGS={kt},{rows}',f'-DCHLKC_KERNEL_PATH="{wrapper}"'])
            with (d/f'trisc{cpu}.asm').open('w') as f:
                subprocess.run([cc.CC.with_name('riscv-tt-elf-objdump'),'-drC',d/obj],stdout=f,check=True)
            subprocess.run([cc.CC.with_name('riscv-tt-elf-size'),d/obj],check=True)
