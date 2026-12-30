"""No live runtime: generate synthetic fixtures, build host and kernel objects, run CPU_ONLY."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

src=Path(__file__).resolve().parent
lab=src.parents[1]
out=lab/'.scratch/T112'
sys.path.insert(0,str(src))
import vectors
import protocol
sys.path.insert(0,str(lab/'probes/gate_m8'))
import cross_compile as cc
cc.OUT=out


def run(args,**kw):
    print(shlex.join(map(str,args)),flush=True)
    return subprocess.run(args,cwd=out,check=True,**kw)


def host():
    build=cc.TT/'build-arch'
    db=json.loads((build/'compile_commands.json').read_bytes())
    cmd=shlex.split(next(e['command'] for e in db if e['file'].endswith('/matmul_single_core.cpp')))
    flags=[]
    i=1
    while i<len(cmd):
        if cmd[i] in ('-I','-D','-isystem'):
            flags+=cmd[i:i+2];i+=2;continue
        if cmd[i].startswith(('-D','-I')): flags.append(cmd[i])
        i+=1
    libs=[build/p for p in ('tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib')]
    common=['-I',out,'-std=c++20','-O2','-Wall','-Wextra','-Wno-unused-parameter',
            '-Wno-missing-field-initializers',src/'host.cpp']
    run(['/usr/bin/g++','-DCPU_ONLY',*common,'-o','cpu'])
    run(['./cpu','--offline-check'])
    assert subprocess.run(['./cpu','--device'],cwd=out).returncode==2
    run([cmd[0],*flags,*common,'-o','diag_linked',*[f'-L{d}' for d in libs],*[f'-Wl,-rpath,{d}' for d in libs],
         '-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-pthread'])
    syms=subprocess.check_output(['nm','-C',out/'diag_linked'],text=True)
    assert ' T diag::capture_once(' in syms and 'EnqueueMeshWorkload' in syms
    (out/'symbols.txt').write_text(syms)


def model(m):
    v=cc.values(m[3]); assert len(v)==64
    if m[2].endswith('_format'):
        assert v[2]==v[17]==255
        v[2]=v[17]=0
        if m[2]=='unpack_dst_format': v[17]=4 # unused Tf32
    elif m[2].endswith('_tile_size'):
        v[2],v[17]=4096,1024
    else:
        v[2],v[17]=v[1],v[16]
    return m[1]+','.join(map(str,v))+m[4]


def desc(d,role):
    d.mkdir(exist_ok=True)
    data=(lab/'.scratch/T074/kernel_objects'/role/'chlkc_descriptors.h').read_bytes()
    assert hashlib.sha256(data).hexdigest()==('2225b45cfbc7f52d50ba1eee175696ba708a4573d861c3520c5f2614a9246d15'
        if role=='kt72' else '290b682808bac8ad3e1c8884c6244828aa73745ef3c76a6dfae6d1c85f071f83')
    (d/'chlkc_descriptors.h').write_text(cc.ARRAY.sub(model,data.decode()))


def kernels():
    k=src/'kernels'
    for role,risc,cpu,args in (('reader','ncrisc',1,'2,512,2,320,2,4096'),('writer','brisc',0,'2,1024,2,512')):
        d=out/role
        desc(d,role)
        (d/'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{k/(role+".cpp")}"\n')
        cc.compile_obj(d,risc+'k.o',risc+'k.cc',['-mcpu=tt-bh','-fno-tree-loop-distribute-patterns',
            f'-DPROCESSOR_INDEX={cpu}',f'-DCOMPILE_FOR_{risc.upper()}',f'-DNOC_INDEX={cpu}',f'-DKERNEL_COMPILE_TIME_ARGS={args}'])
    for rows in (1,8):
        d=out/f'r{rows}'
        desc(d,'kt72')
        (d/'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
        for cpu,stage in enumerate(('UNPACK','MATH','PACK')):
            wrapper=d/f'chlkc_{stage.lower()}.cpp'
            wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{k}/compute.cpp"\n')
            flags=['-mcpu=tt-bh-tensix',f'-DPROCESSOR_INDEX={cpu}',
                f'-DCOMPILE_FOR_TRISC={cpu}',f'-DUCK_CHLKC_{stage}',f'-DTRISC_NS=trisc{cpu}',
                f'-DKERNEL_COMPILE_TIME_ARGS=16,{rows}',f'-DCHLKC_KERNEL_PATH="{wrapper}"']
            cc.compile_obj(d,f'trisc{cpu}.o','trisck.cc',flags)
            if rows==8 and cpu<2:
                bad=out/'negative_tf32'
                bad.mkdir(exist_ok=True)
                text=(d/'chlkc_descriptors.h').read_text()
                mutated,n=re.subn(r'(unpack_dst_format\[64\]\s*=\s*\{5,15,)0,',r'\g<1>4,',text)
                assert n==1
                (bad/'chlkc_descriptors.h').write_text(mutated)
                (bad/'defines_generated.h').write_text((d/'defines_generated.h').read_text())
                (bad/wrapper.name).write_text(wrapper.read_text())
                result=subprocess.run([cc.CC,*cc.FLAGS,*cc.INCLUDES,f'-I{bad}',*flags[:-1],
                                       f'-DCHLKC_KERNEL_PATH="{bad/wrapper.name}"','-fsyntax-only',cc.FW/'trisck.cc'],
                                      cwd=bad,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                (bad/f'{stage}.log').write_text(result.stdout)
                assert result.returncode!=0 and 'static assertion failed' in result.stdout and 'unpack_dst_format[2]' in result.stdout
                print('rejected Tf32 side:',stage,flush=True)
    objs=sorted(out.glob('*/*.o')); assert len(objs)==8
    run([cc.CC.with_name('riscv-tt-elf-size'),*objs])
    for obj in objs:
        asm=subprocess.check_output([cc.CC.with_name('riscv-tt-elf-objdump'),'-drC',obj],text=True)
        obj.with_suffix('.asm').write_text(asm)
        if obj.name=='trisc1.o':
            saved=list(map(int,re.findall(r'sfpstore\s+L0,(\d+),3,7',asm)))
            assert sorted(saved)==[base+q for base in (128,192,224) for q in (0,2,4,6,16,18,20,22)],saved
            assert 'sfpconfig' in asm
            assert asm.count('sfpmad')==(16 if obj.parent.name=='r1' else 32)
            assert asm.count('sfptransp')==8
            for face in (4,5): assert asm.count(f'ttzeroacc\t1,1,0,7,{face}')==2
            print(obj.parent.name,'pair body, lane config, two DST3 snapshots and promotion verified')

if __name__=='__main__':
    if not __debug__ or out.resolve()!=out or (out/'launch.sha256').exists():
        raise SystemExit('need assertions and unsealed canonical output')
    os.umask(0o077)
    out.mkdir(exist_ok=True)
    os.environ.update(TMPDIR=str(out),HOME=str(out),XDG_CACHE_HOME=str(out))
    assert subprocess.check_output(['git','--no-optional-locks','-C',cc.TT,'rev-parse','HEAD'],text=True).strip()=='cbd2992f8c73d2f440aa67626cb841eb1510b814'
    vectors.prepare()
    protocol.check()
    host()
    kernels()
