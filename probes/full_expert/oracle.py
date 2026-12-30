#!/usr/bin/env python3
"""Offline optimized BFP2 expert fixture and BF16-boundary CPU reference."""
import hashlib, importlib.util, json, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'.scratch/full-expert'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'scripts'))
import stq_fetch as sf

def load(name,path):
 s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
opt=load('opt',ROOT/'probes/stq_optimized/run.py')
t007=load('t007',ROOT/'probes/bfp2_host/run.py')
def sha(b): return hashlib.sha256(b).hexdigest()
def bf(x):
 u=np.asarray(x,dtype='<f4').view('<u4'); return ((u+np.uint32(0x7fff)+((u>>16)&1))>>16).astype('<u2')
def f32(x): return (x.astype('<u4')<<16).view('<f4')
def rnd(x): return f32(bf(x))
def pack(q):
 k,n=q.shape; kt,nt=k//32,n//32
 t=q.reshape(kt,32,nt,32).transpose(0,2,1,3).reshape(-1,2,16,2,16).transpose(0,1,3,2,4).reshape(-1,64,16)
 a=np.abs(t); peak=a.max(axis=2); ex=np.zeros(peak.shape,dtype=np.uint8); nz=peak>0; ex[nz]=(np.floor(np.log2(peak[nz])).astype(np.int32)+127).astype(np.uint8)
 code=np.where(t<0,3,1).astype(np.uint8); code[a==0]=0; c=code.reshape(-1,64,4,4).astype(np.uint16)
 payload=(c[:,:,:,0]|c[:,:,:,1]<<2|c[:,:,:,2]<<4|c[:,:,:,3]<<6).astype(np.uint8).reshape(-1,256)
 return np.concatenate([ex,payload],axis=1)
def unpack(p,k,n):
 ex=p[:,:64]; d=p[:,64:].reshape(-1,64,4); c=np.stack([(d>>s)&3 for s in (0,2,4,6)],axis=-1).reshape(-1,64,16); assert not np.any(c==2)
 word=(ex.astype(np.uint32)<<23)[:,:,None]|((c==3).astype(np.uint32)<<31); word=np.where(c==0,0,word).astype('<u4')
 return word.view('<f4').reshape(k//32,n//32,2,2,16,16).transpose(0,2,4,1,3,5).reshape(k,n)
def metric(ref,test):
 a=ref.astype(np.float64).ravel(); b=test.astype(np.float64).ravel(); return {'relative_l2':float(np.linalg.norm(b-a)/np.linalg.norm(a)),'cosine':float(a@b/(np.linalg.norm(a)*np.linalg.norm(b))),'max_abs':float(np.max(np.abs(b-a)))}
def save(name,a,files):
 data=np.ascontiguousarray(a).tobytes(); (OUT/name).write_bytes(data); files[name]={'bytes':len(data),'sha256':sha(data)}
def activate(g,u):
 g=np.minimum(g,10); u=np.clip(u,-10,10); return g/(1+np.exp(-np.clip(g,-80,80)))*u
def mapping():
 # Waves of at most 110 distinct cores. Output tiles are dense and contiguous.
 waves=[[ (n%110,n%11,(n%110)//11,n) for n in range(base,min(base+110,160))] for base in (0,110)]
 assert [x[3] for w in waves for x in w]==list(range(160))
 for w in waves:
  assert len({(x,y) for _,x,y,_ in w})==len(w)
  assert all(0<=x<11 and 0<=y<10 for _,x,y,_ in w)
 return [[{'core':[x,y],'nt':n} for _,x,y,n in w] for w in waves]
def main():
 OUT.mkdir(parents=True,exist_ok=True); sf.load_tools(True); import stq
 assert stq.digest_of(*[stq.table('pair1-w16-v1')[i] for i in (0,2,3)])=='c089b4eb'
 raw=(ROOT/'.scratch/T014/expert-L000-E000.bin').read_bytes(); s=json.loads((ROOT/'.scratch/T014/sample.json').read_text()); assert sha(raw)==s['sha256']=='91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c'
 files={}; ws={}; qs={}; weights={}; at=0; vec=sum(s['trellis_bytes'])
 for label,k,n,rate,window,size in zip(('gate','up','down'),(5120,5120,2304),(2304,2304,5120),s['rates_n'],s['windows'],s['trellis_bytes']):
  pm=np.frombuffer(raw,'<u2',size//2,at).reshape(n//32,k//16,2,rate); su=np.frombuffer(raw,'<f2',k,vec); sv=np.frombuffer(raw,'<f2',n,vec+2*k); at+=size; vec+=2*(k+n)
  w64=stq.weight(stq.pair_major_to_pack(pm,k//16,n//16,rate),su,sv,rate,window=window); h=sha(w64.astype('<f8',copy=False).tobytes()); assert h==next(c['float64_le_sha256'] for c in s['matrix_checks'] if c['matrix']==label)
  w=w64.astype('<f4'); del w64; q,erange=opt.optimize(w); p=pack(q); d=unpack(p,k,n); assert np.array_equal(d,q)
  tiles=q.reshape(k//32,32,n//32,32).transpose(0,2,1,3).reshape(-1,1024)
  for i in (0,1,n//32-1,n//32,len(p)//2,len(p)-1):
   assert np.array_equal(f32(np.frombuffer(t007.decode(p[i].tobytes()),'<u2')),tiles[i]); b,_=t007.reference(tiles[i].tolist(),align=True); assert b==p[i].tobytes()
  save(label+'.bfp2',p,files); ws[label]=w; qs[label]=d; weights[label]={'shape':[k,n],'stq_f64_sha256':h,'exponent_search':erange,'requantization':metric(w,d)}
  if label=='gate': assert (OUT/'gate.bfp2').read_bytes()==(ROOT/'.scratch/T022/gate.bfp2').read_bytes()
 assert vec==len(raw)
 results={}
 for rows in (1,2,4,8,32):
  x=np.zeros((32,5120),dtype='<u2'); x[:rows]=bf(np.random.default_rng(20261224+rows).standard_normal((rows,5120),dtype=np.float32)); xf=f32(x); save(f'input-r{rows}.bf16',x.reshape(32,160,32).transpose(1,0,2),files)
  outputs=[]
  for name,weights_ in (('packed',qs),('stq',ws)):
   g=rnd(xf@weights_['gate']); u=rnd(xf@weights_['up']); hidden=rnd(activate(g,u)); y=rnd(hidden@weights_['down']); assert np.all(y[rows:]==0) and np.all(hidden[rows:]==0)
   for key,a in (('gate',g),('up',u),('hidden',hidden),('output',y)): save(f'{key}-{name}-r{rows}.bf16',bf(a),files)
   outputs.append(y)
  results[str(rows)]=metric(outputs[1][:rows],outputs[0][:rows])
 manifest={'source_sha256':sha(raw),'weights':weights,'runs':results,'files':files,'down_waves':mapping(),'oracle':'BF16 input; FP32 GEMMs, BF16 rounded gate/up, FP32 clamped SiLU and product, BF16 rounded hidden, FP32 down GEMM and BF16 rounded output; not bit-exact device accumulation'}
 (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n'); print(json.dumps({'weights':weights,'runs':results},indent=2))
if __name__=='__main__': main()
