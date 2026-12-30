"""T378 aggregate after all four exits; answer-only view for rubric review."""
from pathlib import Path
import re,sys,json,subprocess as sp,ast,statistics
sys.path.insert(0,str(Path(__file__).resolve().parent))
import workload as w
root=w.folder/'live'

def replay():
    sp.run(['sha256sum','-c',str(w.folder/'start.sha256')],cwd=w.lab,check=True,stdout=sp.DEVNULL)
    data=json.loads((root/'complete.json').read_bytes());plan=w.load();runs=data['runs']
    assert data['plan']==w.PIN and [r['arm'] for r in runs]==list('ABBA')
    answers={};last=0
    for i,r in enumerate(runs):
        d=root/str(i);assert r==json.loads((d/'run.json').read_bytes()) and last<r['start']<r['end']
        last=r['end'];log,=d.glob('.cache/basalt/*/engine.log');assert w.sha(log.read_bytes())==r['stats']['engine_log']
        assert r['mode']==('forward' if i<2 else 'reverse')
        assert r['exe']==('303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422' if i in (0,3) else '599aafb2b04ab842a7486099884bc2e4322b75b794bb291b5112eee92161527b')
        assert list(r['rows'])==plan['plans'][r['mode']] and len(r['hashes'])==17
        clocks=r['snapshots']['ready']['at']
        for j,(k,row) in enumerate(r['rows'].items()):
            raw=(d/f'{j:03}.json').read_bytes();assert w.sha(raw)==r['hashes'][j];v=json.loads(raw)
            assert clocks<v['start_ns'] and w.client.validate(plan['rows'][k],v)==row
            clocks=v['observed_end_ns']
            if k[0]!='S':
                key=w.sha((k+v['text']).encode())[:10]
                answers.setdefault(k,{})[key]=v['text'];row['review']=key
        assert clocks<r['snapshots']['last']['at']<r['end']
    return plan,runs,answers

def metrics(r):
    s=r['snapshots'];rows=r['rows'];hot=[rows['S1'],rows['S2']]
    def rate(rr):return 1000*sum(v['tokens'] for v in rr)/sum(v['ms'] for v in rr)
    def context(k):
        z=rows[k];return [z['ttft'],1000*z['prompt_n']/z['prompt_ms']]
    return dict(arm=r['arm'],tier=r['stats']['tier'],attached=[(x['primary'],x['slots']) for x in r['stats']['attachments']],warm=rate(hot),separate=[rate([v]) for v in hot],warm_acceptance=sum(v['accepted'] for v in hot)/sum(v['draft'] for v in hot),L2=context('L2'),L8=context('L8'),short_ttft=statistics.median(v['ttft'] for k,v in rows.items() if k[0] in 'CF'),pss_gib=[s[k]['pss']/2**30 for k in ('ready','S2','last')],startup_read_gib=s['ready']['reads']/2**30,engine_request_gib=(s['last']['reads']-s['ready']['reads'])/2**30,hot_read_gib=(s['S2']['reads']-s['S0']['reads'])/2**30,refills=r['stats']['expert_reads'],peer=r['peer'],elapsed=(r['end']-r['start'])/1e9)

def main():
    plan,runs,answers=replay()
    if sys.argv[1:]==['--answers']:
        for k,group in sorted(answers.items()):
            print(k,plan['rows'][k]['rubric']);
            for ident,text in sorted(group.items()):print(ident,json.dumps(text,ensure_ascii=True))
        return
    grades=json.loads((w.here/'review.json').read_bytes())
    assert set(grades)=={key for group in answers.values() for key in group}
    for r in runs:
        score={k:grades[v['review']] for k,v in r['rows'].items() if 'review' in v}
        print(json.dumps(metrics(r)|dict(correct=sum(score.values()),misses=sorted(k for k,v in score.items() if not v))))
    trace=(root/'trace.log').read_text().splitlines();assert trace[-1]=='PASS T378'
    samples=[json.loads(x) for x in trace if x.startswith('{"sample"')]
    assert all(not v['swap'] and not any(v['events'][k] for k in ('max','oom','oom_kill')) for v in samples)
    print('samples peak_GiB max_temp',len(samples),max(x['peak'] for x in samples)/2**30,max(ast.literal_eval(x[3:])[0][1] for x in trace if x.startswith('TT '))/1000)
    for arm in 'AB':
        pair=[r for r in runs if r['arm']==arm];ms=[metrics(r) for r in pair]
        print(arm,'pooled warm',6144000/sum(r['rows'][k]['ms'] for r in pair for k in ['S1','S2']))
        print('means', {k:statistics.mean(v[k] for v in ms) for k in ['short_ttft','startup_read_gib','engine_request_gib','hot_read_gib','refills','warm_acceptance']})
        for k in ['L2','L8','pss_gib']:print(k,[statistics.mean(c) for c in zip(*(m[k] for m in ms))])
if __name__=='__main__':main()
