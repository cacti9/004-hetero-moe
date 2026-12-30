"""T145. Direct official FP4 to conventional K,N BFP_B pages only."""
import ctypes as ct
import hashlib
import os
import stat
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    'w1':(2304,'2705331f29b3390271162614bcb648752133d1fb1cf99006e083a5ae4244754d',
               '2a1819c47f8ac8838d25f05c213377d87eff97deb0655bd73d90e7031a4e2942'),
    'w3':(2304,'11ee277097b65e23ed159a906c09af0d9f0287aee44be6281d3b10522be74811',
               '7a70926424f963e799b6222818975cf7e5b12df5d180f40669ef4bca5846f852'),
    'w2':(5120,'4876a5ac180aad5d6a83057a378d26843512dae7c9e8e6741f3b977f459207ef',
               '494750f635f3556c92ca7db6e37219113f20875a74245b2635be25eccea3e0ce')}


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


OUT = ROOT/'.scratch/T145'
SRC = ROOT/'.scratch/T133'
fn = ct.CDLL(str(OUT/'host.so')).quant
fn.argtypes = [ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_void_p,ct.c_void_p]
fn.restype = None


def need(ok):
    if not ok:
        raise ValueError('fixture invariant violated')


def source(role):
    n,weight,scale = PINS[role]
    def get(suffix, digest):
        p = SRC/(role+'.'+suffix)
        st = p.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600)
        buf = p.read_bytes()
        need(sha(buf)==digest)
        return np.frombuffer(buf,'u1').reshape(n,-1)
    raw = get('weight',weight)
    e = get('scale',scale).astype('i2')-127
    need(e.min()==-8 and e.max()==(-4 if role=='w2' else -5))
    code = np.stack((raw&15,raw>>4),axis=-1).reshape(n,-1,32)
    mag = np.array([0,.5,1,1.5,2,3,4,6],'f')[code&7]
    f = np.ldexp(np.where(code<8,mag,-mag),e[:,:,None]).reshape(n,-1).T.copy()
    need(f.shape==((2304,5120) if role=='w2' else (5120,2304)))
    return f


# T138 independent byte oracle for every K slab (only the 4/8 paths).
def faces(a):
    k,n=a.shape
    return a.reshape(k//32,2,16,n//32,2,16).transpose(0,3,1,4,2,5).reshape(-1,64,16)


def check_pages(x,y,width,pg):
    # Independent alignment-aware real-scale model, batched in K slabs.
    n=x.shape[1]
    for first in range(0,len(x),256):
        sl=slice(first,first+256)
        v=faces(x[sl]).astype('d')
        peak=abs(v).max(-1,keepdims=True)
        exponent=np.frexp(peak)[1]-1
        exp=np.where(peak==0,0,exponent+127).astype('u1')
        unit=np.exp2(exponent)
        aligned=np.floor(abs(v)/unit*(1<<23))/(1<<23)
        mag=np.minimum(np.rint(aligned*(1<<(width-2))),(1<<(width-1))-1)
        codes=mag.astype('u1') | (((v<0)&(mag>0)).astype('u1')<<(width-1))
        grouped=codes.reshape(len(v),64,-1,8//width)
        payload=np.sum(grouped<<(np.arange(8//width,dtype='u1')*width),axis=-1,dtype='u1')
        start=first*n//1024
        actual=pg[start:start+len(v)]
        need(np.array_equal(actual[:,:64],exp[:,:,0]))
        need(np.array_equal(actual[:,64:],payload.reshape(len(v),-1)))
        ref=(np.where(v<0,-mag,mag)*unit/(1<<(width-2))).astype('f')
        ref[ref==0]=0
        need(np.array_equal(faces(y[sl]).view('u4'),ref.view('u4')))


def decode(pg,width,n):
    # Inverse from actual serialized pages, low fields first, TL/TR/BL/BR.
    need(pg.shape==(11520,64+128*width))
    body = pg[:,64:].reshape(-1,64,2*width)
    codes = np.empty((len(pg),64,16),'u1')
    for i in range(8//width):
        codes[:,:,i::8//width] = (body>>(width*i)) & ((1<<width)-1)
    sign = 1<<(width-1)
    need(not (codes==sign).any())
    signed = (codes&(sign-1)).astype('f')
    signed[codes>=sign] *= -1
    v = np.ldexp(signed,pg[:,:64,None].astype('i')-127-(width-2))
    return v.reshape(-1,n//32,2,2,16,16).transpose(0,2,4,1,3,5).reshape(-1,n)


def quant(x,width):
    k,n = x.shape
    need(x.flags.c_contiguous and x.dtype==np.float32 and width in (4,8))
    y = np.empty_like(x)
    pg = np.empty((11520,64+128*width),'u1')
    fn(x.ctypes.data,k,n,width,pg.ctypes.data,y.ctypes.data)
    check_pages(x,y,width,pg)
    z = decode(pg,width,n)
    need(np.array_equal(z.view('u4'),y.view('u4')))
    for corrupt in ('exponent','payload','tile order'):
        bad = pg.copy()
        if corrupt=='tile order':
            bad[[0,1]] = bad[[1,0]]
        else:
            bad[0,0 if corrupt=='exponent' else 64] ^= 1
        try:
            check_pages(x,y,width,bad)
        except ValueError:
            continue
        raise RuntimeError('accepted '+corrupt)
    return pg,z


# T142 results.json (aggregate 7cf902dc...): conventional no-gain pages only.
MSE = {'gate':'619ce24301d496603bd0d63dfd9ab5cdce5f947c3260bd0309921c785414bc82',
       'up':'949caacc9f34d90cc88196ff095f060af36dfc6b6ce81d0db11e44075b9b9d08',
       'down':'304e8ac9d8721f60d5beeffb84e1e99e1adfba7c38b713618cf0a5f3c1ec8211'}


def mse(x,role):
    # Exhaust candidate steps in original groups, independent of T142 row merging.
    v = faces(x)
    e = np.frexp(abs(v).max(2))[1]-1
    best = np.full(e.shape,np.inf)
    code = np.empty_like(v,'u1')
    exp = np.empty_like(e,'u1')
    ref = np.empty_like(v)
    for delta in (-2,-1,0,1):
        unit = np.ldexp(np.float32(1),e[:,:,None]+delta-2)
        q = np.clip(np.rint(v/unit),-7,7).astype('i1')
        val = q*unit
        loss = np.sum((val-v)**2,axis=2,dtype='d')
        win = loss<best
        exp[win] = e[win]+delta+127
        code[win] = abs(q[win])+8*(q[win]<0)
        ref[win] = val[win]
        best[win] = loss[win]
    pg = np.concatenate((exp,(code[:,:,0::2]|code[:,:,1::2]<<4).reshape(len(v),512)),axis=1)
    need(sha(pg)==MSE[role])
    y = decode(pg,4,x.shape[1])
    need(np.array_equal(faces(y).view('u4'),ref.view('u4')))
    return pg,y


def bf16(x):
    u = x.view('u4')
    return ((u + np.uint32(0x7fff) + ((u >> 16) & 1)) & np.uint32(0xffff0000)).view('f')


def save(out,w,x):
    g,u = (bf16(x@w[role]) for role in ('gate','up'))
    gc = np.minimum(g,10.)
    uc = np.clip(u,-10.,10.)
    print(out.name,'clamps',int((gc!=g).sum()),int((uc!=u).sum()))
    h = bf16(gc/(1+np.exp(-np.maximum(gc,-80.)))*uc)
    y = bf16(h@w['down'])
    for name,a in zip(('input','gate-packed','up-packed','hidden-packed','output-packed'),(x,g,u,h,y)):
        need(a.dtype==np.float32 and np.isfinite(a).all() and np.all(np.linalg.norm(a,axis=1)>0))
        for rows in (1,8,2,4):
            buf = np.zeros((32,a.shape[1]),dtype='<u2')
            buf[:rows] = a[:rows].view('<u4')>>16
            if name=='input':
                buf = buf.reshape(32,-1,32).transpose(1,0,2).copy()
            with (out/'fixture'/f'{name}-r{rows}.bf16').open('xb') as f:
                f.write(buf)
    frozen = ROOT/'probes/expert_host/kernels'
    candidate = ROOT/'probes/fp4_expert/kernels'
    with (out/'pins.inc').open('x') as f:
        for p in sorted((out/'fixture').iterdir())+sorted(frozen.glob('*.cpp'))+sorted(candidate.iterdir()):
            print('{"%s", %d, "%s"},'%(p.name,p.stat().st_size,sha(p.read_bytes())),file=f)
    return g,u,h,y


def main():
    for d in (OUT,SRC):
        need(d.resolve()==d and d.stat().st_uid==os.geteuid() and d.stat().st_mode==stat.S_IFDIR|0o700)
    weights = {4:{},8:{},'mse':{}}
    for b in weights:
        (OUT/str(b)/'fixture').mkdir(parents=True)
    changed = zeros = 0
    for role,name in [('gate','w1'),('up','w3'),('down','w2')]:
        x = source(name)
        for b,w in weights.items():
            pg,w[role] = mse(x,role) if b=='mse' else quant(x,b)
            with (OUT/str(b)/'fixture'/(role+'.bfp')).open('xb') as f:
                f.write(pg)
            print(role,b,'pages',len(pg),'sha256',sha(pg))
        changed += int((x!=weights[4][role]).sum())
        zeros += int(((x==0)&np.signbit(x)).sum())
        need(np.array_equal(x,weights[8][role]))
    need((changed,zeros)==(6090411,2042364))
    print('T138 direct changed',changed,0,'source negative zeros',zeros)
    x = np.random.default_rng(104001).integers(-110,111,size=(8,5120)).astype('f') / 64
    need(np.array_equal(bf16(x),x))
    refs = {b:save(OUT/str(b),w,x) for b,w in weights.items()}
    for b in (4,'mse'):
        for name,f,g in zip(('gate','up','hidden','output'),refs[b],refs[8]):
            print(name,b,'vs F8 rel L2',np.linalg.norm(f.astype('d')-g)/np.linalg.norm(g.astype('d')))


if __name__=='__main__':
    main()
