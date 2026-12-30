"""Private T272 identity and ledger. No default engine, slot or flag substitution."""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import struct
import os
from pathlib import Path
import re
import stat

LAB=Path(__file__).resolve().parents[1]
BASE=LAB/'.scratch/T266'
ENGINE=BASE/'bin/basalt'
SHA='d192c2a4cce27fedc0cf97da42fef2b759a01932e398c3e9333d62362effe375'
FILES={ENGINE:SHA,
       BASE/'data/profiles/deepseek41-40x384.prof':'4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4',
       BASE/'data/profiles/deepseek41-dspark-3x128.prof':'c19861de959fc354187296dfe07f14524781ca712d7a001610c7e71206294bcd'}
MODES={'A':'control','B':'treatment'}
ENV='LAB266_IQ1S_DOWN'


def need(test,msg):
    if not test:raise RuntimeError('T272 '+msg)


def cpu_set():
    required=set('avx avx2 fma f16c bmi2 xsave avx512f avx512bw avx512dq avx512vl avx512_vnni avx512vbmi'.split())
    blocks=Path('/proc/cpuinfo').read_text().strip().split('\n\n')
    cpus=set()
    for block in blocks:
        info=dict((k.strip(),v.strip()) for k,v in (x.split(':',1) for x in block.splitlines() if ':' in x))
        need(required<=set(info['flags'].split()),'unsupported CPU')
        cpus.add(int(info['processor']))
    need(cpus==set(range(32)) and os.sched_getaffinity(0)<=cpus,'unexpected CPU set')
    return sorted(cpus)


def identity():
    cpu_set()
    manifest=(BASE/'logs/build.sha256').read_bytes()
    need(hashlib.sha256(manifest).hexdigest()=='65d9bbcc3c21b86428755b3d46f095cbf74cd689d8765d39b2f7a3698ce1c05f','build receipt')
    for line in manifest.decode().splitlines():
        sha,name=line.split('  ')
        src=BASE/name.lstrip('/')
        if src not in FILES: need(hashlib.sha256(src.read_bytes()).hexdigest()==sha,'build drift')
        if name.startswith('/probe/'):
            original=LAB/'probes'/('ista_down32' if src.name=='down32.hpp' else 'ista_down32_checked')/src.name
            need(src.read_bytes()==original.read_bytes(),'overlay mismatch')
    for p,expected in FILES.items():
        s=p.lstat()
        need(p.resolve()==p and s.st_uid==os.getuid() and s.st_nlink==1 and stat.S_ISREG(s.st_mode)
             and not s.st_mode&0o022 and hashlib.sha256(p.read_bytes()).hexdigest()==expected,'T266 pin')
    need(set((BASE/'data/profiles').iterdir())==set(FILES)-{ENGINE},'additional profiles')
    need(set((BASE/'bin').iterdir())=={ENGINE},'additional programs')


@contextmanager
def profile_watch():
    # Observe reads of the main ranking profile between spawn and reap. The optional draft is disabled.
    libc=ct.CDLL(None,use_errno=True)
    fd=libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
    need(fd>=0,'inotify')
    try:
        wd=libc.inotify_add_watch(fd,os.fsencode(BASE/'data/profiles/deepseek41-40x384.prof'),1|0x800|0x400)
        need(wd>0,'profile watch')
        yield
        raw=os.read(fd,65536)
        events=list(struct.iter_unpack('iIII',raw))
        need(events and all(e==(wd,1,0,0) for e in events),'profile read or change')
    finally:os.close(fd)


def engine_mount(pid,engine=ENGINE):
    # This pinned boot uses btrfs: maps exposes s_dev, stat the subvolume device.
    exe=Path('/proc',str(pid),'exe')
    with engine.open('rb') as fh:
        st=os.fstat(fh.fileno())
        need((os.major(st.st_dev),os.minor(st.st_dev),st.st_ino)==(0,48,10511326),'engine stat')
        need(exe.readlink()==engine and os.path.samestat(exe.stat(),st),'sampled engine')
        info=Path(f'/proc/self/fdinfo/{fh.fileno()}').read_text()
        need(re.findall(r'^mnt_id:\s+(\d+)$',info,re.M)==['64'],'engine mount id')
        for who in ('self',str(pid)):
            lines=Path('/proc',who,'mountinfo').read_text().splitlines()
            entry=[line.split() for line in lines if line.startswith('64 ')]
            need(len(entry)==1 and entry[0][2:5]==['0:47','/','/home/thebe/ResourceVol'] and
                 entry[0][entry[0].index('-')+1:][:2]==['btrfs','/dev/nvme1n1p1'],'Btrfs mount')
    return (0,47)


def mapping_identity(p,fields,engine_dev):
    s=p.stat()
    dev=engine_dev if p==ENGINE else (os.major(s.st_dev),os.minor(s.st_dev))
    need(s.st_ino==int(fields[4]) and dev==tuple(int(k,16) for k in fields[3].split(':')),'mapping identity '+str(p))
    need(p==ENGINE or str(p).startswith(('/usr/lib/','/opt/cuda/')),'unexpected executable mapping')


def sample(proc,maps):
    engine_dev=engine_mount(proc.pid)
    # Paths and inode identities of executable file mappings only. No access to child memory.
    for line in Path('/proc',str(proc.pid),'maps').read_text().splitlines():
        fields=line.split(None,5)
        if len(fields)<6 or 'x' not in fields[1] or not fields[-1].startswith('/'):continue
        p=Path(fields[-1])
        mapping_identity(p,fields,engine_dev)
        maps.add(str(p))


def confirm_maps(maps):
    runtime=(LAB/'probes/ista_quality_pilot/runtime.sha256').read_text().splitlines()
    pinned={str((LAB/p).resolve()):sha for sha,p in (s.split('  ') for s in runtime)}
    core={p for p in pinned if p.startswith('/usr/lib/')}
    need(str(ENGINE) in maps and core<=maps,'missing mapped engine, runtime or driver')
    return sorted(maps)


def parse(err,arm,n):
    # The only permissible addition to the existing CLI framing is one final quiescent ledger.
    prefix,sep,line=err.rpartition(b'\nLAB266 ')
    need(sep and b'LAB266' not in prefix and arm in MODES,'missing, duplicate or misplaced ledger')
    fields='joined other wide expected prepared jobs tasks rows treated'.split()
    pattern=rb'mode=(control|treatment)'+b''.join(b' '+key.encode()+rb'=(0|[1-9]\d{0,9})' for key in fields)+b'\n'
    m=re.fullmatch(pattern,line)
    need(m and m[1].decode()==MODES[arm],'mode ledger')
    counts=dict(zip(fields,map(int,m.groups()[1:]),strict=True))
    joined,other,wide,expected,prepared,jobs,tasks,rows,treated=counts.values()
    need(joined>0 and 0<other<=n*24*6 and wide==0 and expected==prepared==jobs and
         0<jobs<=n*16*6 and jobs<=tasks<=rows and rows==5120*jobs and treated==(rows if arm=='B' else 0),'incomplete coverage')
    nlookup=n*240
    tier=re.findall(rb'TIER final: (\d+) lookups: (\d+\.\d)% VRAM, 0\.0% second card, 0\.0% bus copy, (\d+\.\d)% CPU ',prefix)
    batch=re.findall(rb"TIER final: the CPU pool's batches: (\d+) MB in ",prefix)
    need(len(tier)==len(batch)==1 and int(tier[0][0])==nlookup,'tier summary')
    cpu_tenths=int(tier[0][2].replace(b'.',b''));mb=int(batch[0])
    need(2*abs(1000*(jobs+other)-cpu_tenths*nlookup)<=nlookup,'pool vs routed CPU percentage')
    need(jobs*6912000+other*7188480-500000<=mb*1000000<=jobs*6912000+other*9861120+500000,'pool byte bounds')
    return prefix+b'\n',dict(mode=MODES[arm],**counts,engine=SHA,cpu_tenths=cpu_tenths,mb=mb)


def verify_child(folder,child,arm,n,env):
    raw=(folder/'stderr').read_bytes()
    need(child['stderr']==hashlib.sha256(raw).hexdigest() and child['env']==dict(env,**{ENV:MODES[arm]}),'stderr/environment')
    need(child['down32']==parse(raw,arm,n)[1],'ledger receipt')
    need(child['maps']==confirm_maps(set(child['maps'])) and child['profile_read'] is True,'runtime receipt')
