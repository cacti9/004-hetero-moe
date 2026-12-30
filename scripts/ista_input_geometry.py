"""T176: aggregate-only activation-geometry diagnostics. No model access."""
import os
from pathlib import Path
import resource
import sys

resource.setrlimit(resource.RLIMIT_CORE,(0,0))
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[var]='1'
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'probes/ista_capture'),str(ROOT/'probes/native_math')]
import numpy as np
import decode
from protocol import moment  # pure population AR geometry only; never call tile()

L,T,K,G=6,12,5120,32
LAGS=(1,2,4,8,16,31,32,64,256,1024,2048)


def require(condition):
    if not condition: raise ValueError('validation failed')


def cos(a,b,axis=None):
    dot=lambda u,v: np.sum(u*v,axis=axis)
    denom=np.sqrt(dot(a,a)*dot(b,b))
    require((denom>0).all())
    return dot(a,b)/denom


def pairs(x,h):
    if h<G:
        z=x.reshape(L,T,K//G,G)
        return z[:,:,:,:-h],z[:,:,:,h:]
    return x[:,:,:-h],x[:,:,h:]


def coordinates(a,b):
    # One uncentered coefficient per layer/coordinate pair with n=12,
    # never concatenate the six layers into a fictitious n=72 sample.
    r=cos(a,b,1)
    lo,med,hi=np.percentile(r,(5,50,95))
    return dict(mean=r.mean(),mean_abs=abs(r).mean(),p05=lo,p50=med,p95=hi,
                abs_p95=np.percentile(abs(r),95),positive80=np.mean(r>=.8),negative80=np.mean(r<=-.8))


def lag(x,h):
    a,b=pairs(x,h)
    val=dict(moment=np.mean(a*b),pool=cos(a,b),**coordinates(a,b))
    if h==1:
        by_layer=cos(a,b,(1,2,3))
        by_group=cos(a,b,(1,3))
        by_row=cos(a,b,(2,3))
        val.update(layer_min=by_layer.min(),layer_max=by_layer.max(),row_mean=by_row.mean(),
                   group_p05=np.percentile(by_group,5),group_p50=np.median(by_group),
                   group_p95=np.percentile(by_group,95),groups_over_half=np.mean(by_group>=.5))
    return val


def time_stats(x):
    y=x/np.linalg.norm(x,axis=2,keepdims=True)
    gram=y@y.swapaxes(1,2)
    i,j=np.triu_indices(T,1)
    p=gram[:,i,j]
    t1=p[:,j-i==1]
    far=p[:,j-i>=6]
    # Rank proxy is bounded by 12, and includes the mean direction.
    rank=T*T/np.square(gram).sum((1,2))
    return dict(pair_mean=p.mean(),adjacent=t1.mean(),adjacent_median=np.median(t1),
                far=far.mean(),adjacent_min_layer=t1.mean(1).min(),adjacent_max_layer=t1.mean(1).max(),
                mean_direction_energy=np.square(y.mean(1)).sum(1).mean(),rank_mean=rank.mean())


def describe(label,x):
    require(x.shape==(L,T,K) and np.isfinite(x).all())
    print(label,'mean second moment %.7g'%np.mean(x*x))
    def show(tag,d):
        require(np.isfinite(list(d.values())).all())
        print(tag,' '.join('%s=%.7g'%(k,v) for k,v in d.items()))
    for h in LAGS: show('lag%d'%h,lag(x,h))
    show('time',time_stats(x))
    centered=x-x.mean(1,keepdims=True)
    for h in (1,256):
        a,b=pairs(centered,h)
        show('centered%d'%h,dict(pool=cos(a,b),**coordinates(a,b)))
    # Same coordinate permutation within each layer across all its windows:
    # preserves all temporal inner products, destroys any systematic locality.
    rng=np.random.default_rng(176)
    shuffled=np.stack([z[:,rng.permutation(K)] for z in x])
    require(np.allclose(x@x.swapaxes(1,2),shuffled@shuffled.swapaxes(1,2)))
    show('permuted1',lag(shuffled,1))


def main():
    rows=decode.load(ROOT/'.scratch/T097/on/capture'/decode.NAME)
    # Reader enforces complete chronological (window,layer) ordering.
    require((len(decode.LAYERS),decode.WINDOWS,decode.N)==(L,T,K))
    x=np.array([r.x for r in rows],dtype='d').reshape(T,L,K).transpose(1,0,2).copy()
    del rows
    describe('anchors',x)
    z=np.random.default_rng(169170).standard_normal((L,T,K//G,G))
    for label,rho in [('positive',.85),('white',0.),('negative',-.85)]:
        root=np.linalg.cholesky(moment(rho))
        require(np.allclose(root@root.T,moment(rho)))
        sample=(z@root.T).reshape(L,T,K)
        # End-of-group channels are excluded, even at the largest local lag.
        for h in (1,31):
            a,b=pairs(sample,h)
            require(a.shape==b.shape==(L,T,160,32-h))
        describe(label,sample)


if __name__=='__main__':
    try:
        np.seterr(over='raise',invalid='raise',divide='raise')
        main()
    except Exception:
        raise SystemExit('Rejected: input or geometry validation failed') from None
