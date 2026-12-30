"""T326 local-continuity guard, with the T273 mount/subvolume distinction."""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import down32_guard as prior

LAB=Path(__file__).resolve().parents[1]
BASE=LAB/'.scratch/T325'
STOCK=LAB/'.scratch/T041/bin/basalt'
ENGINE=BASE/'bin/basalt'
BUILD='b12ba502f91ca6d2a42228bfb749c4c0fc44d245000c7291d2156b1e72b7dfb8'
INODES={STOCK:10392672,ENGINE:10525755}
FILES={STOCK:'303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422',ENGINE:'a1e9ca72bb76d7d51e380cf9fb56552c1a2bb0406327968bbc9e463ef785b397'}
for base in (STOCK.parent.parent,BASE):
    FILES[base/'data/profiles/deepseek41-40x384.prof']='4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4'
    FILES[base/'data/profiles/deepseek41-dspark-3x128.prof']='c19861de959fc354187296dfe07f14524781ca712d7a001610c7e71206294bcd'


def need(ok,msg):
    if not ok: raise RuntimeError('cache identity '+msg)


def identity(BASE=BASE,BUILD=BUILD,FILES=FILES,INODES=INODES,overlay=LAB/'.scratch/T322',
             overlay_sha='c439a72f1bbe0c37c46f5971437d6c130d1d2425cbda835317ebdf1967b1aa8a'):
    prior.cpu_set()
    manifest=(BASE/'logs/build.sha256').read_bytes()
    need(hashlib.sha256(manifest).hexdigest()==BUILD,'build')
    for line in manifest.decode().splitlines():
        digest,name=line.split('  ')
        src=BASE/name
        need(src.resolve().is_relative_to(BASE) and src.resolve()==src and hashlib.sha256(src.read_bytes()).hexdigest()==digest,'build file')
    hashes=(overlay/'manifest').read_bytes()
    need(hashlib.sha256(hashes).hexdigest()==overlay_sha,'source')
    for line in hashes.decode().splitlines():
        digest,name=line.split()
        for root in (overlay/'overlay',BASE/'src'):
            need(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,'overlay')
    for path,digest in FILES.items():
        s=path.lstat()
        need(path.resolve()==path and stat.S_ISREG(s.st_mode) and not s.st_mode&0o022 and s.st_nlink==1 and s.st_uid==os.getuid() and
             hashlib.sha256(path.read_bytes()).hexdigest()==digest,'artifact')
        if path in INODES: need((s.st_dev,s.st_ino)==(48,INODES[path]),'stat')
    need(set((BASE/'data/profiles').iterdir())=={x for x in FILES if x.parent==BASE/'data/profiles'} and
         set((BASE/'bin').iterdir())=={BASE/'bin/basalt'},'private directory')


@contextmanager
def watch(engine,INODES=INODES,FILES=FILES):
    path=engine.parent.parent/'data/profiles/deepseek41-40x384.prof'
    need(engine in INODES and path in FILES,'profile')
    libc=ct.CDLL(None,use_errno=True)
    fd=libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
    need(fd>=0,'inotify')
    try:
        wd=libc.inotify_add_watch(fd,os.fsencode(path),1|0x800|0x400)
        need(wd>0,'watch')
        yield
        events=list(struct.iter_unpack('iIII',os.read(fd,65536)))
        need(events and all(e==(wd,1,0,0) for e in events),'profile read')
    finally: os.close(fd)


def sample(proc,engine,maps,INODES=INODES):
    exe=Path('/proc',str(proc.pid),'exe')
    with engine.open('rb') as f:
        st=os.fstat(f.fileno())
        need((st.st_dev,st.st_ino)==(48,INODES[engine]) and exe.readlink()==engine and os.path.samestat(st,exe.stat()),'exe')
        need(re.findall(r'^mnt_id:\s+(\d+)$',Path(f'/proc/self/fdinfo/{f.fileno()}').read_text(),re.M)==['64'],'mount ID')
        for pid in ('self',str(proc.pid)):
            lines=[s.split() for s in Path('/proc',pid,'mountinfo').read_text().splitlines() if s.startswith('64 ')]
            need(len(lines)==1 and lines[0][2:5]==['0:47','/','/home/thebe/ResourceVol'] and
                 lines[0][lines[0].index('-')+1:][:2]==['btrfs','/dev/nvme1n1p1'],'mount')
    for line in Path('/proc',str(proc.pid),'maps').read_text().splitlines():
        fields=line.split(None,5)
        if len(fields)<6 or 'x' not in fields[1] or not fields[-1].startswith('/'):continue
        p=Path(fields[-1])
        if p==engine:
            need(int(fields[4])==INODES[engine] and fields[3]=='00:2f','engine map')
        else:
            need(p!=prior.ENGINE,'other engine')
            prior.mapping_identity(p,fields,None)
        maps.add(str(p))


def confirm(engine,maps,INODES=INODES):
    runtime=(LAB/'probes/ista_quality_pilot/runtime.sha256').read_text().splitlines()
    core={str((LAB/p).resolve()) for sha,p in (s.split('  ') for s in runtime) if p.startswith('/usr/lib/')}
    need(engine in INODES and str(engine) in maps and core<=set(maps),'incomplete maps')
    return sorted(maps)
