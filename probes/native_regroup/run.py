"""Offline T182: exact channel reindexing before unchanged KN-MSE encoding.
Run with taskset -c 0 python3 -B probes/native_regroup/run.py.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import resource
import sys
from time import process_time

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('ties', Path(__file__).resolve().parents[1]/'native_expert_ties/run.py')
ties = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ties)  # imports T142 (nice +10 and single-thread BLAS)
base = ties.base
np = ties.np


def signatures():
    parts = []
    for key in ('w1','w3'):
        data = (base.ROOT/'.scratch/T133'/(key+'.scale')).read_bytes()
        assert hashlib.sha256(data).hexdigest() == base.PINS[key][2]
        parts.append(np.frombuffer(data,'u1').reshape(2304,160))
    return np.hstack(parts).astype('i2') - 127


def greedy(s):
    # Fixed seed = lowest unused channel; nearest remaining, ascending id on ties.
    remaining = np.arange(len(s))
    groups = []
    while len(remaining):
        diff = s[remaining]-s[remaining[0]]
        near = np.argsort((diff**2).sum(1), kind='stable')[:16]
        groups.append(remaining[near])
        remaining = np.delete(remaining,near)
    return np.concatenate(groups)


def main():
    assert len(os.sched_getaffinity(0)) == 1 and os.nice(0) >= 10
    started = process_time()
    f = [ties.kn(base.source(key).T,i) for i,key in enumerate(base.PINS)]
    data = {'source_cpu_s':process_time()-started}
    rng = np.random.Generator(np.random.PCG64(182))
    x = rng.standard_normal((384,5120),dtype='f')
    x *= (np.repeat(np.array([.25,1,4],'f'),128)/np.sqrt((x*x).mean(1)))[:,None]
    data['input_sha256'] = hashlib.sha256(x).hexdigest()
    ref = ties.expert(x,f)
    def rel(a,b):
        return [base.stats(u,v)['rel'] for u,v in zip(np.split(a,3),np.split(b,3))]
    for name in ('identity','random','energy','greedy'):
        started = process_time()
        if name == 'identity':
            p = np.arange(2304)
        elif name == 'random':
            p = np.random.Generator(np.random.PCG64(18201)).permutation(2304)
        elif name == 'energy':
            p = np.argsort(np.exp2(2*signatures().astype('d')).sum(1), kind='stable')
        else:
            p = greedy(signatures())
        order_cpu = process_time()-started
        assert np.array_equal(np.sort(p),np.arange(2304))
        started = process_time()
        perm = [np.ascontiguousarray(w[p]) for w in f]
        reorder_cpu = process_time()-started
        for w,v in zip(f,perm):
            assert np.array_equal(w,v[np.argsort(p)])
        teacher = ties.expert(x,perm)
        drift = rel(ref,teacher)
        assert max(drift)<1e-5
        weights, streams = [], []
        started = process_time()
        for i,w in enumerate(perm):
            q,e,_ = ties.encode(w,i)
            y,digest = ties.pack_decode(q,i,e)
            if name=='identity':
                assert digest == ties.HASHES[i]
            if i==2:
                if name=='identity':
                    down = y
                assert np.array_equal(y,down[p])
            weights.append(y)
            streams.append({'sha256':digest,'rel':base.stats(w,y)['rel']})
        encode_cpu = process_time()-started
        out = ties.expert(x,weights)
        pooled = []
        for a,b in zip(np.split(ref,3),np.split(out,3)):
            a,b = a.astype('d'),b.astype('d')
            aa,bb = base.squared(a),base.squared(b)
            cosine = float(np.sum(a*b)/(aa*bb)**.5)
            ratio = (bb/aa)**.5
            err = abs(base.squared(a-b)/aa - (1+ratio**2-2*ratio*cosine))
            assert err < 1e-12
            pooled.append({'cosine':cosine,'norm_ratio':ratio,'identity_abs_err':err})
        data[name] = {'pooled_vs_original':pooled, 'order_cpu_s':order_cpu, 'reorder_cpu_s':reorder_cpu,
                      'encode_verify_cpu_s':encode_cpu, 'pages':streams,
                      'drift':drift, 'vs_original':rel(ref,out), 'vs_permuted':rel(teacher,out)}
    data['rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(data,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
