"""Replay T395 receipts; score only after both quality servers have exited."""
import ast,sys,hashlib,subprocess as sp,math,json,re,statistics as st
from pathlib import Path
here=Path(__file__).resolve().parent;lab=here.parents[1];base=lab/'.scratch'
label=sys.argv[1];assert __debug__ and label in ('T395s','T395q');quality=label=='T395q';d=base/label;root=d/'live'
sys.path[:0]=[str(d),str(here)];import workload as w,guard7
# Reuse exactly the archived rate/TTFT and process-tree snapshot definitions.
sys.argv[1]='T389';from table6 import speed;sys.argv[1]=label
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def verify():
    sp.run(['sha256sum','-c','--quiet',d/'start.sha256',base/'T394/start.sha256'],cwd=lab,check=True)
    trace=(root/'trace.log').read_text().splitlines();assert trace[-1]=='PASS '+label
    data=json.loads((root/'complete.json').read_bytes());runs=data['runs'];plan=w.load();answers={};last=0
    assert data['plan']==w.PIN and ''.join(r['arm'] for r in runs)==('AE' if quality else 'AEEA')
    tt=[ast.literal_eval(x[3:])[0] for x in trace if x.startswith('TT ')]
    samples=[json.loads(x) for x in trace if x.startswith('{"sample"')];assert samples and all(not v['swap'] and not any(v['events'][k] for k in ('max','oom','oom_kill')) for v in samples)
    print(label,sha(root/'complete.json'),len(samples),'peak GiB',max(v['peak'] for v in samples)/2**30,'max C/W/MHz',max(x[1] for x in tt)/1000,max(x[2] for x in tt)/1e6,max(x[0] for x in tt))
    for i,r in enumerate(runs):
        arm=r['arm'];sub=root/str(i);assert r==json.loads((sub/'run.json').read_bytes()) and last<r['start']<r['end'];last=r['end']
        log,=sub.glob('.cache/basalt/*/engine.log');assert sha(log)==r['stats']['engine_log'];text=log.read_text()
        assert r['mode']==('forward' if i<2 else 'reverse') and r['exe']==('303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422' if arm=='A' else '550d8a88daea3af981b53d48dea8f8e89f05a4c45ba57febda19fcc48c0048ce')
        assert r['argv'][2]==str(guard7.pack) and r['argv'][r['argv'].index('--resident-budget-gib')+1]=='59.50' and r['stats']['tier']['ram']==156 and not r['stats']['drops']
        assert {(v['primary'],v['slots']) for v in r['stats']['attachments']}=={(16,35)}
        assert list(r['rows'])==plan['plans'][r['mode']] and len(r['hashes'])==(48 if quality else 17)
        clk=r['snapshots']['ready']['at']
        for j,(key,row) in enumerate(r['rows'].items()):
            raw=(sub/f'{j:03}.json').read_bytes();assert w.sha(raw)==r['hashes'][j];v=json.loads(raw)
            assert clk<v['start_ns'] and w.client.validate(plan['rows'][key],v)==row
            clk=v['observed_end_ns'];answers[i,key]=v['text']
        assert clk<r['snapshots']['last']['at']<r['end'] and f'SERVER EXIT {i} 0' in trace
        if not quality:
            assert [int(x) for x in re.findall(r'prefill chunk of (\d+) tokens',text) if int(x)>1000]==([1024,1022,7999] if i<2 else [7999,1024,1022])
            assert all(r['rows'][k]['tokens']==1536 for k in ('S1','S2'))
        if arm=='E':
            guard7.homes(text,r['stats']['tier']);hot,dc,nd,pf,nf,bypass=r['exposure'];assert hot==1 and dc+pf==sum(int(x[2]) for x in r['peer'])
            chunks=re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:',text)
            lengths=[t for n,cut,layer in chunks for t in [int(n)]*int(layer or 40)+[int(n)-int(cut or 0)]*(40-int(layer or 40))]
            assert nf==6*sum(lengths) and bypass==6*sum(t for t in lengths if t>2048)
            assert nd%240==0 and text.count('BH parked all opened cards')==1 and 'BH EXACT' not in text
            print('routes',i,arm,r['exposure'],'physical pairs',[x[2] for x in r['peer']])
        else:assert not r['peer'] and 'GRID id=' not in text
    _,dc,nd,pf,nf,bypass=map(sum,zip(*(r['exposure'] for r in runs if r['arm']=='E')))
    print('E decode, eligible pf, all pf, total %',*[round(100*x,4) for x in (dc/nd,pf/(nf-bypass),pf/nf,(dc+pf)/(nd+nf))])
    return runs,answers

def grade(runs,answers):
    import quality6
    assert sha(base/'T390/freeze.sha256')=='ea89f9da130fc361a837971d1195dfb6ee1595991548eea83d1102f3467ba3df'
    sp.run(['sha256sum','-c','--quiet',base/'T390/freeze.sha256'],cwd=lab,check=True);tasks=json.loads((base/'T390/keys.json').read_text());assert tasks==quality6.cases()
    prior=base/'T391/results.log';assert sha(prior)=='ec67795e3ef247bc6f747bc6b01ac99499b4810dc0611c94f337b2e9730b6341'
    prev=json.loads(next(l[7:] for l in prior.read_text().splitlines() if l.startswith('scores ')))
    scores={k:prev[k]+[int(quality6.mark(answers[i,k],task)) for i in range(2)] for k,task in tasks.items()}
    for prefix in ['P','M','D','']:
        keys=[k for k in tasks if k.startswith(prefix)];print(prefix or 'TOTAL',len(keys),'A B E IA IE',[sum(scores[k][i] for k in keys) for i in range(5)],'IQ2 length',[sum(r['rows'][k]['stop']=='length' for k in keys) for r in runs])
        for i,j in [(4,3),(4,2),(3,0)]:
            won=[k for k in keys if scores[k][i]>scores[k][j]];lost=[k for k in keys if scores[k][i]<scores[k][j]];n=len(won)+len(lost)
            p=min(1,2*sum(math.comb(n,t) for t in range(1+min(len(won),len(lost))))/2**n)
            print(i,'vs',j,len(won),len(lost),len(keys)-n,round(p,4),won,lost)
    print('scores',json.dumps(scores,sort_keys=True));print('generated',[sum(v['tokens'] for v in r['rows'].values()) for r in runs])
if __name__=='__main__':
    runs,answers=verify()
    if quality:grade(runs,answers)
    else:
        vals=[speed(r) for r in runs]
        for i,row in enumerate(vals):print(i,runs[i]['arm'],' '.join(f'{k}={v:.3f}' for k,v in row.items()))
        for k in vals[0]:
            fn=st.harmonic_mean if k=='warm' else st.mean
            a,e=[fn([vals[i][k],vals[3-i][k]]) for i in range(2)];print('%s %.3f %.3f E/A %+.2f%%'%(k,a,e,100*(e/a-1)))
