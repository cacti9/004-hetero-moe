"""T104: bounded T054 loader, T100 SIMD, independent all-page scalar-format oracle."""
import ctypes as ct
import json
from pathlib import Path
import sys
import numpy as np

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB/'probes/ista_qb2'))
import run as q

OUT = LAB/'.scratch/T104'
FIX = OUT/'fixture'
META = LAB/'.scratch/T049'
SLICE = 'f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
PINS = {'header':'07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a',
        'meta':'8a03640ef3154ea528e4b1989cc65c656bdb412124b511b5bd2a4d7108664dbf',
        'experts.layout':'3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b'}
need = q.require


def check_pages(raw, grid, n, k, pages, decoded):
    # Independent of the converter's stripe walk. Decode IQ via pinned T054 grid,
    # reshape [N,K] to [Kt,Nt,TL/TR/BL/BR,row,col], verify EVERY exponent/code.
    iq = q.decode_iq(raw,grid).reshape(n,k)
    need(np.isfinite(iq).all(),'bad IQ')
    for start in range(0,k,256):
        faces = iq[:,start:start+256].T.reshape(8,2,16,n//32,2,16).transpose(0,3,1,4,2,5)
        x = faces.reshape(-1,64,16).astype(np.float64)
        peak = abs(x).max(axis=2,keepdims=True)
        exp = np.frexp(peak)[1]-1
        # 23-place aligned fixed point, RNE then saturation, canonical positive zero.
        fixed = np.floor(np.ldexp(abs(x),23-exp))
        mag = np.minimum(127,np.rint(fixed/131072)).astype('u1')
        codes = mag | (((x<0)&(mag!=0)).astype('u1')<<7)
        chunk = pages[start//32*(n//32):(start+256)//32*(n//32)]
        need(np.array_equal(chunk[:,:64],np.where(peak>0,127+exp,0)[:,:,0]),'exponent mismatch')
        need(np.array_equal(chunk[:,64:],codes.reshape(-1,1024)),'mantissa mismatch')
        # Invert the emitted bytes, never the intermediate FP32 source matrix.
        data = chunk[:,64:].reshape(-1,64,16)
        signed = (data&127).astype('f')*np.where(data&128,-1.,1.)
        weights = np.ldexp(signed,chunk[:,:64,None].astype('i')-133).reshape(faces.shape)
        logical = weights.transpose(0,2,4,1,3,5).reshape(256,n).T
        need(np.array_equal(logical,decoded[:,start:start+256]),'decoder mismatch')


def write(name, data):
    with (FIX/name).open('xb') as f:
        f.write(data)


def main():
    need(OUT.resolve()==OUT and not (OUT/'launch.sha256').exists() and not (OUT/'pins.inc').exists(),'sealed')
    need(q.PACK.resolve()==q.PACK and q.PACK.is_file(),'unexpected model path')
    for name,sha in PINS.items():
        need(q.sha((META/name).read_bytes())==sha,'T049 metadata pin changed')
    grid = q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
    expand = ct.CDLL(str(OUT/'convert.so')).expand
    expand.argtypes = [ct.c_char_p,ct.c_int,ct.c_int]+[ct.c_void_p]*3
    expand.restype = None
    FIX.mkdir()
    blob,(emb,ff,limit),source = q.read_expert(q.PACK,META)
    need((source['offset'],source['bytes'],source['sha256'])==(459276288,6912000,SLICE),'wrong L0 E0 slice')
    print(json.dumps(source,sort_keys=True),flush=True)
    w = {}
    for i,role in enumerate(q.ROLES):
        n,k = (emb,ff) if role=='down' else (ff,emb)
        raw = blob[i*2304000:(i+1)*2304000]
        y = np.empty((3,n,k),dtype='f')
        pg4,pg8 = [np.empty((11520,width),dtype='u1') for width in (576,1088)]
        expand(raw,n,k,y.ctypes.data,pg4.ctypes.data,pg8.ctypes.data)
        check_pages(raw,grid,n,k,pg8,y[1])
        w[role] = y[1].copy()
        write(role+'.bfp8',pg8)
        print(role,'11520 pages verified',q.sha(pg8),flush=True)
    # Deterministic dyadic input, independent rows, exactly BF16-representable.
    x = np.random.default_rng(104001).integers(-110,111,size=(8,emb)).astype('f') / 64
    need(np.array_equal(q.bf16(x),x),'not BF16-safe')
    g,u = (q.bf16(x@w[role].T) for role in ('gate','up'))
    gc = np.minimum(g,limit)
    uc = np.clip(u,-limit,limit)
    h = q.bf16(gc/(1+np.exp(-np.maximum(gc,-80.)))*uc)
    out = q.bf16(h@w['down'].T)
    for name,a in zip(('input','gate-packed','up-packed','hidden-packed','output-packed'),(x,g,u,h,out)):
        need(a.dtype==np.float32 and np.isfinite(a).all() and np.all(np.linalg.norm(a,axis=1)>0),'invalid stage')
        for rows in (1,8,2,4):
            buf = np.zeros((32,a.shape[1]),dtype='<u2')
            buf[:rows] = a[:rows].view('<u4')>>16
            if name=='input':
                buf = buf.reshape(32,-1,32).transpose(1,0,2).copy()
            write(f'{name}-r{rows}.bf16',buf)
    kernels = LAB/'probes/expert_host/kernels'
    with (OUT/'pins.inc').open('x') as f:
        for p in sorted(FIX.iterdir())+sorted(kernels.glob('*.cpp')):
            print('{"%s", %d, "%s"},'%(p.name,p.stat().st_size,q.sha(p.read_bytes())),file=f)
    print('T104 synthetic input and all four BF16 reference stages generated')


if __name__=='__main__':
    main()
