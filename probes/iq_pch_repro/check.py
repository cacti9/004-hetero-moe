"""T217. Two independent offline SFPI C++ header builds only. Linux x86-64."""
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import stat
import subprocess
import sys

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parents[1]/'FROM-GITHUB/tenstorrent/tt-metal'
OUT = LAB/'.scratch/T217'
ROOT = TT/'runtime/sfpi/compiler'
CC = ROOT/'bin/riscv-tt-elf-g++'
PLUS = ROOT/'libexec/gcc/riscv-tt-elf/16.2.0/cc1plus'
UMBRELLA = TT/'tt_metal/hw/inc/internal/pch.h'
SEAL = LAB/'.scratch/T104/launch.sha256'
SEAL_SHA = 'ddf86b8163dcca8a4e11314183390ac3dd2ad0e1813ba1db5b077631fc964dc8'
LIBS = [Path('/usr/lib')/s for s in ('libc.so.6','libm.so.6','libmpfr.so.6','libmpc.so.3','libgmp.so.10','ld-linux-x86-64.so.2')]
LIBS += [Path('/etc/ld.so.cache'),Path('/lib64/ld-linux-x86-64.so.2')]
# jit_build/build.cpp:294-345,675-678; bh_hal.cpp:225-250. DM default O2.
FLAGS = ('-std=c++17 -ftt-nttp -ftt-constinit -ftt-consteval -ftt-no-dyninit '
         '-flto=1 -flto-partition=one -ffast-math -fno-finite-math-only -fsigned-zeros '
         '-fno-associative-math -fno-exceptions -fno-rtti -fno-use-cxa-atexit -g '
         '-MMD -Wall -Werror -Wno-error=deprecated-declarations '
         '-Wno-error=multistatement-macros -Wno-error=parentheses -Wno-error=unused-but-set-variable '
         '-Wno-unused-variable -Wno-unused-function --param=min-pagesize=0 '
         '-mcpu=tt-bh -fno-tree-loop-distribute-patterns ')
ENV = dict(PATH='/usr/bin:/bin',LC_ALL='C',TMPDIR=str(OUT/'tmp'),HOME=str(OUT/'home'))


def need(ok,reason):
    if not ok: raise RuntimeError(reason)


def digest(file):
    with file.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def trusted():
    need(digest(SEAL)==SEAL_SHA,'seal pin')
    entries = {Path(s):d for d,s in (line.split('  ',1) for line in SEAL.read_text().splitlines())}
    tools = {f for f in entries if ROOT in f.parents}
    need(len(tools)==1538 and {CC,PLUS}<=tools,'compiler set')
    tree=set()
    for f in ROOT.rglob('*'):
        need(not f.is_symlink(),'unexpected toolchain link')
        if not f.is_dir(): tree.add(f)
    need(tree==tools,'compiler membership')
    for f in [*tools,UMBRELLA,*LIBS,Path('/usr/bin/python3')]:
        need(f.is_file() and digest(f)==entries[f],str(f))
    need(all(f.resolve()==f for f in [ROOT,CC,PLUS,UMBRELLA]),'toolchain paths')


def library(path,pin):
    p=Path(path)
    need(p.stat().st_uid==0 and digest(p)==pin,'package pin')
    return c.CDLL(path)


# Package-file SHA256 from root-owned local libseccomp and libblake3 mtree.
sc=library('/usr/lib/libseccomp.so.2.6.2','f179073225617a710e3066c2716c82b9143087c5bd9d33fade60bdf96fd65527')
b3=library('/usr/lib/libblake3.so.1.8.7','bffe67ca91fd831b709da938bbb8358d31f2c4990e54daf3dd64bcf288ec4e92')
libc=c.CDLL(None,use_errno=True)
sc.seccomp_init.restype=c.c_void_p


def key(data):
    state=c.create_string_buffer(4096)
    out=c.create_string_buffer(8)
    b3.blake3_hasher_init(state)
    b3.blake3_hasher_update(state,data,c.c_size_t(len(data)))
    b3.blake3_hasher_finalize(state,out,c.c_size_t(8))
    return '%016x'%int.from_bytes(out.raw,'little')


def jail():
    # Child-only: Landlock access to pinned inputs and private output; no
    # network socket creation, io_uring, ptrace, namespaces or mount changes.
    need(libc.prctl(38,1,0,0,0)==0,'no new privs')
    rules=c.c_uint64((1<<16)-1)
    rs=libc.syscall(444,c.byref(rules),8,0)
    need(rs>=0,'landlock')
    def allow(path,rights):
        fd=os.open(path,os.O_PATH|os.O_CLOEXEC)
        rule=(c.c_uint64*2)(rights,fd)
        need(libc.syscall(445,rs,1,c.byref(rule),0)==0,'landlock rule')
        os.close(fd)
    allow(ROOT,4|8)
    for f in set(p.resolve() for p in [CC,PLUS,*LIBS]):
        allow(f,5 if f in (CC,PLUS) or f.name.startswith('ld-linux') else 4)
    allow(OUT,2|4|8|32|256|16384)
    need(libc.syscall(446,rs,0)==0,'landlock restrict')
    os.close(rs)
    ctx=c.c_void_p(sc.seccomp_init(0x7fff0000))
    need(ctx.value,'seccomp')
    for name in 'socket socketpair connect bind listen accept accept4 io_uring_setup ptrace mount umount2 unshare setns'.split():
        nr=sc.seccomp_syscall_resolve_name(name.encode())
        need(nr>=0 and sc.seccomp_rule_add(ctx,0x50001,nr,0)==0,'seccomp rule')
    need(sc.seccomp_load(ctx)==0,'seccomp load')
    resource.setrlimit(resource.RLIMIT_FSIZE,(128<<20,128<<20))
    resource.setrlimit(resource.RLIMIT_CPU,(60,60))


def run(args,cwd):
    res=subprocess.run([CC,*args],cwd=cwd,env=ENV,input=b'',stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,timeout=90,preexec_fn=jail,close_fds=True)
    if res.returncode:
        print(res.stdout.decode(errors='replace')[:4096],flush=True)
        raise RuntimeError('compiler failure')
    return res.stdout


def main():
    need(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode,'isolated python')
    need(os.nice(0)>=10 and len(os.sched_getaffinity(0))==1,'CPU policy')
    need(os.uname().machine=='x86_64' and libc.syscall(444,0,0,1)>=6,'landlock ABI')
    need(OUT.resolve()==OUT and OUT.stat().st_uid==os.geteuid() and
         stat.S_IMODE(OUT.stat().st_mode)==0o700 and not list(OUT.iterdir()),'fresh private output')
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    trusted()
    print('T104 sealed compiler tree and closure verified',flush=True)
    (OUT/'tmp').mkdir(); (OUT/'home').mkdir()
    version=run(['--version'],OUT).splitlines(keepends=True)[0]
    need(version.startswith(b'riscv-tt-elf-g++ ') and version.endswith(b'\n'),'compiler identity')
    material=(str(CC)+' ').encode()+version+b'O2'+FLAGS.encode()+UMBRELLA.read_bytes()
    name=key(material)
    print('recipe',version.strip(),name,flush=True)
    bg=(LAB/'probes/iq_factor_policy/background.txt').read_text().splitlines()
    need(hashlib.sha256('\n'.join(sorted(bg)).encode()).hexdigest()==
         'a37ca6a473e5eaaa279de615b1166b119f47bf13a7b2d3589e369da7bb39a116','background paths')
    rel=Path('tt-metal-cache/pch')/name
    expected={'pch.h','pch.h.gch','build.log'}
    need(all(str(rel/f) in bg for f in expected),'unpredicted PCH key')
    base=OUT/'cache/tt-metal'/rel
    header=base/'pch.h'
    suffix='.'+str(int.from_bytes(os.urandom(8),'little'))+'_'+str(os.getpid())
    tmp=base/('pch.h'+suffix+'.gch')
    argv=['-x','c++-header','-O2',*[v for v in FLAGS.split() if v!='-MMD'],str(header),'-o',str(tmp)]
    print(json.dumps(argv),flush=True)
    checks=[]
    for n in (1,2):
        base.mkdir(parents=True)
        staged=base/('pch'+suffix+'.h')
        shutil.copy(UMBRELLA,staged)
        staged.rename(header)
        log=run(argv,base)
        (base/'build.log').write_bytes(log)
        need(not log and tmp.is_file() and 0<tmp.stat().st_size<128<<20,'compiler diagnostics or size')
        tmp.rename(base/'pch.h.gch')
        need({f.name for f in base.iterdir()}==expected and not list((OUT/'tmp').iterdir()),'unexpected artifacts')
        checks.append({f:(digest(base/f),(base/f).stat().st_size) for f in sorted(expected)})
        print(n,json.dumps(checks[-1]),flush=True)
        (OUT/'cache').rename(OUT/f'pass{n}')
    trusted()
    for f in sorted(expected):
        a,b=((OUT/f'pass{n}'/'tt-metal'/rel/f).read_bytes() for n in (1,2))
        print(f,'equal',a==b,'first difference',next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),None))
    print('MATCH' if checks[0]==checks[1] else 'STOP: raw reproducibility failed')


if __name__=='__main__': main()
