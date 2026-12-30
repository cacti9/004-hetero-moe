"""T354 direct-CLI-only L0 recording. No nested launches, raw stdout or logit retention."""
import fcntl, json, os, resource, shutil, sys
from pathlib import Path
from functools import partial
LAB=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(LAB/'scripts'),str(LAB)]
import ista_cache_guard as shared
from ista_cache_guard import cli,g,p,require,sha,terminal_health
from ista_cache_pss import live
import gsq_identity as identity
from probes.gsq_reader.decode import load
from probes.gsq_context import plan

ROOT=LAB/'.scratch/T354';RUN=ROOT/'serial'
CAP=128*cli.frame.STRIDE
drain=partial(shared.drain,cap=CAP)
ORDER=tuple((i,a) for i in range(8) for a in 'SOCR')
PIN='5bee5d7338b8bed1d6e737dbb633810ec2289e09198c0d03cf82de8a557cb28b'


def setup():
    p.bindings()
    raw=(LAB/'.scratch/T349/plan.json').read_bytes()
    require(sha(raw)==PIN and plan.blob(plan.build())==raw,'split pin')
    cases=json.loads(raw)['cases']
    require(len(cases)==8 and all(x['case']==i and len(x['ids'])==128 and x['ids'][0]==0 and
        not x['eos_indices'] and x['split']==('train' if i<4 else 'test') for i,x in enumerate(cases)),'split')
    return cases


def launch(folder,x,arm):
    i=x['case']
    require((i,arm) in ORDER and folder==RUN/(str(i)+arm),'schedule')
    argv=cli.arguments(x,g.config.PACK,folder/'raw',slot_pin=57)
    require(argv[-2]=='--tokens' and Path(argv[0])==identity.STOCK,'CLI pin')
    argv[-2:-2]=['--diag-tier-frozen','--resident-budget-gib','57']
    engine=identity.STOCK if arm=='S' else identity.ENGINE
    argv[0]=str(engine);env=p.env_for(folder)
    if arm in 'CR':env['LAB348_CASE']=str(i)
    return argv,env,engine


def capture(folder,i,arm):
    path=folder/'gsq.bin'
    if arm in 'SO':
        require(not os.path.lexists(path),'disabled capture')
        return None
    before=p.digest(path);rows=load(path,i)
    require(len(rows)==128 and p.digest(path)==before,'unstable capture')
    return before


def score(folder,x,arm,argv,env,engine,maps,pid,birth,start,end,out,err,raw,memory,boundary):
    ledger=shared.audit_logs(out,err,'S',rows=128)
    cli.frame.validate(tuple(x['ids']),out,err,raw,eos_indices=())
    i=x['case']; record=capture(folder,i,arm)
    r=dict(arm=arm,case=i,exit=0,pid=pid,birth=birth,start_ns=start,end_ns=end,env=env,
           argv_sha=sha(os.fsencode('\0'.join(argv))),stdout=sha(out),stderr=sha(err),logits=sha(raw),
           ledger=ledger,maps=identity.confirm(engine,maps),engine=identity.FILES[engine],
           profile_read=True,boundary=boundary,capture=record)
    with (folder/'receipt.json').open('x') as f:json.dump(r,f,sort_keys=True,allow_nan=False)
    print('validated',folder.name,flush=True)
    return r


def reconcile(runs):
    require(1<=len(runs)<=len(ORDER),'length')
    require(len({(r['pid'],r['birth']) for r in runs})==len(runs),'reused process')
    for j,r in enumerate(runs):
        i,a=ORDER[j];s=runs[4*i]
        require((r['case'],r['arm'])==(i,a) and r['exit']==0 and
                (not j or runs[j-1]['end_ns']<r['start_ns']),'order')
        drain(r['boundary'],r['start_ns'],r['end_ns'])
        require(all(r[k]==s[k] for k in ('logits','ledger','stdout')),'parity drift')
        require((r['capture'] is None)==(a in 'SO'),'treatment')
        if a=='R':require(runs[j-1]['capture']==r['capture'],'capture drift')


def verify(folder):
    require(folder==RUN,'root');cases=setup();runs=[];receipts=[]
    for i,a in ORDER:
        sub=folder/(str(i)+a);argv,env,engine=launch(sub,cases[i],a)
        raw=(sub/'receipt.json').read_bytes();receipts.append(sha(raw));r=json.loads(raw)
        require(not any(os.path.lexists(sub/name) for name in ('raw','stdout')) and
                r['stderr']==p.digest(sub/'stderr') and r['env']==env and r['argv_sha']==sha(os.fsencode('\0'.join(argv))) and
                r['profile_read'] and r['engine']==identity.FILES[engine] and identity.confirm(engine,r['maps'])==r['maps'] and
                r['capture']==capture(sub,i,a),'receipt drift')
        runs.append(r)
    reconcile(runs)
    require(len(set(r['logits'] for r in runs))==8,'repeated context')
    return dict(order=','.join(str(i)+a for i,a in ORDER),plan=PIN,receipts=receipts,
        cases=[{k:r[k] for k in ('case','logits','capture','ledger')} for r in runs[2::4]])


def main():
    require(sys.argv[1:]==['--gsq354'] and Path.cwd()==RUN and RUN.stat().st_mode&0o777==0o700 and
            RUN.stat().st_uid==os.getuid() and not any(RUN.iterdir()),'fresh isolated service')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1].lstrip('/')
    require(cg.name=='basalt-gsq354.service' and cg.parent.name=='labserial354.slice' and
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
    check();libs=p.integrity();cases=setup();identity.identity()
    stock=g.bootstrap(g.config.plan('a1'));runs=[]
    try:
        for i,a in ORDER:
            runs.append(cli.run(RUN/(str(i)+a),cases[i],stock,cg,g.config.PACK,check,gsq_arm=a))
            reconcile(runs)
    finally:
        g.sample(cg,'final')
        stock.health('post');stock.journal();g.recent(stock);check();identity.identity()
        require(p.integrity()==libs,'runtime changed')
    report=verify(RUN)
    with (RUN/'candidate.json').open('x') as f:json.dump(report,f,allow_nan=False)


if __name__=='__main__':main()
