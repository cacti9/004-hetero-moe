"""T344: exact marginal of a hypothetical missing-direction model. Not learned augmentation."""
import os,sys,json,itertools, multiprocessing as mp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import joint as j
from joint import data,np,need

PAGES=[(4+9*i,9+20*i) for i in range(8)]
MODES={'independent':(0.,False),'joint':(1.,False),'blend':(.5,False),'sphere':(.5,True)}


def verify():
    # Exact finite cubature of a continuous expectation: ± coordinate directions
    # agree through order two with the uniform sphere, no Monte Carlo approximation.
    rng=np.random.default_rng(344); z=rng.normal(size=(2,2,3)); delta=rng.normal(size=(2,3,5))
    v=j.projection(z,delta)
    base=.25*(np.square(v.sum(1)).sum()+np.square(v).sum())+.5*(np.square(z).sum((0,2))*np.square(delta).sum((1,2))/3).sum()
    exact=0.
    for row in z:
        def options(a):
            for _ in range(6): yield a
            for t in np.eye(3):
                for s in (-1,1):yield s*t*np.linalg.norm(a)
        for a,b in itertools.product(*map(options,row)):
            exact+=np.square(a@delta[0]+b@delta[1]).sum()/144
    np.testing.assert_allclose(exact,base,rtol=1e-13)
    z=rng.normal(size=(3,2,32)); w=rng.normal(size=(2,32,32))
    for bits in (2,4):
        p,_,_,values=j.gsq.choices(w,j.gsq.mse(w,bits)[0],bits)
        noise=[rng.gumbel(size=x.shape) for x in p]
        def fun():return j.relaxed(z,w,.5,p,values,noise,.73,np.square(z).sum((0,2))[:,None,None]/32)
        _,grads=fun()
        for x,g in zip(p,grads):
            t=rng.normal(size=x.shape); old=x.copy(); eps=1e-5
            x[:]=old+eps*t; a=fun()[0]; x[:]=old-eps*t; b=fun()[0]; x[:]=old
            np.testing.assert_allclose((a-b)/(2*eps),(g*t).sum(),rtol=1e-6,atol=1e-6)


def crop(plane,n,k,length):
    w,s,N,K=plane; need(0<=n<=N-32 and 0<=k<=K-length and k%32==length%32==0,'aligned')
    def subset(raw,block):
        return np.frombuffer(raw,'u1').reshape(N,K//block)[n:n+32,k//block:(k+length)//block].tobytes()
    return data.fp4((subset(w,2),subset(s,32),32,length),32,length)


def pages():
    rows=data.load(); fit=sorted({i for r in rows[:8] for i in r.ids}); n=len(fit)
    ids=fit+sorted({i for r in rows[8:] for i in r.ids}-set(fit))
    x=np.stack([np.frombuffer(r.x,'<f4') for r in rows]); need(x.shape==(12,5120),'input')
    z=np.zeros((8,12,len(ids),32)); w=np.empty((8,len(ids),32,32))
    for i,(gate,up,down) in enumerate(data.planes(ids)):
        r=np.array([dict(zip(row.ids,row.weights)).get(ids[i],0.) for row in rows])
        for a,(kt,nt) in enumerate(PAGES):
            g=np.minimum(x@crop(gate,32*kt,0,5120).T,10.); u=np.clip(x@crop(up,32*kt,0,5120).T,-10.,10.)
            z[a,:,i,:]=r[:,None]*((g/(1+np.exp(-g)))*u)
            w[a,i]=crop(down,32*nt,32*kt,32).T
    need(n==29 and len(ids)==43 and not z[:,:8,n:].any() and (np.any(z,axis=-1).sum(2)==6).all(),'routes')
    return [(z[i],w[i],n,b) for b in (4,2) for i in range(len(PAGES))]


def study(args):
    z,w,n,b=args; base=j.init(w,b)[0]; candidates={'mse':base}
    for name,(alpha,prior) in MODES.items():
        q,_,_=j.train(z[:8,:n],w[:n],b,alpha,prior)
        candidates[name]=np.concatenate((q,base[n:]))
    out={}
    for name,q in candidates.items():
        out[name]={}
        for key,sl in (('fit',slice(0,8)),('later',slice(8,None))):
            m=j.metrics(z[sl],w,q); m.pop('per_row')
            m['seen_only']=j.losses(z[sl,:n],w[:n],q[:n])[1]
            m['weight_sse']=np.square(q[:n]-w[:n]).sum()
            out[name][key]=m
    return out


def pool(results):
    out={}
    for name in results[0]:
        out[name]={}
        for phase in ('fit','later'):
            m={k:sum(r[name][phase][k] for r in results) for k in ('teacher','sse','diagonal','cross','seen_only','weight_sse')}
            m['relative']=np.sqrt(m['sse']/m['teacher'])
            m['wins']={c:sum(int(r[name][phase]['sse']<r[c][phase]['sse']) for r in results) for c in results[0]}
            out[name][phase]=m
    return dict(pooled=out,pages=results)

if __name__=='__main__':
    need(__debug__ and len(os.sched_getaffinity(0))<=4 and os.nice(0)>=10,'CPU guards')
    verify(); tasks=pages()
    with mp.get_context('fork').Pool(4) as workers: cells=workers.map(study,tasks,chunksize=1)
    print(json.dumps({4:pool(cells[:8]),2:pool(cells[8:])},allow_nan=False,indent=2))
