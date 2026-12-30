"""T450 admission: report within-arm paired comparisons, never auto-deploy."""
import json,sys,os,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import table23 as check
from table23 import h,svc,need,sha,table18,t,T,b

def times(r,folder):
    text=svc.engine_log(folder)
    stages=[[int(v) for v in row] for row in re.findall(r'prefill chunk of .*?: attention (\d+) ms, ffn (\d+) ms, engram (\d+) ms .*?, other (\d+) ms;',text)]
    need(len(stages)==len(r['chunks']),'stage logs')
    return stages

def stq_control34():
    # No run.json was emitted: T389's startup parser rejected a first-prompt
    # reattachment after teardown. Validate the surviving data directly;
    # do not invent process snapshots, an argv receipt or a second timing.
    s=h.setup('stq-base34');s.audit_gate();sub=s.root/'0';path=sub/'000.json';trace=s.root/'trace.log'
    paths=[trace,path,sub/'server.log',next(sub.glob('.cache/basalt/*/engine.log'))]
    need([sha(p) for p in paths]==['98d6fc23c9bb55a006e28e7247345df69b720dfee6cf7630c6eea954ad603cd4','f631fd4cb94004450628e48ef37b621a912de78c081eb5cd21bd376a9dcbd3a0','6bd627ef8eaeba46e3620514debd49fa221dcc74b3e2e13b0cabd4c1fb6104e6','4483430d4f69fa4f0781adb95fa6d9413a93377747ef8e7368e24fc48c442ea7'],'control receipts')
    text=svc.engine_log(sub);log=trace.read_text().splitlines();data=json.loads(path.read_bytes());row=s.A.client.validate(s.plan['rows']['long'],data)
    stats=s.A.check_logs(sub,dict(long=row));detail=s.details(text,s.dual)
    need(stats['drops']==0 and detail['shape']==[14,33,140] and len(stats['attachments'])==2 and stats['attachments'][0]==stats['attachments'][1],'34K reattachment')
    need(not (sub/'auth').exists() and log.count('EXIT 0 0')==log.count('RECEIVED 0 0')==1 and log[-1]=='RuntimeError: second startup attachment','control lifecycle')
    need(all(sum(t.startswith('Canary card='+k+' serial='+v) for t in log)==text.count('BH bound slot='+str(i)+' serial='+v+' ')==1 for i,(k,v) in enumerate([('A',s.b.A),('B',s.b.B)])),'serials')
    need(sum(t.startswith('BH parked all opened cards; canary elapsed=') for t in log)==1 and sum(h.MAIL in t for t in log)>=4,'KAT or authority')
    samples=[json.loads(t) for t in log if t.startswith('{"sample"')];need(samples[-1]['sample']=='post' and all(not t['swap'] and not any(t['events'][k] for k in ('oom','max','oom_kill')) for t in samples),'control memory')
    need(min(int(t.split()[1]) for t in log if t.startswith('AVAILABLE '))>=12*2**30 and all(0<int(v)<80000 for t in log if t.startswith('TT ') for v in t.split()[1:3]),'headroom')
    exe,pack,guard=s.candidate(s.dual);guard();need(sha(exe)==svc.stripe.PIN and str(pack)==str(h.d.source),'installed control')
    return dict(arm=s.dual,mode='long',rows={'long':row},control_pin=sha(exe),**detail)

def compare(key):
    mode=h.which(key+'-audit')[0];ref,=check.replay(key+'-audit');old=svc.artifacts(mode,262144)[0];control=sha(old)
    if mode==b.STQ:
        p=b.base/'T448/long/complete.json';need(sha(p)=='059e4f36cc336e6b30cbc1f8340d4f6448fbb3117b45765e9672bbe4ad1d9706','T448')
        before=h.prior.parse('long');pairdir=p.parent
    else:
        before=check.replay('iq-basepair');pairdir=T/'iq-basepair'
    after=check.replay(key+'-pair');left=stq_control34() if mode==b.STQ else check.replay(key+'-base34')[0];right,=check.replay(key+'-tile34')
    for x,y in zip(before+[left],after+[right],strict=True):
        need(x['arm']==y['arm']==mode and x['mode']==y['mode'] and x['chunks']==y['chunks'] and list(x['rows'])==list(y['rows']),'mismatched controls')
        if 'control_pin' in x:need(x is left and mode==b.STQ and x['control_pin']==control,'control')
        else:need(x['exe']==control and x['argv'][1:-1]==y['argv'][1:-1],'argv or control')
        need(y['exe']==ref['exe'] and y['exposure'][-1]==0 and x['exposure'][-1]>0,'runtime or cutoff')
    need(left['exposure'][2:]==[0,4734840,4734840] and right['exposure'][3:]==[4734840,0] and right['exposure'][2]>0,'34K accounting')
    need(left['rows']['long']['prompt_n']==right['rows']['long']['prompt_n']==34122,'prompt tokens')
    a,z=map(table18.summary,(before,after));stages={}
    for tag,r,path,v in [('untiled',left,T/(key+'-base34')/'0',a),('tiled',right,T/(key+'-tile34')/'0',z)]:
        chunks=stages[tag]=times(r,path);v.update(ttft34=r['rows']['long']['ttft'],prompt34=r['rows']['long']['prompt_ms']/1000,ffn34=sum(x[1] for x in chunks)/1000)
    shapes=[r['shape'] for r in before+after+[left,right,ref]]
    gates=dict(placement=len({tuple(x) for x in shapes})==1,L8=all(x['rows']['L8']['ttft']>y['rows']['L8']['ttft'] for x,y in zip(before,after)),long=z['ttft34']<a['ttft34'] and z['prompt34']<a['prompt34'],warm=z['warm']>=a['warm']*(.98 if mode==b.STQ else 1))
    out=dict(mode=mode,untiled=a,tiled=z,change_pct={k:100*(z[k]/a[k]-1) for k in a if a[k]},shapes=shapes,stages=stages,ratios=[a[k]/z[k] for k in ('L8','ttft34','prompt34')],gates=gates,eligible=all(gates.values()),long_hits=right['exposure'][2],long_slots=[v[1] for v in right['logical']],long_peer=right['peer'],audit=dict(exact=len(ref['exact']),mask=sum(x[4] for x in ref['exact']),floats=5120*sum(x[5] for x in ref['exact']),tiles=sum(x[2] for x in ref['tiles']),calls=sum(x[3] for x in ref['tiles']),routes=ref['exposure']),L8ffn=[[times(r,d/str(i))[r['chunks'].index(7999)][1] for i,r in enumerate(group)] for d,group in ((pairdir,before),(T/(key+'-pair'),after))])
    print('DECISION',json.dumps(out));return out

if __name__=='__main__':
    os.umask(0o077)
    for key in sys.argv[1:]:
        result=compare(key);path=T/(key+'-decision.json')
        if path.exists():need(result==json.loads(path.read_bytes()),'decision drift')
        else:h.d.write(result,path)
