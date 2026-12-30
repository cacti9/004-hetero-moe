"""T180: offline, aggregate-only tie policies for T142 KN-MSE pages."""
import hashlib
from itertools import product
import json
from pathlib import Path
import resource
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'fp4_opt'))
import run as base  # T142: nice +10 and single-thread env before NumPy
import numpy as np

HASHES = ('619ce24301d496603bd0d63dfd9ab5cdce5f947c3260bd0309921c785414bc82',
          '949caacc9f34d90cc88196ff095f060af36dfc6b6ce81d0db11e44075b9b9d08',
          '304e8ac9d8721f60d5beeffb84e1e99e1adfba7c38b713618cf0a5f3c1ec8211')


def kn(x, i):  # involution: hidden-major <-> physical
    return x if i == 2 else x.T


def pack_decode(q, i, exp):
    w = kn(q, i)
    k, n = w.shape
    levels = np.ldexp(w.reshape(-1, 16), 2-exp[:, None])
    c = abs(levels).astype('u1')
    assert c.max() <= 7 and np.array_equal(abs(levels), c)
    c[levels < 0] += 8
    idx = np.arange(len(exp)).reshape(k//32, 2, 16, n//32, 2).transpose(0,3,1,4,2).reshape(-1,64)
    pages = np.empty((11520, 576), 'u1')
    pages[:, :64] = (exp + 127)[idx]
    pages[:, 64:] = (c[:, ::2] + 16*c[:, 1::2])[idx].reshape(-1,512)
    decoded = kn(base.unpack(pages, (n,k), False).T, i)
    assert np.array_equal(q, decoded)
    return decoded, hashlib.sha256(pages).hexdigest()


def encode(w, i):
    x = kn(w, i).reshape(-1,16)
    peak = np.frexp(abs(x).max(1))[1] - 1
    best = np.full(len(x), np.inf)
    exp = np.empty_like(peak)
    for offset in (-2,-1,0,1):
        e = peak + offset
        levels = np.rint(np.ldexp(x, 2-e[:,None])).clip(-7,7)
        loss = ((np.ldexp(levels, e[:,None]-2)-x)**2).sum(1, dtype='d')
        take = loss < best
        exp[take], best[take] = e[take], loss[take]
    a = np.ldexp(abs(x), 2-exp[:,None])
    eligible = (a < 7) & (a - np.floor(a) == .5)
    q = np.copysign(np.ldexp(np.rint(a).clip(0,7), exp[:,None]-2), x)
    shape = kn(w,i).shape
    return kn(q.reshape(shape), i), exp, kn(eligible.reshape(shape), i)


def neutral(w, q, mask):
    out = q.copy()
    for v, r, y, m in zip(w, q, out, mask):
        residual = r-v
        bias = float(np.dot(v.astype('d'), residual.astype('d')))
        j = np.flatnonzero(m)
        delta = -2*v[j]*residual[j]
        for t in np.argsort(-abs(delta), kind='stable'):
            new = bias + float(delta[t])
            if abs(new) < abs(bias):
                bias = new
                y[j[t]] = 2*v[j[t]]-r[j[t]]
    return out


def dot(a, b):
    return np.einsum('ij,ij->i', a, b, dtype='d')


def wick(a, b):
    g,u,d = a
    h,v,e = b
    return dot(d,e)*(dot(g,u)*dot(h,v) + dot(g,h)*dot(u,v) + dot(g,v)*dot(u,h))


def extreme(w, q, mask, away):
    flip = mask & ((abs(q) < abs(w)) == away)
    return np.where(flip, 2*w-q, q)


def joint(f, rne, masks, loss):
    best = loss(rne)
    which = np.zeros(len(best), 'i')
    out = [q.copy() for q in rne]
    pairs = [[extreme(w,q,m,b) for b in (False, True)] for w,q,m in zip(f,rne,masks)]
    for idx, cand in enumerate(product(*pairs), 1):
        cost = loss(cand)
        take = cost < best
        best[take], which[take] = cost[take], idx
        for y,z in zip(out,cand):
            y[take] = z[take]
    assert np.array_equal(loss(out), best)
    return out, np.bincount(which, minlength=9).tolist()


def expert(x, weights):
    g,u,d = weights
    z = np.minimum(x @ g.T, 10)
    t = np.exp(-abs(z))
    return (z*np.where(z>=0, 1/(1+t), t/(1+t))*np.clip(x @ u.T,-10,10)) @ d


def main():
    f = [kn(base.source(key).T,i) for i,key in enumerate(base.PINS)]
    rne, exps, masks = zip(*(encode(w,i) for i,w in enumerate(f)))
    norm = wick(f,f)
    def loss(q):
        return norm + wick(q,q) - 2*wick(q,f)
    neu = [neutral(*args) for args in zip(f,rne,masks)]
    chosen, hist = joint(f,rne,masks,loss)
    results = {'ties':[int(m.sum()) for m in masks], 'choices':hist, 'policies':{}}
    decoded = {}
    for name, weights in [('rne',rne), ('neutral',neu), ('joint',chosen)]:
        pages = []
        decoded[name] = []
        for i,(w,r,m,y,e) in enumerate(zip(f,rne,masks,weights,exps)):
            q, digest = pack_decode(y,i,e)
            if name == 'rne':
                assert digest == HASHES[i]
            assert not ((q!=r)&~m).any()
            assert np.array_equal((q-w)**2,(r-w)**2)
            pages.append({'sha256':digest,'flips':int((q!=r).sum()),
                          'mean_abs_bias':float(abs(dot(w,q-w)).mean())})
            decoded[name].append(q)
        results['policies'][name] = {'pages':pages,'prediction':float(np.sqrt(loss(decoded[name]).sum()/norm.sum()))}
    for seed,n in [(54001,32),(180,128)]:
        x = np.random.Generator(np.random.PCG64(seed)).standard_normal((3*n,5120),dtype='f')
        rms = np.repeat(np.array([.25,1,4],'f'),n)
        x *= (rms/np.sqrt((x*x).mean(1)))[:,None]
        digest = hashlib.sha256(x).hexdigest()
        if seed == 54001:
            assert digest == '0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba'
        results[str(seed)] = digest
        ref = expert(x,f)
        for name,weights in decoded.items():
            out = expert(x,weights)
            results['policies'][name][str(seed)] = [base.stats(a,b) for a,b in zip(np.split(ref,3),np.split(out,3))]
    results['rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
