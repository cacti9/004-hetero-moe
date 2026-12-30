"""T253. CPU-only fixed down-activation scale ablation. Aggregate output only."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('delta',ROOT/'probes/ista_backend_delta/run.py')
delta=importlib.util.module_from_spec(spec);spec.loader.exec_module(delta)
a,q,r=delta.a,delta.q,delta.r
check=a.require
NAMES=('stock','ls256','k128','k64','k32','half32','q81','fp32down')


def approx(x,width,*,ls=False,half=False):
    # Scale sign flips preserve the dequantized values under symmetric nearest-even rounding.
    check(width in (32,64,128,256) and x.dtype==np.float32 and np.isfinite(x).all() and x.shape[-1]%width==0)
    z=x.reshape(-1,width); mx=np.max(np.abs(z),axis=1,keepdims=True)
    inv=np.divide(np.float32(127),mx,out=np.zeros_like(mx),where=mx!=0)
    c=np.rint(z*inv)
    check(np.isfinite(inv).all() and (np.abs(c)<=127).all())
    if ls:
        cc=c.astype('d');num=(z*cc).sum(axis=1,keepdims=True);den=(cc*cc).sum(axis=1,keepdims=True)
        d=np.divide(num,den,out=np.zeros_like(num),where=den!=0).astype('f')
    else:
        d=np.divide(np.float32(1),inv,out=np.zeros_like(inv),where=inv!=0)
    if half: d=d.astype('e').astype('f')
    check(np.isfinite(d).all())
    return (d*c).reshape(x.shape)


def synthetic():
    x=np.zeros((2,256),dtype='f');x[1,:6]=[127,-127,0.5,-0.5,1.5,-1.5]
    check(np.array_equal(approx(x,256)[1,:6],[127,-127,0,0,2,-2]))
    lib=a.library();rng=np.random.default_rng(253)
    x=np.concatenate((x,rng.normal(size=(128,256)).astype('f')))
    check(np.array_equal(approx(x,256),delta.quant(x,lib)[0]))
    check(((x-approx(x,256,ls=True))**2).sum()<=((x-approx(x,256))**2).sum())
    for width in (32,64,128,256): check(np.all(approx(x,width)[0]==0))
    for v in (np.inf,np.nan):
        bad=x.copy();bad[0,0]=v
        try:approx(bad,32)
        except Exception:continue
        raise ValueError('nonfinite')


def replay():
    rows=a.capture.load(ROOT/'.scratch/T097/on/capture'/a.capture.NAME)
    cpu=np.array([[not(z.gpu_mask&(1<<j)) for j in range(6)] for z in rows]);wt=np.array([z.weights for z in rows],dtype='f')
    check(len(rows)==72 and cpu.sum()==307)
    tasks={}
    for i,z in enumerate(rows):
        for j,e in enumerate(z.ids):tasks.setdefault((z.layer,e),[]).append((i,j))
    check(len(tasks)==214)
    outputs=np.empty((len(NAMES),72,6,5120),dtype='f');reference=np.empty_like(outputs[0]);errors=np.zeros((len(NAMES),72,6));power=np.zeros_like(errors[0]);lib=a.library()
    fd=os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);check(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
        base=a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
        grid=q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
        for key,items in sorted(tasks.items()):
            raw=q.decode_iq(a.read_slice(fd,base,*key),grid).reshape(3,-1)
            w={name:m.reshape((5120,2304) if name=='down' else (2304,5120)) for name,m in zip(q.ROLES,raw,strict=True)}
            ii,jj=zip(*items);x=np.array([rows[i].x for i in ii],dtype='f')
            reference[ii,jj]=q.expert(w,x,10.)[3]
            xc,xg=delta.quant(x,lib);h=delta.hidden(w,xc);stock,q81=delta.quant(h,lib)
            check(np.array_equal(stock,approx(h,256)))
            g=delta.quant(delta.hidden(w,xg),lib)[1]
            down=lambda y:q.down_proj(w['down'],y)
            gpu=down(g); power[ii,jj]=(h.astype('d')**2).sum(1)
            arms=(stock,approx(h,256,ls=True),approx(h,128),approx(h,64),approx(h,32),approx(h,32,half=True),q81,h)
            for k,y in enumerate(arms):
                errors[k,ii,jj]=((h.astype('d')-y)**2).sum(1)
                outputs[k,ii,jj]=np.where(cpu[ii,jj,None],down(y),gpu)
        end=os.fstat(fd);check(end.st_ctime_ns==st.st_ctime_ns and end.st_size==st.st_size and os.path.samestat(st,a.PACK.lstat()))
    finally: os.close(fd)
    check(np.isfinite(outputs).all() and np.isfinite(reference).all() and (power>0).all())
    truth=r.routed(reference,wt); native=np.array([z.y for z in rows],dtype='f');res={}
    sums=[r.routed(p,wt) for p in outputs]
    base_error=np.linalg.norm((sums[0]-truth).astype('d'),axis=1)
    for k,name in enumerate(NAMES):
        diff=np.linalg.norm((sums[k]-truth).astype('d'),axis=1)
        res[name]=dict(sse_ratio=errors[k][cpu].sum()/errors[0][cpu].sum(),activation_rel=np.sqrt(errors[k][cpu].sum()/power[cpu].sum()),
                       cpu_slot=r.metrics(reference[cpu],outputs[k][cpu]),mixed=r.metrics(truth,sums[k]),
                       wins=int((diff<base_error).sum()),losses=int((diff>base_error).sum()),vs_stock=r.metrics(sums[0],sums[k]))
    res['stock_vs_native']=r.metrics(native,outputs[0]);return res


if __name__=='__main__':
    check(sys.flags.isolated and not sys.flags.optimize and sys.argv[1:] in (['--test'],['--replay']))
    synthetic()
    if sys.argv[1]=='--replay':print(json.dumps(replay(),allow_nan=False,indent=2))
