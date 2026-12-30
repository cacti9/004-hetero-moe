"""T142: offline direct BFP4_B from six pinned T133 files. No array export."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys

os.nice(10)
for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var] = '1'
sys.dont_write_bytecode = True
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    'w1':(2304,'2705331f29b3390271162614bcb648752133d1fb1cf99006e083a5ae4244754d',
               '2a1819c47f8ac8838d25f05c213377d87eff97deb0655bd73d90e7031a4e2942'),
    'w3':(2304,'11ee277097b65e23ed159a906c09af0d9f0287aee44be6281d3b10522be74811',
               '7a70926424f963e799b6222818975cf7e5b12df5d180f40669ef4bca5846f852'),
    'w2':(5120,'4876a5ac180aad5d6a83057a378d26843512dae7c9e8e6741f3b977f459207ef',
               '494750f635f3556c92ca7db6e37219113f20875a74245b2635be25eccea3e0ce')}


def source(name):
    n, wp, sp = PINS[name]
    def load(ext, pin):
        data = (ROOT/'.scratch/T133'/(name+ext)).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pin
        return np.frombuffer(data,'u1').reshape(n,-1)
    w, s = load('.weight',wp), load('.scale',sp)
    assert w.size == 5898240 and s.size == 368640 and s.min()>=119 and s.max()<=123
    c = np.stack((w%16,w//16),axis=-1).reshape(n,-1,32)
    val = np.array([0,.5,1,1.5,2,3,4,6],'f')[c%8]
    f = np.ldexp(np.where(c>=8,-val,val),s.astype('i2')[:,:,None]-127).reshape(n,-1)
    for parity in (0,1):
        code = (w>>(4*parity)) & 15
        exp = (code>>1)&3
        half = ((code&1)+2*(exp>0)) << np.maximum(exp.astype('i2')-1,0)
        d = np.where(code>=8,-half,half).astype('f') * np.exp2(s.astype('f')-128).repeat(16,axis=1)
        assert np.array_equal(d,f[:,parity::2])
    return f


def encode(x, trans):
    # Rows of physical matrix: [N,K] for transpose or [K,N] for regular.
    z = x if trans else x.T.copy()
    groups = z.reshape(-1,16)
    a = abs(groups)
    e = np.frexp(a.max(1))[1]-1
    peak = np.exp2(e.astype('f'))
    # Group permutations, signs and powers of two do not affect normalized SSE.
    norm = a/peak[:,None]*256
    keys = norm.astype('u2')
    assert np.array_equal(norm,keys) and keys.max()<512 and a.max(1).min()>0
    ids = np.sort(keys).view('V32').ravel()
    uniq, inv = np.unique(ids,return_inverse=True)
    inv = inv.ravel()
    rows = uniq.view('u2').reshape(-1,16)
    masses = np.bincount(inv,weights=peak.astype('d')**2)
    levels = np.arange(512,dtype='d')/256
    def search(g):
        step = g*np.exp2(np.arange(-4,0,dtype='d'))[:,None]
        loss = (levels-step*np.minimum(np.rint(levels/step),7))**2
        by_row = loss[:,rows].sum(axis=2)
        index = by_row.argmin(axis=0)
        return float(by_row.min(axis=0)@masses), index[inv]-2
    baseline, shift = search(1.)
    best = (baseline,1.,shift)
    for j in range(129,256):
        g = j/128
        cost, delta = search(g)
        if cost < best[0]:
            best = (cost,g,delta)
    for method,(cost,g,delta) in [('stock',(None,1.,0)),('mse',(baseline,1.,shift)),('gain',best)]:
        E = (e+delta).astype('i2')
        assert E.min()>=-124 and E.max()<=127
        unit = np.ldexp(np.float32(1),E[:,None]-2)
        mag = np.minimum(7,np.rint(a/(unit*g))).astype('u1')
        code = mag + ((groups<0)&(mag>0)).astype('u1')*8
        assert code.max()<16 and not (code==8).any()
        direct = np.where(groups<0,-mag.astype('f'),mag)*unit
        if cost is not None:
            assert np.isclose(squared(a-abs(direct)*g),cost,rtol=1e-11)
            # Independent exhaustive check over a safe normal exponent range and codes.
            sample = np.linspace(0,len(a)-1,64,dtype=int)
            grid = g*np.exp2(np.arange(-124,128,dtype='d')[:,None]-2)*np.arange(8)
            err = a[sample,None,:,None]-grid[None,:,None,:]
            oracle = (err*err).min(3).sum(2).min(1)
            got = ((a[sample]-abs(direct[sample])*g).astype('d')**2).sum(1)
            assert np.array_equal(got,oracle)
        # Physical faces TL TR BL BR, global pages in logical kt,nt order.
        h,w = z.shape
        index = np.arange(len(e)).reshape(h//32,2,16,w//32,2).transpose(0,3,1,4,2)
        if trans:
            index = index.swapaxes(0,1)
        index = index.reshape(-1,64)
        pages = np.empty((11520,576),'u1')
        pages[:,:64] = (E+127)[index]
        pages[:,64:] = (code[:,::2]+16*code[:,1::2])[index].reshape(len(index),512)
        decoded = unpack(pages,x.shape,trans)
        assert np.array_equal(decoded,direct.reshape(z.shape).T if not trans else direct.reshape(z.shape))
        yield method,decoded,g,{'sha256':hashlib.sha256(pages).hexdigest(), 'gain':g,
                                'exp_range':[int(E.min()),int(E.max())]}


def unpack(pages,shape,trans):
    n,k = shape
    exp = pages[:,:64].astype('i2')
    assert exp.min()>=3 and exp.max()<=254
    c = np.stack((pages[:,64:]&15,pages[:,64:]>>4),axis=-1).reshape(-1,64,16)
    assert not (c==8).any()
    vals = np.array([0,1,2,3,4,5,6,7,0,-1,-2,-3,-4,-5,-6,-7],'f')[c]
    vals *= np.exp2(exp.astype('f')-129)[:,:,None]
    out = np.empty(shape,'f')
    for face in range(4):
        block = vals[:,16*face:16*face+16].reshape(k//32,n//32,16,16)
        r,b = divmod(face,2)
        if not trans:
            r,b = b,r
            block = block.swapaxes(2,3)
        view = out.reshape(n//32,2,16,k//32,2,16)
        view[:,r,:,:,b,:] = block.transpose(1,2,0,3)
    return out


def squared(a):
    return float(np.einsum('ij,ij->',a,a,dtype='d'))


def stats(a,b):
    aa, bb = squared(a), squared(b)
    diff = squared(a.astype('d')-b)
    return {'rel':(diff/aa)**.5,'cos':(aa+bb-diff)/(2*(aa*bb)**.5)}


def main():
    rms = np.repeat(np.array([.25,1.,4.],'f'),32)
    x = np.random.default_rng(54001).standard_normal((96,5120),dtype='f')
    x *= (rms/np.sqrt(np.mean(x*x,axis=1)))[:,None]
    digest = hashlib.sha256(x).hexdigest()
    assert digest=='0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba'
    outputs, data = {}, {}
    for part,role in zip(PINS,('gate','up','down')):
        f = source(part)
        def evaluate(tag,y,g,desc):
            rec = data.setdefault(tag,{})
            rec[role] = {**desc,**stats(f,y*g)}
            out = outputs.setdefault(tag,{})
            if role!='down':
                out[role] = (x@y.T)*g
                if role=='up':
                    z = np.minimum(out['gate'],10)
                    t = np.exp(-abs(z))
                    out['hidden'] = z*np.where(z>=0,1/(1+t),t/(1+t))*np.clip(out['up'],-10,10)
            else:
                out['expert'] = (out['hidden']@y.T)*g
                out['down_fixed'] = (outputs['F']['hidden']@y.T)*g
        evaluate('F',f,1.,{})
        for trans in (False,True):
            for method,y,g,desc in encode(f,trans):
                evaluate(('NK-' if trans else 'KN-')+method,y,g,desc)
    for tag,out in outputs.items():
        if tag=='F': continue
        data[tag]['rms'] = {}
        for i,label in enumerate(('.25','1','4')):
            sl = slice(32*i,32*i+32)
            data[tag]['rms'][label] = {key:stats(outputs['F'][key][sl],val[sl]) for key,val in out.items()}
    del data['F']
    print(json.dumps({'results':data,'input_sha256':digest,'numpy':np.__version__,
                      'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},indent=2,allow_nan=False))

if __name__=='__main__':
    main()
