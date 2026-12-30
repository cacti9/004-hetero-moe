"""Exact E2M1 expansion check; no output other than aggregate JSON."""
import argparse
import ctypes as ct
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
lib = ct.CDLL(str(ROOT/'.scratch/T139/expand.so'))
for name,dtype,size,banks in [('bfp','<u2',544,1),('bf','<u4',512,5),('direct','<u2',544,16)]:
    fn = getattr(lib,name)
    fn.argtypes = [np.ctypeslib.ndpointer(dtype=t,shape=(n,),flags=('C_CONTIGUOUS','ALIGNED'))
                   for t,n in [('u1',544),(dtype,banks*256),(dtype,size)]]
    fn.restype = None


def read(name,pin):
    data = (ROOT/'.scratch/T133'/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==pin
    return np.frombuffer(data,'u1')


def lookup_tables():
    # Pair tables generated from E2M1 fields, independent of scalar level list.
    bf = np.empty((5,256),'<u4')
    direct = np.empty((16,256),'<u2')
    for i in range(256):
        lo,hi = i%16,i//16
        def bfword(x,s):
            e = (x>>1)&3
            bits = 0 if not x%8 else ((s+e-1)<<7) | (64 if e and x%2 else 0)
            return bits | ((x>>3)<<15)
        def bfpbyte(x,shift):
            e = (x>>1)&3
            m2 = (2+x%2)<<(e-1) if e else x%2
            return ((m2*8)>>shift) | (128 if x>8 else 0)
        for bank in range(5):
            bf[bank,i] = bfword(lo,119+bank) | (bfword(hi,119+bank)<<16)
        for bank in range(16):
            direct[bank,i] = bfpbyte(lo,bank%4) | (bfpbyte(hi,bank//4)<<8)
    return bf.ravel(),direct[0].copy(),direct.ravel()


BF,BFP,DIRECT = lookup_tables()


def prepack(code,s,normal):
    # Logical [tile,N,K] codes -> transpose-on-unpack or conventional K,N.
    if s.min()<119 or s.max()>123:
        raise ValueError('outside fixture bank range')
    page = np.zeros((len(s),544),'u1')
    if normal:
        code = code.swapaxes(1,2)
        peak = s.reshape(-1,2,16).max(2)
        shift = peak.repeat(16,axis=1)-s
        if shift.max()>3:
            raise ValueError('BFP8 shared-exponent span exceeds 3')
        page[:,:2] = peak+2
        page[:,2:18] = shift[:,::2] + 4*shift[:,1::2]
    else:
        page[:,:32] = s+2
    faces = code.reshape(-1,2,16,2,16).transpose(0,1,3,2,4).reshape(-1,1024)
    page[:,32:] = faces[:,::2] | faces[:,1::2]<<4
    return page


def expanded(name,src):
    lut = {'bf':BF,'bfp':BFP,'direct':DIRECT}[name]
    result = np.empty((len(src),512 if name=='bf' else 544),lut.dtype)
    fn = getattr(lib,name)
    for page,out in zip(src,result,strict=True):
        fn(page,lut,out)
    if name=='bf':
        decoded = (result.view('<u2').astype('<u4')<<16).view('<f4')
    else:
        b = result.view('u1')
        ex = b[:,:64].astype(np.int32)-133
        m = b[:,64:].reshape(-1,64,16)
        assert not np.any(m==128)
        signed = np.where(m&128,-1,1).astype(np.float32)*(m&127)
        decoded = np.ldexp(signed,ex[:,:,None])
    tile = decoded.reshape(-1,2,2,16,16).transpose(0,1,3,2,4).reshape(-1,32,32)
    return tile if name!='direct' else tile.swapaxes(1,2)


def check(code,s,raw=None):
    # T133 table and scale law, float32; negative zero retained.
    levels = np.array([0,.5,1,1.5,2,3,4,6],np.float32)
    expected = np.ldexp(levels[code&7],s.astype(np.int32)[:,:,None]-127)
    expected[code>=8] *= -1
    src = prepack(code,s,False)
    actual = expanded('bf',src)
    np.testing.assert_array_equal(actual.view('u4'),expected.view('u4'))
    if raw is not None:
        # Independent original coordinate walk: low/high separately, fixed K
        # group, compare the full N dimension including first/last columns.
        w,sc = raw
        for kt in range(sc.shape[1]):
            for parity in (0,1):
                packed = w[:,16*kt:16*kt+16]
                idx = (packed//(16**parity))%16
                values = np.concatenate([levels,-levels])[idx]
                scale = np.exp2(sc[:,kt,None].astype(np.float32)-127)
                ref = values*scale
                got = actual[kt*(len(w)//32):(kt+1)*(len(w)//32),:,parity::2].reshape(len(w),16)
                np.testing.assert_array_equal(ref.view('u4'),got.view('u4'))
    expected[expected==0] = 0
    np.testing.assert_array_equal(expanded('bfp',src).view('u4'),expected.view('u4'))
    normal = prepack(code,s,True)
    np.testing.assert_array_equal(expanded('direct',normal).view('u4'),expected.view('u4'))
    return {'tiles':len(s),'scale_hist_119_123':np.bincount((s-119).ravel(),minlength=5).tolist(),
            'span_hist_0_3':np.bincount(np.ptp(s.reshape(-1,16),axis=1),minlength=4).tolist(),
            'positive_zero':int(np.sum(code==0)),'negative_zero':int(np.sum(code==8))}


def synthetic():
    # All nibble pairs and all 16 direct pair banks (pin the peak separately).
    raw = np.tile(np.arange(256,dtype='u1'),8).reshape(64,32)
    pairs = np.stack((raw%16,raw//16),axis=2).reshape(64,32,2)
    codes = np.tile(pairs,(1,1,16)).swapaxes(1,2).copy()
    banks = np.arange(16,dtype='u1')
    s = np.tile(np.stack((122-banks%4,122-banks//4),axis=1).ravel(),(64,1))
    s[:,30] = 122
    check(codes,s)
    s[:,30] = 119
    s[:,28] = 122
    check(codes,s)
    # Every pair, each BF16 bank, first/last faces and both signed zeros.
    codes = np.tile(pairs,(1,1,16))
    for e in range(119,124):
        check(codes,np.full_like(s,e))
    for bad in (118,124,255,123):
        s.fill(119)
        s[0,0] = bad
        try:
            prepack(codes,s,True)
        except ValueError:
            continue
        raise AssertionError('unsafe scale accepted')
    return 'pair and scale sweeps passed; 4 unsupported scale/span cases rejected'


def real(name):
    n,wp,sp = PINS[name]
    w = read(name+'.weight',wp).reshape(n,-1)
    s = read(name+'.scale',sp).reshape(n,-1)
    assert w.size==5898240 and s.size==368640 and s.shape[1]*16==w.shape[1]
    code = np.stack((w&15,w>>4),axis=2).reshape(n//32,32,-1,32)
    tiles = code.transpose(2,0,1,3).copy().reshape(-1,32,32)
    scales = s.T.copy().reshape(-1,32)
    return check(tiles,scales,(w,s))


if __name__=='__main__':
    if not __debug__ or sys.byteorder!='little':
        raise RuntimeError('requires assertions and little endian')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real',action='store_true')
    args = parser.parse_args()
    report = {'synthetic':synthetic()}
    if args.real:
        report.update({name:real(name) for name in PINS})
    print(json.dumps(report,indent=2))
