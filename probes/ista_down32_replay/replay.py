"""T258: matched CPU stock and native K32, captured GPU slots unchanged."""
import ctypes as ct
import json
import os
from pathlib import Path
import stat
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/ista_down_scale'))
from scale import a, q, r, check, approx


def rel(x,y):
    x,y=x.astype('d'),y.astype('d')
    d=np.linalg.norm(x,axis=-1)
    check((d>0).all())
    return np.linalg.norm(y-x,axis=-1)/d


def main():
    check(sys.flags.isolated and not sys.flags.optimize)
    lib=ct.CDLL(str(ROOT/'.scratch/T258/native.so'))
    compare=lib.compare
    compare.argtypes=[ct.c_char_p]+4*[ct.c_void_p]
    compare.restype=ct.c_int
    data=a.capture.load(ROOT/'.scratch/T097/on/capture'/a.capture.NAME)
    cpu=np.array([[not(z.gpu_mask & (1<<j)) for j in range(6)] for z in data])
    check(len(data)==72 and cpu.sum()==307 and cpu.any(1).all())
    weights=np.array([z.weights for z in data],dtype='f')
    actual=np.array([z.y for z in data],dtype='f')
    check(actual.shape==(72,6,5120) and weights.shape==(72,6))
    ref=np.full_like(actual,np.nan)
    stock,alt,oracle=(actual.copy() for _ in range(3))
    tasks={}
    for i,z in enumerate(data):
        for j,e in enumerate(z.ids):tasks.setdefault((z.layer,e),[]).append((i,j))
    check(len(tasks)==214)
    fd=os.open(a.PACK,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd);check(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
        base=a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
        grid=q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
        count=0
        for key,items in sorted(tasks.items()):
            blob=a.read_slice(fd,base,*key)
            raw=q.decode_iq(blob,grid).reshape(3,-1)
            w={n:m.reshape((5120,2304) if n=='down' else (2304,5120)) for n,m in zip(q.ROLES,raw,strict=True)}
            ii,jj=zip(*items)
            x=np.array([data[i].x for i in ii],dtype='f',order='C')
            check(x.shape==(len(items),5120) and np.isfinite(x).all())
            ref[ii,jj]=q.expert(w,x,10.)[3]
            for t,(i,j) in enumerate(items):
                if not cpu[i,j]:continue
                h=np.full((1,2304),np.nan,dtype='f');stock[i,j].fill(np.nan);alt[i,j].fill(np.nan)
                check(compare(blob,x[t].ctypes.data,h.ctypes.data,stock[i,j].ctypes.data,alt[i,j].ctypes.data)==1)
                oracle[i,j]=q.down_proj(w['down'],approx(h,32))[0]
                count+=1
        end=os.fstat(fd);check(end.st_ctime_ns==st.st_ctime_ns and end.st_size==st.st_size and os.path.samestat(st,a.PACK.lstat()))
    finally:os.close(fd)
    check(count==307 and all(np.isfinite(arr).all() for arr in (stock,ref,alt,oracle)))
    stock_max=float(rel(actual[cpu],stock[cpu]).max());candidate_max=float(rel(oracle[cpu],alt[cpu]).max())
    truth,s0,s1=[r.routed(p,weights) for p in (ref,stock,alt)]
    wins=int((rel(truth,s1)<rel(truth,s0)).sum())
    print(json.dumps(dict(cpu_slots=count,stock_vs_capture_max=stock_max,candidate_vs_k32_max=candidate_max,
          stock_slot=r.metrics(ref[cpu],stock[cpu]),candidate_slot=r.metrics(ref[cpu],alt[cpu]),
          stock_mixed=r.metrics(truth,s0),candidate_mixed=r.metrics(truth,s1),perturbation=r.metrics(s0,s1),
          wins=wins),indent=2,allow_nan=False))
    check(stock_max<=1.e-5 and candidate_max<=1.e-5 and wins==72)


if __name__=='__main__':main()
