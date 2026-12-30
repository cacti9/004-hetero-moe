"""T384: selected MXFP4 ranges only. Resume verifies all finished slices before reuse."""
from pathlib import Path
import concurrent.futures as cf,hashlib,sys,os,threading,fcntl,struct,shutil,types,json,io,time,re,http.client
lab=Path(__file__).resolve().parents[2];base=lab/'.scratch';out=base/'T384';root=out/'fp4_hot'
REV='1589ebaad349c28fa53ee02584ff0b48c1728522'; SIZE=18800640; LIMIT=28250000000
sha=lambda data:hashlib.sha256(data).hexdigest()
def check(v,s):
    if not v:raise ValueError(s)
def pinned(p,h):
    b=p.read_bytes();check(sha(b)==h,p.name);return b
client=lab/'probes/iq_source/get_fixture.py';pinned(client,'4c5481c87db16a1f40b71c0816bf94da4f4dffe0c459a07ff0f9703c68b6af2d');sys.path.insert(0,str(client.parent));import get_fixture as g
meta=json.loads(pinned(base/'T126/api2.json','2d5c97f24d1d315166e938afb1b2031ee43e0a2a7883c7fb8e58259ac6b99193'))
check(meta['sha']==REV==g.REV and meta['id']=='deepseek-ai/DeepSeek-V4.1-Flash-1214','revision')
files={f['rfilename']:f for f in meta['siblings']};index=json.loads(pinned(base/'T126/official-model.safetensors.index.json','defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e'),object_pairs_hook=g.unique)['weight_map']
def selected():
    data=pinned(base/'T003/basalt/data/profiles/deepseek41-40x384.prof','4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4')
    layers=[[] for _ in range(40)]
    for l,e in struct.iter_unpack('<HH',data[20:20+4*15360]): layers[l].append(e)
    check(all(sorted(r)==list(range(384)) for r in layers),'profile order')
    check(sha(b''.join(struct.pack('<i',e) for row in layers for e in row[245:320]))=='ba4f7354b8d8a636b77da2f0532b63f5d12b4dcc1d202ca58235c3d5e00cf1a2','cold ID control')
    return [(l,e) for l,row in enumerate(layers) for e in row[55:93-l%2]]
keys=selected();check(len(keys)==1500,'selection');ids=b''.join(struct.pack('<i',e) for l,e in keys)
lock=threading.Lock();stop=threading.Event()
def space(extra=0):check(shutil.disk_usage(out).free>=60*2**30+extra,'60 GiB reserve')
def append(row):
    ledger.write(json.dumps(row,separators=(',',':'))+'\n');ledger.flush();os.fsync(ledger.fileno())
def source(i):
    name=f'model-{i:05d}-of-00048.safetensors';f=files[name];lfs=f['lfs']['sha256'];total=f['size']
    check(3<=i<=42 and total==f['lfs']['size'] and re.fullmatch('[a-f0-9]{64}',lfs),'shard')
    return name,lfs,total

def read(i,start,n):
    global used
    name,lfs,total=source(i);check(0<=start<start+n<=total and n<=36*2**20,'bounds')
    if i==3:
        data=os.pread(local.fileno(),n,start);check(len(data)==n,'local read');return data
    url=f"https://huggingface.co/{meta['id']}/resolve/{REV}/{name}"
    stream=types.FunctionType(g.stream.__code__,dict(vars(g),SHA=lfs,TOTAL=total,URL=url))
    for retry in range(4):
        with lock:
            check(not stop.is_set() and used+n<=LIMIT,'stopped or range budget');space(2**30)
            append(dict(request=[i,start,n],lfs=lfs));used+=n
        b=io.BytesIO();h=hashlib.sha256()
        try:
            tag=stream(start,n,b,h);check(b.tell()==n,'short body')
            with lock:append(dict(received=[i,start,n],sha=h.hexdigest(),etag=tag))
            return b.getvalue()
        except (g.Stop,OSError,http.client.HTTPException) as ex:
            why=str(ex) if isinstance(ex,g.Stop) else type(ex).__name__
            with lock:
                append(dict(failure=[i,start,n],reason=why,read=b.tell()));print('range failure',i,start,why,flush=True)
            if retry==3 or (isinstance(ex,g.Stop) and why not in ('status 429','status 500','status 502','status 503','status 504','short body')):raise RuntimeError(why) from None
            if stop.wait((60 if why=='status 429' else 2)*(retry+1)):raise RuntimeError('stopped')

def header(i):
    def field(suffix,start,n):
        p=out/'headers'/f'{i}.{suffix}'
        if p.exists():
            val=p.read_bytes();check(len(val)==n and (sha(val)==prior.get((i,start,n)) or i==3 or (i==4 and start==0 and sha(val)=='582428514190f83e4798e80120b87f1fdcfc9c41facd1929b0ea7e1a18538285')),'prior header')
            if i==3:check(val==read(i,start,n),'stored local header')
            return val
        val=read(i,start,n)
        with p.open('xb') as fp:fp.write(val)
        return val
    name,lfs,total=source(i);n=int.from_bytes(field('length',0,8),'little');check(0<n<=1048576,'header size')
    h=field('header',8,n);items=json.loads(h,object_pairs_hook=g.unique);items.pop('__metadata__',None)
    check(set(items)=={k for k,v in index.items() if v==name},'index mismatch')
    last=0
    for a,b in sorted(e['data_offsets'] for e in items.values()):
        check(type(a)==type(b)==int and a==last<b,'span');last=b
    check(last+8+n==total,'shard boundary');spans=[]
    for j,(l,e) in enumerate(keys):
        if l+3!=i:continue
        pos=j*SIZE
        for w,r,k in [('w1',2304,5120),('w3',2304,5120),('w2',5120,2304)]:
            for kind,dtype,width in [('weight','I8',k//2),('scale','F8_E8M0',k//32)]:
                key=f'layers.{l}.ffn.experts.{e}.{w}.{kind}';t=items[key];a,b=t['data_offsets']
                check(index[key]==name and t['shape']==[r,width] and t['dtype']==dtype and b-a==r*width,'tensor '+key)
                spans.append((8+n+a,b-a,pos));pos+=b-a
        check(pos==(j+1)*SIZE,'record size')
    jobs=[]
    for start,length,dest in sorted(spans):
        if not jobs or jobs[-1][1]+jobs[-1][2]!=start or jobs[-1][2]+length>36*2**20:jobs.append([i,start,0,[]])
        jobs[-1][2]+=length;jobs[-1][3].append((dest,length))
    return jobs

def populate(job):
    i,start,n,parts=job;key=(i,start,n)
    def replay():return b''.join(os.pread(fd,count,pos) for pos,count in parts)
    if key in done:
        check(sha(replay())==done[key],'resume mismatch');return
    check(online,'unfinished source');buf=read(i,start,n);off=0
    for pos,count in parts:
        check(os.pwrite(fd,memoryview(buf)[off:off+count],pos)==count,'short write');off+=count
    check(off==n and replay()==buf,'readback')
    with lock:append(dict(saved=key,sha=sha(buf)))

def parallel(fn,jobs):
    with cf.ThreadPoolExecutor(max_workers=7) as pool:
        fs=[pool.submit(fn,v) for v in jobs]
        try:
            for k,f in enumerate(cf.as_completed(fs)):
                f.result()
                if k%100==0: print(fn.__name__,k+1,'/',len(fs),'reserved',used,flush=True)
        except BaseException:
            stop.set()
            for f in fs:f.cancel()
            raise
        return [f.result() for f in fs]

def main():
    global ledger,local,used,done,prior,online,fd
    os.umask(0o077);online=sys.argv[1:]==['--selected'];check(online or sys.argv[1:]==['--verify'],'mode')
    (out/'headers').mkdir(mode=0o700,parents=True,exist_ok=True);root.mkdir(exist_ok=True)
    ledger=(out/'ranges.jsonl').open('a+');fcntl.flock(ledger,fcntl.LOCK_EX|fcntl.LOCK_NB);ledger.seek(0);logs=list(map(json.loads,ledger))
    used=sum(x['request'][2] for x in logs if 'request' in x)+8 # 4.length was the pinned transport preflight
    prior={tuple(x['received']):x['sha'] for x in logs if 'received' in x};done={tuple(x['saved']):x['sha'] for x in logs if 'saved' in x}
    name,lfs,total=source(3);local=(base/'T197'/name).open('rb');check(hashlib.file_digest(local,'sha256').hexdigest()==lfs,'T197')
    path=out/'source.bin';new=not path.exists();space(32*2**30+(SIZE*1500 if new else 0));check(not new or (online and not done),'source missing')
    jobs=sum(parallel(header,range(3,43)),[]);check(sum(j[2] for j in jobs)==SIZE*1500 and len(jobs)<=3200,'payload')
    plan=json.dumps(dict(rev=REV,keys=keys,jobs=jobs),separators=(',',':')).encode()
    for dst,payload in [(out/'plan.json',plan),(root/'ids.bin',ids)]:
        if not dst.exists():
            with dst.open('xb') as fp:fp.write(payload)
        check(dst.read_bytes()==payload,'plan drift')
    print('plan',sha(plan),'ids',sha(ids),'jobs',len(jobs),'remote payload',sum(j[2] for j in jobs if j[0]!=3),flush=True)
    fd=os.open(path,(os.O_RDWR if online else os.O_RDONLY)|os.O_NOFOLLOW|(os.O_CREAT|os.O_EXCL if new else 0),0o600)
    if new:os.posix_fallocate(fd,0,SIZE*1500)
    check(os.fstat(fd).st_size==SIZE*1500,'stage length');parallel(populate,jobs);os.fsync(fd);os.close(fd)
    with path.open('rb') as fp:print('COMPLETE',hashlib.file_digest(fp,'sha256').hexdigest(),used,flush=True)
if __name__=='__main__':main()
