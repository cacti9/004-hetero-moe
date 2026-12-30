"""CPU aggregate-only screen using archived strip pack/unpack and existing private loaders."""
import os,sys,json,ctypes as ct
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes'/p) for p in ('ista_real_fidelity','fp4_routed')]
import importlib.util
spec=importlib.util.spec_from_file_location('ista_fidelity', ROOT/'probes/ista_real_fidelity/run.py')
ista=importlib.util.module_from_spec(spec); spec.loader.exec_module(ista)
import routed as fp
q=ista.q
lib=ct.CDLL(str(ROOT/'.scratch/T371/fidelity.so'))
lib.fidelity_quant.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_int]
lib.fidelity_quant.restype=ct.c_int
variants=[('bfp4_off',7,0),('bfp4_on',7,1),('bfp2_off',15,0),('bfp2_on',15,1),('tq_off',33,0),('tq_on',33,1)]
def quant(w,fmt,opt):
 w=np.ascontiguousarray(w,dtype='f'); out=np.empty_like(w)
 assert lib.fidelity_quant(w.ctypes.data,out.ctypes.data,*w.shape,fmt,opt)==0
 assert np.isfinite(out).all()
 return out
def hidden(g,u):
 g=np.minimum(g,10); u=np.clip(u,-10,10); e=np.exp(-np.abs(g)); return g*np.where(g>=0,1/(1+e),e/(1+e))*u
def predict(w,x,vs):
 pre={}; ys={}
 for name,fmt,opt in vs:
  g=x@quant(w['gate'],fmt,opt).T; u=x@quant(w['up'],fmt,opt).T
  pre[name]=hidden(g,u)
 for name,fmt,opt in vs:
  down=quant(w['down'],fmt,opt)
  ys[name]=q.down_proj(down,pre[name])
  if fmt==7: ys[name.replace('bfp4','mixed')]=q.down_proj(down,pre[name.replace('bfp4','bfp2')])
 return ys
def direct_predict(w,x):
 d={role:fp.direct.quant(np.ascontiguousarray(mat.T),4).T.copy() for role,mat in w.items()}
 return q.expert(d,x,10)[3]
def official_l0(rows):
 from probes.gsq_joint import inputs
 rows=[r for r in rows if r.layer==0]
 assert len(rows)==12
 keys=sorted({e for r in rows for e in r.ids})
 out={name:np.full((len(rows),6,5120),np.nan,'f') for name in ['ref','mixed_on','mixed_off']+[v[0] for v in variants[:4]]}
 for e,planes in zip(keys,inputs.planes(keys),strict=True):
  w={role:inputs.fp4(p,*p[2:]) for role,p in zip(('gate','up','down'),planes,strict=True)}
  ii,jj=zip(*[(i,j) for i,r in enumerate(rows) for j,k in enumerate(r.ids) if k==e])
  x=np.array([rows[i].x for i in ii],dtype='f')
  out['ref'][ii,jj]=q.expert(w,x,10)[3]
  for name,y in predict(w,x,variants[:4]).items(): out[name][ii,jj]=y
 assert all(np.isfinite(y).all() for y in out.values())
 wt=np.array([r.weights for r in rows],dtype='f'); ref=out.pop('ref')
 return {'anchors':len(rows),'experts':len(keys),'metrics':{k:{'slot':ista.metrics(ref,y),'all_sum':ista.metrics(ista.routed(ref,wt),ista.routed(y,wt))} for k,y in out.items()}}

def main():
 rows=ista.align.capture.load(ista.CAPTURE)
 assert len(rows)==72
 full=sys.argv[1:]==['--full']
 indices=list(range(72)) if full else [0,13,26,39,52,65]
 rows=[rows[i] for i in indices]
 cpu=np.array([[not (r.gpu_mask&(1<<j)) for j in range(ista.K)] for r in rows])
 fd=os.open(ista.align.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  base=ista.align.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
  grid=q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
  outputs={v:np.empty((len(rows),ista.K,ista.N),'f') for v in ['decoded_fp32','mixed_on','mixed_off']+[v[0] for v in variants]}
  jobs={}
  for i,r in enumerate(rows):
   for j,e in enumerate(r.ids): jobs.setdefault((r.layer,e),[]).append((i,j))
  st=os.fstat(fd); assert st.st_size==ista.align.SIZE
  for key,items in sorted(jobs.items()):
   ii,jj=zip(*items); x=np.array([rows[i].x for i in ii],dtype='f')
   raw=q.decode_iq(ista.align.read_slice(fd,base,*key),grid).reshape(3,-1)
   w={role:m.reshape((ista.N,2304) if role=='down' else (2304,ista.N)) for role,m in zip(q.ROLES,raw,strict=True)}
   outputs['decoded_fp32'][ii,jj]=q.expert(w,x,10)[3]
   for name,y in predict(w,x,variants).items(): outputs[name][ii,jj]=y
  assert all(np.isfinite(y).all() for y in outputs.values()) and os.fstat(fd).st_mtime_ns==st.st_mtime_ns
 finally: os.close(fd)
 ref=np.array([r.y for r in rows],dtype='f'); wt=np.array([r.weights for r in rows],dtype='f')
 result={'ista':{'capture_indices':indices,'anchors':len(rows),'slots':len(rows)*6,'cpu_slots':int(cpu.sum()),'metrics':{k:ista.compare(ref,v,wt,cpu) for k,v in outputs.items()}}}
 if full:
  sys.path.insert(0,str(ROOT)); result['official_l0']=official_l0(rows)
 # T138 official source, captured stimulus; matched routed fixture index 0.
 fp.direct.private()
 typ=fp.typ
 # Both standalone and routed inputs use the same pinned capture.
 ledger=[json.loads(x) for x in (ROOT/'.scratch/T155/0/ranges.jsonl').read_text().splitlines()]
 req=next(z for z in ledger if z.get('name')=='w1.weight')
 header=json.loads((ROOT/'.scratch/T155/0/header').read_text())
 import re
 matches=[re.fullmatch(r'layers\.(\d+)\.ffn\.experts\.(\d+)\.w1\.weight',name) for name,v in header.items() if isinstance(v,dict) and 'data_offsets' in v and v['data_offsets'][0]+len((ROOT/'.scratch/T155/0/header').read_bytes())+8==req['start']]
 matches=[m for m in matches if m]; assert len(matches)==1
 key=tuple(map(int,matches[0].groups())); fp.configure(0,key)
 pairs=[(rr,j) for rr in ista.align.capture.load(ista.CAPTURE) for j,e in enumerate(rr.ids) if (rr.layer,e)==key]
 assert pairs
 xr=np.array([rr.x for rr,j in pairs],dtype='f')
 w={}
 for role,name,n,k in [('gate','w1',2304,5120),('up','w3',2304,5120),('down','w2',5120,2304)]:
  w[role]=typ.witness(name,{})[0]
 yref=q.expert(w,xr,10)[3]
 pred=predict(w,xr,variants[:4]); pred['direct_bfp4']=direct_predict(w,xr)
 refsum=fp.routed([rr for rr,j in pairs],[j for rr,j in pairs],yref)
 result['official_matched']={'fixture_index':0,'anchors':len(pairs),'slots':len(pairs),'metrics':{name:{'slot':ista.metrics(yref,y),'one_sum':ista.metrics(refsum,fp.routed([rr for rr,j in pairs],[j for rr,j in pairs],y))} for name,y in pred.items()}}
 # T138 standalone official fixture, same matched input subset to hold activations fixed.
 w={role:fp.direct.source(role)[0].T.copy() for role in ('gate','up','down')}
 yref=q.expert(w,xr,10)[3]; pred=predict(w,xr,variants[:4]); pred['direct_bfp4']=direct_predict(w,xr)
 result['t138_official']={'input':'same matched routed fixture 0 activations','inputs':len(xr),'metrics':{k:ista.metrics(yref,y) for k,y in pred.items()}}
 result['t138_official']['vs_direct']={k:ista.metrics(pred['direct_bfp4'],y) for k,y in pred.items() if k!='direct_bfp4'}
 print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__': main()
