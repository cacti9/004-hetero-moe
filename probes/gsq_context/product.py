"""T362. Weight-only parity decomposition, exact mixed-width allocation. Never loads T354."""
import sys,os,json,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from evaluate import src,g,np,mp,weights,predict

MASK=np.zeros((924,12),int)
for i,v in enumerate(itertools.combinations(range(12),6)):MASK[i,list(v)]=1
STATES=np.column_stack([np.arange(6)*4]*924).T+2*MASK[:,:6]+MASK[:,6:]
ONE=np.eye(24)[STATES].sum(1)
assert np.all(MASK.sum(1)==6) and len(np.unique(ONE,axis=0))==924


def quant(w,b):
    # RNE, optimal dyadic scale per 16 adjacent N lanes. Test all potentially optimal steps.
    x=w.reshape(-1,16);cap=(1<<(b-1))-1
    peak=np.frexp(abs(x).max(1))[1]-1;best=np.full(len(x),np.inf);exp=np.empty_like(peak)
    for off in range(-8,3):
        e=peak+off
        q=np.ldexp(np.rint(np.ldexp(x,-e[:,None])).clip(-cap,cap),e[:,None])
        loss=np.square(q-x).sum(1); take=loss<best
        best[take]=loss[take];exp[take]=e[take]
    ec=exp+b-2;assert abs(ec).max()<=120
    c=np.rint(np.ldexp(x,-exp[:,None])).clip(-cap,cap).astype(int)
    q=np.ldexp(c.astype('d'),exp[:,None]).reshape(w.shape)
    # Explicit native 32x32 roundtrip, including sign and face order.
    def tiles(a):return a.reshape(160,32,6,2,-1).transpose(0,2,1,3,4).reshape(960,64,-1)
    encoded=np.stack([g.roundtrip(t[:,0],k,b) for t,k in zip(tiles(ec),tiles(c),strict=True)])
    assert np.array_equal(q,encoded.reshape(160,6,32,32).transpose(0,2,1,3).reshape(w.shape))
    for tile in (0,479,959):
        a=w[32*(tile//6):32*(tile//6+1),32*(tile%6):32*(tile%6+1)]
        assert np.array_equal(encoded[tile],g.roundtrip(*g.mse(a,b),b))
    return q


def gram(gate,up,down,n):
    # Each contiguous n columns form one block, e.g. all 32 channels, one candidate.
    gu=gate.T@up
    inner=np.outer(gu.diagonal(),gu.diagonal())+(gate.T@gate)*(up.T@up)+gu*gu.T
    return (inner*(down@down.T)/4).reshape(-1,n,len(gu)//n,n).sum((1,3))


def options(w,d,q):
    a=np.concatenate((w[None],q),axis=0)
    gate=np.concatenate([a[k,0] for k in (0,1,1,2,2)],axis=1)
    up=np.concatenate([a[k,1] for k in (0,1,2,1,2)],axis=1)
    ref=gram(gate,up,np.tile(d,(5,1)),32)
    t=np.zeros((24,30))
    for j in range(24):t[j,j//4]=-1;t[j,j//4+6*(1+j%4)]=1
    m=t@ref@t.T
    np.testing.assert_allclose(m,m.T,atol=1e-11)
    assert np.linalg.eigvalsh(m).min()>-1e-8
    diag=m.diagonal().reshape(6,4)
    exact=((ONE@m)*ONE).sum(1);block=ONE@diag.ravel()
    solo=diag[:,0].sum()+MASK@np.r_[diag[:,2]-diag[:,0],diag[:,1]-diag[:,0]]
    loss=(q-w)**2;cost=loss.reshape(2,2,5120,6,32).sum((2,4)).reshape(2,12)
    mse=cost[0].sum()+MASK@(cost[1]-cost[0])
    scores={'mse':mse,'solo':solo,'block':block,'joint':exact}
    ids={k:int(v.argmin()) for k,v in scores.items()}
    assert all(exact[ids['joint']]<=exact[i] for i in ids.values())
    return ids,exact,mse


def choose(q,idx):
    return np.where(MASK[idx].reshape(2,1,6,1).repeat(32,axis=3).reshape(2,1,192),q[1],q[0])


def expert(job):
    key,x=job
    w,d=weights(next(src.planes([key])))
    q=np.stack([[quant(a,b) for a in w] for b in (2,4)])
    ids,exact,mse=options(w,d,q)
    def calc(w):
        plus=predict(x,w,d);minus=predict(-x,w,d)
        gate,up=x@w;even=((gate*up)*.5)@d
        return np.stack((plus,(plus+minus)*.5,(plus-minus)*.5,even))
    ref=calc(w);out={}
    for k,i in ids.items():
        v=choose(q,i);np.testing.assert_allclose(mse[i],np.square(v-w).sum(),rtol=1e-12)
        out[k]=(i,exact[i],mse[i],calc(v)-ref)
    return out,ref


def fixture():
    # Product quadrature: independent 3-point laws integrate all moments through degree 5.
    rng=np.random.default_rng(362);n=3
    a,b=rng.normal(size=(2,n,8));d=rng.normal(size=(8,5));h=gram(a,b,d,2)
    exact=np.zeros_like(h)
    for nums in itertools.product((-1,0,1),repeat=n):
        x=np.array(nums)*np.sqrt(3);prob=np.prod([1/6 if v else 2/3 for v in nums])
        t=(x@a)*(x@b);u=(t[:,None]*d/2).reshape(4,2,5).sum(1);exact+=prob*u@u.T
        for sign in (1,-1):
            z=sign*x@a;v=sign*x@b
            np.testing.assert_allclose((z/(1+np.exp(-z))*v+(-z)/(1+np.exp(z))*(-v))/2,t/2,atol=1e-12)
    np.testing.assert_allclose(h,exact,rtol=1e-12,atol=1e-12)
    for i,mask in enumerate(MASK):
        assert np.array_equal(np.flatnonzero(ONE[i]),[4*j+2*mask[j]+mask[6+j] for j in range(6)])


def main():
    assert __debug__ and os.nice(0)>=10 and len(os.sched_getaffinity(0))<=8
    fixture();rows=src.load();keys=sorted({k for r in rows for k in r.ids})
    assert len(rows)==12 and len(keys)==43
    x=np.stack([np.frombuffer(r.x,'<f4') for r in rows]).astype('d')
    scale=np.array([[dict(zip(r.ids,r.weights)).get(k,0.) for r in rows] for k in keys]);active=scale>0
    assert np.all(active.sum(0)==6)
    with mp.get_context('fork').Pool(6) as pool:
        runs=pool.map(expert,[(k,x[v]) for k,v in zip(keys,active,strict=True)],chunksize=1)
    def expand(j,v):
        out=np.zeros((4,12,5120));out[:,active[j]]=v*scale[j,active[j],None];return out
    def ss(v):return np.square(v).sum(-1)
    teacher=sum(expand(j,v) for j,(_,v) in enumerate(runs))
    res={'energy':ss(teacher).sum(1).tolist(),'policies':{}}
    for k in ('mse','solo','block','joint'):
        choices=[t[k] for t,_ in runs];total=np.zeros_like(teacher);diag=np.zeros((4,12));ex=[];gate=[]
        for j,(idx,_,_,v) in enumerate(choices):
            a=expand(j,v);total+=a;diag+=ss(a);ex.append(float(ss(a[0]).sum()));gate.append(int(MASK[idx,:6].sum()))
        s=ss(total);np.testing.assert_allclose(s[0],ss(total[1]+total[2]),rtol=1e-12)
        res['policies'][k]=dict(weight=sum(t[2] for t in choices),objective=sum(t[1] for t in choices),
          sse=s.sum(1).tolist(),diag=diag.sum(1).tolist(),windows=s[0].tolist(),
          clipped_even_delta=float(ss(total[1]-total[3]).sum()),gate_promotions=sum(gate),
          mask_matches={p:sum(int(t[p][0]==t[k][0]) for t,_ in runs) for p in runs[0][0]},
          expert_wins={p:sum(int(z<float(ss(expand(j,t[p][3])[0]).sum())) for j,((t,_),z) in enumerate(zip(runs,ex))) for p in runs[0][0]})
    print(json.dumps(res,indent=2,allow_nan=False))
if __name__=='__main__':main()
