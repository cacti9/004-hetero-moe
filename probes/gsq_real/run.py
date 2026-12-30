"""T340: private real tile transfer; writes aggregate results only."""
import os
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[var]='1'
from pathlib import Path
import sys,json
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes'/p) for p in ('fp4_routed','native_gumbel')]
import routed as r
import importlib.util
spec=importlib.util.spec_from_file_location('native_gumbel_t170',ROOT/'probes/native_gumbel/run.py')
g=importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

def main():
    keys=r.matched.keys()
    rows=r.capture.load(ROOT/'.scratch/T097/on/capture'/r.capture.NAME)
    results=[]
    counts=[]
    for i,key in enumerate(keys):
        batch=[row for row in rows if any((row.layer,e)==key for e in row.ids)]
        assert len(batch)>3 and all(batch[j].window<batch[j+1].window for j in range(len(batch)-1))
        assert all(any((row.layer,e)==key and (row.gpu_mask>>j)&1 for j,e in enumerate(row.ids)) for row in batch)
        counts.append({'train':len(batch)-3,'test':3})
        r.configure(i,key)
        for role in ('w1','w3'):
            src=r.typ.witness(role,{})
            f=src[0]
            for kt in range(2):
                w=f[:32,32*kt:32*(kt+1)].T.astype('d')
                x=np.array([row.x[32*kt:32*(kt+1)] for row in batch],dtype='d')
                train,test=x[:-3],x[-3:]
                h=train.T@train/len(train)
                h/=max(np.trace(h)/32,1e-30)
                for b in (2,4):
                    e,c=g.mse(w,b)
                    baseline=g.roundtrip(e,c,b)
                    best,end=g.fit(w,h,b,e,170)
                    def loss(q,z): return float(np.square(z@(q-w)).sum())
                    results.append({'role':role,'k_tile':kt,'bits':b,
                      'train':{name:loss(q,train) for name,q in [('native',baseline),('best',best),('end',end)]},
                      'test':{name:loss(q,test) for name,q in [('native',baseline),('best',best),('end',end)]},
                      'weight_sse':{name:float(np.square(q-w).sum()) for name,q in [('native',baseline),('best',best),('end',end)]}})
            del src,f
    summary={}
    for b in (2,4):
        group=[z for z in results if z['bits']==b]
        summary[str(b)]={}
        for split in ('train','test','weight_sse'):
            sums={m:sum(z[split][m] for z in group) for m in ('native','best','end')}
            summary[str(b)][split]={'sse':sums,'best_wins':sum(z[split]['best']<z[split]['native'] for z in group),'best_losses':sum(z[split]['best']>z[split]['native'] for z in group),'ties':sum(z[split]['best']==z[split]['native'] for z in group),'end_wins':sum(z[split]['end']<z[split]['native'] for z in group)}
    out={'counts':counts,'tiles':len(results)//2,'summary':summary,'tile_aggregates':results}
    (ROOT/'.scratch/T340/results.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'counts':counts,'tiles':out['tiles'],'summary':summary},indent=2))
if __name__=='__main__':
    try: main()
    except Exception: raise SystemExit('Rejected: validation or arithmetic failed') from None
