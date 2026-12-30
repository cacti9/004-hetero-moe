"""T339: joint vs separate GSQ-inspired discrete learning, CPU only."""
import json, sys, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs as data
from inputs import need, np
sys.path.insert(0,str(data.ROOT/'probes/native_gumbel'))
import run as gsq


def projection(z,d):
    return (z.transpose(1,0,2) @ d).transpose(1,0,2)


def losses(z,w,q):
    v=projection(z,q-w)
    return np.square(v).sum((0,2)),np.square(v.sum(1)).sum()


def metrics(z,w,q):
    v=projection(z,q-w); target=projection(z,w).sum(1)
    total=np.square(v.sum(1)).sum(1); diag=np.square(v).sum(); energy=np.square(target).sum()
    cross=2*np.triu(v.transpose(1,0,2).reshape(len(w),-1) @ v.transpose(1,0,2).reshape(len(w),-1).T,1).sum()
    np.testing.assert_allclose(diag+cross,total.sum(),rtol=1e-10)
    np.testing.assert_allclose(v.sum(1),z.reshape(len(z),-1)@(q-w).reshape(-1,32),atol=1e-12)
    return dict(sse=total.sum(),diagonal=diag,cross=cross,teacher=energy,relative=np.sqrt(total.sum()/energy),per_row=total)


def hard(params,e,c,b):
    j=params[0].argmax(-1); idx=np.arange(len(e)); k=params[1][idx,j].argmax(-1)
    exp=e[idx,j]; code=np.take_along_axis(c[idx,j],k[...,None],-1)[...,0]
    return (code*gsq.step(exp[:,None],b)).reshape(-1,32,32),exp,code


def check_pages(q,e,c,b):
    for i,page in enumerate(q):
        sl=slice(64*i,64*i+64)
        need(np.array_equal(page,gsq.roundtrip(e[sl],c[sl],b)),'hard page')


def init(w,b):
    e,c=gsq.mse(w,b); q=(gsq.step(e[:,None],b)*c).reshape(w.shape)
    check_pages(q,e,c,b)
    return q,e,c


def relaxed(z,w,alpha,logits,values,noise,temp,prior=None):
    a,r=[gsq.softmax((p+g)/temp) for p,g in zip(logits,noise)]
    m=(r*values).sum(-1); q=(a[...,None]*m).sum(1)
    v=projection(z,q.reshape(w.shape)-w)
    # Blend the off-diagonal error Gram terms, not the router weights.
    u=(1-alpha)*v+alpha*v.sum(1,keepdims=True)
    dh=z.transpose(1,2,0)@u.transpose(1,0,2)
    obj=(u*v).sum()
    if prior is not None:
        delta=q.reshape(w.shape)-w
        obj=.5*(obj+(prior*delta**2).sum())
        dh=.5*(dh+prior*delta)
    t=2*dh.reshape(-1,1,16)/temp
    da=a*(t*(m-q[:,None])).sum(-1)
    dr=(t*a[...,None])[...,None]*r*(values-m[...,None])
    return obj,[da,dr]


def train(z,w,b,alpha,sphere=False):
    prior=np.square(z).sum((0,2))[:,None,None]/z.shape[2] if sphere else None
    def criterion(diag,total,q):
        obj=(1-alpha)*diag.sum()+alpha*total
        return obj if prior is None else .5*(obj+(prior*(q-w)**2).sum())
    base,e0,c0=init(w,b); params,e,c,values=gsq.choices(w,e0,b)
    need(np.array_equal(hard(params,e,c,b)[0],base),'prior')
    rng=np.random.default_rng(170); m=[0.,0.]; s=[0.,0.]
    diag,total=losses(z,w,base); best=criterion(diag,total,base)
    winner=base.copy(); best_step=0
    separate=base.copy(); best_each=diag.copy()
    for n in range(1,gsq.STEPS+1):
        f=(n-1)/(gsq.STEPS-1)
        noise=[(1-f)*rng.gumbel(size=p.shape) for p in params]
        _,grad=relaxed(z,w,alpha,params,values,noise,1.2*.2**f,prior)
        for i,g in enumerate(grad):
            m[i]=.9*m[i]+.1*g; s[i]=.999*s[i]+.001*g*g
            params[i]-=.08*(m[i]/(1-.9**n))/(np.sqrt(s[i]/(1-.999**n))+1e-12)
        q,eh,ch=hard(params,e,c,b)
        diag,total=losses(z,w,q); obj=criterion(diag,total,q)
        if obj<best:
            best=obj; winner=q.copy(); best_step=n
        take=diag<best_each
        if take.any():
            separate[take]=q[take]; best_each[take]=diag[take]
        if take.any() or n==best_step:
            check_pages(q,eh,ch,b)
    return winner,separate,best_step


def checks():
    rng=np.random.default_rng(339)
    w=rng.normal(size=(3,32,32)); z=rng.normal(size=(4,3,32))
    for b in (2,4):
        p,_,_,values=gsq.choices(w,gsq.mse(w,b)[0],b)
        noise=[rng.gumbel(size=x.shape) for x in p]
        for alpha in (0.,.5,1.):
            def fun():return relaxed(z,w,alpha,p,values,noise,.73)
            _,grads=fun()
            for x,g in zip(p,grads):
                t=rng.normal(size=x.shape); original=x.copy(); eps=1e-5
                x[:]=original+eps*t; a=fun()[0]; x[:]=original-eps*t; d=fun()[0]; x[:]=original
                np.testing.assert_allclose((a-d)/(2*eps),(g*t).sum(),rtol=1e-6,atol=1e-6)
        lone=z.copy(); lone[:,1:]=0
        f=[relaxed(lone,w,alpha,p,values,noise,.73) for alpha in (0.,1.)]
        for a,d in zip(*[v[1] for v in f]): np.testing.assert_array_equal(a,d)
    # Two nonzero, opposite expert residuals have positive individual loss but vanish together.
    z=np.ones((2,2,32)); w=np.zeros((2,32,32)); q=w.copy(); q[0,0,0]=1; q[1,0,0]=-1
    diag,sse=losses(z,w,q); need(diag.sum()==4 and sse==0,'cancellation')


def experiment(z,w,n,b):
    base=init(w,b)[0]; candidates={'mse':base}; steps={}
    for name,alpha in (('independent',0.),('joint',1.)):
        q,sep,steps[name]=train(z[:8,:n],w[:n],b,alpha)
        candidates[name]=np.concatenate((q,base[n:]))
        if alpha==0: candidates['independent_per_expert']=np.concatenate((sep,base[n:]))
    result={}
    for name,q in candidates.items():
        need(np.array_equal(q[n:],base[n:]),'future adaptation')
        result[name]={}
        for key,sl in (('fit',slice(0,8)),('later',slice(8,None))):
            m=metrics(z[sl],w,q); per=m.pop('per_row')
            m['wins_vs_mse']=int((per<np.square(projection(z[sl],base-w).sum(1)).sum(1)).sum())
            m['seen_only']=metrics(z[sl,:n],w[:n],q[:n])['sse']
            result[name][key]=m
    need(result['joint']['fit']['sse']<=result['mse']['fit']['sse'] and result['independent']['fit']['diagonal']<=result['mse']['fit']['diagonal'],'incumbent')
    return dict(bits=b,steps=steps,methods=result)

if __name__=='__main__':
    need(__debug__ and len(os.sched_getaffinity(0))==1 and os.nice(0)>=10,'CPU guards')
    checks(); z,w,n=data.tiles()
    out=dict(fit_experts=n,total=len(w),later_seen_slots=int(np.any(z[8:,:n],axis=-1).sum()),results=[experiment(z,w,n,b) for b in (4,2)])
    print(json.dumps(out,allow_nan=False,indent=2))
