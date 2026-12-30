"""T437 post-move matched T389 pair. Deployed STQ only; no weights or deployment writes."""
import json,os,sys,time,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched18 as h, table18, p150_stq as stq
from matched18 import need,sha,svc,stage as old,base,DEST,c
stage=base/'T437'; NEXT='d3111879-2dff-466b-8712-4ffb68a72742';TASK='T437'
start=1798455600;end=1798457065
service='f69c9c157e3ba73b5a7ecfca4f8acc9e1ea05a6fe2743d7262b1eac0426d4612'

def permit(label):
    need(label=='long' and start<=time.time()<end and not (stage/'closed.json').exists(),'hardware window closed')
    need(sha(Path(svc.__file__))==service and sha(stage/'disk.json')=='998affb190222d6ffde9c8d2fa59f71dee8153756171eee5f87120dbc04f0a0a','service/link evidence drift')
    need((stage/'permit').read_text()==NEXT+'\n' and (stage/'permit').stat().st_mode&0o777==0o600,'no approved permit')
    return end

def authorize(label):
    until=permit(label);h.inactive();print('APPROVED',label,NEXT,c.CANDIDATE,until,flush=True)

def candidate(mode):
    need(mode==stq.DUAL and svc.bank_path(mode)==c.BANK,'deployed dual only')
    exe,pack,verify=svc.artifacts(mode,262144)
    need(exe==DEST/mode/'bin/basalt' and sha(exe)==c.CANDIDATE and pack==stq.PACK==c.s.dest,'deployed payload')
    return exe,pack,verify

def setup(label,*,replay=False):
    need(label=='long' and sha(old/'long/complete.json')==stq.LONG,'historical pair')
    # T436's already-sealed audit and original guard are validated by setup and audit_gate.
    # Keep the frozen workload, engine binding, observer, resource and parity checks.
    m=h.setup(label,replay=True);m.audit_gate()
    m.task,m.root,m.unit,m.__file__=TASK,stage/label,'p150-matched437.service',str(Path(__file__).resolve())
    m.permit,m.authorize,m.candidate=permit,authorize,candidate
    return m

def replay():
    profile=types.SimpleNamespace(**vars(c));profile.RUNTIME={stq.DUAL:DEST/stq.DUAL}
    parser=types.FunctionType(table18.verify.__code__,dict(vars(table18),h=sys.modules[__name__],c=profile))
    runs=parser('long');prior=json.loads((old/'long/complete.json').read_bytes())['runs']
    for x,y in zip(prior,runs,strict=True):
        need(x['arm']==y['arm']==stq.DUAL and x['mode']==y['mode'] and x['exe']==y['exe']==c.CANDIDATE and x['chunks']==y['chunks'],'incomparable workload')
        need(x['argv'][1:-1]==y['argv'][1:-1],'flags')
        # T436 vs T437: equal placement within each pair, but not across the reboot.
        need(x['shape']==[13,32,140] and y['shape']==[16,34,140],'unexpected placement')
    print('System comparison only: placement changed',prior[0]['shape'],'->',runs[0]['shape'])
    a,b=map(table18.summary,(prior,runs));print('before',a);print('delta %',{k:100*(b[k]/v-1) for k,v in a.items()})
    return runs

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['replay']:replay()
    else:
        label,action=sys.argv[1:];need(action in ('launch','inside'),'action');authorize(label);h.private(stage)
        m=setup(label);candidate(stq.DUAL)[2]()
        if action=='inside':m.inside()
        else:
            need(permit(label)-time.time()>800,'window short');svc.health('speed2',pre=True);svc.check_port(svc.PORT);h.headroom('ADMIT',80)
            m.launch(label);replay()
