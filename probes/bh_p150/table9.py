"""Replay sealed streams after exit. Never execute generated material outside the frozen T391 sandbox."""
import json,math,re,statistics as st,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched9 as m
from matched9 import need,sha,base

def replay(label):
    m.setup(label)
    root=m.root;receipt=root/'complete.json'
    data=json.loads(receipt.read_bytes());runs=data['runs'];answers={};last=0
    need(data['plan']==m.pin and [(r['arm'],r['mode']) for r in runs]==m.schedule,'plan or order')
    trace=(root/'trace.log').read_text().splitlines()
    need(trace[-1]=='PASS '+m.task+' '+label+' '+sha(receipt),'run seal')
    samples=[json.loads(x) for x in trace if x.startswith('{"sample"')]
    tt=[list(map(int,x.split()[1:])) for x in trace if x.startswith('TT ')]
    need(tt and samples and all(not s['swap'] and not any(s['events'][k] for k in ('max','oom','oom_kill')) for s in samples),'resources')
    print(label,sha(receipt),'samples',len(samples),'peak GiB',max(x['peak'] for x in samples)/2**30,'max C',*[max(x[i] for x in tt)/1000 for i in (0,1)])
    for i,r in enumerate(runs):
        sub=root/str(i);arm=r['arm'];order=r['mode'];rows=r['rows']
        need(json.loads((sub/'run.json').read_bytes())==r and last<r['start']<r['end'] and not (sub/'auth').exists(),'session')
        last=r['end']
        need(r['exe']=={**m.SERIAL_PINS,**m.DUAL_PINS}[arm] and r['argv'][-3]==m.A.BUDGET,'binary or budget')
        need(r['stats']==m.A.check_logs(sub,rows) and not r['stats']['drops'],'log or drops')
        text=m.svc.engine_log(sub)
        need(all(r[k]==v for k,v in m.details(text,arm).items()),'accounting')
        need(list(rows)==m.plan['plans'][order] and len(rows)==len(r['hashes']),'workload')
        clk=r['snapshots']['ready']['at']
        for j,(name,row) in enumerate(rows.items()):
            raw=(sub/f'{j:03}.json').read_bytes();v=json.loads(raw)
            need(m.w.sha(raw)==r['hashes'][j] and clk<v['start_ns'] and m.A.client.validate(m.plan['rows'][name],v)==row,'stream drift')
            clk=v['observed_end_ns'];answers[name]=v['text']
        need(clk<r['snapshots']['last']['at']<last,'snapshot clocks')
        if m.dev:
            print('audit checks',len(r['exact']),'mask',sum(x[4] for x in r['exact']),'floats',sum(x[5] for x in r['exact'])*5120,'routes',r['exposure'],'logical',r['logical'])
        elif not m.quality:
            expected=[1024,1022,7999] if order=='forward' else [7999,1024,1022]
            need([int(x) for x in re.findall(r'prefill chunk of (\d+) tokens',text) if int(x)>1000]==expected,'chunking')
            need(all(rows[k]['tokens']==1536 for k in ('S1','S2')),'generation caps')
    return runs,answers

def speed(r):
    snap=r['snapshots'];a=snap['ready'];z=snap['last'];gib=2**30;rows=r['rows']
    return dict(warm=3072000/(rows['S1']['ms']+rows['S2']['ms']),short=st.median(v['ttft'] for k,v in rows.items() if k[0] in 'CF'),
                L2=rows['L2']['ttft'],L8=rows['L8']['ttft'],refills=r['stats']['expert_reads'],reads=(z['reads']-a['reads'])/gib,
                warm_reads=(snap['S2']['reads']-snap['S0']['reads'])/gib,ready_pss=a['pss']/gib,final_pss=z['pss']/gib,
                ready_s=(a['at']-r['start'])/1e9,total_s=(r['end']-r['start'])/1e9,client_s=sum(v['e2e'] for v in rows.values()))

def exposure(group):
    dc,nd,pf,nf,cut=map(sum,zip(*(r['exposure'] for r in group)))
    per=[sum(x[0] for x in bycard) for bycard in zip(*(r['logical'] for r in group))]
    print(group[0]['arm'],'decode % by card, combined, eligible prefill, total',*[round(x*100,4) for x in [*[d/nd for d in per],dc/nd,pf/(nf-cut),(dc+pf)/(nd+nf)]])

def compare(runs):
    for i,r in enumerate(runs):print(i,r['arm'],' '.join(f'{k}={v:.3f}' for k,v in speed(r).items()))
    groups=[[runs[i],runs[3-i]] for i in (0,1)]
    for k in speed(runs[0]):
        fn=st.harmonic_mean if k=='warm' else st.mean
        a,d=[fn(speed(r)[k] for r in g) for g in groups]
        print('%s %.4f %.4f %+.2f%%'%(k,a,d,100*(d/a-1)))
    for group in groups:exposure(group)

def score(runs,answers):
    import quality6
    prev=base/'T391/results.log'
    need(sha(prev)=='ec67795e3ef247bc6f747bc6b01ac99499b4810dc0611c94f337b2e9730b6341','T391 grades drift')
    old=json.loads(next(x[7:] for x in prev.read_text().splitlines() if x.startswith('scores ')))
    tasks=json.loads((base/'T390/keys.json').read_bytes());need(tasks==quality6.cases(),'hidden test drift')
    scores={k:[old[k][2],int(quality6.mark(answers[k],task))] for k,task in tasks.items()}
    for prefix in ['P','M','D','']:
        keys=[k for k in tasks if k.startswith(prefix)]
        wins=[k for k in keys if scores[k][1]>scores[k][0]];losses=[k for k in keys if scores[k][0]>scores[k][1]];n=len(wins)+len(losses)
        p=min(1,2*sum(math.comb(n,t) for t in range(1+min(len(wins),len(losses))))/2**n)
        print(prefix or 'TOTAL',len(keys),[sum(scores[k][i] for k in keys) for i in range(2)],'caps',sum(runs[0]['rows'][k]['stop']=='length' for k in keys),'wins losses ties p',len(wins),len(losses),len(keys)-n,p,wins,losses)
    print('scores',json.dumps(scores,sort_keys=True));exposure(runs)

if __name__=='__main__':
    runs,answers=replay(sys.argv[1])
    if m.quality:score(runs,answers)
    elif not m.dev:compare(runs)
