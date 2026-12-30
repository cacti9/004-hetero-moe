#!/usr/bin/env python3
"""T111: synthetic one-owner exact arithmetic diagnostic; --real verifies T106 read-only."""
import os
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var] = '1'
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
T106 = ROOT/'probes/iq_factor_pack'
if hashlib.sha256((T106/'pack.py').read_bytes()).hexdigest() != '8dca1f957143f1d67ba0ab5fa07e9728969c97f82532955b1c560217ac9d5eb8':
    raise RuntimeError('T106 pack helper drift')
sys.path.insert(0,str(T106))
from pack import factors, reconstruct, sha, ternary_pages

PIN = 'da6bdf9f05d973edf02990fe9377601b178a82b8d93d12c0d7fa4ae9a43f69fa'
OUT = ROOT/'.scratch/T111'
SEED = 111001


def folded(v,d,h):
    s = np.where(h>=8,-1,1).astype('i1')
    a = (1 + 2*(h&7)).astype('i1')
    c = d.repeat(8,axis=0)*(s*a)
    q = v*s.repeat(32,axis=0)
    # Use the packed folded pages, not the pre-packing q, for the identity.
    pages = ternary_pages(q)
    k,n = v.shape
    decoded,_,_ = factors(pages, bytes(k//256*(n//32)*192),k,n)
    np.testing.assert_array_equal(decoded,q)
    b = (decoded.astype('<f4') + np.float32(.125))*c.repeat(32,axis=0)
    return pages,c,decoded,b


def real_identity():
    src = ROOT/'.scratch/T106'
    blob = (src/'manifest.json').read_bytes()
    assert sha(blob)==PIN
    manifest = json.loads(blob)
    report = {}
    for role,rec in manifest['roles'].items():
        k,n = rec['shape_kn']
        names = [role+'.bfp2',role+'.meta']
        hashes = [manifest['files'][name]['sha256'] for name in names]
        v,d,h = factors(*[(src/name).read_bytes() for name in names],k,n,hashes)
        pages,c,q,b = folded(v,d,h)
        expected = reconstruct(v,d,h)
        assert b.dtype==np.float32 and c.dtype==np.float32
        np.testing.assert_array_equal(b.view('u4'),expected.view('u4'))
        assert sha(b)==rec['fp32_kn_sha256']
        report[role] = {'weights':b.size,'pages_sha256':sha(pages),'c_sha256':sha(c),
                        'fp32_kn_sha256':sha(b),'negative_c':int(np.sum(c<0))}
    return report


def tile(x):
    # [...,8,32] -> [...,2,8,16] face order for BF16 or FP32.
    return x.reshape(*x.shape[:-1],2,16).swapaxes(-3,-2).copy()


def bf(x):
    u = np.asarray(x,dtype='<f4').view('<u4')
    hi,lo = u>>16,u&65535
    return (hi + ((lo>32768) | ((lo==32768)&((hi&1)!=0)))).astype('<u2')


def f32(words):
    return (words.astype('<u4')<<16).view('<f4')


def inputs():
    rng = np.random.default_rng(SEED)
    x = rng.integers(-1,2,(16,8,32),dtype=np.int32)
    x[:,0] = 1
    x[:,1] = np.tile([1,-1],16)
    x[:,2] = 0
    x[np.arange(16),2,[0,15,16,31]*4] = 1
    x[8:,3] = 0
    x[:8,4] = 0
    x[:,7] = 0
    x[[0,8],7,:17] = 1
    v = rng.integers(-1,2,(16,32,32),dtype=np.int8)
    # Force zero face rows and an offset-only column.
    v[7,15,:16] = 0
    v[8,16,16:] = 0
    v[:,:,31] = 0
    # Two distinct sets of odd half-scale numerators (D/2048).
    d = np.stack([rng.choice(np.arange(129,240,2),32,replace=False) for _ in range(2)]).astype('<i4')
    d[1] = np.roll(d[1],next(i for i in range(32) if np.all(d[0]!=np.roll(d[1],i))))
    h = np.stack([rng.permutation(np.arange(32)%16) for _ in range(16)]).astype('u1')
    # Row 7, col 0: exact cancellation between groups 0 and 8; col 1: near miss.
    d[:,0:2] = [[135,135],[225,223]]
    h[0,:2],h[8,:2] = 2,9
    v[0,:,:2] = 1
    v[8,:,:2] = -1
    assert np.all(d[0]!=d[1]) and all(len(set(row))==16 for row in h)
    return x,v,d,h


def reference(x,v,d,h):
    # All variables integer. Each output has implicit denominator 2048*8.
    s = np.where(h>=8,-1,1).astype('<i4')
    a = 2*(h.astype('<i4')%8)+1
    r = x.sum(axis=-1,dtype='<i4')
    p = x@v.astype('<i4')
    scale = a*d.repeat(8,axis=0)
    corr = 8*p + r[:,:,None]*s[:,None,:]
    term = corr*scale[:,None,:]
    acc = np.cumsum(term,axis=0,dtype='<i4')
    # Dense scalar definition uses ungrouped K order and exact int64 arithmetic.
    weights = (8*v.astype(np.int64)+s[:,None,:])*scale[:,None,:]
    dense = x.transpose(1,0,2).reshape(8,512).astype(np.int64) @ weights.reshape(512,32)
    np.testing.assert_array_equal(dense,acc[-1])
    assert np.abs(term).sum(axis=0).max() < 2**24
    assert acc[7,7,0]!=0 and acc[-1,7,0]==0 and acc[-1,7,1]!=0
    return r,p,s,scale,corr,term,acc


def faults(x,v,d,h,ref):
    r,p,s,scale,corr,term,acc = ref
    expected = acc[-1].astype('<f4')/16384
    expected_bf = bf(expected)
    c = scale*s
    q = p*s[:,None,:]
    rr = r[:,:,None]
    col = lambda w:w[:,None,:]
    def run(dot=q,offset=rr,coef=c):
        return ((8*dot+offset)*col(coef)).sum(axis=0)/16384
    wrong_d = np.vstack((d[0],d[0]))
    early = d.repeat(8,axis=0)
    early[7] = d[1]
    late = d.repeat(8,axis=0)
    late[8] = d[0]
    signed_odd = s*(2*(h%8)+1)
    bad_x = x.reshape(16,8,2,16).swapaxes(1,2).reshape(16,8,32)
    resets = np.where((np.arange(16)%8==0)[:,None,None],0,np.roll(q,1,axis=0))
    tests = {
        'never_reset_dot':run(dot=q.cumsum(axis=0)),
        'stale_previous_dot_within_slab':run(dot=q+resets),
        'stale_dot_at_slab_crossing':run(dot=q+np.where(np.arange(16)[:,None,None]==8,q[7],0)),
        'repeat_first_slab_r8':run(offset=np.tile(rr[:8],(2,1,1))),
        'clear_acc_at_slab':term[8:].sum(axis=0)/16384,
        'clear_acc_each_group':term[-1]/16384,
        'drop_offset':run(offset=0), 'negate_offset':run(offset=-rr),
        'double_sign_on_offset':run(offset=rr*col(s)), 'forget_div8':run(offset=rr*8),
        'shift_sum_row':run(offset=np.roll(rr,1,axis=1)),
        'shift_sum_group':run(offset=np.roll(rr,1,axis=0)),
        'direct_dot_signed_c':run(dot=p), 'unsigned_c':run(coef=scale),
        'swap_coeff_faces':run(coef=np.roll(c,16,axis=1)),
        'swap_metadata_nibbles':run(coef=d.repeat(8,axis=0)*signed_odd[:,np.arange(32)^1]),
        'stale_scale':run(coef=wrong_d.repeat(8,axis=0)*signed_odd),
        'early_scale':run(coef=early*signed_odd), 'late_scale':run(coef=late*signed_odd),
        'swap_k7_k8_pages':run(dot=x@((v*col(s))[[*range(7),8,7,*range(9,16)]])),
        'row_major_x_instead_of_faces':run(dot=bad_x@(v*col(s)),offset=bad_x.sum(axis=2)[:,:,None]),
        'bf16_c':run(coef=f32(bf(c/2048))*2048),
    }
    partial = np.zeros((8,32),np.float32)
    for t in term:
        partial = f32(bf(partial+t.astype('<f4')/16384))
    tests['bf16_partial'] = partial
    report = {}
    for name,y in tests.items():
        wrong = int(np.sum(bf(y)!=expected_bf))
        assert wrong, name
        report[name] = wrong
    return report


def generate():
    x,v,d,h = inputs()
    ref = reference(x,v,d,h)
    r,p,s,scale,corr,term,acc = ref
    slabs = np.empty((2,192),'u1')
    slabs[:,:64] = (d/2048).astype('<f2').view('u1')
    slabs[:,64:] = (h[:,::2] | h[:,1::2]<<4).reshape(2,128)
    pages = ternary_pages(v.reshape(512,32))
    vv,dd,hh = factors(pages,slabs.tobytes(),512,32)
    np.testing.assert_array_equal(vv,v.reshape(512,32))
    np.testing.assert_array_equal(dd*2048,d)
    np.testing.assert_array_equal(hh,h)
    folded_pages,c,q,b = folded(vv,dd,hh)
    np.testing.assert_array_equal(b,reconstruct(vv,dd,hh))
    np.testing.assert_array_equal(c*2048,scale*s)
    xb = tile(bf(x))
    xf = f32(xb).transpose(0,2,1,3).reshape(x.shape)
    np.testing.assert_array_equal(x,xf)
    r8 = xf.sum(axis=2)/8
    np.testing.assert_array_equal(r8*8,r)
    p0 = xf@vv.astype('<f4').reshape(16,32,32)
    p1 = xf@q.astype('<f4').reshape(16,32,32)
    np.testing.assert_array_equal(p0,p)
    np.testing.assert_array_equal(p1,p*s[:,None,:])
    direct = (p0+r8[:,:,None]*s[:,None,:].astype('<f4'))*(scale.astype('<f4')/2048)[:,None,:]
    signed = (p1+r8[:,:,None])*c[:,None,:]
    prefix = acc.astype('<f4')/16384
    for arithmetic in (direct,signed):
        assert arithmetic.dtype==np.float32
        np.testing.assert_array_equal(arithmetic*16384,term)
        np.testing.assert_array_equal(arithmetic.cumsum(axis=0),prefix)
    out = bf(prefix[-1])
    u = prefix[-1].view('u4')
    np.testing.assert_array_equal(out,(u+32767+((u>>16)&1))>>16)
    arrays = {
        'x.bf16':xb, 'direct.bfp2':pages, 'direct.meta':slabs,
        'folded.bfp2':folded_pages, 'c.f32':c, 'r8.f32':r8,
        'r.i32':r,'p.i32':p,'folded_p.i32':p*s[:,None,:],
        'corr8.i32':corr,'term16384.i32':term,'acc16384.i32':acc,
        'prefix.f32':tile(prefix),'expected.f32':tile(prefix[-1]),'expected.bf16':tile(out),
    }
    for src,tiled in ((x,xb),(prefix,tile(prefix)),(out,tile(out))):
        # Index the two short faces independently of reshape/transposition.
        logical = src.reshape(-1,8,32)
        rows,cols = np.indices((8,32))
        restored = tiled.reshape(-1,256)[:,128*(cols//16)+16*rows+cols%16]
        np.testing.assert_array_equal(f32(restored) if src is x else restored,logical)
    result = {'version':'T111-v1','seed':SEED,'shape_mkn':[8,512,32],
              'cancel_col01_prefix7_final':acc[[7,15],7,:2].tolist(),
              'bf16_final_ties':int(np.sum((u&65535)==32768)),
              'bf16_changed_lanes':faults(x,v,d,h,ref),'files':{}}
    for name,arr in arrays.items():
        blob = arr if isinstance(arr,bytes) else arr.tobytes()
        result['files'][name] = {'bytes':len(blob),'sha256':sha(blob)}
    return result,arrays


if __name__=='__main__':
    if not __debug__ or sys.byteorder!='little':
        raise RuntimeError('requires little endian and assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real',action='store_true')
    args = parser.parse_args()
    manifest,arrays = generate()
    if args.real:
        manifest['T106_manifest_sha256'] = PIN
        manifest['real'] = real_identity()
    os.umask(0o077)
    folder = OUT/('verified' if args.real else 'synthetic')
    folder.mkdir(parents=True,exist_ok=True)
    for name,arr in arrays.items():
        data = arr if isinstance(arr,bytes) else arr.tobytes()
        dest = folder/name
        if not dest.exists():
            with dest.open('xb') as f:
                f.write(data)
        assert sha(dest.read_bytes())==manifest['files'][name]['sha256']
    path = folder/'manifest.json'
    encoded = (json.dumps(manifest,indent=2)+'\n').encode()
    if not path.exists():
        with path.open('xb') as f:
            f.write(encoded)
    assert path.read_bytes()==encoded
    print(path,sha(encoded))
