"""T448: frozen T389 pair on the private T447 dual. No hardware in --check or replay."""
import inspect,json,os,re,stat,sys,time,types
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched18 as h,table18,build22 as b, stripe22 as d
from matched18 import need,sha,stamp,svc,c,base,DEST,change
stage=base/'T448'; TASK='T448'; APPROVAL=NEXT='4a6108d7-f5bc-4196-88a4-e6528d8e5dea'
ELF='3fe38edcb40e4d94efe1e017cb99a11cb0f9931b00973f62e8c804123b262e76'
BUILD='79fb1480285d62272efb0d91e7bfcbd152a869d4826d94d39eec5954c06e2e70'
BASELINE='85c5d2b700c9ad8a3eeb4901ecd78d9999a7461e7b2b78a5e31388f85703f3c8'
SERVICE='68fa0f3e51532dba951384fed19bf5d57594bd838bf5fa47156ce95eba5cd9ba'
CHECK='67b1a2d5b618ccead4e1e6928ac52f15550269d28c244c445811fd667ce66361'
AUDIT='5d9299212593430957ceb414a15f43996e416610cae2cffb9aa16510d3cc303a'

def frozen():
    # The single-card T388 executable was explicitly retired by T444. It is
    # not a benchmark input here; validate every other line of the sealed list.
    lines=(base/'T389/start.sha256').read_text().splitlines()
    need(len(lines)==9 and sha(base/'T389/start.sha256')=='c623f0eaf945f9cb70f421401e4510979634ca73d89382707d08596c60373288','freeze')
    for line in lines:
        pin,rel=line.split();p=base.parent/rel
        if rel=='.scratch/T388/bin/basalt':need(not os.path.lexists(p) and pin=='9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791','retired control')
        else:need(sha(p)==pin,rel)

def permit(label):
    h.private(stage);p=stage/'permit';before=stamp(p)
    need(label in ('audit','long') and before[2]<300 and stat.S_IMODE(p.stat().st_mode)==0o600 and not (stage/'closed.json').exists(),'closed')
    obj=json.loads(p.read_bytes());end=obj['until']
    need(stamp(p)==before and obj==dict(mailbox=APPROVAL,elf=ELF,label=label,until=end) and 1798477237<=time.time()<end<=time.time()+2000,'permit')
    return end

def authorize(label):
    end=permit(label);h.inactive();print('APPROVED',label,APPROVAL,ELF,end,flush=True)

def candidate(mode):
    need(mode==c.DUAL and svc.bank_path(mode)==c.BANK and svc.CANARY_RELEASED,'dual T400')
    guard=d.sealed();paths=[Path(svc.__file__),d.T/'build.json',d.T/'check.json',b.exe]
    watch={p:stamp(p) for p in paths}
    need([sha(p) for p in paths]==[SERVICE,BUILD,CHECK,ELF],'service or build receipt')
    build=json.loads(paths[1].read_bytes());test=json.loads(paths[2].read_bytes())
    need(build['control']==c.CANDIDATE and build['receipt']==d.SEAL and build['elf']==ELF and all(sha(Path(p))==v for p,v in build['inputs'].items()),'T447 drift')
    need(test['build']==BUILD and test['log']==sha(d.T/'check.log') and test['test']==sha(d.T/'check'),'host parity')
    need(b.tree(b.runtime)=={**b.tree(b.template),'bin/basalt':ELF},'candidate tree')
    def verify():
        guard();need(all(stamp(p)==st for p,st in watch.items()),'candidate drift')
    verify();return b.exe,d.source,verify

def canary(cards,fds):
    svc.canary.run(svc,cards,fds);svc.health('speed2',pre=True,cards=cards)

def descriptors(pid,cards):
    paths=svc.binding.check_fds(pid,cards);need(str(d.data) in paths,'stripe descriptor');return paths

def setup(label,*,replay=False,baseline=False):
    need(sha(here/'matched18.py')=='4d12f420e399dde1b5a7cd9238355588789f5973b4da8d943ef2537fcba8c008' and label in ('audit','long'),'T436 supervisor')
    # Retain membership, locks, all observers and workload gates. Add KAT before
    # the session timer and after idle checks, bound to the two held lock FDs.
    patch='''    s=change(s,"    sp.run(['sha256sum','--quiet','-c',base/ref/'start.sha256'],cwd=lab,check=True)","    frozen22()")
    m.frozen22=frozen22
    if not baseline22:
        s=change(s,'        audit_gate();runs=', '        global fds22\\n        fds22=(lock.fileno(),old.fileno())\\n        audit_gate();runs=')
        s=change(s,'    sensors=[next(', '    canary22(cards,fds22)\\n    sensors=[next(')
        s=change(s,'    if dev:extra.update(', '    extra["BASALT_STQ_STRIPE"]=stripe22\\n    if dev:extra.update(')
        m.canary22,m.stripe22=canary22,stripe22
'''
    code=change(inspect.getsource(h.setup),"    exec(compile(s,'T436-supervisor'",patch+"    exec(compile(s,'T436-supervisor'")
    g=dict(vars(h),baseline22=baseline,frozen22=frozen,canary22=canary,stripe22=str(d.data));exec(compile(code,'T448-supervisor','exec'),g)
    m=g['setup'](label,replay=True)
    m.task,m.root,m.unit,m.__file__=TASK,stage/label,'p150-matched448.service',str(Path(__file__).resolve())
    if baseline:
        m.task,m.root='T437',base/'T437/long';return m
    m.permit,m.authorize,m.candidate=permit,authorize,candidate;m.DUAL_PINS={c.DUAL:ELF}
    m.b=types.SimpleNamespace(**vars(m.b));m.b.check_fds=descriptors
    def gate():
        if not m.dev:
            p=stage/'audit/complete.json';need(AUDIT and sha(p)==AUDIT,'sealed audit')
            r,=json.loads(p.read_bytes())['runs'];need(r['exe']==ELF and r['exact'] and r['images']==80 and r['words']==4800 and min(r['stripe'][:2])>0,'audit coverage')
    m.audit_gate=gate;raw=m.details
    def details(text,mode):
        result=raw(text,mode);rows=[list(map(int,x)) for x in re.findall(r'STQ22 BYTES async=(\d+),(\d+) prompt=(\d+),(\d+)',text)]
        need(text.count('STQ22 DIRECT records=7680 alignment=4096')==1 and len(rows)==text.count('STQ22 BYTES')>0 and min(rows[-1][:2])>0,'direct traffic')
        need(all(all(x<=y for x,y in zip(a,b)) for a,b in zip(rows,rows[1:])),'counters');result['stripe']=rows[-1];return result
    m.details=details;original=m.A.snapshot
    def snapshot(*args):
        row=original(*args);row['sectors']=[int(Path('/sys/block/'+dev+'/stat').read_text().split()[2]) for dev in ('nvme0n1','nvme1n1')];return row
    m.A.snapshot=snapshot;return m

def parse(label,baseline=False):
    profile=types.SimpleNamespace(**vars(c));profile.RUNTIME={c.DUAL:b.template if baseline else b.runtime}
    protocol=types.SimpleNamespace(**vars(sys.modules[__name__]))
    if baseline:
        need(label=='long' and sha(base/'T437/long/complete.json')==BASELINE,'baseline')
        protocol.NEXT='d3111879-2dff-466b-8712-4ffb68a72742';protocol.setup=lambda label,replay:setup(label,replay=replay,baseline=True)
    else:
        profile.CANDIDATE=ELF;trace=(stage/label/'trace.log').read_text();count=1 if label=='audit' else 2
        need(trace.count('BH parked all opened cards; canary elapsed=')==trace.count('Canary card=A')==trace.count('Canary card=B')==count,'KAT')
    return types.FunctionType(table18.verify.__code__,dict(vars(table18),h=protocol,c=profile))(label)

def compare(label):
    runs=parse(label)
    for r in runs:
        a,z=(r['snapshots'][k]['sectors'] for k in ('ready','last'));mb=[(y-x)*512/1e6 for x,y in zip(a,z,strict=True)]
        need(min(mb)>0,'physical read activity');print('STQ22',r['stripe'],'system MB',mb)
    if label=='audit':return
    old=parse('long',True)
    for x,y in zip(old,runs,strict=True):
        need(x['arm']==y['arm']==c.DUAL and x['mode']==y['mode'] and x['chunks']==y['chunks'] and x['argv'][1:-1]==y['argv'][1:-1],'workload mismatch')
    a,both=map(table18.summary,(old,runs));print('delta %',{k:100*(both[k]/v-1) for k,v in a.items()})
    print('equal placement',all(x['shape']==y['shape'] for x,y in zip(old,runs)))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        for label in ('audit','long'):print(label,setup(label).schedule)
        parse('long',True);candidate(c.DUAL)[2]()
    else:
        label,action=sys.argv[1:]
        if action=='replay':compare(label)
        else:
            need(action in ('launch','inside'),'action');authorize(label);m=setup(label);m.audit_gate();candidate(c.DUAL)[2]()
            if action=='inside':m.inside()
            else:
                svc.health('speed2',pre=True);svc.check_port(svc.PORT);h.headroom('ADMIT',80);m.launch(label);svc.health('speed2',pre=True);d.health()
