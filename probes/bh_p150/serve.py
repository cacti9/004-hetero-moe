"""Card-0-only Basalt dev smoke. Keep T363 requests, one-user T365 runtime and telemetry."""
from pathlib import Path
import sys, os, fcntl, json, time, re, subprocess as sp, hashlib, shutil, resource
here=Path(__file__).resolve().parent
lab=here.parents[1]; work=lab/'.scratch/T376'; bank=lab/'.scratch/T373/full'
sys.path[:0]=[str(here),str(lab/'scripts')]
import run as hw
import engine_a_guard as a
from engine_a_guard import g,need,pilot
exe=work/'bin/basalt'
sha='599aafb2b04ab842a7486099884bc2e4322b75b794bb291b5112eee92161527b'
unit='p150-basalt376.service'

def journal():
    r=sp.run(['journalctl','-b','-k','--no-pager','--since','@1798249990','-g','(?i)AER:|NVRM: Xid|IOMMU.*fault|IO_PAGE_FAULT|AMD-Vi: Event|tenstorrent|pcieport|oom-kill|DMAR:.*fault'],text=True,capture_output=True,timeout=6)
    need(r.returncode==0 and not r.stderr and len(r.stdout.splitlines())==1 and '19:00.0: AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x001b address=0x3e5d2c0 flags=0x0000]' in r.stdout,'unexpected kernel fault history')

def check():
    g.pack_id(); journal(); need(shutil.disk_usage(work).free>32*2**30,'space')
    need(sp.check_output(['systemctl','--user','is-active','qwen-asr.service'],timeout=6).strip()==b'active','ASR')
    need(hw.rd(Path('/sys/kernel/iommu_groups/26/type')) in ['DMA','DMA-FQ'],'IOMMU')
    rows=hw.snapshot(); need(hw.safe(rows),'pressure/thermal')
    print('TT',rows,flush=True)
    for d in hw.D:
        for k in ('correctable','nonfatal','fatal'):
            need(re.search(r'TOTAL_\w+ 0$',hw.rd(d/('device/aer_dev_'+k))),'AER')

def run(paired=None):
    os.umask(0o077)
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    need(cg.name==unit and int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0 and resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'service limits')
    need(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'environment')
    need((lab/'.scratch/T374/fulldma0.log').read_text().strip().endswith('PASS'),'card 0 not cleared')
    locks=[]
    for p in [hw.W/'device.lock',lab/'.scratch/T042/download.lock',lab/'.scratch/T050/download.lock',g.config.PACK,exe,g.config.ENGINE,bank/'ids.bin',bank/'bank.bin']:
        f=p.open('rb'); fcntl.flock(f,(fcntl.LOCK_EX if len(locks)<2 else fcntl.LOCK_SH)|fcntl.LOCK_NB); locks.append(f)
    stamps=[os.fstat(f.fileno()) for f in locks]
    def integrity():
        for f,s in zip(locks,stamps):
            t=Path(f.name).stat(); need(os.path.samestat(t,s) and s.st_ctime_ns==t.st_ctime_ns,'identity')
    need(pilot.digest(exe)==sha,'private build pin')
    sp.run(['sha256sum','-c','linked.sha256'],cwd=work,check=True)
    plan=a.frozen() if paired is None else None; libs=pilot.integrity(); stock=g.bootstrap(a.flags()); stock.health('pre'); g.recent(stock); stock.journal()
    def observe(): check(); integrity()
    observe(); pre=hw.check()
    for f,h in zip(locks[-2:],['ba4f7354b8d8a636b77da2f0532b63f5d12b4dcc1d202ca58235c3d5e00cf1a2','08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2']):
        with open(f.name,'rb',buffering=0) as b:
            digest=hashlib.sha256()
            while buf:=b.read(4<<20):
                digest.update(buf)
                if b.tell()%(256<<20)==0: os.posix_fadvise(b.fileno(),b.tell()-(256<<20),256<<20,os.POSIX_FADV_DONTNEED)
            need(digest.hexdigest()==h,'private bank')
    print('BANK VERIFIED',flush=True); hw.check()
    sub=Path.cwd()/'dev'; orig=g.config.ENGINE; env=pilot.env_for
    try:
        if paired is not None:
            return paired(cg,stock,observe)
        g.config.ENGINE=exe
        pilot.env_for=lambda folder: dict(env(folder),BASALT_BH_BANK=str(bank),BH_DIAG='dma0',BH_VERIFY='1')
        a.run(sub,'dev',cg,stock,observe,plan,g.config.PACK)
        result=a.replay(sub,'dev',plan,g.config.PACK)
        log,=sub.glob('.cache/basalt/*/engine.log'); text=log.read_text()
        need(text.count('GRID id=')==1 and 'GRID id=0' in text and text.count('BH parked all opened cards')==1 and 'BH loaded width=75 bytes=29859840000' in text and 'BH shutdown failure' not in text,'peer lifecycle')
        dispatch=re.findall(r'BH card=0 prefill=(\d) calls=(\d+) pairs=(\d+) worker_us=(\d+) join_us=(\d+)',text)
        need([x[0] for x in dispatch]==['0','1'] and all(int(x[2])>=int(x[1])>0 for x in dispatch),'missing peer dispatch')
        exact=[list(map(int,r)) for r in re.findall(r'BH EXACT pf=(\d) L=(\d+) T=(\d+) hits=(\d+) mask=(\d+) rows=(\d+)',text)]
        need('BH DIFFER' not in text and all(n==6*t and checked>0 for p,l,t,h,n,checked in exact),'merge error')
        for prefill in (0,1):
            for owned in (False,True):
                need(any(p==prefill and (t>2048 if p else t>1) and (l<20 and 0<h<n if owned else l==20 and not h) for p,l,t,h,n,checked in exact),'uncovered merge path')
        result.update(peer=dispatch,engine=sha,exact=exact)
    finally:
        g.config.ENGINE=orig; pilot.env_for=env
        time.sleep(1); observe(); post=hw.check(); g.sample(cg,'final'); stock.health('post'); stock.journal(); g.recent(stock)
        need(libs==pilot.integrity() and all(x[3]<y[3] for x,y in zip(pre,post)),'runtime/heartbeat')
    with open('complete.json','x') as f: json.dump(result,f,allow_nan=False)
    print('PASS',dispatch,flush=True)

def launch(pair=False):
    os.umask(0o077); dst=lab/'.scratch/T378/live' if pair else lab/'.scratch/T377'/('audit-'+str(time.time_ns())); dst.mkdir()
    print(dst,flush=True)
    opts=['RuntimeMaxSec=15min','MemoryMax=82G','MemorySwapMax=0','LimitCORE=0','LimitFSIZE=214604800','UMask=0077','TimeoutStopSec=60','KillMode=control-group','StandardOutput=append:'+str(dst/'trace.log'),'StandardError=inherit']
    cmd=['systemd-run','--user','--collect','--unit='+unit,'--slice=labserve376.slice','--working-directory='+str(dst),*('--property='+o for o in opts),'/usr/bin/env','-i','PATH=/usr/bin:/opt/cuda/bin','LD_LIBRARY_PATH=/opt/cuda/lib64','LANG=C.UTF-8','CUDA_DEVICE_ORDER=PCI_BUS_ID','CUDA_VISIBLE_DEVICES='+g.config.UUID,'XDG_RUNTIME_DIR=/run/user/'+str(os.getuid()),'HOME='+str(dst),'TMPDIR='+str(dst),'OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1','MKL_NUM_THREADS=1',str(g.config.PYTHON),'-IB',str(here/'serve.py'),'--inside']
    if pair:
        cmd[cmd.index('--property=RuntimeMaxSec=15min')]='--property=RuntimeMaxSec=40min'
        cmd[-2]=str(here/'paired.py')
    sp.run(cmd,check=True)

if __name__=='__main__':
    if sys.argv[1:]==['--inside']: run()
    elif sys.argv[1:]==['--dev']: launch()
    else: raise SystemExit('expected --dev')
