#!/usr/bin/env python3
"""Build once (--real), test only (default), or reuse without T050 (--verify SHA256)."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys

import numpy as np
from pack import factors, pack, reconstruct, sha, ternary_pages

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'.scratch/T106'
sys.path.insert(0,str(ROOT/'probes/ista_qb2'))
import run as ref
spec = importlib.util.spec_from_file_location('t030',ROOT/'probes/full_expert/oracle.py')
o = importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)
SOURCE = 'f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
SHAPES = {'gate':(5120,2304), 'up':(5120,2304), 'down':(2304,5120)}


def checked(raw,k,n,grid):
    pages,meta = pack(raw,k,n,grid)
    v,d,h = factors(pages,meta,k,n)
    # Check both factors directly (zero scales can mask errors in reconstruction).
    src = np.frombuffer(raw,'u1').reshape(n,k//256,50)
    expected_d = src[:,:,:2].copy().view('<f2').astype('<f4').reshape(n,-1).T
    expected_h = (src[:,:,35::2]>>4).reshape(n,-1).T
    np.testing.assert_array_equal(d.view('u4'),expected_d.view('u4'))
    np.testing.assert_array_equal(h,expected_h)
    # Neutralize d and h's high bits to use T054 itself as the V oracle.
    neutral = src.copy()
    neutral[:,:,:2] = [0,60]  # binary16 +1
    neutral[:,:,35::2] &= 15
    expected_v = ref.decode_iq(neutral,grid).reshape(n,k).T-np.float32(.125)
    np.testing.assert_array_equal(v,expected_v)
    p = np.frombuffer(pages,'u1').reshape(-1,320)
    np.testing.assert_array_equal(p,o.pack(expected_v))
    np.testing.assert_array_equal(o.unpack(p,k,n),expected_v)
    for i in sorted({0,1,n//32-1,n//32,len(p)//2,len(p)-1}):
        kt,nt = divmod(i,n//32)
        tile = expected_v[32*kt:32*kt+32,32*nt:32*nt+32]
        assert o.t007.reference(tile.ravel().tolist(),align=True)[0] == p[i].tobytes()
    actual = reconstruct(v,d,h)
    expected = ref.decode_iq(raw,grid).reshape(n,k).T.copy()
    assert actual.dtype==expected.dtype==np.float32
    np.testing.assert_array_equal(actual.view('u4'),expected.view('u4'))
    return pages,meta,{'shape_kn':[k,n], 'source_sha256':sha(raw),
                        'fp32_kn_sha256':sha(actual), 'tiles':len(p), 'slabs':len(meta)//192,
                        'zero_face_rows':int(np.sum(p[:,:64]==0)),
                        'top_nibble_counts':np.bincount(h.ravel(),minlength=16).tolist()}


def flip(data,i,x):
    b = bytearray(data)
    b[i] ^= x
    return bytes(b)


def synthetic(grid):
    # Exhaust each octet index with each of 16 header nibbles; avoid
    # symmetry between adjacent columns, slab groups, and K vs N tiles.
    k,n = 1024,256
    rng = np.random.default_rng(106001)
    ids = rng.permutation(2048).reshape(64,8,4)
    records = np.empty((16,64,25),'<u2')
    records[:,:,1:17] = (ids%256).astype('u1').view('<u2').reshape(64,16)
    records[:,:,17:] = np.sum((ids//256)*[1,8,64,512],axis=-1) + np.arange(16)[:,None,None]*4096
    records = records.reshape(-1,25)[rng.permutation(1024)]
    records[:,0] = np.resize(np.array([0,0x8000,1,0x83ff,0x0400,0xbc00,0x7bff,0xfbff],'<u2'),1024)
    raw = records.tobytes()
    pages,meta,_ = checked(raw,k,n,grid)
    # Direct byte walk of a full slab, not via the unpacker.
    first = records[::4][:32]
    assert meta[:64] == first[:,0].tobytes()
    for g in range(8):
        for j in range(16):
            assert meta[64+16*g+j] == int(first[2*j,17+g]>>12) + 16*int(first[2*j+1,17+g]>>12)
    # Explicit face sign/bit positions and zero-exponent rows.
    v = np.zeros((256,32),np.int8)
    assert ternary_pages(v)==bytes(8*320)
    v[0,:4] = [1,0,-1,1]
    v[31,31] = -1
    v[-1,16] = 1
    golden = bytearray(8*320)
    golden[0] = golden[63] = golden[7*320+63] = 127
    golden[64],golden[319],golden[-4] = 0x71,0xc0,1
    assert ternary_pages(v)==golden
    hashes = (sha(pages),sha(meta))
    v[1,1] = 2
    bad = [lambda: ternary_pages(v), lambda:pack(raw[:-1],k,n,grid),
           lambda:pack(b'\x00\x7c'+raw[2:],k,n,grid), lambda:pack(raw,k+32,n,grid),
           lambda:factors(pages[:-1],meta,k,n), lambda:factors(pages,meta+b'x',k,n),
           lambda:factors(pages,b'\x00\x7e'+meta[2:],k,n),
           lambda:factors(flip(golden,0,127),bytes(192),256,32),
           lambda:factors(flip(golden,1,127),bytes(192),256,32),
           lambda:factors(flip(golden,64,3),bytes(192),256,32),
           lambda:factors(flip(pages,64,2),meta,k,n,hashes),
           lambda:factors(pages,flip(meta,64,1),k,n,hashes),
           lambda:factors(pages,meta[192:]+meta[:192],k,n,hashes)]
    for fn in bad:
        try:
            fn()
        except ValueError:
            continue
        raise AssertionError('corruption accepted')
    return {'blocks':len(records),'negative_cases':len(bad)}


def save(name,b):
    with (OUT/name).open('xb') as f:
        f.write(b)
    return {'bytes':len(b),'sha256':sha(b)}


def build(grid,tests):
    os.umask(0o077)
    OUT.mkdir(mode=0o700,exist_ok=False)
    save('.gitignore',b'*\n')
    raw,_,source = ref.read_expert(ref.PACK,ROOT/'.scratch/T049')
    assert source['sha256']==SOURCE and source['offset']==459276288
    doc = {'format':'T106-v1','source':source,'synthetic':tests,'roles':{},'files':{}}
    size = len(raw)//3
    for i,(role,(k,n)) in enumerate(SHAPES.items()):
        pages,meta,info = checked(memoryview(raw)[i*size:(i+1)*size],k,n,grid)
        doc['roles'][role] = info
        doc['files'][role+'.bfp2'] = save(role+'.bfp2',pages)
        doc['files'][role+'.meta'] = save(role+'.meta',meta)
    digest = save('manifest.json',(json.dumps(doc,indent=2)+'\n').encode())['sha256']
    verify(digest)


def verify(digest):
    data = (OUT/'manifest.json').read_bytes()
    assert sha(data)==digest, 'wrong manifest'
    doc = json.loads(data)
    assert doc['format']=='T106-v1' and doc['source']['sha256']==SOURCE
    for role,(k,n) in SHAPES.items():
        parts,hashes = [],[]
        for ext in ('.bfp2','.meta'):
            name = role+ext
            b = (OUT/name).read_bytes()
            entry = doc['files'][name]
            assert len(b)==entry['bytes']
            parts.append(b)
            hashes.append(entry['sha256'])
        v,d,h = factors(*parts,k,n,hashes)
        rec = doc['roles'][role]
        assert rec['shape_kn']==[k,n] and sha(reconstruct(v,d,h))==rec['fp32_kn_sha256']
    print('Verified T106-v1 manifest SHA256',digest)


if __name__=='__main__':
    if not __debug__ or sys.byteorder!='little':
        raise RuntimeError('requires assertions and little endian')
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--real',action='store_true')
    mode.add_argument('--verify',metavar='SHA256')
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        grid = ref.cpu_grid(ref.BASALT/'include/basalt/ggml/ggml_common.h')
        np.testing.assert_array_equal(grid,ref.compact_grid(ref.BASALT/'tools/ggufq.py'))
        tests = synthetic(grid)
        print('Synthetic passed:',tests)
        if args.real:
            build(grid,tests)
