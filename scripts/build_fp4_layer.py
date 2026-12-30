#!/usr/bin/python3
"""T212: one supervised CPU-only real L0 build. Acceptance only outside the service."""
import contextlib, ctypes, datetime, fcntl, hashlib, json, os, re, resource, secrets
import stat, subprocess, sys, threading, time, traceback, types
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
S=ROOT/'.scratch'
RUN=S/'T212'
OUTPUT=RUN/'artifact'
PARENT=S/'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
SHARD=S/'T197/model-00003-of-00048.safetensors'
LOCKS=[S/task/'download.lock' for task in ('T050','T042')]
STREAM='6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15'
BUILDER=ROOT/'probes/fp4_layer_build/build.py'
PINS={BUILDER:'2ce9a776497f62d7d28d85d95b8b14ee00afa7459a0d60d91acc046f08474aac',
      ROOT/'probes/fp4_layer_pack/layer_pack.py':'e1f032092046697b064e96a7c3c03a6bd77451168207107d8556346d81b7bc62',
      ROOT/'probes/fp4_layer_stream/repack.py':'f50fde165102e838dea7467854ce330164b224b2db47dcddba3a249ae4ea7b92',
      S/'T049/header':'07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a',
      S/'T049/meta':'8a03640ef3154ea528e4b1989cc65c656bdb412124b511b5bd2a4d7108664dbf',
      S/'T049/experts.layout':'3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b',
      S/'T189/receipt.json':'47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71',
      S/'T206/stream.json':STREAM}
EXPECTED=dict(bytes=245614625131,parent_sha256='8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae',
              shard_sha256='d21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab',stream_sha256=STREAM,
              type39_sha256='f9355f6754fbfb1000f575cfce97957cdfbe150cb432c051b4e72c72550590cb',
              meta_sha256='e263f1db816c85d3d0c24cb10671de71614043203d6e6d28c9c555ce6f947358',
              layout_sha256='e18997e6f42ecc8e5cb5eae72b2c9b1aaa7cf9ab0f46d0d7a2853d7d991a94cd')
G=1<<30
RESERVE=60*G
UNIT='fp4-layer-t212.service'
CLOCK=time.monotonic


def need(ok,msg):
    if not ok: raise RuntimeError(msg)


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(b): return hashlib.sha256(b).hexdigest()
def info(st): return {k:getattr(st,'st_'+k) for k in ('dev','ino','size','mode','uid','gid','nlink','ctime_ns','mtime_ns')}


def safe(p,directory=False):
    need(p.resolve(strict=True)==p,'symlink '+str(p))
    s=p.lstat()
    need(s.st_uid==os.getuid() and s.st_mode&0o022==0,'untrusted '+str(p))
    need(stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1,'kind '+str(p))
    return info(s)


def open_ro(p,directory=False):
    expected=safe(p,directory)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|(os.O_DIRECTORY if directory else os.O_NONBLOCK))
    if info(os.fstat(fd))!=expected:
        os.close(fd); raise RuntimeError('inode drift')
    return fd


def small(p):
    with os.fdopen(open_ro(p),'rb') as f:
        b=f.read(8<<20)
        need(len(b)==os.fstat(f.fileno()).st_size,'unexpected length')
        return b


def sync_dir(p):
    d=open_ro(p,True)
    try: os.fsync(d)
    finally: os.close(d)


def write_json(p,obj):
    with p.open('xb') as f:
        b=json.dumps(obj,sort_keys=True,indent=2,allow_nan=False).encode()+b'\n'
        need(f.write(b)==len(b),'write')
        f.flush(); os.fsync(f.fileno())
    sync_dir(p.parent)


def verify_pins():
    for p,h in PINS.items(): need(sha(small(p))==h,'pin '+str(p))
    return sha(small(Path(__file__).resolve()))


def bindings():
    return {str(p.relative_to(ROOT)):safe(p) for p in [PARENT,SHARD,*LOCKS,*PINS,Path(__file__).resolve()]}


def check_inputs(guard):
    need(bindings()==guard['identities'],'identity changed')
    for p in (OUTPUT,RUN):
        i=safe(p,True)
        need(i['ino']==guard[p.name] and stat.S_IMODE(i['mode'])==0o700,'workspace changed')


def sample(initial=False):
    v=os.statvfs(RUN); free=v.f_frsize*v.f_bavail
    need(free>=RESERVE+(EXPECTED['bytes'] if initial else 0),'disk reserve')
    m={l.split(':')[0]:int(l.split()[1])*1024 for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith(('MemAvailable:','SwapFree:'))}
    psi=float(Path('/proc/pressure/memory').read_text().splitlines()[1].split()[1].split('=')[1])
    need(m['MemAvailable']>=8*G and psi<10,'host pressure')
    return dict(time=now(),available_bytes=free,full_avg10=psi,**m)


def inspect_result(result):
    need(all(result.get(k)==v for k,v in EXPECTED.items()),'result pins')
    need(all(re.fullmatch('[0-9a-f]{64}',result[k]) for k in ('sha256','header_sha256','experts_sha256')),'result hash')
    name=result['name']
    need(re.fullmatch('ISTA-1214-L0-MXFP4-[0-9a-f]{32}\\.basalt',name) and os.listdir(OUTPUT)==[name],'output name')
    runs=result['clones']
    need(len(runs)==3 and sum(r['size'] for r in runs)==238386610176 and all(0<r['shared_bytes']<=r['size'] for r in runs),'clone result')
    p=OUTPUT/name
    fd=open_ro(p)
    try:
        i=info(os.fstat(fd))
        need(i==safe(p) and i['size']==EXPECTED['bytes'] and stat.S_IMODE(i['mode'])==0o600,'artifact stat')
        need(sha(os.pread(fd,65536,0))==result['header_sha256'],'artifact header')
        return i
    finally: os.close(fd)


def worker(nonce):
    group=Path('/sys/fs/cgroup'+Path('/proc/self/cgroup').read_text().strip().split('::')[1])
    need(group.name==UNIT and re.fullmatch('[0-9a-f]{32}',nonce),'unapproved worker')
    guard=json.loads(small(RUN/'attempted.json'))
    need(nonce==guard['run_id'] and verify_pins()==guard['supervisor_sha256'],'run binding')
    def cg(k): return (group/k).read_text().strip()
    need(int(cg('memory.max'))==8*G and int(cg('memory.swap.max'))==0 and cg('cpu.max')=='150000 100000','service caps')
    need(os.sched_getaffinity(0)=={0,1} and os.nice(0)>=10 and resource.getrlimit(resource.RLIMIT_FSIZE)[0]==-1,'cpu/filesize')
    check_inputs(guard)
    sample(True)
    write_json(RUN/'started.json',dict(run_id=nonce,time=now(),cgroup=str(group)))
    b=types.ModuleType('t207'); b.__file__=str(BUILDER)
    code=small(BUILDER); need(sha(code)==PINS[BUILDER],'builder')
    exec(compile(code,str(BUILDER),'exec'),b.__dict__)
    clock=CLOCK(); stop=threading.Event()
    with contextlib.ExitStack() as stack:
        def borrow(path,dirfd=False):
            fd=open_ro(path,dirfd);stack.callback(os.close,fd);return fd
        parent=borrow(PARENT); shard=borrow(SHARD); out=borrow(OUTPUT,True)
        # Advisory locks belong to the live supervising parent, not to this child.
        locks=[borrow(p) for p in LOCKS]
        def monitor(initial=False):
            check_inputs(guard)
            for fd,p in ((parent,PARENT),(shard,SHARD)):
                need(info(os.fstat(fd))==safe(p),'source FD')
            for fd in locks:
                try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: continue
                raise RuntimeError('supervisor lock lost')
            events={k:int(v) for k,v in (line.split() for line in cg('memory.events').splitlines())}
            need(events['oom']==events['oom_kill']==events['oom_group_kill']==0 and int(cg('memory.swap.current'))==0,'OOM/swap')
            need(CLOCK()-clock<2630,'deadline')
            return dict(**sample(initial),elapsed=round(CLOCK()-clock,3),current=int(cg('memory.current')),
                        peak=int(cg('memory.peak')),events=events,pressure=cg('memory.pressure'))
        with (RUN/'monitor.jsonl').open('x',buffering=1) as log:
            def save(initial=False):
                row=monitor(initial);print(json.dumps(row),file=log,flush=True);return row
            def watchdog():
                try:
                    while not stop.wait(5): save()
                except BaseException:
                    traceback.print_exc();os._exit(70)
            save(True)
            thread=threading.Thread(target=watchdog);thread.start()
            try:
                result=b.build(parent,shard,out,STREAM)
            finally:
                stop.set();thread.join()
            last=save();os.fsync(log.fileno())
        observed=inspect_result(result)
        need(verify_pins()==guard['supervisor_sha256'],'changed helper')
    write_json(RUN/'candidate.json',dict(run_id=nonce,result=result,artifact=observed,last=last))


def quota():
    signals={}
    for key,args in [('usage',['filesystem','usage','-b']),('quotas',['qgroup','show','--raw'])]:
        q=subprocess.run(['/usr/bin/btrfs',*args,str(RUN)],capture_output=True,text=True,timeout=20,env={'PATH':'/usr/bin','LC_ALL':'C'})
        signals[key]=dict(rc=q.returncode,stdout=q.stdout,stderr=q.stderr)
        if key=='usage':
            need(q.returncode==0 and 'Global reserve:' in q.stdout and '(used: 0)' in q.stdout,'btrfs reserve')
            unalloc=int(re.search(r'Device unallocated:\s*(\d+)',q.stdout)[1])
            capacity,used=map(int,re.search(r'Metadata,single: Size:(\d+), Used:(\d+)',q.stdout).groups())
            need(unalloc>8*G and capacity-used>=128<<20,'metadata headroom')
        else:
            need(q.returncode!=0 and 'Operation not permitted' in q.stderr,'unexpected quota policy, re-review')
    return signals


def supervise():
    need(os.getuid()==os.geteuid()!=0 and Path.cwd()==ROOT,'workspace')
    for p in (ROOT,S,*[x.parent for x in [PARENT,SHARD,*LOCKS,*PINS]]): safe(p,True)
    RUN.mkdir(mode=0o700); sync_dir(S)
    OUTPUT.mkdir(mode=0o700);sync_dir(RUN)
    nonce=secrets.token_hex(16)
    start=CLOCK()
    with contextlib.ExitStack() as stack:
        for p in LOCKS:
            lock=open_ro(p);stack.callback(os.close,lock)
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        guard=dict(run_id=nonce,start=now(),identities=bindings(),supervisor_sha256=verify_pins(),
                   T212=RUN.stat().st_ino,artifact=OUTPUT.stat().st_ino,initial=sample(True),quota=quota())
        need(guard['identities'][str(PARENT.relative_to(ROOT))]==json.loads(small(S/'T189/receipt.json'))['fd_after'],'T189 continuity')
        check_inputs(guard)
        write_json(RUN/'attempted.json',guard)
        props=['Nice=10','IOSchedulingClass=idle','MemoryMax=8G','MemorySwapMax=0','CPUQuota=150%',
               'CPUAffinity=0 1','TasksMax=12','NoNewPrivileges=yes','LimitCORE=0','LimitFSIZE=infinity',
               'UMask=0077','RuntimeMaxSec=2700','TimeoutStopSec=15','KillMode=control-group','Restart=no']
        cmd=['/usr/bin/systemd-run','--user','--wait','--pipe','--collect','--unit='+UNIT,'--working-directory='+str(ROOT),
             *['--property='+p for p in props],'--','/usr/bin/env','-i','PATH=/usr/bin','LANG=C','HOME='+str(RUN),
             'TMPDIR='+str(RUN),'OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1','MKL_NUM_THREADS=1','BLIS_NUM_THREADS=1',
             '/usr/bin/python3','-IB',str(Path(__file__).resolve()),'--worker',nonce]
        with (RUN/'service.log').open('xb') as log:
            proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
            try:
                rc=proc.wait(timeout=2750)
            except BaseException:
                subprocess.run(['/usr/bin/systemctl','--user','stop',UNIT],timeout=30,check=False)
                proc.wait(timeout=30);raise
            os.fsync(log.fileno())
        need(rc==0 and b'Finished with result: success' in small(RUN/'service.log'),'service failed; quarantine')
        candidate=json.loads(small(RUN/'candidate.json'))
        result=candidate['result']
        need(candidate['run_id']==nonce and candidate['artifact']==inspect_result(result),'final binding')
        check_inputs(guard)
        need(verify_pins()==guard['supervisor_sha256'],'final pins')
        samples=[json.loads(line) for line in small(RUN/'monitor.jsonl').splitlines()]
        need(len(samples)>=2 and samples[-1]==candidate['last'] and all(x['events']['oom']==x['events']['oom_kill']==0 for x in samples),'monitor')
        receipt=dict(**candidate,task='T212',status='accepted',start=guard['start'],finished=now(),
                     service_exit=rc,service_props=props,elapsed=round(CLOCK()-start,3),final=sample(),
                     samples=len(samples),min_avail=min(x['available_bytes'] for x in samples),
                     min_mem=min(x['MemAvailable'] for x in samples),max_psi=max(x['full_avg10'] for x in samples),
                     supervisor_sha256=guard['supervisor_sha256'],builder_sha256=PINS[BUILDER],
                     log_hashes={p:sha(small(RUN/p)) for p in ['attempted.json','monitor.jsonl','candidate.json','service.log']})
        tmp=RUN/'pending-acceptance.json'
        write_json(tmp,receipt)
        check_inputs(guard)
        need(inspect_result(result)==candidate['artifact'],'final stat')
        libc=ctypes.CDLL(None,use_errno=True)
        need(libc.renameat2(-100,os.fsencode(tmp),-100,os.fsencode(RUN/'receipt.json'),1)==0,'exclusive receipt')
        sync_dir(RUN)
        print(json.dumps(receipt,sort_keys=True),flush=True)


if __name__=='__main__':
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    if len(sys.argv)==3 and sys.argv[1]=='--worker': worker(sys.argv[2])
    elif sys.argv[1:]==['--one-authorized-T212']: supervise()
    else: raise SystemExit('T212: explicit one-shot authorization required')
