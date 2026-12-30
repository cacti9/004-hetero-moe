"""T243 aggregate-only host activation counterfactual; run via offline.sh."""
import os, sys, json, stat
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes'/p) for p in ('ista_alignment','ista_encoder','ista_real_fidelity')]
import check as a
from run_encoder import q
import importlib.util
spec=importlib.util.spec_from_file_location('fidelity',ROOT/'probes/ista_real_fidelity/run.py')
r=importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
N,K=a.N,a.K

def quant(x, lib):
    x=np.ascontiguousarray(x,dtype='f'); assert x.shape[1]%256==0
    cpu=np.empty_like(x); gpu=np.empty_like(x); tmp=np.empty(512,dtype='f')
    for i in range(x.shape[0]):
        for j in range(0,x.shape[1],256):
            assert lib.test_quant(x[i,j:].ctypes.data,tmp.ctypes.data)
            cpu[i,j:j+256]=tmp[:256]; gpu[i,j:j+256]=tmp[256:]
    return cpu,gpu

def hidden(w,x):
    g=x@w['gate'].T; u=x@w['up'].T
    g=np.minimum(g,10); u=np.clip(u,-10,10)
    e=np.exp(-np.abs(g)); return (g*np.where(g>=0,1/(1+e),e/(1+e))*u).astype('f')

def evaluate(w,x,lib):
    xc,xg=quant(x,lib); hc=hidden(w,xc); hg=hidden(w,xg)
    hcc,hcg=quant(hc,lib); hgc,hgg=quant(hg,lib)
    return np.stack([q.expert(w,x,10.)[3], q.down_proj(w['down'],hcc), q.down_proj(w['down'],hgc), q.down_proj(w['down'],hcg), q.down_proj(w['down'],hgg)])

def main():
    rows=a.capture.load(ROOT/'.scratch/T097/on/capture'/a.capture.NAME)
    cpu=np.array([[not (z.gpu_mask & (1<<j)) for j in range(K)] for z in rows]); a.require(len(rows)==72 and cpu.sum()==307)
    lib=a.library(); jobs={}
    for i,z in enumerate(rows):
        for j,e in enumerate(z.ids): jobs.setdefault((z.layer,e),[]).append((i,j))
    out=np.empty((5,len(rows),K,N),dtype='f'); fd=os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd); a.require(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
        base=a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
        grid=q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
        for key,items in sorted(jobs.items()):
            data=a.read_slice(fd,base,*key); raw=q.decode_iq(data,grid).reshape(3,-1)
            w={name:m.reshape((N,2304) if name=='down' else (2304,N)) for name,m in zip(q.ROLES,raw)}
            ix,jx=zip(*items); x=np.array([rows[i].x for i in ix],dtype='f')
            out[:,ix,jx,:]=evaluate(w,x,lib)
        a.require(os.fstat(fd).st_mtime_ns==st.st_mtime_ns and np.isfinite(out).all())
    finally: os.close(fd)
    wt=np.array([z.weights for z in rows],dtype='f'); native=np.array([z.y for z in rows],dtype='f')
    names=('fp32','cpu_cpu','gpu_cpu','cpu_gpu','gpu_gpu')
    native_metrics={n:r.compare(native,p,wt,cpu) for n,p in zip(names,out)}
    # Every one of the 432 slots replaced; same fixed all-CPU or all-FP32 sums.
    def one(ref,p):
        s=r.routed(ref,wt); ii,jj=np.indices((len(rows),K)); ii=ii.ravel(); jj=jj.ravel()
        changed=ref[ii].copy(); changed[np.arange(len(ii)),jj]=p[ii,jj]
        return r.metrics(s[ii],r.routed(changed,wt[ii]))
    result={'anchors':len(rows),'slots':len(rows)*K,'experts':len(jobs),'native':native_metrics,
       'one_slot_vs_cpu_cpu':{n:one(out[1],out[i]) for i,n in enumerate(names) if i!=1},
       'one_slot_vs_fp32':{n:one(out[0],out[i]) for i,n in enumerate(names) if i},
       'slot_vs_fp32':{n:r.metrics(out[0],out[i]) for i,n in enumerate(names) if i}}
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__': main()
