"""T347. Six disjoint hidden blocks. Joint scoring, never joint training across test rows."""
import os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from nonlinear import r,ROOT,np,mp,fit_page

GROUPS=(6,17,28,39,50,61)
ARMS={'mse':(0,0),'gate_only':(1,0),'up_only':(0,1),'sphere':(1,1)}


def inputs(i,key,rows):
    batch=[row for row in rows if any((row.layer,e)==key for e in row.ids)]
    assert all(a.window<b.window for a,b in zip(batch,batch[1:])) and len(batch)>3
    assert all(any((row.layer,e)==key and (row.gpu_mask>>j)&1 for j,e in enumerate(row.ids)) for row in batch)
    x=np.array([row.x for row in batch],dtype='d'); assert x.shape==(len(batch),5120)
    indices=(np.array(GROUPS)[:,None]*32+np.arange(32)).ravel()
    r.configure(i,key)
    w=np.stack([r.typ.witness(role,{})[0][indices,:].T.astype('d') for role in ('w1','w3')])
    down=r.typ.witness('w2',{})[0][:,indices].T.astype('d')
    assert w.shape==(2,5120,192) and down.shape==(192,5120)
    return x,w,down


def evaluate(x,w,down,codes):
    def project(u):
        g,p=x@u; h=r.typ.hidden(g,p)
        blocks=h.reshape(len(x),6,32).transpose(1,0,2)@down.reshape(6,32,5120)
        np.testing.assert_allclose(h@down,blocks.sum(0),rtol=1e-9,atol=1e-12)
        return blocks,h,g,p
    y,h,g,p=project(w); result={}
    for name,(a,b) in ARMS.items():
        v,k,gate,up=project(np.stack([codes[a,0],codes[b,1]])); result[name]={}
        for split,sl in (('fit',slice(None,-3)),('later',slice(-3,None))):
            delta=v[:,sl]-y[:,sl]; diagonal=np.square(delta).sum((1,2)); total=np.square(delta.sum(0)).sum()
            diff=(k-h)[sl]
            np.testing.assert_allclose(np.sum((diff@(down@down.T))*diff),total,rtol=1e-10)
            result[name][split]=dict(out_sse=total,energy=np.square(y[:,sl].sum(0)).sum(),individual=diagonal.tolist(),
                hidden_sse=np.square(diff).sum(),gate_sse=np.square((gate-g)[sl]).sum(),up_sse=np.square((up-p)[sl]).sum())
    return result


def summary(rows,split):
    stats={}
    for name in ARMS:
        metrics=[r[name][split] for r in rows]; base=[r['mse'][split] for r in rows]
        s={k:sum(m[k] for m in metrics) for k in ('out_sse','energy','hidden_sse','gate_sse','up_sse')}
        s['relative']=np.sqrt(s['out_sse']/s['energy']); s['diagonal']=sum(sum(m['individual']) for m in metrics)
        s['expert_wins']=sum(int(m['out_sse']<b['out_sse']) for m,b in zip(metrics,base))
        s['block_wins']=sum(int(x<y) for m,b in zip(metrics,base) for x,y in zip(m['individual'],b['individual']))
        s['sse_change']=s['out_sse']/sum(m['out_sse'] for m in base)-1
        stats[name]=s
    return stats


def main():
    assert __debug__ and os.nice(0)>=10 and 1<=len(os.sched_getaffinity(0))<=10
    assert set(GROUPS).isdisjoint({0,35}|{4+9*j for j in range(8)})
    keys=r.matched.keys(); assert len(keys)==3
    rows=r.capture.load(ROOT/'.scratch/T097/on/capture'/r.capture.NAME)
    out={}
    with mp.get_context('fork').Pool(10) as pool:
        for b in (2,4):
            records=[]
            for i,key in enumerate(keys):
                x,w,down=inputs(i,key,rows)
                jobs=[(w[j,k:k+32,t:t+32],x[:-3,k:k+32],b) for j in range(2) for k in range(0,5120,32) for t in range(0,192,32)]
                pages=np.stack(pool.map(fit_page,jobs,chunksize=4)).reshape(2,160,6,2,32,32)
                codes=pages.transpose(3,0,1,4,2,5).reshape(2,2,5120,192)
                for j,k,t in np.ndindex(2,160,6):
                    assert np.array_equal(codes[:,j,32*k:32*k+32,32*t:32*t+32],pages[j,k,t])
                records.append(evaluate(x,w,down,codes))
            later=summary(records,'later'); s=later['sphere']
            out[b]=dict(experts=records,fit=summary(records,'fit'),later=later,
                replicate=bool(s['sse_change']<0 and s['expert_wins']>=2 and s['block_wins']>9))
    print(json.dumps(out,allow_nan=False,indent=2))

if __name__=='__main__': main()
