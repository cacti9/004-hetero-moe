"""Offline native checks. Validate both arms to completion before sandboxed grading."""
import json,sys,math,statistics as st
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import table9 as t,matched12 as h
from matched12 import mx,sha,need,base,stage,svc,dual,solo,DEST

def verify(label):
    need(sha(h.here/'table9.py')=='f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4','replay source')
    m=h.setup(label);m.setup=lambda _:None;t.m=m
    runs,_=t.replay(label);trace=(m.root/'trace.log').read_text().splitlines()
    need(len({tuple(r['shape']) for r in runs})==1,'placement changed')
    samples=[int(x.split()[1])/2**30 for x in trace if x.startswith('AVAILABLE ')]
    print('shape primary/total/ram',runs[0]['shape'],'host low GiB',min(samples))
    answers={}
    for i,r in enumerate(runs):
        sub=m.root/str(i);arm=r['arm'];argv=m.A.argv_for(sub,mx.PARTS[0]);argv[0]=str(stage/arm/'bin/basalt');argv[argv.index('--python')+1]=str(DEST/'venv/bin/python')
        need(r['argv']==argv and trace.count(f'EXIT {i} 0')==1,'launch or close')
        need(set(r['opens'])==({m.b.A,m.b.B} if arm==dual else set()),'device access')
        tier=r['stats']['tier'];p,n,ram=r['shape'];need((tier['primary'],tier['slots'],tier['ram'])==(p,n,ram),'geometry drift')
        need(all(2<=v['primary']==p<v['slots']<=45 for v in r['stats']['attachments']),'extension placement')
        print(i,arm,'tier',tier,'ready_s',(r['snapshots']['ready']['at']-r['start'])/1e9,'final_pss',r['snapshots']['last']['pss']/2**30)
        if m.dev:
            print('images, words',r['images'],r['words'],'occupancy',r['occupancy'],'writers',r['writers'])
        if m.quality:
            for j,k in enumerate(r['rows']):
                data=(sub/f'{j:03}.json').read_bytes();need(m.w.sha(data)==r['hashes'][j],'grading stream drift');answers[i,k]=json.loads(data)['text']
    t.exposure([r for r in runs if r['arm']==dual]);return runs,answers

def score(runs,answers):
    import quality6
    keys=json.loads((base/'T390/keys.json').read_bytes());need(keys==quality6.cases() and len(answers)==96,'grading inputs')
    scores={k:[int(quality6.mark(answers[i,k],task)) for i in (0,1)] for k,task in keys.items()}
    for prefix in ['P','M','D','']:
        subset=[k for k in keys if k.startswith(prefix)]
        wins=[k for k in subset if scores[k]==[0,1]];losses=[k for k in subset if scores[k]==[1,0]];n=len(wins)+len(losses)
        p=min(1,2*sum(math.comb(n,u) for u in range(1+min(len(wins),len(losses))))/2**n)
        caps=[{k for k in subset if r['rows'][k]['stop']=='length'} for r in runs]
        print(prefix or 'ALL','n',len(subset),'stock dual',[sum(scores[k][i] for k in subset) for i in (0,1)],'wins losses ties p',len(wins),len(losses),len(subset)-n,round(p,5),wins,losses)
        print('caps stock dual',*[len(c) for c in caps],'new caps',sorted(caps[1]-caps[0]),'uncapped',sorted(caps[0]-caps[1]),'new caps among losses',len((caps[1]-caps[0]).intersection(losses)))
    print('generated tokens',[sum(x['tokens'] for x in r['rows'].values()) for r in runs]);print('scores',json.dumps(scores,sort_keys=True))

def speeds(runs):
    groups=[runs[::3],runs[1:3]]
    for i,r in enumerate(runs):print(i,r['arm'],t.speed(r))
    for key in t.speed(runs[0]):
        fn=st.harmonic_mean if key=='warm' else st.mean
        a,b=[fn(t.speed(r)[key] for r in group) for group in groups]
        print(key,round(a,5),round(b,5),'dual vs stock %',round(100*(b/a-1),4))

if __name__=='__main__':
    label,=sys.argv[1:];runs,answers=verify(label)
    if label=='quality':score(runs,answers)
    if label=='speed':speeds(runs)
