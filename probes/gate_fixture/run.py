#!/usr/bin/env python3
"""CPU-only T022 real gate fixture; no network, device, or external repository."""
import hashlib, json, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'.scratch/T022'
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'scripts'), str(ROOT/'probes/stq_mix')]
import stq_fetch as sf
import importlib.util
spec=importlib.util.spec_from_file_location('optimized',ROOT/'probes/stq_optimized/run.py'); optimized=importlib.util.module_from_spec(spec); spec.loader.exec_module(optimized)
# Explicitly load the independently implemented T007 page decoder.
spec=importlib.util.spec_from_file_location('t007',ROOT/'probes/bfp2_host/run.py'); t007=importlib.util.module_from_spec(spec); spec.loader.exec_module(t007)
def sha(x): return hashlib.sha256(x).hexdigest()
def save(name,a):
    data=a if isinstance(a,bytes) else np.ascontiguousarray(a).tobytes(); (OUT/name).write_bytes(data)
    return {'bytes':len(data),'sha256':sha(data)}
def bf16(x):
    u=np.asarray(x,dtype='<f4').view('<u4'); return ((u + np.uint32(0x7fff) + ((u>>16)&1))>>16).astype('<u2')
def f32(b): return (b.astype('<u4')<<16).view('<f4')
def pack(q):
    # (kt,nt,face-row,face-column,lane) => 64 groups of 16 per page.
    t=q.reshape(160,32,72,32).transpose(0,2,1,3).reshape(-1,2,16,2,16).transpose(0,1,3,2,4).reshape(-1,64,16)
    a=np.abs(t); peak=a.max(axis=2); ex=np.zeros(peak.shape,dtype=np.uint8); nz=peak>0
    ex[nz]=(np.floor(np.log2(peak[nz])).astype(np.int32)+127).astype(np.uint8)
    code=np.where(t<0,3,1).astype(np.uint8); code[a==0]=0
    c=code.reshape(-1,64,4,4).astype(np.uint16)
    payload=(c[:,:,:,0]|(c[:,:,:,1]<<2)|(c[:,:,:,2]<<4)|(c[:,:,:,3]<<6)).astype(np.uint8).reshape(-1,256)
    return np.concatenate([ex,payload],axis=1)
def unpack(p):
    ex=p[:,:64]; data=p[:,64:].reshape(-1,64,4)
    codes=np.stack([(data>>s)&3 for s in (0,2,4,6)],axis=-1).reshape(-1,64,16)
    assert not np.any(codes==2)
    word=(ex.astype(np.uint32)<<23)[:,:,None] | ((codes==3).astype(np.uint32)<<31)
    word=np.where(codes==0,0,word).astype('<u4')
    return word.view('<f4').reshape(160,72,2,2,16,16).transpose(0,2,4,1,3,5).reshape(5120,2304)
def metric(a,b):
    x=a.astype(np.float64).ravel(); y=b.astype(np.float64).ravel(); d=y-x
    return {'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(x)), 'cosine':float(x@y/(np.linalg.norm(x)*np.linalg.norm(y))), 'max_abs':float(np.max(np.abs(d)))}
def main():
    OUT.mkdir(parents=True,exist_ok=True); sf.load_tools(True); import stq
    assert stq.digest_of(*[stq.table('pair1-w16-v1')[i] for i in (0,2,3)])=='c089b4eb'
    raw=(ROOT/'.scratch/T014/expert-L000-E000.bin').read_bytes(); s=json.loads((ROOT/'.scratch/T014/sample.json').read_text())
    assert sha(raw)==s['sha256']=='91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c'
    k,n=5120,2304; size=s['trellis_bytes'][0]; offset=sum(s['trellis_bytes'])
    pm=np.frombuffer(raw,'<u2',size//2).reshape(n//32,k//16,2,s['rates_n'][0]); su=np.frombuffer(raw,'<f2',k,offset); sv=np.frombuffer(raw,'<f2',n,offset+2*k)
    w64=stq.weight(stq.pair_major_to_pack(pm,k//16,n//16,s['rates_n'][0]),su,sv,s['rates_n'][0],window=s['windows'][0]); assert w64.shape==(k,n)
    h=sha(w64.astype('<f8',copy=False).tobytes()); assert h==next(x['float64_le_sha256'] for x in s['matrix_checks'] if x['matrix']=='gate')
    w=w64.astype('<f4'); del w64
    q,erange=optimized.optimize(w); p=pack(q); decoded=unpack(p); assert np.array_equal(q,decoded)
    # T007 scalar page decoder, previously checked against pinned Metalium host packer.
    qt=q.reshape(160,32,72,32).transpose(0,2,1,3).reshape(-1,1024)
    for i in range(len(p)):
        d=np.frombuffer(t007.decode(p[i].tobytes()),'<u2'); assert np.array_equal(f32(d),qt[i])
    for i in (0,1,71,72,5759,11519):
        scalar,_=t007.reference(qt[i].tolist(),align=True); assert scalar==p[i].tobytes()
    files={'gate.bfp2':save('gate.bfp2',p)}; runs={}
    for rows in (1,2,4,8,32):
        seed=20261224+rows; rng=np.random.default_rng(seed)
        x=np.zeros((32,k),dtype='<u2'); x[:rows]=bf16(rng.standard_normal((rows,k),dtype=np.float32)); xf=f32(x)
        # Activation pages k-major, each 32x32 row-major BF16.
        tiled=x.reshape(32,160,32).transpose(1,0,2)
        files[f'input-r{rows}.bf16']=save(f'input-r{rows}.bf16',tiled)
        a=xf@decoded; b=xf@w; assert np.all(a[rows:]==0) and np.all(b[rows:]==0)
        files[f'oracle-packed-r{rows}.f32']=save(f'oracle-packed-r{rows}.f32',a.astype('<f4'))
        files[f'oracle-stq-r{rows}.f32']=save(f'oracle-stq-r{rows}.f32',b.astype('<f4'))
        runs[str(rows)]={'seed':seed,'requantization':metric(b[:rows],a[:rows])}
    result={'source_sha256':sha(raw),'gate_float64_sha256':h,'shape':[k,n],'exponent_search':erange,'weight_requantization':metric(w,decoded),'runs':runs,'files':files,'roundtrip':'all pages independently decoded by T007 scalar software mock; six pages also checked by T007 scalar encoder; no live Metalium host mock invoked'}
    (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2))
if __name__=='__main__': main()
