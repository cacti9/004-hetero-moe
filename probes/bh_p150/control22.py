"""T448 same-boot control for the changed placement. Same supervisor, no stripe."""
import sys,os,types,json,inspect,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched22 as m
from matched22 import need,sha,stamp,stage,svc,table18,c,h,NEXT,DEST,d
ELF=c.CANDIDATE
LONG='059e4f36cc336e6b30cbc1f8340d4f6448fbb3117b45765e9672bbe4ad1d9706'

def permit(label):
    h.private(stage);p=stage/'permit';before=stamp(p)
    need(label=='control' and before[2]<300 and p.stat().st_mode&0o777==0o600 and not (stage/'closed.json').exists(),'closed')
    obj=json.loads(p.read_bytes());end=obj['until']
    need(stamp(p)==before and obj==dict(mailbox=NEXT,elf=ELF,label=label,until=end) and 1798477237<=time.time()<end<=time.time()+2000,'permit')
    return end

def authorize(label):
    end=permit(label);h.inactive();print('APPROVED',label,NEXT,ELF,end,flush=True)

def candidate(mode):
    need(mode==c.DUAL and svc.bank_path(mode)==c.BANK and sha(Path(svc.__file__))==m.SERVICE and svc.CANARY_RELEASED,'T436 deployment')
    exe,pack,verify=svc.artifacts(mode,262144);need(exe==m.b.template/'bin/basalt' and sha(exe)==ELF and pack==d.source,'T437 payload')
    def guard():verify();d.health()
    guard();return exe,pack,guard

def setup(label,*,replay=False):
    need(label=='control' and sha(Path(m.__file__))=='8b7b9c903d57a60c312337630cb6efa65d43997d8cb2d2acfa3884c82d598255','T448 controls')
    # Use the exact KAT and per-session observer of the striped pair. Do not set
    # BASALT_STQ_STRIPE; the active baseline needs only the original pack fd.
    code=inspect.getsource(m.setup)
    start=code.index('        s=change(s,\'    if dev:extra.update(');end=code.index('        m.canary22,',start)
    code=code[:start]+code[end:];code=code[:code.index('    if baseline:\n')]+'''    return m\n'''
    scope=dict(vars(m));exec(compile(code,'T448-control','exec'),scope);job=scope['setup']('long',replay=True)
    job.root=stage/label;job.__file__=str(Path(__file__).resolve());job.DUAL_PINS={c.DUAL:ELF}
    job.candidate,job.permit,job.authorize=candidate,permit,authorize
    def gate():
        need(LONG and sha(stage/'long/complete.json')==LONG and sha(stage/'audit/complete.json')==m.AUDIT,'striped receipts')
        need(sha(h.stage/'audit/complete.json')==h.AUDIT and sha(m.base/'T437/long/complete.json')==m.BASELINE,'control receipts')
    # Require a cool drive before the second all-ResourceVol session. The
    # interval is outside the session clocks and both cards must stay idle.
    original=job.one
    def one(i,*args):
        if i:
            deadline=time.monotonic()+120
            while max(int(f.read_text()) for f in Path('/sys/class/nvme/nvme0').glob('hwmon*/temp*_input'))>=62000:
                permit(label);h.inactive();d.health();svc.health('speed2',pre=True)
                need(time.monotonic()<deadline,'NVMe not cool');time.sleep(2)
        return original(i,*args)
    job.one=one;job.audit_gate=gate;raw=job.details
    def details(text,mode):
        need('STQ22' not in text,'unexpected stripe');return raw(text,mode)
    job.details=details;return job

def replay():
    profile=types.SimpleNamespace(**vars(c));profile.RUNTIME={c.DUAL:m.b.template}
    trace=(stage/'control/trace.log').read_text();need(trace.count('BH parked all opened cards; canary elapsed=')==trace.count('Canary card=A')==trace.count('Canary card=B')==2,'KAT')
    parser=types.FunctionType(table18.verify.__code__,dict(vars(table18),h=sys.modules[__name__],c=profile));control=parser('control')
    striped=m.parse('long')
    for x,y in zip(control,striped,strict=True):
        need(x['arm']==y['arm']==c.DUAL and x['mode']==y['mode'] and x['chunks']==y['chunks'] and x['argv'][1:-1]==y['argv'][1:-1] and x['shape']==y['shape'],'unmatched control')
    a,b=map(table18.summary,(control,striped));print('striped vs control %',{k:100*(b[k]/v-1) for k,v in a.items()});return control

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:print(setup('control').schedule);candidate(c.DUAL)[2]()
    elif sys.argv[1:]==['replay']:replay()
    else:
        label,action=sys.argv[1:];need(action in ('launch','inside'),'action');authorize(label);job=setup(label);job.audit_gate();candidate(c.DUAL)[2]()
        if action=='inside':job.inside()
        else:
            svc.health('speed2',pre=True);svc.check_port(svc.PORT);h.headroom('ADMIT',80);job.launch(label);svc.health('speed2',pre=True);d.health()
