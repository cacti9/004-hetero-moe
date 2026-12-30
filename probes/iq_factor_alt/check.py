#!/usr/bin/env python3
"""Offline IQ1_S decompositions. --real: exactly one T054 expert pread."""
import argparse
import itertools
import json
import os
from pathlib import Path
import sys
for var in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[var] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ODD = np.arange(1,16,2)
COEF = (1,4,10)
DIGITS = {sum(c*x for c,x in zip(COEF,row)):row for row in itertools.product((-1,0,1),repeat=3)}


def check(x, v, d, a, s):
    # x[M,G,32], v[G,32,N], d[G/8,N], a,s[G,N]. Binary64, small dyadic data.
    g,k,n = v.shape
    assert k==32 and np.isin(v,(-1,0,1)).all()
    p = np.einsum('mgk,gkn->mgn',x,v)
    r = x.sum(axis=-1)
    ref = x.reshape(len(x),-1) @ (d.repeat(8,axis=0)[:,None,:]*a[:,None,:]*(v+s[:,None,:]/8)).reshape(-1,n)
    def collapse(y):
        return y.reshape(len(x),-1,8,n).sum(axis=2)
    def outer(y):
        return (y*d).sum(axis=1)
    corr = r @ (d.repeat(8,axis=0)*a*s/8)
    local = collapse(r[:,:,None]*(a*s/8))
    assert np.array_equal(corr, outer(local))
    np.testing.assert_array_equal(outer(collapse((p+r[:,:,None]*s/8)*a)),ref)
    np.testing.assert_array_equal(outer(collapse(p*a))+corr,ref)
    sf = np.einsum('mgk,gkn->mgn',x,v*s[:,None,:])
    coef = d.repeat(8,axis=0)*a*s
    np.testing.assert_array_equal(((sf+r[:,:,None]/8)*coef).sum(axis=1),ref)
    np.testing.assert_array_equal((sf*coef).sum(axis=1)+(r/8)@coef,ref)
    def plane(f):
        return collapse(np.einsum('mgk,gkn->mgn',x,v*f[:,None,:]))
    # BFP2 v at exponent 3 plus BFP4 signed integer residual at exponent 2.
    assert np.max(np.abs(a-8))<=7
    np.testing.assert_array_equal(outer(8*plane(np.ones_like(a))+plane(a-8)+local),ref)
    digits = np.array([DIGITS[t] for t in ODD])[a//2]
    np.testing.assert_array_equal(outer(sum(c*plane(digits[:,:,i]) for i,c in enumerate(COEF))+local),ref)


def synthetic():
    rng = np.random.default_rng(109)
    g,n = 24,32
    a = np.resize(ODD,(g,n))
    s = np.tile(np.repeat([1,-1],8), (g,2))
    v = rng.integers(-1,2,(g,32,n))
    v[:,:3,:] = np.arange(-1,2)[None,:,None]
    d = rng.integers(-2047,2048,(g//8,n))/2048.
    d[:,0]=0
    # independent basis rows for every K, plus full reductions
    for x in (np.eye(32*g).reshape(-1,g,32),rng.integers(-128,128,(8,g,32))/64.):
        check(x,v,d,a,s)
    # Counterexample for deferred BF16 sum: 257 rounds to 256.
    assert np.float32(257.).view(np.uint32)&0xffff == 0x8000
    return {'basis':32*g,'dense':8,'digits':[DIGITS[i] for i in ODD]}


def real():
    sys.path.insert(0,str(ROOT/'probes/ista_qb2'))
    import run as t
    data,(_,_,_),source=t.read_expert(t.PACK,ROOT/'.scratch/T049')
    assert source['sha256']=='f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
    grid=t.cpu_grid(t.BASALT/'include/basalt/ggml/ggml_common.h')
    stats={'source':source}
    for part,role in zip(np.frombuffer(data,np.uint8).reshape(3,-1,50), t.ROLES):
        n,k = (5120,2304) if role=='down' else (2304,5120)
        d=part[:,:2].copy().view('<f2').reshape(n,-1).T.astype(float)
        h=part[:,34:].copy().view('<u2').reshape(n,-1).T
        a=((h>>12)&7).astype(int)*2+1
        s=np.where(h&0x8000,-1,1)
        # T054 decoder used to independently recover/check ternary v
        W=t.decode_iq(part,grid).reshape(n,k//32,32).transpose(1,2,0)
        assert np.isfinite(d).all() and np.all(d!=0)
        v=W/(d.repeat(8,axis=0)*a)[:,None,:]-s[:,None,:]/8
        # Numerical ranks over consecutive 8x32 slabs of odd multipliers.
        rows=a.reshape(-1,8,n//32,32).transpose(0,2,1,3).reshape(-1,8,32)
        cnt=np.stack([(rows==j).any(axis=-1) for j in ODD]).sum(axis=0)
        scales=d.repeat(8,axis=0)*a
        def classes(b,width):
            return (np.diff(np.sort(b.reshape(-1,width),axis=1),axis=1)!=0).sum(axis=1)+1
        ranks=np.linalg.matrix_rank(rows.astype(float))
        stats[role]={'tiles':cnt.size,'odd_hist':np.bincount(cnt.ravel(),minlength=9).tolist(),
            'mean_scales':float(classes(scales,32).mean()),'constant_16':int((classes(a,16)==1).sum()),
            'over4_16':int((classes(a,16)>4).sum()),'ranks':np.bincount(ranks,minlength=9).tolist(),
            'odd15':int((a==15).sum())}
        for start in range(0,n,32):
            c=slice(start,start+32)
            x=np.random.default_rng(start+109).integers(-8,8,(8,k//32,32)).astype(float)
            check(x,v[:,:,c],d[:,c],a[:,c],s[:,c])
    return stats


def cost():
    # Main weight, metadata (per tile), additional B offset tiles, extra A reads, main passes
    t,b,nw=34560,4320,17960960
    r=72*2*5+110*3+50*3
    cases={'T105':(1088,0,0,0,1),'direct':(320,24,0,0,1),'fold32':(320,128,0,0,1),
           'defer32':(320,128,4096*r,1024*r+8192,1),'mixed':(896,24,0,0,2),
           'planes':(960,24,0,0,3),'mixed_std':(896,8,1088*b,0,2)}
    out={}
    for key,(main,meta,extra,act,p) in cases.items():
        w=t*(main+meta)+extra
        total=w+nw+act
        out[key]=dict(weight=w,requested=total,no_reuse=total+(p-1)*512*t,main_flop=p*2*8*1024*t,
                      GBs=round(total/309423,1))
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--real',action='store_true')
    args=ap.parse_args()
    out={'synthetic':synthetic(),'budget':cost()}
    if args.real:
        out['real']=real()
    print(json.dumps(out,indent=2))
