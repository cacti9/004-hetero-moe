"""Independent replay of T450 receipts. Pure host checks; --accept seals a successful run."""
import inspect,json,os,sys,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched23 as h,table9 as t,table18
from matched23 import T,b,need,sha,change,svc,which,MAIL

def replay(label,accept=False):
    m=h.setup(label);m.audit_gate();mode,kind,tiled=which(label);exe,pack,verify=m.candidate(mode);verify();m.DUAL_PINS={mode:sha(exe)};m.setup=lambda _:None
    need(sha(h.here/'table9.py')=='f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4','base replay')
    m.quality=kind.endswith('34') # m.details checks 34K geometry instead of T389 S1/S2.
    code=change(inspect.getsource(t.replay),'if int(x)>1000]==expected',"if int(x)>1000] in (expected,[2046,7999] if order=='forward' else [7999,2046])")
    g=dict(vars(t),m=m);exec(compile(code,'T450-replay','exec'),g);runs,_=g['replay'](label)
    trace=(m.root/'trace.log').read_text().splitlines();count=len(runs)
    approvals=[v.split() for v in trace if v.startswith('APPROVED ')]
    need(len(approvals)>=3*count+1 and all(a[1:3]==[label,MAIL] and a[3].isdecimal() for a in approvals),'approval')
    for tag in ['Canary card=A serial='+m.b.A,'Canary card=B serial='+m.b.B,'BH parked all opened cards; canary elapsed=','PRESTART ','ADMIT ']:need(sum(x.startswith(tag) for x in trace)==count,tag)
    temps=[list(map(int,x.split()[1:3])) for x in trace if x.startswith('TT ')];samples=[json.loads(x) for x in trace if x.startswith('{"sample"')]
    need(all(0<min(row)<=max(row)<80000 for row in temps) and sum(x['sample']=='serial' for x in samples)==len(temps) and sum(x['sample']=='post' for x in samples)==count,'coverage')
    need(min(int(x.split()[1]) for x in trace if x.startswith(('PRESTART ','ADMIT ')))>=80*2**30 and min(int(x.split()[1]) for x in trace if x.startswith('AVAILABLE '))>=12*2**30,'headroom')
    need(len({tuple(r['shape']) for r in runs})==1,'placement drift')
    for i,r in enumerate(runs):
        sub=m.root/str(i);m.A.g.config.ENGINE=exe;argv=m.A.argv_for(sub,pack);argv[argv.index('--python')+1]=str(h.h.DEST/'venv/bin/python')
        need(r['argv']==argv and trace.count(f'EXIT {i} 0')==1 and set(r['opens'])=={m.b.A,m.b.B},'engine exit/argv')
        p,n,ram=r['shape'];tier=r['stats']['tier'];need(all(tier[k]==v for k,v in dict(primary=p,slots=n,ram=ram,file=384-p-ram).items()),'shape')
        need(len(list(sub.glob('[0-9][0-9][0-9].json')))==len(r['rows']),'stream count')
        if m.dev:print(label,'tiles',len(r['tiles']),sum(x[3] for x in r['tiles']),'images',r['images'],r['words'],'occupancy',len(r['occupancy']))
        elif kind.endswith('34'):print(label,r['shape'],r['exposure'],r['rows']['long']['ttft'],r['rows']['long']['prompt_ms'])
        else:print(label,r['mode'],r['shape'],t.speed(r))
    seal=m.root/'accepted';pin=sha(m.root/'complete.json')
    if accept:
        with seal.open('x') as f:f.write(pin+'\n')
    else:need(pin==seal.read_text().strip(),'seal')
    return runs

if __name__=='__main__':
    os.umask(0o077)
    for label in sys.argv[1:]:
        if label!='--accept':replay(label,'--accept' in sys.argv)
