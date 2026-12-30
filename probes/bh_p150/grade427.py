"""Verify all three T391 exits before accessing keys; run Python only via frozen sandbox6."""
from pathlib import Path
import sys,os,json,math,itertools,subprocess as sp
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import quality427 as q
from quality427 import arms,stage,base,need,sha

def summary(scores,capped):
    result={}
    for prefix in ('P','M','D',''):
        names=[k for k in scores if k.startswith(prefix)];pairs={}
        for i,j in itertools.combinations(range(3),2):
            wins=[k for k in names if scores[k][j]>scores[k][i]];losses=[k for k in names if scores[k][j]<scores[k][i]]
            w,l=len(wins),len(losses);n=w+l
            p=min(1,2*sum(math.comb(n,m) for m in range(1+min(w,l)))/2**n)
            pairs[f'{arms[j]} vs {arms[i]}']=dict(wins=wins,losses=losses,ties=len(names)-n,p=p,new_caps=[k for k in names if capped[k][j]>capped[k][i]],cleared_caps=[k for k in names if capped[k][i]>capped[k][j]])
        result[prefix or 'all']=dict(n=len(names),scores=list(map(sum,zip(*(scores[k] for k in names)))),caps=list(map(sum,zip(*(capped[k] for k in names)))),pairs=pairs)
    return result

def grade():
    need(not (stage/'quality.json').exists(),'fresh receipt required')
    q.inactive();q.svc.health(q.dual)
    sealed={a:sha(stage/a/'complete.json') for a in arms}
    groups=[q.verify(a) for a in arms];runs,answers=zip(*groups)
    need(all(list(ans)==list(answers[0]) and len(ans)==48 for ans in answers),'workload')
    need(all(a['end']<b['start'] for a,b in zip(runs,runs[1:])),'nonserial runs')
    need(sha(here/'quality6.py')=='8b583109dc06e9e9f0556e494c136a461daeb74edd610efb9ced75000ce254b4' and sha(here/'sandbox6.py')=='fe21a67f0af966f1c13e1534d7e6b7c5dcf6ac00ae7f80d09f256dc3b950584f','grader')
    sp.run(['/usr/bin/python3','-IB',here/'sandbox6.py'],check=True,timeout=60)
    import quality6
    keys=json.loads((base/'T390/keys.json').read_bytes());need(keys==quality6.cases() and set(keys)==set(answers[0]),'case drift')
    scores={k:[int(quality6.mark(ans[k],task)) for ans in answers] for k,task in keys.items()}
    capped={k:[int(r['rows'][k]['stop']=='length') for r in runs] for k in keys}
    totals=summary(scores,capped);print('totals',totals['all'],flush=True)
    receipt=dict(protocol='T391',arms=arms,seals=sealed,executables=q.pins,placements=[r['shape'] for r in runs],scores=scores,capped=capped,totals=totals,tokens=[sum(row['tokens'] for row in r['rows'].values()) for r in runs],elapsed_s=[(r['end']-r['start'])/1e9 for r in runs],exposure=[r.get('exposure') for r in runs],freeze=sha(base/'T390/freeze.sha256'),supervisor=sha(here/'quality427.py'),grader=sha(Path(__file__)))
    q.gate();need(sealed=={a:sha(stage/a/'complete.json') for a in arms},'receipt drift');q.inactive();q.svc.health(q.dual)
    out=stage/'quality.json'
    with out.open('x') as f:json.dump(receipt,f,allow_nan=False,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    print('PASS T427',sha(out))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        s=summary({'P1':[1,0,1],'M1':[0,1,1],'D1':[0,0,0]},{k:[0,0,0] for k in ['P1','M1','D1']});need(s['all']['scores']==[1,1,2] and s['all']['pairs']['hybrid2 vs mxfp4-stock']['wins']==['M1'],'fixture');print('PASS score arithmetic')
    elif sys.argv[1:]==['grade']:grade()
    else:raise ValueError('--check|grade')
