"""T342 offline only: pinned official teachers, private in-memory residuals."""
import os, sys, json, ctypes, resource, time
from pathlib import Path
for n in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'): os.environ[n]='2'
os.umask(0o077); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/gsq_joint'))
import inputs
sys.path.insert(0,str(ROOT/'probes/fp4_routed'))
import routed
import numpy as np
from allocate import allocate

lib=ctypes.CDLL(str(ROOT/'probes/gsq_alloc/quant.so'))
fn=lib.quant
fn.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
fn.restype=ctypes.c_uint64

def hidden(g,u):
    g=np.minimum(g,10.)
    return (g/(1+np.exp(-g)))*np.clip(u,-10,10)

def main():
    assert os.nice(0)>=10 and len(os.sched_getaffinity(0))<=2
    rows=inputs.load(); assert len(rows)==12 and len({r.window for r in rows})==12
    assert [r.window for r in rows]==sorted(r.window for r in rows)
    ids=sorted({i for r in rows for i in r.ids}); keys=np.array([r.ids for r in rows])
    x=np.stack([np.frombuffer(r.x,'<f4') for r in rows]); assert x.shape==(12,5120)
    low=np.zeros((12,6,5120)); high=np.zeros_like(low); teacher=np.zeros_like(low)
    changed=0; weights_checked=0
    for expert,planes in zip(ids,inputs.planes(ids)):
        pos=[(r,s) for r,row in enumerate(rows) for s,v in enumerate(row.ids) if v==expert]
        ix=np.array([r for r,s in pos]); batch=x[ix]; pre={}
        for role,plane in zip(('w1','w3','w2'),planes):
            n,k=plane[2:]; f=inputs.fp4(plane,n,k); assert f.flags.c_contiguous
            b=np.empty_like(f); c=np.empty_like(f)
            changed+=fn(f.ctypes.data,b.ctypes.data,c.ctypes.data,n,k); weights_checked+=n*k
            # T156 independently constructs/decode-checks packed BFP4; T138
            # independently checks all direct BFP8 pages and decoded values.
            assert np.array_equal(b,routed.mse(f))
            assert np.array_equal(c,routed.direct.quant(f.T.copy(),8).T)
            if role!='w2':
                pre[role]=(batch@f.T,batch@b.T,batch@c.T)
            else:
                h=[hidden(pre['w1'][i],pre['w3'][i]) for i in range(3)]
                ys=[h[0]@f.T,h[1]@b.T,h[2]@c.T]
                assert all(np.isfinite(v).all() for v in ys)
                for z,(r,s) in enumerate(pos):
                    w=float(rows[r].weights[s]); teacher[r,s]=w*ys[0][z]
                    low[r,s]=w*(ys[1][z].astype('d')-ys[0][z])
                    high[r,s]=w*(ys[2][z].astype('d')-ys[0][z])
            del f,b,c
    result=allocate(keys,low,high,weights=np.array([r.weights for r in rows]))
    result.update(experts=len(ids), slots=72, bfp8_numeric_changed=changed, checked_weights=weights_checked,
                  bfp4_bytes_per_expert=19906560,bfp8_bytes_per_expert=37601280,
                  all_43_expert_bank_bytes=len(ids)*19906560+3*(37601280-19906560),
                  teacher_sse_train=float(np.square(teacher[:8].sum(axis=1)).sum()),
                  teacher_sse_test=float(np.square(teacher[8:].sum(axis=1)).sum()),
                  route_mass_train=float(sum(sum(r.weights) for r in rows[:8])),
                  route_mass_test=float(sum(sum(r.weights) for r in rows[8:])),
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    out=ROOT/'.scratch/T342'; out.mkdir(mode=0o700,exist_ok=True)
    path=out/'result.json'
    with path.open('x') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=='__main__': main()
