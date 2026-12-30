#!/usr/bin/env python3
"""Offline T022 fixture, independently assemble 72 tiled outputs; no device APIs."""
import hashlib, json, subprocess
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; FIX=ROOT/'.scratch/T022'; OUT=ROOT/'.scratch/T023'
KT,NT=160,72

def require(ok,msg):
    if not ok: raise ValueError(msg)

def load(name):
    b=(FIX/name).read_bytes(); item=manifest['files'][name]
    require(len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256'], 'fixture identity: '+name)
    return b

def layout(grid, slot=None, bstride=NT):
    gx,gy=grid; require(gx>0 and gy>0 and gx*gy>=NT,'undersized grid')
    coords=[(n%gx,n//gx) for n in range(NT)]
    require(len(set(coords))==NT and all(x<gx and y<gy for x,y in coords),'bad coordinates')
    slots=list(range(NT)) if slot is None else slot
    require(sorted(slots)==list(range(NT)), 'invalid output slots')
    pages=[k*bstride+n for k in range(KT) for n in range(NT)]
    require(pages==list(range(KT*NT)), 'invalid B addressing')
    return coords

def face(a): return a.reshape(2,16,2,16).transpose(0,2,1,3).reshape(1024)
def unface(a): return a.reshape(2,2,16,16).transpose(0,2,1,3).reshape(32,32)
def f32(a): return (a.astype('<u4')<<16).view('<f4')
def decode(p):
    ex=p[:,:64]; data=p[:,64:].reshape(-1,64,4)
    code=np.stack([(data>>s)&3 for s in (0,2,4,6)],axis=-1).reshape(-1,64,16)
    require(not np.any(code==2),'invalid BFP2 code')
    word=(ex.astype(np.uint32)<<23)[:,:,None] | ((code==3).astype(np.uint32)<<31)
    return np.where(code==0,0,word).astype('<u4').view('<f4').reshape(-1,2,2,16,16).transpose(0,1,3,2,4).reshape(-1,32,32)
def metrics(a,b):
    d=a.astype('f8')-b.astype('f8'); return {'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(b.astype('f8'))),'max_abs':float(np.max(np.abs(d)))}
def main():
    global manifest
    manifest=json.loads((FIX/'manifest.json').read_text()); OUT.mkdir(parents=True,exist_ok=True)
    require(hashlib.sha256(load('gate.bfp2')).hexdigest()=='2529ce4b5000a6494103162df452090653bd68927d77fb1eecfcf103eb472811','unexpected gate identity')
    coords=layout((8,9)); assert coords[0]==(0,0) and coords[-1]==(7,8)
    for grid in [(8,8),(0,72)]:
        try: layout(grid); raise AssertionError('accepted bad grid')
        except ValueError: pass
    for args in [dict(slot=[0]*72),dict(slot=list(range(71))+[72]),dict(bstride=71),dict(bstride=73)]:
        try: layout((8,9),**args); raise AssertionError('accepted bad mapping')
        except ValueError: pass
    tile=np.arange(1024).reshape(32,32); q=face(tile)
    assert np.array_equal(unface(q),tile)
    assert not np.array_equal(q.reshape(32,32),tile)  # missing untilize must be detected
    for r in range(32):
        for c in range(32): assert q[(2*(r//16)+c//16)*256+(r%16)*16+c%16]==tile[r,c]
    p=np.frombuffer(load('gate.bfp2'),np.uint8).reshape(KT*NT,320)
    # Output slot nt is a face-ordered tile; independently untilize into columns nt*32.
    results={}
    for rows in (1,2,4,8,32):
        raw=np.frombuffer(load(f'input-r{rows}.bf16'),'<u2').reshape(KT,32,32)
        # Exercise the same host face conversion and its inverse for every activation tile.
        af=np.stack([face(t) for t in raw]); ar=np.stack([unface(t) for t in af]); assert np.array_equal(raw,ar)
        x=f32(ar).transpose(1,0,2).reshape(32,5120)
        require(np.all(x[rows:]==0),'nonzero activation padding')
        got=np.empty((32,2304),dtype='f4')
        for nt in range(NT):
            bt=decode(p[np.arange(KT)*NT+nt]); b=bt.reshape(5120,32)
            logical=x@b
            output_face=face(logical); got[:,nt*32:(nt+1)*32]=unface(output_face)
        ref=np.frombuffer(load(f'oracle-packed-r{rows}.f32'),'<f4').reshape(32,2304)
        stq=np.frombuffer(load(f'oracle-stq-r{rows}.f32'),'<f4').reshape(32,2304)
        require(np.all(np.isfinite(got)) and np.all(got[rows:]==0) and np.all(ref[rows:]==0) and np.all(stq[rows:]==0),'nonfinite or nonzero padding')
        m=metrics(got[:rows],ref[:rows]); require(m['relative_l2']<1e-5 and m['max_abs']<1e-4,'CPU tiled mismatch')
        bad=got.copy(); bad[0,0]+=1
        require(metrics(bad[:rows],ref[:rows])['max_abs']>1e-4,'output corruption undetected')
        results[str(rows)]={'offline_vs_packed':m,'packed_vs_stq':metrics(ref[:rows],stq[:rows])}
        # Address and output-order faults must actually change numerical output.
        swapped=got.copy(); swapped[:,:32],swapped[:,32:64]=got[:,32:64],got[:,:32]
        require(not np.allclose(swapped[:rows],ref[:rows],rtol=1e-5,atol=1e-4),'slot swap undetected')
        wrong=decode(p[np.arange(KT)*NT+1]).reshape(5120,32)
        require(not np.allclose(x[:rows]@wrong,ref[:rows,:32],rtol=1e-5,atol=1e-4),'B column address fault undetected')
    print(json.dumps({'grid':[8,9],'negative_cases':'passed','rows':results},indent=2))
if __name__=='__main__': main()
