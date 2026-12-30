"""Check native expansion in memory against the T054 CPU decoder. No weight files written."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'probes/ista_qb2'))
import run as ref

if not __debug__ or sys.byteorder != 'little':
    raise RuntimeError('Requires little endian and assertions')

native = ct.CDLL(str(ROOT / '.scratch/T093/slab.so')).slab
native.argtypes = [np.ctypeslib.ndpointer(dtype=np.uint16, shape=(n,), flags=('C_CONTIGUOUS','ALIGNED'))
                   for n in (800,2048,8192)]
native.restype = None


def expand(raw, n, k, lut, grid):
    # Original [N,K/256,25 halfwords] -> [K/256,N/32,800 halfwords].
    assert n%32 == k%256 == 0 and len(raw) == n*k//256*50
    b = np.frombuffer(raw, '<u2').reshape(n//32, 32, k//256, 25).transpose(2,0,1,3)
    assert np.all((b[...,0] & 0x7c00) != 0x7c00)
    slabs = np.empty((k//256, n//32, 800), np.uint16)
    slabs[..., :32] = b[...,0]
    slabs[..., 32:288] = b[...,17:].swapaxes(-1,-2).reshape(*b.shape[:2],256)
    slabs[..., 288:] = b[...,1:17].reshape(*b.shape[:3],8,2).swapaxes(2,3).reshape(*b.shape[:2],512)
    pages = np.empty((*slabs.shape[:2],8192), np.uint16)
    for s, out in zip(slabs.reshape(-1,800), pages.reshape(-1,8192), strict=True):
        native(s, lut, out)
    # Read face pages as B[K,N], compare the entire transpose bitwise.
    unpacked = pages.reshape(k//256,n//32,8,2,2,16,16).transpose(0,2,3,5,1,4,6).reshape(k,n)
    y = (unpacked.T.copy().astype(np.uint32)<<16).view(np.float32)
    x = ref.decode_iq(raw, grid).reshape(n,k)
    np.testing.assert_array_equal(y.view(np.uint32), ref.bf16(x).view(np.uint32))
    return x, y, {'slabs':slabs.size//800, 'zero_d':int(np.sum((b[...,0]&32767)==0)),
                  'slab_sha256':ref.sha(slabs), 'page_sha256':ref.sha(pages)}


def synthetic(lut, grid, compact):
    # Every finite half including signed zeros, subnormals and maximum.
    d = np.arange(65536, dtype=np.uint16)
    d = d[(d&0x7c00)!=0x7c00]
    b = np.empty((len(d),25), np.uint16)
    b[:,0] = d
    rng = np.random.default_rng(93001)
    b[:,1:] = rng.integers(0,65536,(len(d),24),dtype=np.uint16)
    # First 1024 blocks: each grid index under all 16 scale/delta settings.
    i = np.arange(32768, dtype=np.uint16).reshape(1024,8,4)
    b[:1024,1:17] = (i&255).astype('u1').view('<u2').reshape(1024,16)
    b[:1024,17:] = (((i[:,:,0]>>8)&7)*0x249 + ((i[:,:,0]>>11)<<12))
    raw = b.tobytes()
    x, _, info = expand(raw, len(b)//2,512,lut,grid)
    for a in range(1024):
        expected = ref.iq_scalar(raw[50*a:50*a+50], compact)
        np.testing.assert_array_equal(x.reshape(-1,256)[a].view('u4'), expected.view('u4'))
    info['blocks'] = len(b)
    info['ties'] = int(np.sum((x.view('u4')&65535)==32768))
    assert info['ties'] > 0
    return info


def real(lut, grid):
    raw, (emb, ff, lim), source = ref.read_expert(ref.PACK, ROOT/'.scratch/T049')
    assert source['sha256']=='f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
    assert source['offset']==459276288
    w, rounded, projections = {}, {}, {}
    size = len(raw)//3
    for i, name in enumerate(ref.ROLES):
        n, k = (emb,ff) if name=='down' else (ff,emb)
        w[name], rounded[name], rec = expand(memoryview(raw)[i*size:(i+1)*size],n,k,lut,grid)
        rec.update(ref.stats(w[name],rounded[name]))
        projections[name] = rec
    # Same synthetic inputs and isolated full-expert evaluation as T054.
    rms = np.repeat(np.array([.25,1.,4.], np.float32),ref.N)
    x = np.random.default_rng(ref.SEED).standard_normal((len(rms),emb),dtype=np.float32)
    x *= (rms/np.sqrt(np.mean(x*x,axis=1)))[:,None]
    metrics = {}
    for proxy in (False,True):
        a, b = [ref.expert(m,x,lim,proxy)[3] for m in (w,rounded)]
        metrics['bf16_boundaries' if proxy else 'weights_only'] = {
            str(v):ref.stats(a[rms==v],b[rms==v]) for v in np.unique(rms)}
    return {'source':source,'projections':projections,'input_sha256':ref.sha(x),'metrics':metrics}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real', action='store_true', help='also perform one T054 L0 E0 read')
    args = parser.parse_args()
    grid = ref.cpu_grid(ref.BASALT/'include/basalt/ggml/ggml_common.h')
    compact = ref.compact_grid(ref.BASALT/'tools/ggufq.py')
    np.testing.assert_array_equal(grid,compact)
    assert np.max(np.abs(grid.astype(int)))==1
    lut = ((np.asarray(compact)+1) @ (4**np.arange(8))).astype('<u2')
    report = {'numpy':np.__version__, 'synthetic':synthetic(lut,grid,compact)}
    if args.real:
        report['real'] = real(lut,grid)
    print(json.dumps(report,indent=2))
