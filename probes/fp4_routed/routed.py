"""T156: private matched FP4 arithmetic; only aggregate results leave memory."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes'/d) for d in ('iq_source','fp4_type39','fp4_direct')]
import matched
import witness as typ
import study as direct
import numpy as np

capture=matched.a.capture
PINS=(
    '4a87092d5a22d8de5fb64ac92d3afd56b7e8c92ecfafcb7407fd32a09d04d287',
    '123ea9135df471f4fdd3b6d3fdf65c320f1fceaeefbc1ca220603709ab58e235',
    '1727e1b7e35e028023699359bfcd19ce2ad3e272dd5deadb5345dee542cf4b23')
LAYOUT=(('w1',2304,5120),('w3',2304,5120),('w2',5120,2304))


def need(ok):
    if not ok: raise ValueError('validation failed')


def read_private(path,pin,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(fd)
        typ.private(st,0o600)
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=limit)
        data=f.read(limit+1)
        need(len(data)==st.st_size and hashlib.sha256(data).hexdigest()==pin)
        return data


def configure(i,key):
    # Override T152's in-memory fixture bindings before any source access.
    d=ROOT/'.scratch/T155'/str(i)
    for directory in (d.parent,d):
        st=directory.lstat()
        need(stat.S_ISDIR(st.st_mode))
        typ.private(st,0o700)
    ledger=read_private(d/'ranges.jsonl',PINS[i],16384)
    records=list(map(json.loads,ledger.splitlines()))
    requests={r['name']:r for r in records if 'name' in r}
    hashes={r['done']:r['sha256'] for r in records if 'done' in r}
    need(len(hashes)==len(requests)==8 and set(hashes)==set(requests))
    h=read_private(d/'header',hashes['header'],1<<20)
    need(int.from_bytes(read_private(d/'length',hashes['length'],8),'little')==len(h))
    entries=json.loads(h,object_pairs_hook=matched.g.unique)
    pins={}
    for name,n,k in LAYOUT:
        for ext,dtype,width in (('weight','I8',k//2),('scale','F8_E8M0',k//32)):
            filename=name+'.'+ext
            entry=entries[('layers.%d.ffn.experts.%d.'%key)+filename]
            lo,hi=entry['data_offsets']
            req=requests[filename]
            need(entry['dtype']==dtype and entry['shape']==[n,width] and req['revision']==matched.g.REV)
            need(req['start']==lo+len(h)+8 and hi-lo==req['size']==n*width)
        pins[name]=(n,hashes[name+'.weight'],hashes[name+'.scale'])
    typ.SRC=d
    typ.PINS=pins


def mse(x):
    # T142 KN, no gain. SSE over rows of 16 outputs at fixed K; ties lower step.
    n,k=x.shape
    v=direct.faces(x.T)
    mag=abs(v)
    peak=mag.max(2)
    exp=np.frexp(peak)[1]-1
    cost=np.full(peak.shape,np.inf)
    best=np.empty_like(exp)
    for shift in (-2,-1,0,1):
        scale=np.exp2((exp+shift-2).astype('f'))[:,:,None]
        err=np.square(mag-np.minimum(np.rint(mag/scale),7)*scale,dtype='d').sum(2)
        take=err<cost
        best[take]=exp[take]+shift
        cost[take]=err[take]
    step=np.exp2(best.astype('f')-2)[:,:,None]
    code=np.minimum(7,np.rint(mag/step)).astype('u1')
    code+=8*((v<0)&(code!=0)).astype('u1')
    header=np.where(peak==0,0,best+127).astype('u1')
    need(not (code==8).any() and ((header>=3)|(peak==0)).all() and header.max()<=254)
    payload=code[:,:,::2]+16*code[:,:,1::2]
    recovered=np.stack((payload&15,payload>>4),axis=-1).reshape(-1,64,16)
    signed=np.array([0,1,2,3,4,5,6,7,0,-1,-2,-3,-4,-5,-6,-7],dtype='f')[recovered]
    w=np.ldexp(signed,header.astype('i2')[:,:,None]-129)
    need(np.array_equal(np.square(w-v,dtype='d').sum(2),cost))
    # Independent all-exponent search on a fixed subset per matrix.
    idx=np.linspace(0,peak.size-1,64,dtype=int)
    sample=mag.reshape(-1,16)[idx].astype('d')
    levels=np.exp2(np.arange(-124,128)[:,None]-2.)*np.arange(8)
    opt=np.square(sample[:,None,:,None]-levels[None,:,None,:]).min(3).sum(2).min(1)
    need(np.array_equal(opt,cost.ravel()[idx]))
    return w.reshape(k//32,n//32,2,2,16,16).transpose(1,3,5,0,2,4).reshape(n,k)


def predict(x):
    changes=0
    groups=0
    checked={}
    pre={}
    qx=typ.q8(x)
    for name,n,k in LAYOUT:
        # T152 verifies digest, permissions, sizes, roundtrip, FP32 decode and faults.
        src=typ.witness(name,checked)
        f=src[0]
        need(f.shape==(n,k) and np.isfinite(f).all())
        b8=direct.quant(f.T,8).T.copy()
        changes+=int((b8!=f).sum())
        groups+=int(np.any((b8!=f).T.reshape(-1,16),axis=1).sum())
        opt=mse(f)
        if name!='w2':
            pre[name]={'F':x@f.T,'F8':x@b8.T,'MSE':x@opt.T,'Q8':typ.dot(src,qx)}
        else:
            h={m:typ.hidden(pre['w1'][m],pre['w3'][m]) for m in pre['w1']}
            y={'F':h['F']@f.T,'F8':h['F8']@b8.T,'MSE':h['MSE']@opt.T,'Q8':typ.dot(src,typ.q8(h['Q8']))}
            need(all(np.isfinite(t).all() for t in y.values()))
            if not changes: need(np.array_equal(y['F'],y['F8']))
        del f,src,b8,opt
    return y,changes,groups


def routed(rows,slots,pred):
    s=np.zeros((len(rows),capture.N),'f')
    for k in range(capture.K):
        term=np.stack([pred[i] if slots[i]==k else r.y[k] for i,r in enumerate(rows)])
        s+=term*np.array([r.weights[k] for r in rows],dtype='f')[:,None]
    return s


def metrics(ref,y):
    x=ref.astype('d')
    z=y.astype('d')
    norm=np.linalg.norm
    need((norm(x,axis=1)>0).all() and (norm(z,axis=1)>0).all())
    e=100*norm(z-x,axis=1)/norm(x,axis=1)
    return dict(pooled_pct=100*norm(z-x)/norm(x),p50_pct=float(np.median(e)),p95_pct=float(np.percentile(e,95)),
                pooled_cos=float(np.sum(x*z)/(norm(x)*norm(z))),pooled_ratio=norm(z)/norm(x))


def main():
    keys=matched.keys()
    rows=capture.load(ROOT/'.scratch/T097/on/capture'/capture.NAME)
    affected=[]
    slots=[]
    outputs={}
    changed=groups=0
    for i,key in enumerate(keys):
        configure(i,key)
        batch=[(r,j) for r in rows for j,e in enumerate(r.ids) if (r.layer,e)==key]
        need(len(batch)>0 and all((r.gpu_mask>>j)&1 for r,j in batch))
        affected.extend(r for r,j in batch)
        slots.extend(j for r,j in batch)
        pred,m,g=predict(np.array([r.x for r,j in batch],dtype='f'))
        changed+=m
        groups+=g
        for name,v in pred.items(): outputs.setdefault(name,[]).append(v)
    need(len(affected)==len(set((r.window,r.layer) for r in affected))==25)
    expert={k:np.concatenate(v) for k,v in outputs.items()}
    expert['stock']=np.array([r.y[k] for r,k in zip(affected,slots)],dtype='f')
    sums={name:routed(affected,slots,y) for name,y in expert.items()}
    # Check the direct recomputation against a separate one-delta formula.
    weights=np.array([r.weights[j] for r,j in zip(affected,slots)],dtype='d')
    for name,y in expert.items():
        alt=sums['stock']+weights[:,None]*(y.astype('d')-expert['stock'])
        need(np.linalg.norm(alt-sums[name])<1e-6*np.linalg.norm(sums[name]))
    result=dict(anchors=len(affected),experts=len(keys),matched_mass=float(weights.sum()),
                f8_numeric_changed=changed,f8_changed_face_rows=groups)
    for tag,data in (('expert',expert),('sum',sums)):
        result[tag]={ref:{k:metrics(data[ref],y) for k,y in data.items() if k!=ref}
                     for ref in ('F','stock')}
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    try:
        np.seterr(divide='raise',invalid='raise',over='raise')
        main()
    except Exception:
        raise SystemExit('Rejected: private validation or arithmetic failed') from None
