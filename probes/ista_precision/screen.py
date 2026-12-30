"""Private T097 replay; aggregate outputs only. offline.sh test | real."""
import ctypes as ct
import importlib.util
import itertools
import json
import os
from pathlib import Path
import stat
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('t098', ROOT/'probes/ista_real_fidelity/run.py')
prev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prev)
q, a = prev.q, prev.align
require = a.require
grid = q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
expand = ct.CDLL(str(ROOT/'.scratch/T100/convert.so')).expand
expand.argtypes = [ct.c_char_p, ct.c_int, ct.c_int] + [ct.c_void_p]*3
expand.restype = None
FMT = '48B'
CASES = [''.join(p) for p in itertools.product(FMT, repeat=3)]


def oracle(b, width):
    # Independent real-scale model on a single K x N tile; groups are horizontal.
    # Compute the 23-place aligned fixed-point ratio before RNE (not ideal RNE).
    x = b.astype('d').reshape(2,16,2,16).transpose(0,2,1,3).reshape(64,16)
    peak = abs(x).max(1,keepdims=True)
    exp = np.frexp(peak)[1]-1
    unit = np.exp2(exp)
    frac = np.floor(abs(x)/unit * (1<<23))/(1<<23)
    mag = np.minimum(np.rint(frac*(1<<(width-2))), (1<<(width-1))-1)
    codes = mag.astype('u1') | (((x<0)&(mag>0)).astype('u1') << (width-1))
    if width == 4:
        codes = codes[:,::2] | (codes[:,1::2] << 4)
    page = np.where(peak>0,exp+127,0).astype('u1').tobytes() + codes.tobytes()
    d = np.where(x<0,-mag,mag)*unit/(1<<(width-2))
    return page, d.reshape(2,2,16,16).transpose(0,2,1,3).reshape(32,32).astype('f')


def convert(raw, n, k, full=False):
    require(n%32==0 and k%256==0 and len(raw)==n*k//256*50)
    count = n*k//1024
    y = np.empty((3,n,k), dtype='f')
    pages = [np.empty((count,size), dtype='u1') for size in (576,1088)]
    expand(raw,n,k,y.ctypes.data,*(p.ctypes.data for p in pages))
    # Fixed corners plus one interior tile. T054 [N,K] -> B[K,N].
    blocks = np.frombuffer(raw,dtype='u1').reshape(n,k//256,50)
    for t in (range(count) if full else (0,count//2+3,count-1)):
        kt, nt = divmod(t,n//32)
        nc, kc = slice(nt*32,nt*32+32), slice(kt*32,kt*32+32)
        b = q.decode_iq(blocks[nc,kt//8].tobytes(),grid)[:,(kt%8)*32:(kt%8+1)*32].T
        require(np.array_equal(y[2,nc,kc],q.bf16(b.T)))
        for i,width in enumerate((4,8)):
            page, values = oracle(b,width)
            require(page==pages[i][t].tobytes() and np.array_equal(y[i,nc,kc],values.T))
    return y


def test():
    rng = np.random.default_rng(100)
    blocks = rng.integers(256,size=(96,2,50),dtype='u1')
    d = np.exp2(rng.integers(-20,3,size=(96,2))).astype('e')
    d[:16,0] = 0
    blocks[:,:,:2] = d.view('u1').reshape(96,2,2)
    raw = blocks.tobytes()
    y = convert(raw,96,512,True)
    b = q.decode_iq(raw,grid).reshape(96,512)[:32,:32].T
    for i,width in enumerate((4,8)):
        wrong_axis = oracle(b.T,width)[1]
        require(not np.array_equal(y[i,:32,:32],wrong_axis))
    # Compare all secret-independent model combinations against T054 direct calls.
    z = tuple(rng.standard_normal(s,dtype='f') for s in [(3,64,96),(3,64,96),(3,96,64)])
    x = rng.standard_normal((3,96),dtype='f')
    ans = forward(*z,x)
    for i,seq in enumerate(CASES):
        w = {r:arr[FMT.index(f)] for r,arr,f in zip(q.ROLES,z,seq)}
        require(np.array_equal(ans[i],q.expert(w,x,10.,True)[3]))


def forward(g,u,d,x):
    x = q.bf16(x)
    gates = [np.minimum(x@w.T,10.) for w in g]
    ups = [np.clip(x@w.T,-10.,10.) for w in u]
    values = []
    for gc in gates:
        e = np.exp(-np.abs(gc))
        sig = np.where(gc>=0,1/(1+e),e/(1+e))
        for uc in ups:
            h = q.bf16(gc*sig*uc)
            for w in d:
                values.append(q.down_proj(w,h,True))
    return np.stack(values)


def replay(rows,fd):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
    base = a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
    jobs = {}
    for i,r in enumerate(rows):
        for j,e in enumerate(r.ids):
            jobs.setdefault((r.layer,e),[]).append((i,j))
    require(len(jobs)==214)
    out = np.full((len(CASES),len(rows),a.K,a.N),np.nan,dtype='f')
    size = a.SLICE//3
    for key,items in sorted(jobs.items()):
        raw = a.read_slice(fd,base,*key)
        ix,jx = zip(*items)
        x = np.array([rows[i].x for i in ix],dtype='f')
        g = convert(raw[:size],2304,a.N)
        u = convert(raw[size:2*size],2304,a.N)
        d = convert(raw[2*size:],a.N,2304)
        out[:,ix,jx,:] = forward(g,u,d,x)
        del g,u,d,raw
    require(np.isfinite(out).all() and st.st_mtime_ns==os.fstat(fd).st_mtime_ns)
    return out


def main():
    rows = a.capture.load(prev.CAPTURE)
    cpu = np.array([[not (r.gpu_mask & (1<<j)) for j in range(a.K)] for r in rows])
    require(len(rows)==72 and cpu.sum()==307 and cpu.any(1).all())
    fd = os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        out = replay(rows,fd)
    finally:
        os.close(fd)
    y = np.array([r.y for r in rows],dtype='f')
    wt = np.array([r.weights for r in rows],dtype='f')
    results = {case:prev.compare(y,p,wt,cpu) for case,p in zip(CASES,out)}
    old = json.loads((ROOT/'.scratch/T098/aggregate.json').read_text())['vs_native']['iq_bf16']
    diff = max(abs(v-results['BBB'][cohort][k]) for cohort,m in old.items() for k,v in m.items())
    b = out[CASES.index('BBB')]
    vs_b = {c:prev.metrics(b,p) for c,p in zip(CASES,out)}
    print(json.dumps(dict(vs_native=results,vs_bf16_slot=vs_b,bf16_t098_max_delta=diff),indent=2,allow_nan=False))


if __name__=='__main__':
    try:
        np.seterr(invalid='raise',divide='raise',over='raise')
        test()
        if sys.argv[1]=='real':
            main()
        elif sys.argv[1]=='test':
            print('PASS: 48 synthetic tiles per format, transpose negatives, 27 mixed T054 checks')
        else:
            raise ValueError
    except Exception:
        raise SystemExit('Rejected: pack, capture or precision check failed') from None
