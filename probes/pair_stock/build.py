"""Link the factory only. Cross-compile using archived T104 descriptors, no JIT."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

src=Path(__file__).resolve().parent
lab=src.parents[1]
out=lab/'.scratch/T134'
sys.path.insert(0,str(src.parent/'gate_overlap'))
import cross_compile as base


def host():
    tt=base.cross.TT
    pin=subprocess.check_output(['git','--no-optional-locks','-C',tt,'rev-parse','HEAD'],text=True).strip()
    if pin!='cbd2992f8c73d2f440aa67626cb841eb1510b814': raise ValueError('checkout')
    build=tt/'build-arch'
    db=json.loads((build/'compile_commands.json').read_text())
    cmd=shlex.split(next(x['command'] for x in db if x['file'].endswith('/matmul_single_core.cpp')))
    flags=[]
    args=iter(cmd[1:])
    for arg in args:
        if arg in ('-D','-I','-isystem'): flags.extend((arg,next(args)))
        elif arg.startswith(('-D','-I')): flags.append(arg)
    libs=['-L'+str(build/d) for d in ['tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib']]
    subprocess.run([cmd[0],*flags,'-std=c++20','-O2','-Wall','-Wextra','-Wno-unused-parameter',
                    '-Wno-missing-field-initializers','-shared','-fPIC','-Wl,-z,defs',src/'factory.cpp',
                    '-o',out/'factory.so',*libs,'-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-pthread','-lcrypto'],
                   cwd=out,check=True)
    print('Linked factory.so',pin,flush=True)


def kernels():
    cap=lab/'.scratch/T104/authorized-expert-bfp8/r1'
    audit=json.loads((cap/'jit-audit.json').read_text())
    def descriptor(role):
        texts=set()
        for variant in audit['variants'][role]:
            path=variant+'/chlkc_descriptors.h'
            raw=(cap/path).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=audit['jit_sha256'][path]: raise ValueError(role)
            texts.add(raw.decode())
        text,=texts
        return text
    base.SRC=src.parent/'expert_bfp8/kernels'
    base.cross.OUT=out/'obj'
    for role,ctas in [('reader_g8d8','2,512,2,1088,2'),('writer8','2,512'),
                      ('bridge_reader','2,512,2,512'),('bridge_writer','2,512')]:
        cpu=int('reader' in role)
        base.data(role,'ncrisc' if cpu else 'brisc',cpu,ctas,base.cross.OUT/role,descriptor(role))
    for kt in (72,160,0):
        role='compute_g8d8' if kt else 'activation_compute'
        file=(base.SRC if kt else src.parent/'expert_host/kernels')/(role+'.cpp')
        text=descriptor(role)
        if 'DST_ACCUM_MODE = true;' not in text or 'static_cast<ckernel::MathFidelity>(4)' not in text:
            raise ValueError('DST or fidelity')
        d=base.cross.OUT/f'kt{kt}'
        d.mkdir(parents=True,exist_ok=True)
        (d/'chlkc_descriptors.h').write_text(text)
        (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
        for cpu,stage in enumerate(('UNPACK','MATH','PACK')):
            wrapper=d/f'chlkc_{stage.lower()}.cpp'
            wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{file}"\n')
            ctas=[f'-DKERNEL_COMPILE_TIME_ARGS={kt},2'] if kt else []
            base.cross.compile_obj(d,f'trisc{cpu}.o','trisck.cc',['-mcpu=tt-bh-tensix',f'-DPROCESSOR_INDEX={cpu}',
                f'-DCOMPILE_FOR_TRISC={cpu}',f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',*ctas,
                f'-DCHLKC_KERNEL_PATH="{wrapper}"'])


if __name__=='__main__':
    host()
    kernels()
