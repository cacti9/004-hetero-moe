"""T214: paired single-row serial loss. Disabled until the build and admission evidence is pinned."""
from pathlib import Path
from contextlib import contextmanager, ExitStack
import fcntl
import signal
import shutil
import json
import math
import os
import re
import stat
import sys

LAB=Path(__file__).resolve().parents[1]
ROOT=LAB/'.scratch/T214'
sys.path[:0]=[str(LAB/'scripts'),str(LAB)]
import ista_loss_guard as cli
from ista_loss_guard import require,p,g,digest

STREAM='6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15'
LAYOUT='e18997e6f42ecc8e5cb5eae72b2c9b1aaa7cf9ab0f46d0d7a2853d7d991a94cd'
META='e263f1db816c85d3d0c24cb10671de71614043203d6e6d28c9c555ce6f947358'
L0='f9355f6754fbfb1000f575cfce97957cdfbe150cb432c051b4e72c72550590cb'
SIZE=245614625131
ORDER=('a1','b1','b2','a2')


ACCEPT_SHA='b713b428acf31d702fd674e0485445c311f59a8f372a7fcd5c8cd5e2cff6f410'
PACK_SHA='b555271bd70b12eae03f07bd5d712261ada6508b8258452a9656c51335af0279'


def accepted():
    root=LAB/'.scratch/T212'
    path=root/'receipt.json'
    require(digest(path)==ACCEPT_SHA,'unaccepted T212 receipt')
    r=json.loads(path.read_bytes())
    require(r['task']=='T212' and r['status']=='accepted' and r['service_exit']==0 and
            digest(LAB/'scripts/build_fp4_layer.py')==r['supervisor_sha256'] and r['result']['sha256']==PACK_SHA and
            r['builder_sha256']==digest(LAB/'probes/fp4_layer_build/build.py'),'derivative provenance')
    for log in ('attempted.json','monitor.jsonl','candidate.json','service.log'):
        require(digest(root/log)==r['log_hashes'][log],'T212 evidence')
    return root/'artifact'/r['result']['name'], r['result'], r['artifact']


@contextmanager
def leases(paths, lost=None):
    # A writer request is a terminal veto, even if no bytes actually changed.
    broken=[]
    def notify(*_):
        broken.append(True)
        if lost: lost()
    with ExitStack() as stack:
        stack.callback(signal.signal,signal.SIGIO,signal.signal(signal.SIGIO,notify))
        handles=[]
        for path in paths:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
            stack.callback(os.close,fd)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            fcntl.fcntl(fd,fcntl.F_SETLEASE,fcntl.F_RDLCK)
            handles.append((fd,path))
        def check():
            for fd,path in handles:
                require(not broken and fcntl.fcntl(fd,fcntl.F_GETLEASE)==fcntl.F_RDLCK and
                        os.path.samestat(os.fstat(fd),path.lstat()),'pack lease')
        check()
        yield check
        check()


def shape():
    require(digest(LAB/'probes/fp4_layer_build/build.py')=='2ce9a776497f62d7d28d85d95b8b14ee00afa7459a0d60d91acc046f08474aac','builder drift')
    from probes.fp4_layer_build import build as b
    stream=b.read_stream(STREAM)
    require(stream['type39_sha256']==L0,'stream payload')
    _,base,raw,layout=b.archive()
    table,body,meta,size=b.plan(base,raw,layout,stream,STREAM)
    require(size==SIZE and b.hexdigest(meta)==META and b.hexdigest(body)==LAYOUT,'metadata')
    require(sum(int(line.split()[-1]) for line in body.splitlines()[1:])==311040000,'layer spans')
    m=json.loads(meta); geo=m['geometry']; kv=m['gguf_kv']; head=m['tensors']['output.weight']
    require(len(kv['tokenizer.ggml.tokens'])==129280 and head['shape']==[5120,129280] and
            head['type']=='Q5_K' and head['bytes']==455065600 and
            geo['swiglu_clamp_exp'][0]==kv['deepseek41.swiglu_clamp_exp'][0]==10. and
            [geo[k] for k in ('block_count','expert_count','expert_used_count','embedding_length','expert_feed_forward_length')]==[40,384,6,5120,2304], 'head or route geometry')
    return b,table,body,meta


def verify(path,receipt,st):
    b,table,body,meta=shape()
    require(path.resolve(strict=True)==path and path.is_relative_to(LAB/'.scratch/T212') and path.name==receipt['name'] and
            re.fullmatch(r'ISTA-1214-L0-MXFP4-[0-9a-f]{32}\.basalt',path.name),'candidate path')
    require(receipt['bytes']==SIZE and receipt['layout_sha256']==LAYOUT and receipt['meta_sha256']==META and
            receipt['parent_sha256']==p.pilot.ISTA and receipt['type39_sha256']==L0 and receipt['stream_sha256']==STREAM and
            receipt['shard_sha256']==b.stream.SHARD_SHA and b.is_sha(receipt['sha256']),'receipt identity')
    off,n,_=table['experts']
    table['experts']=(off,n,bytes.fromhex(receipt['experts_sha256']))
    header=b.pack.encode(table)
    require(b.hexdigest(header)==receipt['header_sha256'],'header pin')
    def check():
        g.pack_id()
        s=path.lstat()
        require(st=={k:getattr(s,'st_'+k) for k in ('dev','ino','size','ctime_ns','mtime_ns','mode','nlink','uid','gid')} and
                stat.S_ISREG(s.st_mode) and s.st_size==SIZE and stat.S_IMODE(s.st_mode)==0o600 and s.st_uid==os.getuid() and s.st_nlink==1,'stat continuity')
    check()
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        require(b.source(fd,SIZE)==st,'opened identity')
        for off,data in [(0,header),(table['experts.layout'][0],body),(table['meta'][0],meta)]:
            require(os.pread(fd,len(data),off)==data,'candidate section')
    finally:
        os.close(fd)
    check()
    return check


def compare(proofs):
    require(tuple(proofs)==ORDER,'cohort order')
    runs=list(proofs.values())
    require(len({(r['pid'],r['birth']) for r in runs})==4 and all(a['end_ns']<b['start_ns'] for a,b in zip(runs,runs[1:])),'instances')
    require(all(r['lookups']==99600 and r['exit']==0 and r['score']['plan_sha256']==cli.plan.FROZEN and
                r['score']['answer_tokens']==29 and len(r['score']['per_turn'])==18 for r in runs),'complete runs')
    def summary(values):
        require(all(math.isfinite(v) and v>=0 for v in values),'NLL')
        a,b,c,d=values
        return dict(abba=values,delta=math.fsum((b,c,-a,-d))/2,pairs=[b-a,c-d],stock_repeat=d-a,hybrid_repeat=c-b)
    report={key:summary([r['score'][key] for r in runs]) for key in ('mean_answer_nll','mean_turn_nll')}
    turns=[]
    for i in range(18):
        data=[r['score']['per_turn'][i] for r in runs]
        require(len({(t['turn'],t['family'],t['answer_tokens']) for t in data})==1 and data[0]['turn']==i+1,'turn mismatch')
        turns.append(dict(turn=i+1,family=data[0]['family'],tokens=data[0]['answer_tokens'],**summary([t['mean_answer_nll'] for t in data])))
    report.update(per_turn=turns,tiers=[r['tier'] for r in runs],same_stock=runs[0]['logits']==runs[3]['logits'],same_hybrid=runs[1]['logits']==runs[2]['logits'])
    return report


def main():
    require(sys.argv[1:]==['--compare-l0'],'explicit launch')
    folder=Path.cwd()
    require(folder==ROOT/'abba' and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid() and not any(folder.iterdir()),'fresh directory')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    require(cg.name=='basalt-loss-l0.service' and int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'cgroup')
    require(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'environment')
    require(digest(Path(cli.__file__))=='e2f0cfe604fde9995867942bb72092d861f54766d10012d8bc4ddc5b831613a2','loss supervisor')
    candidate,receipt,st=accepted()
    # The external supervisor owns the locks before service start until publication.
    owner=int(os.environ['SERIAL_OWNER'])
    owner_start=os.environ['SERIAL_BIRTH']
    def held():
        require(cg.parent.name=='labserial214.slice' and not (ROOT/'broken').exists() and
                Path('/proc',str(owner),'stat').read_text().rsplit(')',1)[1].split()[19]==owner_start,'lease owner gone')
        for path in (candidate,g.config.PACK,LAB/'.scratch/T042/download.lock',LAB/'.scratch/T050/download.lock'):
            with path.open('rb') as handle:
                try: fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: continue
                raise RuntimeError('outer lock not held')
    report=cohort(folder,cg,candidate,receipt,st,held)
    (folder/'candidate.json').write_text(json.dumps(report,allow_nan=False,indent=2))
    print('complete paired serial',report['mean_answer_nll'],report['mean_turn_nll'],flush=True)


def cohort(folder,cg,candidate,receipt,st,held):
    audit=verify(candidate,receipt,st)
    def check():
        held(); audit()
        require(shutil.disk_usage(folder).free>=32*2**30,'space')
    check(); libs=p.integrity(); x=cli.setup()
    stock=g.bootstrap(g.config.plan('a1'))
    runs={}
    try:
        for name in ORDER:
            model=candidate if name.startswith('b') else g.config.PACK
            r=cli.run(folder/name,x,stock,cg,model,check)
            log=(folder/name/'stderr').read_text()
            r['tier']['promoted']=int(g.match(r'TIER final: 99600 lookups: .*; promoted (\d+), dropped 0,',log))
            runs[name]=r
    finally:
        stock.health('post'); stock.journal(); g.recent(stock); g.sample(cg,'final')
        require(p.integrity()==libs,'library drift')
        verify(candidate,receipt,st)
        require(accepted()==(candidate,receipt,st),'receipt changed')
    report=compare(runs)
    report.update(candidate=receipt['sha256'],stock=p.pilot.ISTA,plan=cli.plan.FROZEN)
    return report


if __name__=='__main__': main()
