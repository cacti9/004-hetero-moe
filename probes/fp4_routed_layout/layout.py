"""T185 offline. From root: (ulimit -c 0; ulimit -v 2097152; taskset -c 0 python3 -B probes/fp4_routed_layout/layout.py)"""
import json
import os
from pathlib import Path
import resource
import sys
import types

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root/'probes'/d) for d in ('fp4_opt','fp4_routed')]
import run as base  # T142 sets nice +10 and single thread; only use unpack
import numpy as np


def faces(a):
    k,n = a.shape
    return a.reshape(k//32,2,16,n//32,2,16).transpose(0,3,1,4,2,5).reshape(-1,64,16)


# T156.mse needs only faces; do not load study's unrelated T138 shared library.
sys.modules['study'] = types.SimpleNamespace(faces=faces)
import routed as r
from routed import need


def encode(f, nk=False):
    # Physical contiguous groups with page order always logical kt,nt.
    physical = f if nk else f.T
    x = physical.reshape(-1,16)
    peak = np.frexp(abs(x).max(1))[1]-1
    best = np.full(len(x),np.inf)
    exp = np.empty_like(peak)
    for shift in (-2,-1,0,1):
        e = peak+shift
        level = np.rint(np.ldexp(x,2-e[:,None])).clip(-7,7)
        cost = np.square(x-np.ldexp(level,e[:,None]-2),dtype='d').sum(1)
        take = cost<best
        exp[take],best[take] = e[take],cost[take]
    c = np.minimum(np.rint(np.ldexp(abs(x),2-exp[:,None])),7).astype('u1')
    c[(x<0)&(c!=0)] += 8
    h,w = physical.shape
    idx = np.arange(len(x)).reshape(h//32,2,16,w//32,2).transpose(0,3,1,4,2)
    if nk:
        idx = idx.swapaxes(0,1)
    idx = idx.reshape(-1,64)
    pages = np.empty((11520,576),'u1')
    pages[:,:64] = (exp+127)[idx]
    pages[:,64:] = (c[:,::2]+16*c[:,1::2])[idx].reshape(-1,512)
    decoded = base.unpack(pages,f.shape,nk)
    expected = r.mse(f.T).T if nk else r.mse(f)
    need(np.array_equal(decoded,expected))
    return decoded


def predict(x):
    checked = {}
    f = [r.typ.witness(name,checked) for name,n,k in r.LAYOUT]
    energy = sum((v[2].astype('d')**2).sum(1) for v in f[:2])  # common scale factor cancels
    p = np.argsort(energy,kind='stable')
    g,u,d = [v[0] for v in f]
    del f
    def expert(g,u,d):
        return r.typ.hidden(x@g.T,x@u.T)@d.T
    out = {'F':expert(g,u,d)}
    for name in ('KN','NK','energy'):
        a,b,c = (g[p],u[p],d[:,p].copy()) if name=='energy' else (g,u,d)
        out[name] = expert(*(encode(w,name=='NK') for w in (a,b,c)))
    return out


def summarize(data):
    ref = data['F']
    baseline = np.linalg.norm(data['KN'].astype('d')-ref,axis=1)
    result = {}
    for name,y in data.items():
        if name=='F':
            continue
        m = r.metrics(ref,y)
        ratio = m['pooled_ratio']
        need(abs((m['pooled_pct']/100)**2-(1+ratio**2-2*ratio*m['pooled_cos']))<1e-12)
        m['lower_than_KN'] = int((np.linalg.norm(y.astype('d')-ref,axis=1)<baseline).sum())
        result[name] = m
    return result


def main():
    need(len(os.sched_getaffinity(0))==1 and os.nice(0)>=10)
    rows = r.capture.load(root/'.scratch/T097/on/capture'/r.capture.NAME)
    batches = []
    seen = set()
    for i,key in enumerate(r.matched.keys()):
        r.configure(i,key)
        batch = [(row,j) for row in rows for j,e in enumerate(row.ids) if (row.layer,e)==key]
        need(batch and all((row.gpu_mask>>j)&1 for row,j in batch))
        anchors,slots = zip(*batch)
        seen.update((row.window,row.layer) for row in anchors)
        expert = predict(np.array([row.x for row in anchors],dtype='f'))
        def route(y):
            return r.routed(anchors,slots,y)
        sums = {k:route(y) for k,y in expert.items()}
        stock = np.array([row.y[j] for row,j in batch],dtype='f')
        orig = route(stock)
        weight = np.array([row.weights[j] for row,j in batch],dtype='d')
        for k,y in expert.items():
            alt = orig+weight[:,None]*(y.astype('d')-stock)
            need(np.linalg.norm(alt-sums[k])<1e-6*np.linalg.norm(sums[k]))
        batches.append({'expert':expert,'sum':sums,'n':len(batch)})
    need(len(batches)==3 and sum(b['n'] for b in batches)==len(seen)==25)
    result = {'per_expert':[{'n':b['n'], 'expert':summarize(b['expert']), 'sum':summarize(b['sum'])}
                            for b in sorted(batches,key=lambda b:b['n'])]}
    for target,expected in [('expert',(10.386,10.679,11.940,.995068,.96428)),
                            ('sum',(5.367,4.695,8.112,.998604,.98914))]:
        result[target] = summarize({k:np.concatenate([b[target][k] for b in batches]) for k in expert})
        kn = result[target]['KN']
        for metric,digits,value in zip(('pooled_pct','p50_pct','p95_pct','pooled_cos','pooled_ratio'),(3,3,3,6,5),expected):
            need(round(kn[metric],digits)==value)
    result['rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    try:
        np.seterr(divide='raise',invalid='raise',over='raise')
        main()
    except Exception:
        raise SystemExit('Private validation or arithmetic failed') from None
