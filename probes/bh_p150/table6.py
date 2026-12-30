"""Replay only after the matched group finishes. Never execute generated material outside sandbox6."""
import sys,re,hashlib,subprocess as sp,statistics as st,ast,json,math
from pathlib import Path
here=Path(__file__).resolve().parent;lab=here.parents[1];base=lab/'.scratch'
label=sys.argv[1];assert label in ('T389','T391') and __debug__;quality=label=='T391';d=base/label;root=d/'live'
sys.path[:0]=[str(d),str(here)];import workload as w
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def check():
    sp.run(['sha256sum','-c','--quiet',d/'start.sha256'],cwd=lab,check=True)
    trace=(root/'trace.log').read_text().splitlines();assert trace[-1]=='PASS '+label
    data=json.loads((root/'complete.json').read_bytes());runs=data['runs'];plan=w.load();answers={};last=0
    assert data['plan']==w.PIN and ''.join(r['arm'] for r in runs)==('ABE' if quality else 'ABEEBA')
    tt=[ast.literal_eval(x[3:])[0] for x in trace if x.startswith('TT ')]
    samples=[json.loads(x) for x in trace if x.startswith('{"sample"')];assert samples and all(not v['swap'] and not any(v['events'][k] for k in ('max','oom','oom_kill')) for v in samples)
    print(label,sha(root/'complete.json'),len(samples),'peak GiB',max(v['peak'] for v in samples)/2**30,'max C/W/MHz',max(x[1] for x in tt)/1000,max(x[2] for x in tt)/1e6,max(x[0] for x in tt))
    for i,r in enumerate(runs):
        arm=r['arm'];sub=root/str(i);assert r==json.loads((sub/'run.json').read_bytes()) and last<r['start']<r['end'];last=r['end']
        log,=sub.glob('.cache/basalt/*/engine.log');assert sha(log)==r['stats']['engine_log'];text=log.read_text()
        assert r['mode']==('forward' if i<3 else 'reverse') and r['exe']==('303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422' if arm=='A' else '9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791')
        assert r['argv'][r['argv'].index('--resident-budget-gib')+1]=='59.50' and r['stats']['tier']['ram']==213 and not r['stats']['drops']
        assert {(v['primary'],v['slots']) for v in r['stats']['attachments']}=={(30,55)}
        assert list(r['rows'])==plan['plans'][r['mode']] and len(r['hashes'])==(48 if quality else 17)
        clk=r['snapshots']['ready']['at']
        for j,(key,row) in enumerate(r['rows'].items()):
            raw=(sub/f'{j:03}.json').read_bytes();assert w.sha(raw)==r['hashes'][j];v=json.loads(raw)
            assert clk<v['start_ns'] and w.client.validate(plan['rows'][key],v)==row
            clk=v['observed_end_ns'];answers[i,key]=v['text']
        assert clk<r['snapshots']['last']['at']<r['end']
        if not quality:
            assert [int(x) for x in re.findall(r'prefill chunk of (\d+) tokens',text) if int(x)>1000]==([1024,1022,7999] if i<3 else [7999,1024,1022])
            assert all(r['rows'][k]['tokens']==1536 for k in ('S1','S2'))
        if arm!='A':
            hot,dc,nd,pf,nf,bypass=r['exposure'];assert hot==(arm=='E') and dc+pf==sum(int(x[2]) for x in r['peer'])
            # The 8k prefill stops 5331 rows at L20. Reconstruct actual per-layer work from engine log.
            chunks=re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:',text)
            lengths=[t for n,cut,layer in chunks for t in [int(n)]*int(layer or 40)+[int(n)-int(cut or 0)]*(40-int(layer or 40))]
            assert nf==6*sum(lengths) and bypass==6*sum(t for t in lengths if t>2048)
            assert nd%240==0 and text.count('BH parked all opened cards')==1 and 'BH EXACT' not in text
            print('routes',i,arm,r['exposure'],'physical pairs',[x[2] for x in r['peer']])
    return runs,answers

def speed(r):
    rows=r['rows'];snap=r['snapshots'];a=snap['ready'];z=snap['last'];units=2**30
    p,q=rows['S1'],rows['S2'];rate=lambda x:1000*x['tokens']/x['ms']
    return dict(warm=3072000/(p['ms']+q['ms']),py=rate(p),rust=rate(q),acc=100*(p['accepted']+q['accepted'])/(p['draft']+q['draft']),short=st.median(v['ttft'] for k,v in rows.items() if k[0] in 'CF'),L2=rows['L2']['ttft'],L8=rows['L8']['ttft'],refills=r['stats']['expert_reads'],reads=(z['reads']-a['reads'])/units,warm_reads=(snap['S2']['reads']-snap['S0']['reads'])/units,ready_pss=a['pss']/units,final_pss=z['pss']/units,ready_s=(a['at']-r['start'])/1e9,total_s=(r['end']-r['start'])/1e9,client_s=sum(v['e2e'] for v in rows.values()))

def grade(runs,answers):
    import quality6
    assert sha(base/'T390/freeze.sha256')=='ea89f9da130fc361a837971d1195dfb6ee1595991548eea83d1102f3467ba3df'
    sp.run(['sha256sum','-c','--quiet',base/'T390/freeze.sha256'],cwd=lab,check=True);tasks=json.loads((base/'T390/keys.json').read_text());assert tasks==quality6.cases()
    scores={k:[int(quality6.mark(answers[i,k],task)) for i in range(3)] for k,task in tasks.items()}
    for prefix in ['P','M','D','']:
        keys=[k for k in tasks if k.startswith(prefix)];print(prefix or 'TOTAL',len(keys),'A B E',[sum(scores[k][i] for k in keys) for i in range(3)],'length',[sum(r['rows'][k]['stop']=='length' for k in keys) for r in runs])
        for i,j in [(1,0),(2,0),(2,1)]:
            won=[k for k in keys if scores[k][i]>scores[k][j]];lost=[k for k in keys if scores[k][i]<scores[k][j]];n=len(won)+len(lost)
            p=min(1,2*sum(math.comb(n,t) for t in range(1+min(len(won),len(lost))))/2**n)
            print('ABE'[i]+' vs '+'ABE'[j],len(won),len(lost),len(keys)-n,round(p,4),won,lost)
    print('scores',json.dumps(scores,sort_keys=True));print('generated',[sum(v['tokens'] for v in r['rows'].values()) for r in runs])

def main():
    runs,answers=check()
    if quality:grade(runs,answers)
    else:
        vals=[speed(r) for r in runs]
        for i,row in enumerate(vals):print(i,runs[i]['arm'],' '.join(f'{k}={v:.3f}' for k,v in row.items()))
        for k in vals[0]:
            fn=st.harmonic_mean if k=='warm' else st.mean
            a,b,e=[fn([vals[i][k],vals[5-i][k]]) for i in range(3)];print('%s %.3f %.3f %.3f B/A %+.2f%% E/A %+.2f%% E/B %+.2f%%'%(k,a,b,e,100*(b/a-1),100*(e/a-1),100*(e/b-1)))
    for arm in 'BE':
        _,dc,nd,pf,nf,bypass=map(sum,zip(*(r['exposure'] for r in runs if r['arm']==arm)))
        print(arm,'decode, eligible pf, all pf, total %',*[round(100*x,4) for x in (dc/nd,pf/(nf-bypass),pf/nf,(dc+pf)/(nd+nf))])
if __name__=='__main__':main()
