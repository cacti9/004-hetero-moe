"""T345: matched private tiles; output only pooled aggregates."""
import os
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[v]='1'
from pathlib import Path
import sys, json, importlib.util
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/fp4_routed'))
import routed as r
spec=importlib.util.spec_from_file_location('t170',ROOT/'probes/native_gumbel/run.py')
g=importlib.util.module_from_spec(spec); spec.loader.exec_module(g)

def main():
    # Uniform signed coordinate directions have exactly the same second moment
    # as a uniform sphere; each has norm ||x||. Check objective independently.
    rng=np.random.default_rng(345)
    x=rng.normal(size=(7,32)); d=rng.normal(size=(32,32))
    h=x.T@x/len(x); hs=.5*h+.5*np.trace(h)/32*np.eye(32)
    direct=.5*np.square(x@d).sum()/len(x)+.5*np.square(x).sum()/len(x)/32*np.square(d).sum()
    np.testing.assert_allclose(np.sum(d*(hs@d)),direct,rtol=1e-13)
    keys=r.matched.keys(); assert len(keys)==3
    rows=r.capture.load(ROOT/'.scratch/T097/on/capture'/r.capture.NAME)
    records=[]; counts=[]
    for i,key in enumerate(keys):
        batch=[row for row in rows if any((row.layer,e)==key for e in row.ids)]
        assert len(batch)>3 and all(batch[j].window<batch[j+1].window for j in range(len(batch)-1))
        assert all(any((row.layer,e)==key and (row.gpu_mask>>j)&1 for j,e in enumerate(row.ids)) for row in batch)
        counts.append({'fit':len(batch)-3,'later':3})
        r.configure(i,key)
        for role in ('w1','w3'):
            src=r.typ.witness(role,{}); f=src[0]
            assert f.shape==(2304,5120) and np.isfinite(f).all()
            for j in range(8):
                kt,nt=9+20*j,4+9*j
                w=f[32*nt:32*(nt+1),32*kt:32*(kt+1)].T.astype('d')
                xx=np.array([row.x[32*kt:32*(kt+1)] for row in batch],dtype='d')
                train,test=xx[:-3],xx[-3:]
                h=train.T@train/len(train); h/=max(np.trace(h)/32,1e-30)
                hs=.5*h+.5*np.trace(h)/32*np.eye(32)
                for b in (2,4):
                    e,c=g.mse(w,b); base=g.roundtrip(e,c,b)
                    pages={'mse':base}
                    for name,objective in (('gsq',h),('sphere',hs)):
                        candidate,_=g.fit(w,objective,b,e,170)
                        score=lambda q: float(np.sum((q-w)*(objective@(q-w))))
                        pages[name]=candidate if score(candidate)<score(base) else base
                    def loss(q,z): return float(np.square(z@(q-w)).sum())
                    records.append({'bits':b,'fit':{n:loss(q,train) for n,q in pages.items()},'later':{n:loss(q,test) for n,q in pages.items()},'weight':{n:float(np.square(q-w).sum()) for n,q in pages.items()}})
            del src,f
    names=('mse','gsq','sphere'); comparisons=(('gsq','mse'),('sphere','mse'),('sphere','gsq'))
    out={'counts':counts,'tiles_per_width':len(records)//2,'summary':{}}
    assert out['tiles_per_width']==48
    for b in (2,4):
        group=[z for z in records if z['bits']==b]; out['summary'][str(b)]={}
        for metric in ('fit','later','weight'):
            s={n:sum(z[metric][n] for z in group) for n in names}
            cmp={}
            for a,c in comparisons:
                cmp[a+'_vs_'+c]={'wins':sum(z[metric][a]<z[metric][c] for z in group),'ties':sum(z[metric][a]==z[metric][c] for z in group),'losses':sum(z[metric][a]>z[metric][c] for z in group)}
            out['summary'][str(b)][metric]={'sse':s,'comparisons':cmp}
    path=ROOT/'.scratch/T345/aggregates.json'; path.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps(out,indent=2,allow_nan=False))
if __name__=='__main__':
    try: main()
    except Exception: raise SystemExit('Rejected: validation or arithmetic failed') from None
