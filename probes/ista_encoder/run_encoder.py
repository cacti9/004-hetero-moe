"""T066. Calibrate once, transfer settings; all optimized variants are native BFP2_B."""
import ctypes as ct
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'.scratch/T066'
sys.path.insert(0, str(ROOT/'probes/ista_qb2'))
import calibrate as cal
from calibrate import q
sys.path.insert(0, str(ROOT/'probes/full_expert'))
import oracle

search = ct.CDLL(str(OUT/'search.so')).search16
search.argtypes = [np.ctypeslib.ndpointer(np.float32, flags='C_CONTIGUOUS')]*2+[ct.c_int]
search.restype = None
STEPS = (0, -1, 1, -2, 2)


def encode(w, scale=1.):
    assert not w.shape[0] % 16
    a = np.ascontiguousarray(w.T, dtype='f') * np.float32(scale)
    b = np.empty_like(a)
    search(a,b,a.size//16)
    return b.T.copy()


def check():
    x = np.random.default_rng(66).standard_normal((16,512),dtype='f')
    x[:,0] = 0
    x[:,1] = 1
    x[0,1] = .5
    y = encode(x)
    assert y[0,1] == 1
    err = ((x.astype('d')-y)**2).sum(0)
    for e in range(-120,128):
        s = 2.**e
        a = np.abs(x.astype('d'))
        assert np.all(err <= np.minimum(a*a, (a-s)**2).sum(0)+1e-12)
    np.testing.assert_array_equal(oracle.unpack(oracle.pack(y.T.repeat(2,axis=1)),512,32),y.T.repeat(2,axis=1))


def tune(w,x,y,lim):
    # Single sweep: keep the previous coordinates at their calibrated optimum.
    params = {}
    paths = {}
    z = {r:encode(w[r]) for r in q.ROLES}
    for r in q.ROLES:
        trials = {}
        best = None
        for i in STEPS:
            z[r] = encode(w[r],2**(i/5))
            c = q.stats(y,q.expert(z,x,lim)[3])['cosine']
            trials[i] = c
            if best is None or c > best[0]:
                best = c,i,z[r]
        _, params[r], z[r] = best
        paths[r] = trials
    return params,paths


def blocks(a,role):
    # Shared hidden block: 16 up rows and their corresponding 16 down columns.
    return (a if role=='up' else a.T).reshape(-1,16,5120)


def balance(w,z,params):
    zs = dict(z)
    cost = []
    for i in STEPS:
        score = 0.
        for r,sign in (('up',1),('down',-1)):
            s = np.float32(2**(params[r]/5 + sign*i/5))
            a = w[r]*s
            b = encode(a) if i else z[r]
            score += blocks((a-b)**2,r).sum((1,2),dtype='d') / blocks(a*a,r).sum((1,2),dtype='d')
        cost.append(score)
    ix = np.argmin(cost,axis=0)
    phi = np.repeat(np.array(STEPS)[ix]/5,16)
    zs['up'] = encode(w['up']*np.exp2(params['up']/5+phi[:,None]).astype('f'))
    zs['down'] = encode(w['down']*np.exp2(params['down']/5-phi).astype('f'))
    return zs,dict(zip(STEPS,np.bincount(ix,minlength=len(STEPS)).tolist()))


def native(z):
    hashes = {}
    for r,a in z.items():
        p = oracle.pack(a.T)
        assert p.shape == (11520,320)
        assert np.all((p[:,:64]==0)|((p[:,:64]>=7)&(p[:,:64]<255)))
        np.testing.assert_array_equal(oracle.unpack(p,*a.T.shape),a.T)
        hashes[r] = q.sha(p)
    return hashes


def score(y,p):
    gain = float(q.bf16(np.array([cal.gain(y[:32],p[:32])],dtype='f'))[0])
    assert gain > 0
    runs = []
    for i,rms in enumerate((1,.25,1,4)):
        sl = slice(32*i,32*(i+1))
        raw = q.stats(y[sl],p[sl])
        local = q.stats(y[sl],p[sl]*gain)
        runs.append(dict(rms=rms,cos=raw['cosine'],raw=raw['rel_l2'],l2=local['rel_l2']))
    return dict(gain=gain,cal=runs[0],test=runs[1:])


def main():
    check()
    rng = np.random.default_rng(57001)
    x = rng.standard_normal((128,5120),dtype='f')
    x /= np.sqrt(np.mean(x*x,axis=1,keepdims=True))
    x *= np.repeat(np.array([1,.25,1,4],dtype='f'),32)[:,None]
    grid = q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
    report = {'experts':{}}
    for name,digest,lim,w in cal.weights(grid):
        if not report['experts']:
            params,path = tune(w,x[:32],q.expert(w,x[:32],lim)[3],lim)
            report.update(params=params,path=path)
        z = {r:encode(w[r]) for r in q.ROLES}
        tuned = {r:encode(w[r],2**(params[r]/5)) for r in q.ROLES}
        balanced,hist = balance(w,tuned,params)
        variants = dict(search=z,tuned=tuned,balanced=balanced)
        if 'choice' not in report:
            ref = q.expert(w,x[:32],lim)[3]
            report['choice'] = max(variants,key=lambda k:q.stats(ref,q.expert(variants[k],x[:32],lim)[3])['cosine'])
        out = {}
        y = q.expert(w,x,lim)[3]
        for kind,v in variants.items():
            out[kind] = score(y,q.expert(v,x,lim)[3])
            out[kind]['native_sha256'] = native(v)
        for kind in ('hot','cold'):
            v = {r:np.concatenate([q.pack_shard(a,kind,set())[0] for a in np.split(w[r],4,axis=int(r=='down'))],axis=int(r=='down')) for r in q.ROLES}
            out[kind] = score(y,q.expert(v,x,lim)[3])
        report['experts'][name] = dict(sha256=digest,blocks=hist,results=out)
        (OUT/'scores.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    prior = json.loads((ROOT/'.scratch/T057/cal.json').read_text())
    assert len(prior)==36
    for a in prior:
        exp = report['experts'][a['expert']]
        b = exp['results'][a['kind']]
        c = next(t for t in b['test'] if t['rms']==a['rms'])
        assert exp['sha256']==a['sha256'] and b['gain']==a['gains']['local']
        np.testing.assert_allclose([c['cos'],c['raw'],c['l2']], [a['scores']['base']['cosine'],a['scores']['base']['rel_l2'],a['scores']['local']['rel_l2']],rtol=0,atol=1e-7)
    print('36 T057 rows agree; selected:', report['choice'])


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
