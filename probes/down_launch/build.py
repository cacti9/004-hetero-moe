"""Static preparation only: no vendor-linked execution."""
from pathlib import Path
import hashlib
import json
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
LAB=HERE.parents[1]
OUT=LAB/'.scratch/T140'
TT=LAB.parent.parent/'FROM-GITHUB/tenstorrent/tt-metal'
BUILD=TT/'build-arch'
BIN=OUT/'down_reuse_physical'
FIX={'hidden.bf16':'85aa7daeabe917704a1e950a52d4d8d9b61bf84156598b9ee755fbe36989eba5',
     'down.bfp8':'09fe566edd19ce90e6a7edb13c9c303fadd59781b771a4cb589336bf58468732',
     'oracle.bf16':'df0400fe90bb7b17c6e1c3b2fc4d639b1491b47ceb91299806a0170f19a6528e'}


def pins():
    files=[LAB/'.scratch/T121'/name for name in FIX]+[LAB/'probes/expert_bfp8/kernels/protocol.hpp']
    for name in ('down_reuse','down_handoff'):
        files.extend(sorted((LAB/'probes'/name/'kernels').iterdir()))
    if len(files)!=12: raise ValueError('kernel set changed')
    result={}
    for p in files:
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        if p.resolve()!=p or digest!=FIX.get(p.name,digest): raise ValueError(f'unexpected input: {p}')
        result[p]=digest
    return result


def include(files):
    return ''.join('{"%s", %d, "%s"},\n'%(p.relative_to(LAB),p.stat().st_size,d) for p,d in files.items())


def main():
    if OUT.resolve()!=OUT or any(p.is_symlink() or p.exists() for p in (OUT/'launch.sha256',OUT/'case-inputs.sha256')):
        raise SystemExit('sealed or noncanonical output')
    if subprocess.check_output(['git','--no-optional-locks','-C',TT,'rev-parse','HEAD'],text=True).strip()!='cbd2992f8c73d2f440aa67626cb841eb1510b814':
        raise SystemExit('unexpected tt-metal')
    if BIN.is_symlink() or (OUT/'pins.inc').is_symlink(): raise ValueError('symlinked output')
    (OUT/'pins.inc').write_text(include(pins()))
    db=json.loads((BUILD/'compile_commands.json').read_text())
    cmd=shlex.split(next(x['command'] for x in db if x['file'].endswith('/matmul_single_core.cpp')))
    flags=[]
    it=iter(cmd[1:])
    for flag in it:
        if flag in ('-D','-I','-isystem'): flags.extend((flag,next(it)))
        elif flag.startswith(('-D','-I')): flags.append(flag)
    libs=[BUILD/s for s in ('tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib')]
    command=[cmd[0],'-DEXPERT_ENABLE_PHYSICAL=1',f'-DLAB_ROOT="{LAB}"','-I',OUT,*flags,'-std=c++20','-O2','-Wall','-Wextra',
             '-Wno-unused-parameter','-Wno-missing-field-initializers',HERE/'host.cpp','-o',BIN,*[f'-L{p}' for p in libs],
             *[f'-Wl,-rpath,{p}' for p in libs],'-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-pthread','-lcrypto']
    print(shlex.join(map(str,command)),flush=True)
    subprocess.run(command,cwd=OUT,check=True)

if __name__=='__main__':main()
