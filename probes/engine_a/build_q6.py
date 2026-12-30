"""T366 one private derivative, mandatory Btrfs range clones. No inference."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess as sp
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import donor as d
from donor import LAB,ROOT,fmt,check,sha,info
sys.path.insert(0,str(LAB/'probes/fp4_layer_build'))
d.pinned('probes/fp4_layer_build/build.py','2ce9a776497f62d7d28d85d95b8b14ee00afa7459a0d60d91acc046f08474aac')
import build as prior

ART=ROOT/'artifact'
NAME='ISTA-1214-IQ1_M-Engram-Q6_K'
PATH=ART/(NAME+'.basalt')
G=1<<30


def compact(obj): return json.dumps(obj,separators=(',',':'),allow_nan=False).encode()


def plan(parents):
    (base,a),(source,b)=parents
    raw=d.pinned('.scratch/T049/meta',base['meta'][2].hex())
    src=b['engram']; new=dict(a['engram'])
    for key in ('type','type_id','row_bytes','bytes'): new[key]=src[key]
    provenance=dict(parent=d.FULL[0],donor=d.FULL[1],section='engram',section_sha256=source['engram'][2].hex(),
                    supersedes=a['sources'][5]['path'],revision=d.official.REV)
    # Leave all numeric spellings in unaffected JSON tokens exactly as received.
    for k,old,v in [('name',a['name'],NAME),('engram',a['engram'],new),(d.TENSOR,a['tensors'][d.TENSOR],b['tensors'][d.TENSOR])]:
        tag=compact(k)+b':'+compact(old)
        check(raw.count(tag)==1,'unique metadata '+k)
        raw=raw.replace(tag,compact(k)+b':'+compact(v),1)
    check(raw.endswith(b'}') and 'engram_overlay' not in a,'metadata structure')
    raw=raw[:-1]+b',"engram_overlay":'+compact(provenance)+b'}'
    tensors=a['tensors']|{d.TENSOR:b['tensors'][d.TENSOR]}
    check(json.loads(raw,object_pairs_hook=d.unique)==dict(a,name=NAME,engram=new,tensors=tensors,engram_overlay=provenance),'metadata diff')
    end=fmt.HEAD; table={}
    for key,(_,n,h) in base.items():
        if key=='engram': _,n,h=source[key]
        if key=='meta': n,h=len(raw),hashlib.sha256(raw).digest()
        start=fmt.align(end); table[key]=(start,n,h); end=start+n
    for t in tensors.values():
        name=t.get('section','gguf')
        check(name in ('gguf','engram') and 0<=t['offset']<t['offset']+t['bytes']<=table[name][1],'tensor bounds')
    # Logical ranges include the source padding immediately following each section.
    split=base['engram'][0]; left=base['vision/mmproj'][0]; right=table['vision/mmproj'][0]
    ranges=[(0,fmt.HEAD,split-fmt.HEAD,fmt.HEAD),(1,source['engram'][0],right-split,split),
            (0,left,base['meta'][0]-left,right)]
    check(source['gguf'][0]-source['engram'][0]==right-split and table['engram'][0]==split and
          right+ranges[2][2]==table['meta'][0] and table['gguf']==base['gguf'] and
          271*G<end<272*G and len(raw)+fmt.HEAD<6*2**20,'clone plan')
    return table,raw,ranges,end


def space():
    v=os.statvfs(ROOT); return v.f_bavail*v.f_frsize


def admission():
    check(ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid() and stat.S_IMODE(ROOT.stat().st_mode)==0o700,'private root')
    for p in [ROOT,*d.PATHS]:
        check(p.stat().st_dev==ROOT.stat().st_dev and sp.check_output(['/usr/bin/stat','-f','-c','%T',p],text=True).strip()=='btrfs','same Btrfs')
    text=sp.check_output(['/usr/bin/btrfs','filesystem','usage','-b',ROOT],text=True,timeout=12)
    size,used=map(int,re.search(r'Metadata,single: Size:(\d+), Used:(\d+)',text).groups())
    spare=int(re.search(r'Device unallocated:\s+(\d+)',text)[1]); check(size-used>=128*2**20 and spare>=8*G,'metadata runway')
    check(re.search(r'Global reserve:.*?\(used: 0\)',text) and space()>=68*G,'reserve')
    return dict(free=space(),meta_available=size-used,unallocated=spare)


def fsync_dir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)


def emit(path,obj):
    with path.open('xb') as f:
        f.write(fmt.canonical(obj)+b'\n'); f.flush(); os.fsync(f.fileno())
    fsync_dir(path.parent)


def stage(fds,verify,parents,proof,cg,source_pin):
    t0=time.monotonic(); initial=admission(); low=initial['free']
    table,raw,ranges,size=plan(parents)
    check(not os.path.lexists(ART) and not os.path.lexists(ROOT/'candidate-build.json'),'fresh staging')
    def guard():
        nonlocal low
        verify(); low=min(low,space()); check(low>60*G and low+8*G>=initial['free'],'capacity drift')
        m=int(re.search(r'MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text())[1])
        check(m>8*2**20 and int((cg/'memory.swap.current').read_text())==0,'pressure')
    for fd,pin in zip(fds,d.FULL,strict=True):
        h=hashlib.sha256(); at=0; total=os.fstat(fd).st_size
        while at<total:
            if at%G==0: guard()
            piece=fmt.read(fd,at,min(8<<20,total-at)); h.update(piece); at+=len(piece)
        check(h.hexdigest()==pin,'parent SHA-256'); print('verified parent',total,flush=True)
    guard(); ART.mkdir(mode=0o700); fsync_dir(ROOT)
    stage_path=ART/'staged.v2'
    fd=os.open(stage_path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    try:
        fmt.put(fd,0,fmt.encode(table))
        for i,start,n,target in ranges:
            check(os.fstat(fd).st_size==target,'append only')
            for j in range(0,n,G):
                guard(); fmt.clone(fd,fds[i],start+j,min(G,n-j),target+j)
        check(os.fstat(fd).st_size==table['meta'][0],'range end')
        fmt.put(fd,table['meta'][0],raw); os.fsync(fd); staged=info(os.fstat(fd))
    finally: os.close(fd)
    runs=[]; guard()
    fd=os.open(stage_path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        check(staged==info(os.fstat(fd)) and staged['size']==size,'stage stat')
        for i,start,n,target in ranges:
            guard(); coverage=prior.coverage(fds[i],start,n)
            check(coverage==prior.coverage(fd,target,n),'FIEMAP mismatch')
            shared=sum(hi-lo for lo,hi in coverage); check(shared>=n-128*2**20,'shared coverage')
            runs.append(dict(parent=i,start=start,size=n,target=target,shared_bytes=shared))
        print('shared',runs,flush=True)
        # Same streaming verification as T212 plus a guard on every ~1 GiB read.
        reader=prior.pack.read; last=-G
        def bounded(file,at,n):
            nonlocal last
            if at>=last+G: guard(); last=at
            return reader(file,at,n)
        prior.pack.read=bounded
        try: whole=prior.verify_pack(fd,table)
        finally: prior.pack.read=reader
        guard(); check(info(os.fstat(fd))==staged==info(stage_path.lstat()),'file changed')
        check(fmt.read(fd,table['meta'][0],len(raw))==raw,'output metadata')
        check(fmt.LIB.renameat2(-100,os.fsencode(stage_path),-100,os.fsencode(PATH),1)==0,'rename no replace')
        fsync_dir(ART); st=info(os.fstat(fd));check(st==info(PATH.lstat()) and st['nlink']==1 and stat.S_IMODE(st['mode'])==0o600,'publication')
    finally: os.close(fd)
    guard(); status=dict(line.split() for line in (cg/'memory.events').read_text().splitlines())
    check(all(int(status[k])==0 for k in ('oom','oom_kill','oom_group_kill')) and int((cg/'memory.swap.peak').read_text())==0,'OOM or swap')
    result=dict(status='verified_stage',task=366,sha256=whole,header=sha(fmt.encode(table)),meta=sha(raw),
                artifact=st,parents=list(d.FULL),proof=proof,clones=runs,admission=initial,minimum_free=low,
                remaining=space(),seconds=time.monotonic()-t0,events=status,source_seal=source_pin)
    emit(ROOT/'candidate-build.json',result); print('verified stage',whole,st['size'])


def main():
    os.umask(0o077)
    if sys.argv[1:]==['--plan']:
        with d.hold() as (fds,verify):
            parents=[d.source(fd,i) for i,fd in enumerate(fds)]; d.mapping(parents)
            table,raw,ranges,size=plan(parents)
            print('size',size,'explicit',fmt.HEAD+len(raw),'clones',ranges,'header',sha(fmt.encode(table)),'meta',sha(raw),admission())
        return
    check(len(sys.argv)==3 and sys.argv[1]=='--build366' and sha((ROOT/'build.sha256').read_bytes())==sys.argv[2],'explicit seal')
    cg=Path('/sys/fs/cgroup'+Path('/proc/self/cgroup').read_text().strip().split('::')[1])
    check(cg.name=='engram366.service' and int((cg/'memory.max').read_text())==8*G and int((cg/'memory.swap.max').read_text())==0,'build cgroup')
    check(os.nice(0)>=10 and os.sched_getaffinity(0)=={0,1} and resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'resource controls')
    with d.hold() as (fds,verify):
        parents,proof=d.gate(fds); verify(); stage(fds,verify,parents,proof,cg,sys.argv[2])


if __name__=='__main__': main()
