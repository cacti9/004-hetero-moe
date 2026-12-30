"""T411/T412: same audited T401 supervisor, native placements and two-file identity. No IQ2 payload dependencies."""
import inspect,os,sys,types,re,json
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched9 as orig
from matched9 import base,need,sha,svc
from install_p150 import tree,stamp,FAST_AUDITS,DEST,MANIFEST,DUAL_MANIFEST,DUAL_RECEIPT,FAST_COMMIT
from dual9 import change
from audit10b import transfers
import p150_native as mx
stage=base/'T411';solo=mx.SOLO;dual=mx.DUAL
AUDIT='57499dbb119e705b3364b7738043d47a0f18df205cb92ed1806d5a50992e5180'

def candidate(mode):
    need(mode in mx.PINS,'mode')
    watched=mx.watch_parts(base/'T410/receipt.json',svc.HOME_FS)
    need(sha(DEST/'pins.json')==MANIFEST and sha(DEST/'dual-pins.json')==DUAL_MANIFEST and (DEST/'fast-pins.json').read_bytes()==FAST_COMMIT,'prior deployment')
    data=json.loads((DEST/'pins.json').read_bytes());runtime=stage/mode;exe=runtime/'bin/basalt'
    need(tree(runtime)=={**data['trees']['speed'],'bin/basalt':mx.PINS[mode]} and tree(DEST/'venv')==data['trees']['venv'] and sha(Path('/usr/bin/python3'))==data['python'],'runtime drift')
    if mode==dual:
        files=json.loads((DEST/'dual-pins.json').read_bytes());need(files['source']==DUAL_RECEIPT,'bank seal')
        for name in ('ids.bin','bank.bin'):
            p=svc.bank_path(mode)/name;watched[p]=stamp(p)
            need(watched[p][1:]==files['files'][str(p.relative_to(DEST))][1:] and svc.command('findmnt','-nro','UUID','-T',str(p))==svc.RESOURCE_FS,'bank drift')
    watched[exe]=stamp(exe)
    def guard():
        for p,v in watched.items():need(stamp(p)==v,'drift '+str(p))
    guard();return exe,mx.PARTS[0],guard

def patch_logs(m):
    # Do not edit the frozen A protocol or its imported modules.
    a=types.SimpleNamespace(**vars(m.A));g=types.SimpleNamespace(**vars(a.g));a.g=g
    code=inspect.getsource(g.placements)+'\n'+inspect.getsource(g.budget_metrics)
    code=change(code,'(30|31)',r'(\d+)');code=change(code,'299151360',str(mx.SLOT),2)
    code=change(code,'(ram == limit or (limit == 222 and 210 <= ram < limit))','(66 <= ram <= limit == 84)')
    code=change(code,'50 <= slots <= 60','2 <= primary <= 8 and primary < slots <= 45')
    code=change(code,', exact_t181=primary == 31 and slots == 55 and ram == limit','')
    exec(compile(code,'T411-placements','exec'),vars(g))
    code=inspect.getsource(a.placement_history)+'\n'+inspect.getsource(a.check_logs)
    code=change(code,'50<=n<=60','2<=m<=8 and m<n<=45')
    code=change(code,"tier['ram']==(192 if BUDGET=='53.50' else 213)","66<=tier['ram']<=84 and BUDGET=='59.50'")
    if m.fixed:
        diag='diag-tier-ram=72 ' if m.dev else 'diag-tier-ram=72 diag-tier-vram=16 '
        code=change(code,'reserve=2304MiB resident-budget=', 'reserve=2496MiB '+diag+'resident-budget=')
    exec(compile(code,'T411-checks','exec'),vars(a));m.A=a

def setup(label):
    need(label in ('audit','fixed','speed','quality'),'label');file=here/'matched9.py'
    need(sha(file)=='306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027','supervisor')
    need(sha(base/'T407/audit/complete.json')==FAST_AUDITS['T407'],'writer qualification')
    s=change(file.read_text(),'exe,pack,verify=svc.artifacts(mode)','exe,pack,verify=candidate(mode)')
    s=change(s,'T401/audit/complete.json','T411/audit/complete.json')
    s=change(s,"    if dev:extra.update", "    if mode==single:extra={}\n    if dev:extra.update")
    s=change(s,";b.check_fds(ids['engine'],cards)",";need({str(p) for p in mx.PARTS}<=b.check_fds(ids['engine'],cards),'native descriptors')")
    s=change(s,"    need({(v['primary'],v['slots']) for v in stats['attachments']}==({(16,35)} if single=='iq2' else {(30,55)}),'dynamic attachments')", "    need(all(v['primary']==tier['primary'] and v['primary']<v['slots']<=45 for v in stats['attachments']),'dynamic attachments')")
    # T391 allows up to 2,560 tokens: at 8 tok/s this already exceeds the old 300 s wall timeout.
    if label=='quality':
        s=change(s,"else base/ref/'workload.py'", "else here/'transport12.py'")
        s=change(s,'time.monotonic()+315','time.monotonic()+615')
    s=change(s,'RuntimeMaxSec=3600',f"RuntimeMaxSec={28800 if label=='quality' else 7200 if label=='speed' else 2200}")
    s=change(s,"        print('TT',", "        print('AVAILABLE',svc.psutil.virtual_memory().available,flush=True)\n        print('TT',")
    s=change(s,"        with (root/'complete.json').open", "        need(len({tuple(r['shape']) for r in runs})==1,'unmatched placement')\n        with (root/'complete.json').open")
    m=types.ModuleType('native12');m.__file__=str(Path(__file__).resolve());m.candidate=candidate;m.mx=mx
    exec(compile(s,'T411-supervisor','exec'),vars(m));m.setup('audit' if label=='fixed' else label);m.fixed=label!='audit';patch_logs(m)
    if m.quality:
        from transport12 import client600
        m.A.client=client600(m.A.client)
    m.task='T412' if m.fixed else 'T411';m.root=base/m.task/label;m.unit='p150-matched12.service';m.dual=dual;m.single=solo;m.AUDIT=AUDIT
    gate=m.audit_gate
    def audit_gate():
        gate()
        if not m.dev:need(mx.FIXED and sha(base/'T412/fixed/complete.json')==mx.FIXED,'fixed parity gate')
    m.audit_gate=audit_gate
    m.schedule=[(dual,'dev')] if m.dev else [(solo,'forward'),(dual,'forward')]
    if label=='speed':m.schedule.extend([(dual,'reverse'),(solo,'reverse')])
    m.DUAL_PINS=mx.PINS;m.SERIAL_PINS={}
    if m.fixed:
        # Match 59.50 GiB requested and the actual 72 RAM homes of the T411 audit.
        original=m.A.argv_for
        def fixed(sub,pack):
            argv=original(sub,pack);argv[argv.index('--vram-reserve-mib')+1]='2496';argv[-4:-4]=['--diag-tier-ram','72']
            if not m.dev:argv[-4:-4]=['--diag-tier-vram','16']
            return argv
        m.A.argv_for=fixed
    raw=m.details
    def details(text,mode):
        shape=list(mx.geometry(text,mode));result={'shape':shape}
        if not m.dev:need(tuple(shape)==mx.SHAPE,'unmatched T412 placement')
        if mode==solo:return result
        result.update(raw(text,mode))
        if m.dev:
            result.update(transfers(text));p,n,r=shape
            checks=[list(map(int,row)) for row in re.findall(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)',text)]
            need(checks and checks[0]==[0,40*n,40*n,3000,0] and all(conf==0 and h==3000 and 40*p<=g<=total<=45*40 for _,g,total,h,conf in checks),'exclusive GPU/card occupancy')
            result['occupancy']=checks
        else:need(not any(x in text for x in ('BH NOC','BH BYTE','BH150R','BH occupancy')),'debug mode')
        return result
    m.details=details
    return m

if __name__=='__main__':
    os.umask(0o077);label,action=sys.argv[1:];m=setup(label)
    if action=='inside':m.inside()
    elif action=='launch':
        for arm in set(a for a,_ in m.schedule):candidate(arm)
        m.launch(label)
    elif action=='check':
        print(m.pin,m.schedule,m.A.flags()['argv'][-8:]);need(m.A.flags()['requested_budget_bytes']==63887638528,'budget')
        for arm,pin in mx.PINS.items():need(sha(stage/arm/'bin/basalt')==pin,'runtime pin')
    else:raise ValueError(action)
