"""Private T107 offline screen. No array output; aggregate metrics only."""
import ctypes as ct
import json
import os
from pathlib import Path
import stat
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/ista_precision'))
import screen as precision
from screen import prev, q, a, require

VAR = ('immediate','deferred','scale_bf16','scale_fp16','dot_bf16','partials_bf16',
       'group_bf16','combined','omit','fixed_hidden')
V = len(VAR)
ALL = (*VAR,'decoded','BBB','888')
lib = ct.CDLL(str(ROOT/'.scratch/T107/factor.so'))
lib.project.argtypes = [ct.c_char_p]+[ct.c_int]*4+[ct.c_void_p]*3
lib.project.restype = None
bf = q.bf16


def project(raw,n,x,parts=1):
    k = x.shape[-1]
    require(x.shape==(len(x),1 if parts==1 else V,k) and x.dtype==np.float32 and
            0<k<=5120 and not k%256 and parts in (1,4) and n>0 and len(x)>0 and
            len(raw)==n*k//256*50 and isinstance(raw,bytes))
    x = np.ascontiguousarray(x)
    w = np.empty((n,k),dtype='f')
    out = np.empty((len(x),V,parts,n),dtype='f')
    lib.project(raw,n,k,len(x),parts,x.ctypes.data,out.ctypes.data,w.ctypes.data)
    require(np.isfinite(out).all())
    return out,w


def activation(g,u):
    gc = np.minimum(g,10.)
    e = np.exp(-abs(gc))
    return gc*np.where(gc>=0,1/(1+e),e/(1+e))*np.clip(u,-10.,10.)


def down(h,w):
    return np.stack([p@q_.T for p,q_ in zip(np.split(h,4,axis=1),np.split(w,4,axis=1))],axis=1)


def reduce(parts):
    v = bf(parts)
    return ((v[...,0,:]+v[...,1,:])+v[...,2,:])+v[...,3,:]


def selftest():
    rng = np.random.default_rng(107)
    # Exact dyadics exercise the shift signs and the dyadic sum identity.
    # K=2304 makes all interior shard starts straddle IQ blocks.
    for k,parts in [(5120,1),(2304,4)]:
        n = 32
        blocks = rng.integers(256,size=(n,k//256,50),dtype='u1')
        d = rng.uniform(-.125,.125,size=(n,k//256)).astype('e')
        d.flat[0] = 0
        d.flat[1] = 2**-24
        blocks[:,:,:2] = d.view('u1').reshape(n,-1,2)
        raw = blocks.tobytes()
        x = rng.integers(-128,129,size=(1,1 if parts==1 else V,k)).astype('f')/128
        out,w = project(raw,n,x,parts)
        require(np.array_equal(w,q.decode_iq(raw,precision.grid).reshape(n,k)))
        # Scalar-independent NumPy group identity and explicit ordered accumulation.
        h = blocks[:,:,34:].copy().view('<u2').reshape(n,-1)
        s = np.repeat(d.astype('f'),8,axis=1)*(1+2*((h>>12)&7))
        delta = np.where(h&32768,-.125,.125).astype('f')
        v = np.rint(w.reshape(n,-1,32)/np.where(s==0,1,s)[:,:,None]-delta[:,:,None])
        require((abs(v)<=1).all())
        for j,key in enumerate(VAR):
            arg = x[0,j if parts==4 else 0].reshape(-1,32)
            z = (v*arg).sum(-1)
            c = delta*arg.sum(-1)
            dense = (w.astype('d')*arg.ravel()).reshape(n,-1,32).sum(-1)
            require(np.array_equal(dense,s.astype('d')*(z+c)))
            b = bf(s) if key in ('scale_bf16','combined') else s
            if key=='scale_fp16': b=s.astype('e').astype('f')
            if key in ('dot_bf16','partials_bf16','combined'): z=bf(z)
            if key in ('partials_bf16','combined'): c=bf(c)
            t = b*z if key in ('deferred','omit') else b*(z+c)
            if key in ('group_bf16','combined'): t=bf(t)
            def acc(m):
                return np.cumsum(m.reshape(n,parts,-1),axis=2)[:,:,-1].T
            expected = acc(t)
            if key=='deferred': expected=expected+acc(b*c)
            require(np.array_equal(expected,out[0,j]))
        require(not np.array_equal(out[0,6],out[0,0]))


class Diagnostics:
    def __init__(self):
        self.sums = {}
    def add(self,stage,base,trial):
        # All variants by batch, then packed FP32 scalar lanes.
        base = base.ravel().astype('d')
        trial = trial.swapaxes(0,1).reshape(V,-1)
        require(trial.shape[1]==base.size)
        sums = self.sums.setdefault(stage,np.zeros((V,5),'d'))
        sums[:,0] += base.size
        sums[:,1] += np.square(base).sum()
        sums[:,2] += np.square(trial-base).sum(1)
        sums[:,3] += (trial!=base).sum(1)
        sums[:,4] += (bf(trial)!=bf(base.astype('f'))).sum(1)
    def finish(self):
        return {stage:{name:dict(lanes=int(n),pooled_rel=float(np.sqrt(e/b)),
                                 changed=int(c),changed_after_bf16=int(cb))
                       for name,(n,b,e,c,cb) in zip(VAR,sums)} for stage,sums in self.sums.items()}


def evaluate(raw,x,diag):
    size = a.SLICE//3
    x = bf(x)
    gu,control = [],[]
    for i,role in enumerate(('gate','up')):
        data = raw[i*size:(i+1)*size]
        proj,w = project(data,2304,x[:,None,:])
        gu.append(proj[:,:,0,:])
        b = precision.convert(data,2304,a.N)
        control.append([x@m.T for m in (w,b[2],b[1])])
        diag.add(role,control[-1][0],gu[-1])
        del w,b
    ref_h = [bf(activation(g,u)) for g,u in zip(*control)]
    h = activation(*gu)
    diag.add('hidden_before_round',activation(control[0][0],control[1][0]),h)
    h = bf(h)
    h[:,-1] = ref_h[0]
    data = raw[2*size:]
    trial,w = project(data,a.N,h,4)
    p = down(ref_h[0],w)
    diag.add('down_partial_before_round',p,trial)
    del w
    d = precision.convert(data,a.N,2304)
    return np.concatenate((reduce(trial).swapaxes(0,1),
                           np.stack([reduce(p),reduce(down(ref_h[1],d[2])),reduce(down(ref_h[2],d[1]))])))


def replay(rows,fd):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
    base = a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
    jobs = {}
    for i,r in enumerate(rows):
        for j,e in enumerate(r.ids):
            jobs.setdefault((r.layer,e),[]).append((i,j))
    require(len(jobs)==214)
    diag = Diagnostics()
    out = np.full((len(ALL),len(rows),a.K,a.N),np.nan,dtype='f')
    for key,items in sorted(jobs.items()):
        ix,jx = zip(*items)
        x = np.array([rows[i].x for i in ix],dtype='f')
        out[:,ix,jx,:] = evaluate(a.read_slice(fd,base,*key),x,diag)
    require(np.isfinite(out).all() and st.st_mtime_ns==os.fstat(fd).st_mtime_ns)
    return dict(zip(ALL,out)),diag.finish()


def distance(y,p):
    m = prev.metrics(y,p)
    den = np.linalg.norm(y.astype('d').reshape(-1,a.N),axis=1)
    err = np.linalg.norm((p.astype('d')-y).reshape(-1,a.N),axis=1)
    return dict(**m,pooled_rel=float(np.linalg.norm(err)/np.linalg.norm(den)),
                rel_max=float(np.max(err/den)),exact_rows=int((err==0).sum()))


def main():
    rows = a.capture.load(prev.CAPTURE)
    cpu = np.array([[not (r.gpu_mask & (1<<j)) for j in range(a.K)] for r in rows])
    require(len(rows)==72 and cpu.sum()==307 and cpu.any(1).all())
    fd = os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        out,diagnostics = replay(rows,fd)
    finally:
        os.close(fd)
    y = np.array([r.y for r in rows],dtype='f')
    wt = np.array([r.weights for r in rows],dtype='f')
    native = {k:prev.compare(y,p,wt,cpu) for k,p in out.items()}
    old98 = json.loads((ROOT/'.scratch/T098/aggregate.json').read_text())['vs_native']
    old100 = json.loads((ROOT/'.scratch/T100/aggregate.json').read_text())['vs_native']
    old = dict(decoded=old98['decoded_boundary'],BBB=old100['BBB'],**{'888':old100['888']})
    delta = {k:max(abs(value-native[k][cohort][field]) for cohort,row in data.items()
                   for field,value in row.items()) for k,data in old.items()}
    comps = {ref:{k:distance(out[ref],v) for k,v in out.items()} for ref in ('decoded','BBB','888','immediate')}
    print(json.dumps(dict(prior_max_delta=delta,vs_native=native,slot_pairs=comps,diagnostics=diagnostics),
                     indent=2,allow_nan=False))


if __name__=='__main__':
    if sys.argv[1:] == ['test']:
        selftest()
        print('PASS: synthetic IQ direct decode, FP64 identity, ordered FP32 rounding and all variants')
    elif sys.argv[1:] == ['real']:
        try:
            selftest()
            np.seterr(invalid='raise',divide='raise',over='raise')
            main()
        except Exception:
            raise SystemExit('Rejected: input, arithmetic or replay check failed') from None
    else:
        raise SystemExit('usage: offline.sh test | real')
