"""T408. Reuse the T401/T402 supervisor and exact T389 workload; no daily image writes."""
import inspect,os,sys,types,json
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched9 as orig
from matched9 import base,need,sha,svc
from install_p150 import LITE,LITE_SHA,tree,stamp,FAST_AUDITS
from dual9 import change
from audit10b import transfers
stage=base/'T408'
AUDIT='1fdc4efa9d71ed15868c52a73e2b15b35b7c45e96f60a3e5ccf5673451eed87f'

def candidate(mode):
    need(mode==LITE,'mode')
    prior,pack,verify=svc.artifacts('ram2')
    runtime=stage/'runtime';exe=runtime/'bin/basalt'
    need(tree(runtime)=={**tree(prior.parents[1]),'bin/basalt':LITE_SHA},'runtime drift')
    initial=stamp(exe)
    def guard():
        verify();need(stamp(exe)==initial,'lite changed')
    return exe,pack,guard

def setup(label):
    need(label in ('audit','bench'),'label')
    file=here/'matched9.py';need(sha(file)=='306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027','T401 supervisor')
    need(sha(base/'T407/audit/complete.json')==FAST_AUDITS['T407'],'writer qualification')
    s=change(file.read_text(),'exe,pack,verify=svc.artifacts(mode)','exe,pack,verify=candidate(mode)')
    s=change(s,'T401/audit/complete.json','T408/audit/complete.json')
    # Audit used 72G. Measure uncapped cache growth with the same 82G envelope as T402 for both starts.
    if label=='audit':
        s=change(s,'MemoryMax=82G','MemoryMax=72G');s=change(s,'==82*svc.GIB','==72*svc.GIB')
    s=change(s,"    print('TT',", "    print('AVAILABLE',svc.psutil.virtual_memory().available,flush=True)\n        print('TT',")
    m=types.ModuleType('lite11');m.__file__=str(Path(__file__).resolve());m.candidate=candidate
    exec(compile(s,'T408-supervisor','exec'),vars(m))
    m.setup('audit' if label=='audit' else 'ram')
    m.task='T408';m.root=stage/label;m.unit='p150-lite408.service';m.dual=LITE;m.single='ram';m.AUDIT=AUDIT
    m.A.BUDGET='39.50'
    code=change(inspect.getsource(m.A.check_logs),"(192 if BUDGET=='53.50' else 213)","141 and BUDGET=='39.50'")
    m.A=types.SimpleNamespace(**vars(m.A));exec(compile(code,'T408-log-check','exec'),vars(m.A))
    m.schedule=[(LITE,'dev')] if m.dev else [(LITE,'forward'),(LITE,'reverse')]
    m.DUAL_PINS={**m.DUAL_PINS,LITE:LITE_SHA}
    raw=m.details
    def details(text,mode):
        result=raw(text,mode)
        if m.dev:result.update(transfers(text))
        else:need(not any(x in text for x in ('BH NOC','BH BYTE','BH150R')),'debug mode')
        for i in range(40):
            need(text.count(f'BH homes L={i} primary=30 ram=141 file=138 card=75 RAM_ranks=30:54,130:245')==1,'lite homes')
        return result
    m.details=details
    return m

if __name__=='__main__':
    os.umask(0o077);label,action=sys.argv[1:];m=setup(label)
    if action=='inside':m.inside()
    elif action=='launch':candidate(LITE);m.launch(label)
    elif action=='check':print(m.pin,m.schedule,m.A.flags()['argv'])
    else:raise ValueError(action)
