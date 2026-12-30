"""Compare fast quantizer to T156 packed MSE and T138 verified BFP8 decoder."""
import ctypes, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes/fp4_routed'),str(ROOT/'probes/gsq_joint')]
import inputs
import routed
fn=ctypes.CDLL(str(ROOT/'probes/gsq_alloc/quant.so')).quant
fn.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
fn.restype=ctypes.c_uint64

def check(a):
    a=np.ascontiguousarray(a,dtype='f'); n,k=a.shape
    b=np.empty_like(a); c=np.empty_like(a)
    changes=fn(a.ctypes.data,b.ctypes.data,c.ctypes.data,n,k)
    want=routed.mse(a)
    want8=routed.direct.quant(a.T.copy(),8).T
    assert np.array_equal(b,want) and np.array_equal(c,want8)
    assert changes==np.count_nonzero(c!=a)

rng=np.random.default_rng(342)
for shape in [(32,32),(64,64)]:
    check(rng.normal(size=shape).astype('f'))
    a=rng.choice([0.,.5,-.5,1.,-1.,3.,-3.,6.],size=shape).astype('f')
    check(a)
rows=inputs.load(); ids=sorted({i for r in rows for i in r.ids})
plane=next(inputs.planes(ids[:1]))[0]
check(inputs.fp4(plane,2304,5120))
print('packed MSE and decoded direct BFP8 equivalence: passed')
