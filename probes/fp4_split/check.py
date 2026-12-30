"""T143: BFP4_B + BFP2_B physical [N,K] native pages. CPU, no saved weights."""
import os
for v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[v] = '1'
import argparse
import hashlib
import json
from pathlib import Path
import sys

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


def read(name,pin):
    raw = (ROOT/'.scratch/T133'/name).read_bytes()
    assert sha(raw)==pin
    return np.frombuffer(raw,'u1')


def split(w,s,adaptive=False):
    n,kb = s.shape
    if not (n and kb and n%32==0 and w.shape==(n,kb*16) and s.min()>=2 and s.max()<=252):
        raise ValueError('requires full tiles and normal finite plane exponents')
    # Face order (N half, K half); original packed K pairs are consecutive.
    pairs = w.reshape(n//32,2,16,kb,2,8).transpose(3,0,1,4,2,5).reshape(-1,64,8)
    codes = np.stack((pairs&15,pairs>>4),axis=-1).reshape(-1,64,16)
    e8 = s.T.copy().reshape(-1,2,16).repeat(2,axis=1).reshape(-1,64)
    m = np.array([0,1,2,3,4,6,8,12],'u1')[codes&7]
    sign = codes>>3
    q,r = m>>1,m&1
    if adaptive:
        # With no level >=4, the full half-unit magnitude fits in three bits.
        fits = (m.max(axis=2)<=7)
        q = np.where(fits[:,:,None],m,q)
        r = np.where(fits[:,:,None],0,r)
        e8 = e8-fits
    # Normalize q to the actual face-row maximum (canonical shared exponent).
    peak = q.max(axis=2)
    shift = np.array([0,2,1,1,0,0,0],'u1')[peak]
    eq = np.where(peak==0,0,e8+2-shift)
    er = np.where(r.any(axis=2),e8-1,0)
    qc = (q<<shift[:,:,None]) | ((sign*(q!=0))<<3)
    rc = r | ((r*sign)<<1)
    hi = np.concatenate((eq,(qc[:,:,::2] | (qc[:,:,1::2]<<4)).reshape(-1,512)),axis=1)
    lo = np.concatenate((er,(rc[:,:,::4] | rc[:,:,1::4]<<2 | rc[:,:,2::4]<<4 | rc[:,:,3::4]<<6).reshape(-1,256)),axis=1)
    return hi,lo


def unpack(p,bits,n):
    # Decode the serialized buffers, one code position within a byte at a time.
    assert p.dtype==np.uint8 and p.shape[1]==64+128*bits
    exp = p[:,:64].astype(np.int32)
    body = p[:,64:].reshape(-1,64,2*bits)
    codes = np.empty((*exp.shape,16),'u1')
    for i in range(8//bits):
        codes[:,:,i::8//bits] = (body>>(bits*i)) & ((1<<bits)-1)
    sign = 1<<(bits-1)
    assert not (codes==sign).any()
    mag = codes&(sign-1)
    peak = mag.max(axis=2)
    assert np.all(np.where(exp==0,peak==0,(peak>=sign//2)&(exp<255)))
    vals = np.ldexp(mag.astype(np.float32),exp[:,:,None]-127-(bits-2))
    vals[codes>=sign] *= -1
    # Read physical [N,K] tiles as pre-transposed B, return logical [K,N].
    return vals.reshape(-1,n//32,2,2,16,16).transpose(0,3,5,1,2,4).reshape(-1,n)


def reference(w,s):
    x = np.empty((len(w),w.shape[1]*2),'u1')
    x[:,::2],x[:,1::2] = w%16,w//16
    e = s.astype(np.int32).repeat(32,axis=1)-127
    mag = np.array([0,.5,1,1.5,2,3,4,6],np.float32)[x%8]
    mag[x>=8] *= -1
    return np.ldexp(mag,e).T.copy()


def bf(a):
    u = a.view('u4')
    return ((u+32767+((u>>16)&1))>>16).astype('<u2')


def projections(b,q,r):
    k,n = b.shape
    x = np.random.default_rng(143001).standard_normal((8,k),dtype=np.float32)
    x = (bf(x).astype('u4')<<16).view('<f4')
    # Exact for these bounded dyadic vectors; use a stronger FP64 dense check.
    wide = x.astype(np.float64)
    np.testing.assert_array_equal(wide@b,wide@q + wide@r)
    # Fixed order K32 partials, all K in one accumulator. Not TT arithmetic.
    def project(planes,step):
        y = np.zeros((8,n),np.float32)
        for start in range(0,k,step):
            for plane in planes:
                for j in range(start,start+step,32):
                    y += x[:,j:j+32] @ plane[j:j+32]
        return y
    base = project([b],k)
    stats = {'outputs':base.size}
    for step in (256,k):
        y = project([q,r],step)
        delta = y.astype(np.float64)-base
        stats[f'step{step}'] = {'fp32_values_changed':int((base!=y).sum()),
                                'bf16_values_changed':int((bf(base)!=bf(y)).sum()),
                                'max_abs':float(np.abs(delta).max()),
                                'rel_l2':float(np.linalg.norm(delta)/np.linalg.norm(base.astype(np.float64)))}
    return stats


def check(w,s,real=False):
    n = len(w)
    hi,lo = split(w,s)
    q,r = unpack(hi,4,n),unpack(lo,2,n)
    b = reference(w,s)
    nz = int(np.signbit(b[b==0]).sum())
    b[b==0] = 0
    np.testing.assert_array_equal((q+r).view('u4'),b.view('u4'))
    live = lo[:,64:]!=0
    counts = (r!=0).reshape(-1,32,n//32,32).sum(axis=(1,3))
    result = {'tiles':len(hi),'q_sha256':sha(hi),'r_sha256':sha(lo),'negative_zeros':nz,
              'residual_nonzero':int(counts.sum()),'min_max_per_tile':[int(counts.min()),int(counts.max())],
              'empty_tiles':int((~live.any(axis=1)).sum()),
              'empty_faces':int((~live.reshape(-1,64).any(axis=1)).sum()),
              'empty_face_rows':int((lo[:,:64]==0).sum())}
    q2,r2 = split(w,s,adaptive=True)
    adapted = unpack(q2,4,n)+unpack(r2,2,n)
    np.testing.assert_array_equal(adapted.view('u4'),b.view('u4'))
    result['adaptive'] = {'residual_nonzero':int(np.count_nonzero(unpack(r2,2,n))),
                          'empty_face_rows':int((r2[:,:64]==0).sum()),
                          'empty_faces':int((~r2[:,64:].reshape(-1,64).any(axis=1)).sum()),
                          'empty_tiles':int((~r2[:,64:].any(axis=1)).sum())}
    if real:
        result['projection'] = projections(b,q,r)
    return result


def synthetic():
    w = np.arange(256,dtype='u1').reshape(16,16)
    w = np.tile(w,(4,16))
    s = np.resize(np.arange(2,253,dtype='u1'),(64,16))
    check(w,s)
    # Known positions in 4 physical faces and both exponent planes.
    w = np.zeros((32,16),'u1')
    s = np.full((32,1),127,'u1')
    w[0,0],w[0,8],w[16,0],w[31,15] = 0xb7,0x81,0xc6,0xf0
    hi,lo = split(w,s)
    a,b = np.zeros_like(hi),np.zeros_like(lo)
    a[0,[0,32,63,64,64+256,-1]] = [129,129,129,0x96,0xa4,0xe0]
    b[0,[0,16,64,64+64]] = [126,126,0x0c,1]
    np.testing.assert_array_equal(hi,a)
    np.testing.assert_array_equal(lo,b)
    check(w,s)
    for invalid in (1,253,255):
        s[0,0] = invalid
        try:
            split(w,s)
        except ValueError:
            continue
        raise AssertionError('unsafe scale accepted')
    return 'all 256 bytes, S=2..252 sweep, four-face golden bytes, 3 negative cases'


if __name__=='__main__':
    if not __debug__ or sys.byteorder!='little':
        raise RuntimeError('requires assertions and little endian')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real',action='store_true')
    args = parser.parse_args()
    results = {'synthetic':synthetic(),'numpy':np.__version__}
    if args.real:
        for name,(n,wp,sp) in PINS.items():
            results[name] = check(read(name+'.weight',wp).reshape(n,-1),
                                  read(name+'.scale',sp).reshape(n,-1),True)
    print(json.dumps(results,indent=2))
