"""Locked T359 study: train-only selection and quantization, then whole held contexts."""
import os,sys,json,hashlib,multiprocessing as mp
from pathlib import Path
for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','BLIS_NUM_THREADS']:os.environ[key]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import data
from data import LAB,ROOT,RUN,digest
sys.path[:0]=[str(LAB/'probes'/name) for name in ('gsq_joint','native_gumbel')]
import inputs as src
import run as g
import numpy as np
BLOCKS=(6,17,28,39,50,61)
COLS=(np.array(BLOCKS)[:,None]*32+np.arange(32)).ravel()
ARMS={'mse':(0,0),'gate':(1,0),'up':(0,1),'sphere':(1,1)}


def page(job):
    w,train,b=job
    assert w.shape==(32,32) and train.shape[1]==32 and len(train)>=8
    h=train.T@train/len(train);h/=max(np.trace(h)/32,1e-30)
    prior=.5*h+.5*np.trace(h)/32*np.eye(32)
    e,c=g.mse(w,b);base=g.roundtrip(e,c,b)
    learned,_=g.fit(w,prior,b,e,170)
    def loss(q):return np.sum((q-w)*(prior@(q-w)))
    q=learned if loss(learned)<loss(base) else base
    assert np.isfinite(q).all() and loss(q)<=loss(base)
    return np.stack((base,q))


def prepare(batch):
    x=np.stack([np.asarray(r.x,dtype='d') for r in batch]); route=np.zeros((len(x),384))
    for k,r in enumerate(batch):route[k,list(r.ids)]=r.weights
    assert x.shape==(len(batch),5120) and np.all((route>0).sum(1)==6)
    np.testing.assert_allclose(route.sum(1),1.5,rtol=1e-5)
    return x,route


def pick(route):
    count=(route>0).sum(0);ids=np.argsort(-count,kind='stable')[:3].tolist()
    assert min(count[ids])>=8
    return ids


def weights(planes):
    a,b,c=planes
    w=np.stack([src.fp4(p,32*(1+max(BLOCKS)),5120)[COLS,:].T for p in (a,b)]).astype('d')
    d=src.fp4(c,5120,32*(1+max(BLOCKS)))[:,COLS].T.astype('d')
    assert w.shape==(2,5120,192) and d.shape==(192,5120)
    return w,d


def fit(pool,x,w,b):
    jobs=[(w[j,k:k+32,t:t+32],x[:,k:k+32],b) for j in range(2) for k in range(0,5120,32) for t in range(0,192,32)]
    pages=np.stack(pool.map(page,jobs,chunksize=4)).reshape(2,160,6,2,32,32)
    codes=pages.transpose(3,0,1,4,2,5).reshape(2,2,5120,192)
    for j,k,t in np.ndindex(2,160,6):
        assert np.array_equal(codes[:,j,32*k:32*k+32,32*t:32*t+32],pages[j,k,t])
    return codes


def predict(x,w,d):
    gate,up=x@w;gate=np.minimum(gate,10.)
    return ((gate/(1+np.exp(-gate)))*np.clip(up,-10.,10.))@d


def metrics(x,r,models,b):
    # Candidate error relative to the same FP4 expert contribution, including zero where not routed.
    active=r>0;diag={a:[] for a in ARMS};total={a:np.zeros((len(r),5120)) for a in ARMS}
    reference=np.zeros_like(total['mse'])
    for j,(w,d,codes) in enumerate(models):
        rows=active[:,j];xx=x[rows];scale=r[rows,j,None]
        y=predict(xx,w,d);reference[rows]+=scale*y
        for name,(u,v) in ARMS.items():
            pred=predict(xx,np.stack((codes[b][u,0],codes[b][v,1])),d)
            err=scale*(pred-y);total[name][rows]+=err
            diag[name].append(float(np.square(err).sum()))
    sse={a:float(np.square(t).sum()) for a,t in total.items()}
    return dict(sse=sse,diagonal=diag,energy=float(np.square(reference).sum()),visits=active.sum(0).tolist(),
                mass=float(r.sum()),rows=int(active.any(1).sum()),coactive=int((active.sum(1)>1).sum()))


def summary(results):
    sse={a:sum(v['sse'][a] for v in results) for a in ARMS}
    diagonal={a:np.sum([v['diagonal'][a] for v in results],axis=0).tolist() for a in ARMS}
    visits=np.sum([v['visits'] for v in results],axis=0).tolist()
    wins=sum(v['sse']['sphere']<v['sse']['mse'] for v in results)
    ok=min(visits)>=8 and all(sum(v['visits'])>=4 and v['sse']['mse']>0 for v in results)
    changes={a:sse[a]/sse['mse']-1 if sse['mse'] else None for a in ARMS}
    return dict(visits=visits,slots=sum(visits),rows=sum(v['rows'] for v in results),mass=sum(v['mass'] for v in results),
        wins=wins,sse=sse,changes=changes,diagonal=diagonal,interaction=sse['sphere']-sse['gate']-sse['up']+sse['mse'],
        energy=sum(v['energy'] for v in results),contexts=results,
        decision=('pass' if changes['sphere']<=-.05 and wins>=3 else 'miss') if ok else 'insufficient')


def main():
    assert __debug__ and os.nice(0)>=10 and len(os.sched_getaffinity(0))<=10
    assert digest(Path(g.__file__))=='6d4044f42c7f5d2a3999687d7e753c95a7e2e882f0ee5688bf61eed439ca3184'
    assert digest(Path(src.__file__))=='79c95de4b66304413bc37f9e1898605c0be5f56463c2649144ec673b1f68d454'
    assert digest(Path(g.p.__file__))=='de6913baa70057776d9d3c96de16a8f6122482b143d56167585347f86a1fdf6d'
    r=data.accepted();validation=json.loads((ROOT/'router.json').read_bytes())
    assert validation['rows']==1024 and validation['complete']==digest(RUN/'complete.json')
    train=[row for i in range(4) for row in data.one(r,i)[1:]]
    x,u=prepare(train);ids=pick(u);models=[];lock=hashlib.sha256()
    with mp.get_context('fork').Pool(10) as pool:
        for j,planes in zip(ids,src.planes(ids),strict=True):
            w,d=weights(planes);codes={}
            for b in (2,4):
                codes[b]=fit(pool,x[u[:,j]>0],w,b);lock.update(codes[b].tobytes())
            models.append((w,d,codes))
    print('fit lock',lock.hexdigest(),flush=True,file=sys.stderr)
    test=[prepare(data.one(r,i)[1:]) for i in range(4,8)]
    result=dict(lock=lock.hexdigest(),train_visits=(u[:,ids]>0).sum(0).tolist(),train_support=int((u.sum(0)>0).sum()),
                unseen_slots=sum(int((route[:,u.sum(0)==0]>0).sum()) for _,route in test),
                test_support=int((sum(route.sum(0) for _,route in test)>0).sum()),router=validation)
    for b in (2,4):
        result[b]=summary([metrics(z,route[:,ids],models,b) for z,route in test])
        result[b]['fit']=metrics(x,u[:,ids],models,b)
    assert data.accepted()==r
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=='__main__':main()
