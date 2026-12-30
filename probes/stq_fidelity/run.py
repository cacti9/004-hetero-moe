#!/usr/bin/env python3
"""Offline single-expert weight-only fidelity; run with OPENBLAS_NUM_THREADS=1."""
import os, sys, json, hashlib, subprocess, shlex
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'.scratch/T016'; OUT.mkdir(parents=True,exist_ok=True)
METAL=Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
PIN='cbd2992f8c73d2f440aa67626cb841eb1510b814'
sys.path.insert(0,str(ROOT/'scripts')); import stq_fetch as sf
sf.load_tools(True); import stq
clipping_source='src/models/deepseek41/dspark_moe.cu'
assert subprocess.check_output(['git','--no-optional-locks','-C',str(sf.TOOLS),'show',f'{sf.BASALT_REV}:{clipping_source}']) == (sf.TOOLS/clipping_source).read_bytes()
sample=json.loads((ROOT/'.scratch/T014/sample.json').read_text()); raw=(ROOT/'.scratch/T014/expert-L000-E000.bin').read_bytes()
assert sf.sha(raw)==sample['sha256']; assert stq.digest_of(*[stq.table('pair1-w16-v1')[i] for i in (0,2,3)])=='c089b4eb'
def run(a,**kw): subprocess.run(a,check=True,**kw)
def build():
 assert subprocess.check_output(['git','--no-optional-locks','-C',str(METAL),'rev-parse','HEAD'],text=True).strip()==PIN
 run(['git','--no-optional-locks','-C',str(METAL),'diff','--quiet','HEAD','--','tt_metal/impl/data_format','tt_metal/api/tt-metalium/data_formats'])
 entries=json.loads((METAL/'build-arch/compile_commands.json').read_text()); src=METAL/'tt_metal/impl/data_format'; objs=[]
 for name,path in [('bfloat2.cpp',src/'bfloat2.cpp'),('bfloat4.cpp',src/'bfloat4.cpp'),('blockfloat_common.cpp',src/'blockfloat_common.cpp'),('metal.cpp',ROOT/'probes/stq_fidelity/metal.cpp')]:
  base=src/('bfloat2.cpp' if name=='metal.cpp' else name); entry,=[e for e in entries if Path(e['file'])==base]; cmd=shlex.split(entry['command']); i=cmd.index('-include'); del cmd[i:i+2]; assert cmd[-4]=='-o' and cmd[-2]=='-c'; cmd[-3]=name+'.o'; cmd[-1]=str(path); run(cmd+['-ffunction-sections','-fdata-sections'],cwd=OUT); objs.append(name+'.o')
 dirs=[METAL/'build-arch'/p for p in ('tt_metal','lib','tt_stl','tt_metal/third_party/umd/lib')]
 run([cmd[0],*objs,'-Wl,--gc-sections','-Wl,-rpath,'+':'.join(map(str,dirs)),*(f'-L{p}' for p in dirs),'-ltt_metal','-ltracy','-ltt_stl','-ltt-umd','-latomic','-o','metal'],cwd=OUT)
def metal(w,name,bits):
 k,n=w.shape; tiles=np.ascontiguousarray(w.reshape(k//32,32,n//32,32).transpose(0,2,1,3),dtype='<f4'); inp=OUT/'input.f32'; tiles.tofile(inp); prefix=OUT/f'{name}-{bits}'
 # Namespaces forbid accelerator access, network and writes outside the experiment.
 desc=METAL/'tt_metal/third_party/tt-cluster-descriptors/blackhole/p100_cluster_desc/p100_cluster_desc.yaml'
 run(['/usr/bin/bwrap','--die-with-parent','--unshare-net','--ro-bind','/','/','--dev','/dev','--proc','/proc','--bind',str(OUT),str(OUT),'--chdir',str(OUT),'--clearenv','--setenv','PATH','/usr/bin:/bin','--setenv','HOME',str(OUT),'--setenv','TMPDIR',str(OUT),'--setenv','XDG_CACHE_HOME',str(OUT),'--setenv','TT_METAL_CACHE',str(OUT),'--setenv','TT_METAL_RUNTIME_ROOT',str(METAL),'--setenv','TT_METAL_MOCK_CLUSTER_DESC_PATH',str(desc),'--',str(OUT/'metal'),str(inp),str(prefix),str(bits)])
 p=prefix.with_suffix('.packed'); u=prefix.with_suffix('.f32'); assert p.stat().st_size==k*n*(bits+0.5)/8
 result=np.fromfile(u,dtype='<f4').reshape(k//32,n//32,32,32).transpose(0,2,1,3).reshape(k,n); p.unlink(); u.unlink(); inp.unlink(); return result

def metric(a,b):
 a=np.asarray(a,dtype=np.float64).ravel(); b=np.asarray(b,dtype=np.float64).ravel(); return {'relative_l2':float(np.linalg.norm(b-a)/np.linalg.norm(a)),'cosine':float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)))}
def main():
 build(); E,F=sample['embedding'],sample['expert_ff']; at=0; vec=sum(sample['trellis_bytes']); ws={}; qs={2:{},4:{}}; report={'seed':42,'weights':{},'runs':{}}
 for label,K,N,n,window,size in zip(('gate','up','down'),(E,E,F),(F,F,E),sample['rates_n'],sample['windows'],sample['trellis_bytes']):
  pm=np.frombuffer(raw,'<u2',count=size//2,offset=at).reshape(N//32,K//16,2,n); su=np.frombuffer(raw,'<f2',count=K,offset=vec); sv=np.frombuffer(raw,'<f2',count=N,offset=vec+2*K); at+=size;vec+=2*(K+N)
  w=stq.weight(stq.pair_major_to_pack(pm,K//16,N//16,n),su,sv,n,window=window); h=hashlib.sha256(w.astype('<f8',copy=False).tobytes()).hexdigest(); expected=next(c['float64_le_sha256'] for c in sample['matrix_checks'] if c['matrix']==label); assert h==expected and w.shape==(K,N); ws[label]=w.astype(np.float32); del w
  report['weights'][label]={'sha256_float64':h,'shape_K_N':[K,N],'stq_zero_fraction':float(np.mean(ws[label]==0))}
  for bits in (2,4):
   q=metal(ws[label],label,bits); qs[bits][label]=q; report['weights'][label][str(bits)]={**metric(ws[label],q),'zero_fraction':float(np.mean(q==0))}
 assert vec==len(raw)
 rng=np.random.default_rng(42); x=rng.standard_normal((16,E),dtype=np.float32)
 # Include a stress distribution to exercise clipping, not a representation of real activations.
 for scale in (1.,16.):
  xx=x*scale; ref={k:xx@ws[k] for k in ('gate','up')}; lim=json.loads((ROOT/'.scratch/T014/meta.json').read_text())['geometry']['swiglu_clamp_exp'][0]; assert lim==10.
  def activate(g,u):
   g=np.minimum(g,lim); u=np.clip(u,-lim,lim); return (g/(1+np.exp(-np.clip(g,-80,80))))*u
  baseline=activate(ref['gate'],ref['up'])@ws['down']; result={'clipped_gate_fraction':float(np.mean(ref['gate']>lim)),'clipped_up_fraction':float(np.mean(np.abs(ref['up'])>lim)),'formats':{}}
  for bits in (2,4):
   q=qs[bits]; g=xx@q['gate']; u=xx@q['up']
   formats={'clipped_gate_fraction':float(np.mean(g>lim)), 'clipped_up_fraction':float(np.mean(np.abs(u)>lim)), 'gate_projection':metric(ref['gate'],g),'up_projection':metric(ref['up'],u)}
   for key in ('gate','up','down','all'):
    gg=g if key in ('gate','all') else ref['gate']; uu=u if key in ('up','all') else ref['up']; dd=q['down'] if key in ('down','all') else ws['down']; formats['expert_'+key]=metric(baseline,activate(gg,uu)@dd)
   h=activate(ref['gate'],ref['up']); formats['down_projection']=metric(h@ws['down'],h@q['down']); result['formats'][str(bits)]=formats
  report['runs'][str(scale)]=result
 (OUT/'results.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
