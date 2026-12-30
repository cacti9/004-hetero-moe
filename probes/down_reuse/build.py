"""Offline host shared-library link check and five unlinked device objects. Never load them."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
OUT = LAB/'.scratch/T121'
sys.path.insert(0,str(HERE.parent/'gate_overlap'))
import cross_compile as base
TT = base.cross.TT
BUILD = TT/'build-arch'
PIN = 'cbd2992f8c73d2f440aa67626cb841eb1510b814'


def kernels():
    base.SRC = HERE/'kernels'
    base.cross.OUT = out = OUT/'kernel_objects'

    def native(role):
        s = base.captured(role)
        if s.count('512,320,') != 2 or s.count('5,15,') < 3:
            raise ValueError('unexpected archived layout')
        return s.replace('512,320,','512,1088,').replace('5,15,','5,6,')

    base.data('writer','brisc',0,'2,512',out/'writer',native('writer'))
    base.data('reader','ncrisc',1,'2,512,2,1088',out/'reader',native('reader'))
    d = out/'compute'
    d.mkdir(parents=True,exist_ok=True)
    (d/'chlkc_descriptors.h').write_text(native('compute'))
    (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
    for cpu, stage in enumerate(('UNPACK','MATH','PACK')):
        wrapper = d/f'chlkc_{stage.lower()}.cpp'
        file = base.SRC/'compute.cpp'
        wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{file}"\n')
        base.cross.compile_obj(d,f'trisc{cpu}.o','trisck.cc',['-mcpu=tt-bh-tensix',f'-DPROCESSOR_INDEX={cpu}',
            f'-DCOMPILE_FOR_TRISC={cpu}',f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',f'-DCHLKC_KERNEL_PATH="{wrapper}"'])


def host():
    db = json.loads((BUILD/'compile_commands.json').read_text())
    cmd = shlex.split(next(x['command'] for x in db if x['file'].endswith('/matmul_single_core.cpp')))
    flags = []
    it = iter(cmd[1:])
    for arg in it:
        if arg in ('-D','-I','-isystem'):
            flags.extend((arg,next(it)))
        elif arg.startswith(('-D','-I')):
            flags.append(arg)
    libs = [BUILD/p for p in ('tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib')]
    command = [cmd[0],*flags,'-std=c++20','-O2','-fPIC','-shared','-Wl,-z,defs',
               HERE/'factory.cpp','-o',OUT/'factory.so',*[f'-L{p}' for p in libs],
               '-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-pthread','-lcrypto']
    print(shlex.join(map(str,command)),flush=True)
    subprocess.run(command,cwd=OUT,check=True)


if __name__ == '__main__':
    if OUT.resolve()!=OUT or subprocess.check_output(['git','--no-optional-locks','-C',TT,'rev-parse','HEAD'],text=True).strip()!=PIN:
        sys.exit('unexpected checkout or output directory')
    OUT.mkdir(parents=True,exist_ok=True)
    kernels()
    for cpu in (1,2):
        with (OUT/f'trisc{cpu}.txt').open('w') as log:
            subprocess.run([TT/'runtime/sfpi/compiler/bin/riscv-tt-elf-objdump','-drC',
                            OUT/f'kernel_objects/compute/trisc{cpu}.o'],check=True,stdout=log)
    host()
    print('PASS factory.so link; not executed')
