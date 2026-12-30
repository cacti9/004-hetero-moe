"""Build the changed Blackhole kernels offline; preserve the T069 g8d8 code control."""
import hashlib
from pathlib import Path
import sys

LAB=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(LAB/'probes/gate_overlap'))
import cross_compile as base

OUT=LAB/'.scratch/T074/kernel_objects'
base.SRC=LAB/'probes/expert_m8/kernels'
base.cross.OUT=OUT


def main():
    reader,writer,compute=map(base.captured,('reader','writer','compute'))
    activation,=(LAB/'.scratch/expert-bench-launch/authorized-benchmark/r1/cache/tt-metal').glob(
        '*/kernels/activation_reader/*/chlkc_descriptors.h')
    desc=activation.read_bytes()
    if hashlib.sha256(desc).hexdigest()!='20e330f04fd054cdaf5b6527b823824a759dd60c164114b8aee858214a2d2402':
        raise ValueError('T039 dataflow descriptor changed')
    base.data('bridge_reader','ncrisc',1,'2,512,2,512',OUT/'bridge_reader',desc.decode())
    base.data('bridge_writer','brisc',0,'2,512',OUT/'bridge_writer',desc.decode())
    base.data('writer8','brisc',0,'2,512',OUT/'writer',writer)
    base.data('reader_g8d8','ncrisc',1,'2,512,2,320,2',OUT/'reader',reader)
    for kt in (72,160):
        d=OUT/f'kt{kt}'
        d.mkdir(parents=True,exist_ok=True)
        (d/'chlkc_descriptors.h').write_text(compute)
        (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
        for cpu,stage in enumerate(('UNPACK','MATH','PACK')):
            wrapper=d/f'chlkc_{stage.lower()}.cpp'
            file=base.SRC/'compute_g8d8.cpp'
            wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{file}"\n')
            base.cross.compile_obj(d,f'trisc{cpu}.o','trisck.cc',['-mcpu=tt-bh-tensix',f'-DPROCESSOR_INDEX={cpu}',
                f'-DCOMPILE_FOR_TRISC={cpu}', f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',
                f'-DKERNEL_COMPILE_TIME_ARGS={kt},2',f'-DCHLKC_KERNEL_PATH="{wrapper}"'])
    for rel in ['reader/ncrisck.o']+[f'kt160/trisc{i}.o' for i in range(3)]:
        if base.code(OUT/rel)!=base.code(LAB/'.scratch/T069/kernel_objects/g8d8'/rel):
            raise ValueError(f'T069 .text mismatch {rel}')
    print('10 relocatables; reader and K5120 TRISCs match T069 g8d8 .text')


if __name__=='__main__':
    main()
