"""T346: from independently learned native pages to a complete 32-channel contribution."""
import json, multiprocessing as mp, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import r,g,ROOT,np

BLOCK=slice(35*32,36*32)


def fit_page(args):
    w,train,b=args
    assert w.shape==(32,32) and train.shape[1]==32 and len(train) in (4,5,7)
    h=train.T@train/len(train); h/=max(np.trace(h)/32,1e-30)
    prior=.5*h+.5*np.trace(h)/32*np.eye(32)
    e,c=g.mse(w,b); base=g.roundtrip(e,c,b)
    learned,_=g.fit(w,prior,b,e,170)
    def score(q):return np.sum((q-w)*(prior@(q-w)))
    q=learned if score(learned)<score(base) else base
    assert np.isfinite(q).all() and score(q)<=score(base)
    return np.stack((base,q))


def read(i,key,rows):
    batch=[row for row in rows if any((row.layer,e)==key for e in row.ids)]
    assert all(a.window<b.window for a,b in zip(batch,batch[1:])) and len(batch)>3
    assert all(any((row.layer,e)==key and (row.gpu_mask>>j)&1 for j,e in enumerate(row.ids)) for row in batch)
    x=np.array([row.x for row in batch],dtype='d'); assert x.shape==(len(batch),5120)
    r.configure(i,key)
    w=np.stack([r.typ.witness(role,{})[0][BLOCK,:].T.astype('d') for role in ('w1','w3')])
    down=r.typ.witness('w2',{})[0][:,BLOCK].T.astype('d')
    assert w.shape==(2,5120,32) and down.shape==(32,5120)
    return x,w,down


def measure(x,w,down,encoded):
    def pred(u):
        gate,up=x@u
        hidden=r.typ.hidden(gate,up)
        return {'gate':gate,'up':up,'hidden':hidden,'out':hidden@down}
    ref=pred(w); predq=pred(encoded)
    residual=(x.reshape(-1,160,32).transpose(1,0,2) @ (encoded-w).reshape(2,160,32,32)).transpose(0,2,1,3)
    np.testing.assert_allclose(residual.sum(2),np.stack([predq[a]-ref[a] for a in ('gate','up')]),atol=1e-11)
    metrics={}
    for phase,sl in (('fit',slice(None,-3)),('later',slice(-3,None))):
        d={'tile_sse':np.square(residual[:,sl]).sum(), 'weight_sse':np.square(encoded-w).sum()}
        for name,truth in ref.items():
            assert np.isfinite(predq[name]).all()
            diff=predq[name][sl]-truth[sl]
            d[name+'_sse']=np.square(diff).sum(); d[name+'_energy']=np.square(truth[sl]).sum()
        # Check all 5120-d output energy errors via the induced metric in hidden coordinates.
        h=predq['hidden'][sl]-ref['hidden'][sl]
        np.testing.assert_allclose(d['out_sse'],np.sum(h*(h@(down@down.T))),rtol=1e-11)
        metrics[phase]=d
    return metrics


def main():
    assert __debug__ and os.nice(0)>=10 and 1<=len(os.sched_getaffinity(0))<=6
    keys=r.matched.keys(); assert len(keys)==3
    rows=r.capture.load(ROOT/'.scratch/T097/on/capture'/r.capture.NAME)
    summary={}
    with mp.get_context('fork').Pool(6) as pool:
        for b in (2,4):
            results=[]
            for i,key in enumerate(keys):
                x,w,down=read(i,key,rows)
                jobs=[(w[j,k:k+32],x[:-3,k:k+32],b) for j in range(2) for k in range(0,5120,32)]
                codes=np.stack(pool.map(fit_page,jobs,chunksize=4)).transpose(1,0,2,3).reshape(2,2,5120,32)
                results.append({name:measure(x,w,down,q) for name,q in zip(('mse','sphere'),codes)})
            summary[b]={'experts':results,'pooled':{}}
            for name in ('mse','sphere'):
                summary[b]['pooled'][name]={phase:{k:sum(res[name][phase][k] for res in results) for k in results[0][name][phase]} for phase in ('fit','later')}
    print(json.dumps(summary,allow_nan=False,indent=2))

if __name__=='__main__':main()
