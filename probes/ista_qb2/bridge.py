"""Transform T054 strip bytes to K-paired pages; verify C++ against T030."""
import ctypes as ct
import importlib.util
import json
import sys
import numpy as np
import run as q
from calibrate import weights

out = q.ROOT / '.scratch/T058'
spec = importlib.util.spec_from_file_location('oracle', q.ROOT / 'probes/full_expert/oracle.py')
o = importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)
assert sys.byteorder == 'little'
expand = ct.CDLL(str(out / 'expand.so')).pairs
expand.restype = ct.c_bool
expand.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]


def faces(raw, k):
    a = np.frombuffer(raw, dtype='u1')
    chunks = []
    for start in range(0, k, 2048):
        n = min(k-start, 2048)//16
        pos = start//16*56
        b = a[pos:pos+56*n]
        chunks.append(np.hstack([b[:4*n].reshape(n,4), b[4*n:].reshape(n,52)]))
    return np.vstack(chunks)


def bridge(w, role):
    n, k = w.shape
    nt, kt = n//32, k//32
    assert not k%64 and not n%32
    strips = [q.pack_strip(w[i:i+16], 'cold') for i in range(0,n,16)]
    f = np.stack([faces(s,k) for s in strips])
    # [Ntile, Nhalf, Kpair, Ktile-in-pair, Khalf, byte] -> two pages per pair.
    src = f.reshape(nt,2,kt//2,2,2,56).transpose(2,0,3,4,1,5).copy().reshape(-1,448)
    dst = np.zeros((kt//2,nt,2,320), dtype='u1')
    assert expand(src.ctypes.data,src.nbytes,dst.ctypes.data,dst.nbytes)
    pages = dst.transpose(0,2,1,3).copy().reshape(-1,320)
    ref = np.vstack([q.unpack_strip(s,k,'cold')[0] for s in strips]).T
    shards = [q.pack_shard(m,'cold',set())[0] for m in np.split(w,4,axis=int(role=='down'))]
    np.testing.assert_array_equal(ref, np.concatenate(shards,axis=int(role=='down')).T)
    np.testing.assert_array_equal(pages, o.pack(ref))
    np.testing.assert_array_equal(o.unpack(pages,k,n),ref)
    for i in [0,1,nt-1,nt,len(pages)-1]:
        a,b = divmod(i,nt)
        decoded = o.f32(np.frombuffer(o.t007.decode(pages[i].tobytes()),'<u2')).reshape(32,32)
        np.testing.assert_array_equal(decoded,ref[32*a:32*a+32,32*b:32*b+32])
    src.tofile(out/(role+'.tqpair'))
    pages.tofile(out/(role+'.bfp2'))
    return dict(pair_count=len(src), tiles=len(pages), compressed=q.sha(src), expanded=q.sha(pages))


def negatives():
    x = np.zeros(448,'u1')
    y = np.full(640,255,'u1')
    def call(n=448,cap=640): return expand(x.ctypes.data,n,y.ctypes.data,cap)
    assert call() and not y.any()
    assert not call(0) and not call(224) and not call(448,639)
    for i,v in [(0,255),(0,6),(4,3),(8,243),(8,1),(447,255)]:
        x[i] = v
        assert not call()
        x[i] = 0


if __name__ == '__main__':
    if not __debug__: raise RuntimeError('assertions required')
    negatives()
    grid = q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
    _, digest, _, ws = next(weights(grid))
    result = {r:bridge(ws[r],r) for r in q.ROLES}
    print(json.dumps(dict(source=digest, roles=result),indent=2))
