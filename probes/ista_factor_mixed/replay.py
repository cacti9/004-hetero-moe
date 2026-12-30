"""T257 aggregate-only CPU replay; existing T107 binary, no compilation."""
import importlib.util, json, os, stat, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    s=importlib.util.spec_from_file_location(name,ROOT/path); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
s=load('scale','probes/ista_down_scale/scale.py'); d=s.delta; a,q,r=d.a,d.q,d.r
f=load('factor','probes/iq_factor_fidelity/screen_factor.py')

def bfp(x):
    # BFP8_B host model: contiguous 16 K values per row, shared exponent.
    z=x.reshape(-1,16).astype('d'); peak=np.abs(z).max(1,keepdims=True)
    exp=np.frexp(peak)[1]-1; unit=np.exp2(exp)
    frac=np.floor(np.abs(z)/unit*(1<<23))/(1<<23)
    mag=np.minimum(np.rint(frac*64),127)
    return (np.copysign(mag,z)*unit/64).astype('f').reshape(x.shape)

def test():
    s.synthetic(); f.selftest()
    x=np.zeros((2,32),dtype='f');x[1,:4]=[1,-1,.5,-.5]
    a.require(np.array_equal(bfp(x),x) and np.array_equal(q.bf16(x),x))
    tile=np.random.default_rng(257).normal(size=(32,32)).astype('f')
    tile[0]=0
    a.require(np.array_equal(bfp(tile),f.precision.oracle(tile,8)[1]))

def run():
    rows=a.capture.load(ROOT/'.scratch/T097/on/capture'/a.capture.NAME)
    cpu=np.array([[not(z.gpu_mask&(1<<j)) for j in range(6)] for z in rows]);wt=np.array([z.weights for z in rows],dtype='f')
    a.require(len(rows)==72 and cpu.sum()==307)
    jobs={}
    for i,z in enumerate(rows):
        for j,e in enumerate(z.ids):jobs.setdefault((z.layer,e),[]).append((i,j))
    a.require(len(jobs)==214)
    names=('decoded_k32','factor_k32','factor_bf16','factor_bfp8','factor_bf16_both','factor_bfp8_both')
    out=np.empty((len(names),72,6,5120),dtype='f');ref=np.empty_like(out[0]);lib=a.library()
    fd=os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);a.require(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
        base=a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392));grid=q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
        size=a.SLICE//3
        for key,items in sorted(jobs.items()):
            data=a.read_slice(fd,base,*key);raw=q.decode_iq(data,grid).reshape(3,-1)
            w={name:m.reshape((5120,2304) if name=='down' else (2304,5120)) for name,m in zip(q.ROLES,raw,strict=True)}
            ii,jj=zip(*items); x=np.array([rows[i].x for i in ii],dtype='f');xc,xg=d.quant(x,lib)
            ref[ii,jj]=q.expert(w,x,10.)[3]
            gpu=q.down_proj(w['down'],d.quant(d.hidden(w,xg),lib)[1]);h=d.hidden(w,xc)
            out[0,ii,jj]=np.where(cpu[ii,jj,None],q.down_proj(w['down'],s.approx(h,32)),gpu)
            # Inputs are stacked so each immediate factor call handles all three cases.
            xx=np.concatenate((xc,q.bf16(x),bfp(x)),axis=0);gu=[]
            for idx in (0,1):gu.append(f.project(data[idx*size:(idx+1)*size],2304,xx[:,None,:])[0][:,0,0,:])
            hf=f.activation(*gu); n=len(x)
            hs=[s.approx(hf[:n],32),q.bf16(hf[:n]),bfp(hf[:n]),q.bf16(hf[n:2*n]),bfp(hf[2*n:])]
            hh=np.concatenate(hs,axis=0);hh=np.repeat(hh[:,None,:],f.V,axis=1)
            p=f.project(data[2*size:],5120,hh,4)[0][:,0]
            y=((p[:,0]+p[:,1])+p[:,2])+p[:,3]
            for k,part in enumerate(np.split(y,5)):
                out[k+1,ii,jj]=np.where(cpu[ii,jj,None],part,gpu)
        end=os.fstat(fd);a.require(end.st_ctime_ns==st.st_ctime_ns and end.st_size==st.st_size and os.path.samestat(st,a.PACK.lstat()))
    finally:os.close(fd)
    a.require(np.isfinite(out).all() and np.isfinite(ref).all())
    truth=r.routed(ref,wt); sums=[r.routed(v,wt) for v in out]; target=np.linalg.norm((sums[0]-truth).astype('d'),axis=1)
    result={}
    for name,v,total in zip(names,out,sums):
        err=np.linalg.norm((total-truth).astype('d'),axis=1)
        result[name]={'cpu_slot':r.metrics(ref[cpu],v[cpu]),'mixed':r.metrics(truth,total),'wins_vs_decoded_k32':int((err<target).sum()),'losses_vs_decoded_k32':int((err>target).sum())}
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':
    a.require(sys.flags.isolated and sys.argv[1:] in (['test'],['real']));test()
    if sys.argv[1]=='real':run()
    else:print('PASS')
