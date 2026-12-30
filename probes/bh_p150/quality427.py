"""Fresh, deployed three-arm T391. No scoring in any engine process or between arms."""
import inspect,json,os,stat,subprocess as sp,sys,types,re
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched12 as old, matched13 as t, matched15 as hy, stripe16 as disk, table9
from matched13 import svc,mx,need,sha,base,DEST,change,stamp
from transport12 import client600
import p150_hybrid as archived  # T443: historical fixtures only, no longer a serving mode.
stock,dual,hybrid=arms=(mx.SOLO,mx.DUAL,archived.MODE)
stage=base/'T427';approval=''  # Operator deferred T391. New explicit hardware permission required.
pins={stock:mx.PINS[stock],dual:t.CANDIDATE,hybrid:archived.PIN}
launcher='359b29f96fbba88adaf35d440c99e3961999c4a8f81bb29965e404623cc990c6'

def inactive():
    hy.inactive();disk.health();need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')

def gate():
    for script,d in {'matched9':'306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027','matched12':'6aa8fc6ab7f22b1e137005e24078f4d4117e45af379ae4c8bf484503b9067665','matched13':'6c3da6516ffc693dee0a30d41cfb7dd801abe5c631415155c7cca4a7594a3e53','matched15':'9b9d425a9c32a72ec86a43ac8e67591d277a7b4dd31c1bcda11148ddf9742a22','transport12':'9ab0384dd404e771c03aa3f7b6e338d4c62e66c0daca7e5dde5476cbc603163a','table9':'f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4'}.items():
        need(sha(here/(script+'.py'))==d,'protocol: '+script)
    need(sha(Path(svc.__file__))==launcher,'launcher')
    for run,d in zip(('T412/fixed','T416/audit','T420/audit8','T420/audit'),(mx.FIXED,t.AUDIT,*archived.AUDITS),strict=True):
        need(sha(base/run/'complete.json')==d,'audit '+run)

def authorize(mode):
    need(approval,'T391 deferred: obtain fresh permission')
    t.private(stage);permit=stage/'permit'
    need(stat.S_IMODE(permit.stat().st_mode)==0o600 and stamp(permit)[2]<200 and permit.read_text()==f'T427 {sha(Path(__file__))} mailbox={approval}\n','approval')
    inactive();svc.health(dual,pre=True)
    for arm in arms[:arms.index(mode)]:verify(arm)
    print('APPROVED',mode,approval,flush=True)

def descriptors(pid,cards,mode):
    paths=svc.binding.check_fds(pid,cards)
    expected=(hy.PACK,mx.PARTS[0]) if mode==hybrid else mx.PARTS
    need({str(p) for p in expected}<=paths and str(disk.data) not in paths,'pack identity')

def setup(mode):
    gate();need(mode in arms,'arm');exe,pack,guard=svc.artifacts(mode)
    need(sha(exe)==pins[mode] and pack==(hy.PACK if mode==hybrid else mx.PARTS[0]),'installed image')
    s=(here/'matched9.py').read_text()
    if mode==dual:s=change(s,'cut==6*sum(t for t in sizes if t>2048)','cut==0')
    s=change(s,"else base/ref/'workload.py'", "else here/'transport12.py'")
    s=change(s,'time.monotonic()+315','time.monotonic()+615')
    s=change(s,'RuntimeMaxSec=3600','RuntimeMaxSec=28800')
    s=change(s,'    if dev:extra.update', '''    if mode==single:extra={}
    if mode==hybrid:extra['BASALT_HYBRID_MX']=str(mx.PARTS[0])
    if dev:extra.update''')
    s=change(s,'svc.ready(server,key,svc.PORT)',"svc.ready(server,key,svc.PORT,'basalt','off')")
    s=change(s,";b.check_fds(ids['engine'],cards)",";descriptors(ids['engine'],cards,mode)")
    s=change(s,"        print('TT',", "        disk.health();headroom('AVAILABLE',12)\n        print('TT',")
    s=change(s,'        start=time.monotonic_ns()',"        inactive();headroom('ADMIT',80)\n        start=time.monotonic_ns()")
    s=change(s,"    need({(v['primary'],v['slots']) for v in stats['attachments']}==({(16,35)} if single=='iq2' else {(30,55)}),'dynamic attachments')", "    placements(stats,mode)")
    m=types.ModuleType('quality427');m.__file__=str(Path(__file__).resolve());m.hybrid=hybrid;m.mx=mx;m.descriptors=descriptors;m.disk=disk;m.headroom=t.headroom;m.inactive=inactive;m.placements=placements
    exec(compile(s,'T427-supervisor','exec'),vars(m));m.setup('quality')
    m.ctx=8192;m.task='T427';m.root=stage/mode;m.unit='p150-matched427.service';m.dual=mode if mode!=stock else dual;m.single=stock;m.DUAL_PINS=pins;m.SERIAL_PINS={};m.audit_gate=gate
    m.schedule=[(mode,'forward')];m.fixed=True
    if mode==stock:old.patch_logs(m)
    elif mode==hybrid:hy.patch_logs(m)
    else:
        # T391 has no T389 L2/L8 cases. Only omit the T389 chunk-list assertion.
        code=inspect.getsource(t.patch_logs);a=code.index("    code = change(code, '    front=");b=code.index('    code = change(code, "    match(r',a)
        g=dict(vars(t));exec(compile(code[:a]+code[b:],'T427-logs','exec'),g);g['patch_logs'](m)
    m.A.client=client600(m.A.client);orig=m.A.argv_for
    def argv_for(sub,p):
        args=orig(sub,p);args[0]=str(exe);args[args.index('--python')+1]=str(DEST/'venv/bin/python')
        args[args.index('--vram-reserve-mib')+1]='1792' if mode==hybrid else '2496'
        args[-4:-4]=['--diag-tier-ram','210','--diag-tier-vram','32'] if mode==hybrid else svc.tier_args(mode,8192)
        need(args[args.index('--alias')+1]=='basalt' and args[args.index('--vision')+1]=='off' and args[-3]=='59.50','T391 flags')
        return args
    m.A.argv_for=argv_for
    baseline=m.A.g.placements
    def startup(text,flags):
        tier=baseline(text,flags);placements(dict(tier=tier,attachments=[tier]),mode);return tier
    m.A.g.placements=startup
    raw=m.details
    def details(text,arm):
        need(mode==arm,'arm changed')
        if arm==stock:
            need(mx.geometry(text,arm)==mx.SHAPE and 'BH bound' not in text,'stock placement');return {'shape':list(mx.SHAPE)}
        shape=list(archived.geometry(text) if arm==hybrid else svc.p150_geometry13.geometry(text,arm))
        need('BH NOC' not in text and 'BH occupancy' not in text,'diagnostics')
        return dict(shape=shape,**raw(text,arm))
    m.details=details;m.pack=pack;m.guard=guard
    return m

def placements(stats,mode):
    tier=stats['tier'];p,n,r=[tier[k] for k in ('primary','slots','ram')]
    expect={stock:mx.SHAPE,dual:(4,16,82),hybrid:(12,32,210)}[mode]
    need((p,n,r)==expect and stats['attachments'] and all((v['primary'],v['slots'])==(p,n) for v in stats['attachments']),'placement')

def verify(mode):
    m=setup(mode);m.setup=lambda _:None;table9.m=m
    runs,answers=table9.replay(mode);r,=runs;sub=m.root/'0';trace=(m.root/'trace.log').read_text().splitlines()
    need(r['argv']==m.A.argv_for(sub,m.pack) and len(answers)==48 and trace.count('EXIT 0 0')==1 and trace.count('APPROVED '+mode+' '+approval)==1,'arm replay')
    need(len(list(sub.glob('[0-9][0-9][0-9].json')))==48 and set(r['opens'])==(set() if mode==stock else {m.b.A,m.b.B}),'opens or stream count')
    placements(r['stats'],mode);need(r['shape']==[r['stats']['tier'][k] for k in ('primary','slots','ram')],'shape drift')
    need(min(int(x.split()[1]) for x in trace if x.startswith('AVAILABLE '))>=12*svc.GIB,'host low')
    return r,answers

def check(mode):
    m=setup(mode);m.guard();print(mode,m.pin,m.A.argv_for(m.root/'0',m.pack))
    prior={stock:'T412',dual:'T416',hybrid:'T420'}[mode];sub=base/prior/'speed/0';r=json.loads((sub/'run.json').read_bytes())
    need(m.A.check_logs(sub,r['rows'])==r['stats'],'historical parser');placements(r['stats'],mode)
    d=m.details(svc.engine_log(sub),mode);need(all(v==r[k] for k,v in d.items()),'historical accounting')
    need(m.A.argv_for(sub,m.pack)[1:]==r['argv'][1:],'historical flags');print('PASS offline',mode,flush=True)

if __name__=='__main__':
    os.umask(0o077);mode,action=sys.argv[1:];need(mode in arms,'arm')
    if action=='check':check(mode)
    elif action=='replay':verify(mode)
    else:
        need(action in ('launch','inside'),'action');authorize(mode);m=setup(mode);m.guard()
        if action=='launch':m.launch(mode)
        else:m.inside()
        inactive();svc.health(dual);m.guard()
