"""T334 direct serial diagnostic. No CLI server, draft, peer or raw-logit retention."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import sys

LAB=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(LAB/'scripts'),str(LAB)]
import ista_loss_guard as cli
from ista_loss_guard import g,p,require
import ista_cache_identity as identity
import ista_cache_pss as pss
from probes.ista_variable_receipt import receipt
from probes.ista_pilot_framing.framing import normalize

ROOT=LAB/'.scratch/T334'
RUN=ROOT/'serial'
ORDER='SOABDCEFFECDBA'
ARMS={key:(mode,victim) for (a,b),mode in zip(('AB','CD','EF'),('uniform','low198','low189'),strict=True)
      for key,victim in ((a,'stock'),(b,'duplicate'))}
HISTORY=LAB/'.scratch/T318/serial/complete.json'
CAP=415*cli.frame.STRIDE


def sha(b):return hashlib.sha256(b).hexdigest()


def launch(folder,x,arm):
    require(folder in [RUN/(str(i)+label) for i,label in enumerate(ORDER) if label==arm],'schedule')
    argv=cli.arguments(x,g.config.PACK,folder/'raw',slot_pin=57)
    require(argv[-2]=='--tokens' and Path(argv[0])==identity.STOCK,'CLI pin')
    argv[-2:-2]=['--diag-tier-frozen','--resident-budget-gib','57']
    engine=identity.STOCK if arm=='S' else identity.ENGINE
    argv[0]=str(engine)
    env=p.env_for(folder)
    if arm in ARMS:env['LAB302_CAPS'],env['LAB313_VICTIM']=ARMS[arm]
    return argv,env,engine


def audit_logs(out,err,arm,*,rows=415):
    banner=out.partition(b'\n')[0]+b'\n'
    require(rows==415 or (rows==128 and arm=='S'),'scope')
    require(out.endswith(b'\n') and len(out.splitlines())==rows+1 and len(out)<=128+13*rows,'output')
    require(0<len(err)<=2**20 and err.endswith(b'\n') and b'\0' not in err,'stderr')
    if arm in ARMS:
        ledger=receipt.parse(banner,err,*ARMS[arm],price=True)
        require(err.endswith(b'LAB310 cli_return=0\n') and (arm not in 'BDF' or ledger['changed']>0),'missing treatment or return')
        require(len(re.findall(rb'(?m)^basalt deepseek41: VRAM expert tier ',err))==2,'VRAM drift')
    else:
        require(arm in ('S','O') and b'LAB' not in err,'disabled')
        normalize(banner,err)
        text=err.decode('utf8')
        g.match(r'expert homes of 384 per layer: main card 33, second card 0, RAM 204, file 147; main card copies 0',text)
        g.match(r'VRAM expert tier 9\.19 GiB, 33 of 384 experts per layer \(9%\); CPU pool 15 workers',text)
        g.match(r'VRAM expert tier 57 of 384 experts per layer \(33 beside the prompt workspaces\)',text)
        g.match(r'VRAM expert tier seed: 960 of 960 copy slots filled from the 204 experts a layer held in RAM',text)
        ledger={'blobs':int(g.match(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',text))}
    g.match(rf'TIER final: {240*rows} lookups: [0-9.]+% VRAM, 0\.0% second card, 0\.0% bus copy, .*; promoted 0, dropped 0,',err.decode('utf8'))
    gen=[s for s in err.splitlines() if b'basalt generate:' in s]
    require(len(gen)==3 and re.fullmatch(rb'basalt generate: RAM floor \d+\.\d GiB of \d+\.\d GiB free',gen[0]) and
            gen[1]==b'basalt generate: sampling greedy' and re.fullmatch(rb'basalt generate: prompt \d+ ms, 1 tokens in \d+ ms',gen[2]),'generation')
    return ledger


def terminal_health(stock,cg,check,unreaped_pid):
    # The direct child's PID cannot be reused until its one parent waits. Do not
    # use psutil.Process(child) or tolerate descendants during a teardown race.
    require(not stock.paired and stock.uid==g.config.UUID,'terminal scope')
    allowed={unreaped_pid} if unreaped_pid is not None else set()
    check(); g.sample(cg,'serial')
    query=['/usr/bin/nvidia-smi','-i',stock.bdf,'--format=csv,noheader,nounits']
    ident=stock.capture(*query,'--query-gpu=index,uuid,memory.free,temperature.gpu,utilization.gpu,power.draw').split(', ')
    apps=set(map(int,stock.capture(*query,'--query-compute-apps=pid').splitlines()))
    require(ident[:2]==['0',stock.uid] and apps<=allowed,'terminal GPU ownership')
    mem=stock.psutil.virtual_memory().available//2**20
    require(mem>4096 and float(ident[3])<85 and int(ident[2])>1024,'terminal safety floor')
    for name in ('correctable','nonfatal','fatal'):
        path=Path('/sys/bus/pci/devices')/stock.bdf/('aer_dev_'+name)
        require([int(s.split()[-1]) for s in path.read_text().splitlines() if s.startswith('TOTAL')]==[0],'terminal AER')
    g.recent(stock); check()
    require(set(map(int,(cg/'cgroup.procs').read_text().split()))<=allowed|{os.getpid()},'terminal cgroup')
    print('terminal health',ident,sorted(apps),mem,flush=True)


def drain(boundary,start,end,cap=CAP):
    t=boundary['cut_ns']; last=boundary['last_watch_ns']
    require(boundary['previous']==cap and type(t) is int and type(last) is int and
            start<last<=t<=boundary['watch_done_ns']<=end and boundary['phase'] in ('unreaped','exit-first') and
            end-t<=600_000_000 and end-last<=2_300_000_000,'terminal interval')


def score(folder,x,arm,argv,env,engine,maps,pid,birth,start,end,out,err,raw,memory,boundary):
    import numpy as np
    ledger=audit_logs(out,err,arm)
    if arm not in ARMS:
        cli.frame.validate(tuple(x['ids']),out,err,raw,eos_indices=tuple(x['eos_indices']))
    require(len(raw)==CAP and sys.byteorder=='little','logit size')
    logits=np.frombuffer(raw,dtype='<f4').reshape(415,cli.frame.VOCAB)
    require(np.isfinite(logits).all(),'nonfinite logits')
    lines=out.split(b'\n')[1:-1]
    require(len(lines)==415,'prediction count')
    for i,(line,pick) in enumerate(zip(lines,logits.argmax(axis=1),strict=True)):
        require(line==(f'R {i} {pick}' if i<414 else f'T {pick}').encode(),'prediction mismatch')
    r=dict(arm=arm,exit=0,pid=pid,birth=birth,start_ns=start,end_ns=end,env=env,argv_sha=sha(os.fsencode('\0'.join(argv))),
           stdout=sha(out),stderr=sha(err),logits=sha(raw),ledger=ledger,maps=identity.confirm(engine,maps),engine=identity.FILES[engine],
           profile_read=True,score=cli.plan.score(x,logits),memory=memory,bin_pss=pss.bins(memory,start,end),boundary=boundary)
    with (folder/'receipt.json').open('x') as f:json.dump(r,f,sort_keys=True,allow_nan=False)
    print('cache validated',folder.name,r['logits'],ledger,flush=True)
    return r


def reconcile(runs):
    require(1<=len(runs)<=len(ORDER),'count')
    first=runs[0]; seen={}
    historical=HISTORY.read_bytes()
    require(sha(historical)=='5030307f6958b65fefe0e82cb5145d0d9f090c292b68298e97334f16e2844e58','T318 digest')
    prior=json.loads(historical)
    require(first['logits']==prior['logits'],'historical logits')
    for i,r in enumerate(runs):
        arm=r['arm']; ledger=r['ledger']
        require(arm==ORDER[i] and r['exit']==0 and r['end_ns']>r['start_ns'] and
                (not i or runs[i-1]['end_ns']<r['start_ns']),'order')
        require(r['logits']==first['logits'] and r['score']==first['score'],'logit drift')
        drain(r['boundary'],r['start_ns'],r['end_ns'])
        require(pss.bins(r['memory'],r['start_ns'],r['end_ns'])==r['bin_pss'],'progress')
        if arm in 'SOAB': require(ledger==prior['table'][arm],'historical ledger drift')
        if arm in ARMS: require(ledger['route']==runs[2]['ledger']['route'],'route drift')
        if arm in seen: require(ledger==seen[arm],'repeat drift')
        seen[arm]=ledger
    require(len({(r['pid'],r['birth']) for r in runs})==len(runs),'reused process')
    return seen


def verify(folder):
    require(folder==RUN,'workdir'); x=cli.setup(); runs=[]
    for i,arm in enumerate(ORDER):
        sub=folder/(str(i)+arm); argv,env,engine=launch(sub,x,arm)
        r=json.loads((sub/'receipt.json').read_bytes()); out=(sub/'stdout').read_bytes(); err=(sub/'stderr').read_bytes()
        require(not (sub/'raw').exists() and r['stdout']==sha(out) and r['stderr']==sha(err) and
                audit_logs(out,err,arm)==r['ledger'] and r['env']==env and r['argv_sha']==sha(os.fsencode('\0'.join(argv))) and
                r['profile_read'] and r['engine']==identity.FILES[engine] and identity.confirm(engine,r['maps'])==r['maps'],'receipt')
        runs.append(r)
    table=reconcile(runs); metrics={}
    for control,test in ('AB','AC','AE','BD','BF','CD','EF','AD','AF'):
        a,b=table[control],table[test]
        result=pss.matched(runs,control,test)
        result.update({k:1-b[k]/a[k] for k in ('logical_bytes','active','blobs')})
        if control=='A' and test in 'DF':
            result['pass']=min(result['half_gib'])>=(1.5 if test=='D' else 4.0) and all(b[k]<=a[k] for k in ('logical_bytes','active'))
        metrics[control+test]=result
    # Valid measurement is distinct from either treatment clearing its adoption screen.
    decisions={name:metrics[name]['pass'] for name in ('AD','AF')}
    decisions['smallest_passing_cap']=189 if decisions['AF'] else 198 if decisions['AD'] else None
    return dict(order=ORDER,logits=runs[0]['logits'],plan=cli.plan.FROZEN,table=table,metrics=metrics,decisions=decisions,
                receipts=[p.digest(folder/(str(i)+arm)/'receipt.json') for i,arm in enumerate(ORDER)])


def main():
    require(sys.argv[1:]==['--cache334'] and Path.cwd()==RUN and RUN.stat().st_mode&0o777==0o700 and
            RUN.stat().st_uid==os.getuid() and not any(RUN.iterdir()),'fresh isolated service')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1].lstrip('/')
    require(cg.name=='basalt-cache334.service' and cg.parent.name=='labserial334.slice' and
            int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'cgroup')
    require(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith(('BASALT_','LAB')) for k in os.environ),'environment')
    owner=int(os.environ['SERIAL_OWNER']); birth=os.environ['SERIAL_BIRTH']
    def check():
        require(not (ROOT/'broken').exists() and Path('/proc',str(owner),'stat').read_text().rsplit(')',1)[1].split()[19]==birth,'outer leases')
        require(shutil.disk_usage(RUN).free>=32*2**30,'disk space'); g.pack_id()
        for path in (g.config.PACK,LAB/'.scratch/T042/download.lock',LAB/'.scratch/T050/download.lock',*identity.FILES):
            with path.open('rb') as f:
                try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: continue
                raise RuntimeError('missing outer lock')
    require(resource.getrlimit(resource.RLIMIT_FSIZE)==(CAP,CAP) and resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'limits')
    check(); libs=p.integrity(); x=cli.setup(); identity.identity()
    stock=g.bootstrap(g.config.plan('a1')); runs=[]
    try:
        for i,arm in enumerate(ORDER):
            runs.append(cli.run(RUN/(str(i)+arm),x,stock,cg,g.config.PACK,check,cache_arm=arm))
            reconcile(runs)
    finally:
        g.sample(cg,'final')
        stock.health('post');stock.journal();g.recent(stock);check();identity.identity()
        require(p.integrity()==libs,'runtime changed')
    report=verify(RUN)
    with (RUN/'candidate.json').open('x') as f:json.dump(report,f,allow_nan=False)


if __name__=='__main__':main()
