"""Fixed L0 E0 arithmetic; print aggregate diagnostics only. No private artifacts."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'probes'/d) for d in ('fp4_direct','ista_capture')]
import decode
import study as t
from study import q,need


def sha(a):
    return hashlib.sha256(a).hexdigest()


def anchors():
    rows=decode.load(ROOT/'.scratch/T097/on/capture'/decode.NAME)
    first=[r for r in rows if r.layer==0]
    need(len(first)==decode.WINDOWS==12)
    return np.array([r.x for r in first],dtype='f'),sum(0 in r.ids for r in first)


def physical(a):
    k,n=a.shape
    return a.reshape(k//32,2,16,n//32,2,16).transpose(0,3,1,4,2,5).reshape(-1,64,16)


def stock(x,width,pin=None):
    # T138 pinned host library, packed from F. Recheck exact pages/values.
    x=np.ascontiguousarray(x)
    k,n=x.shape
    need(x.dtype==np.float32 and x.size==11796480 and width in (4,8))
    pg=np.empty((11520,64+128*width),'u1')
    out=np.empty_like(x)
    t.fn(x.ctypes.data,k,n,width,pg.ctypes.data,out.ctypes.data)
    t.check_pages(x,out,width,pg)
    if width==4:
        need(sha(pg)==pin)
    else:
        # T138 had no F8 digest. Independently construct canonical pages from
        # the exactly representable values, not the library's header or codes.
        v=physical(x)
        peak=abs(v).max(axis=2)
        need(np.all(peak>0))
        e=np.floor(np.log2(peak)).astype('i2')
        signed=np.ldexp(v,6-e[:,:,None])
        need(np.array_equal(signed,np.rint(signed)) and abs(signed).max()<=127)
        codes=abs(signed).astype('u1')+128*(v<0).astype('u1')
        expected=np.concatenate(((e+127).astype('u1'),codes.reshape(11520,-1)),axis=1)
        need(sha(pg)==sha(expected) and np.array_equal(out,x))
    return out.T.copy()


def mse(x,pin):
    # Fixed T142 KN no-gain rule only. No activation-dependent choice or gain search.
    groups=physical(x)
    a=abs(groups)
    e=np.frexp(a.max(2))[1]-1
    best=np.full(e.shape,np.inf)
    chosen=np.empty(e.shape,'i2')
    for shift in (-2,-1,0,1):
        scale=np.exp2((e+shift-2).astype('f'))[:,:,None]
        err=np.square(a-np.minimum(np.rint(a/scale),7)*scale,dtype='d').sum(2)
        take=err<best
        chosen[take]=(e+shift)[take]
        best[take]=err[take]
    step=np.exp2(chosen.astype('f')-2)[:,:,None]
    mag=np.minimum(np.rint(a/step),7).astype('u1')
    code=mag+8*((groups<0)&(mag>0)).astype('u1')
    pg=np.concatenate(((chosen+127).astype('u1'),(code[:,:,::2]+16*code[:,:,1::2]).reshape(11520,-1)),1)
    need(sha(pg)==pin)
    # Decode the verified nibbles and undo physical faces to logical N x K.
    c=np.stack((pg[:,64:]&15,pg[:,64:]>>4),axis=-1).reshape(-1,64,16)
    need(not np.any(c==8))
    w=np.where(c<8,1.,-1.).astype('f')*(c&7)*np.exp2(pg[:,:64].astype('f')-129)[:,:,None]
    k,n=x.shape
    return w.reshape(k//32,n//32,2,2,16,16).transpose(1,3,5,0,2,4).reshape(n,k)


def load():
    t.private()
    raw=(ROOT/'.scratch/T142/results.json').read_bytes()
    need(sha(raw)=='7cf902dc882f0b8919b1cff8a2fa57046fe86095f824e02c710a994e348adc4f')
    pins=json.loads(raw)['results']
    weights={name:{} for name in ('F','I','F8','F4','MSE')}
    for role in ('gate','up','down'):
        f,i,_=t.source(role)
        weights['F'][role]=f.T.copy()
        weights['I'][role]=i.T.copy()
        weights['F8'][role]=stock(f,8)
        weights['F4'][role]=stock(f,4,pins['KN-stock'][role]['sha256'])
        weights['MSE'][role]=mse(f,pins['KN-mse'][role]['sha256'])
    return weights,pins


def stat(y,p):
    # Pooled and per-row relative error; no individual samples reported.
    m=t.metrics(y,p)
    err=np.linalg.norm(p.astype('d')-y,axis=1)/np.linalg.norm(y.astype('d'),axis=1)
    return [round(m['rel_l2']*100,6),round(m['cosine'],8),round(m['norm_ratio'],7),
            round(float(np.median(err))*100,6),round(float(np.percentile(err,95))*100,6)]


def describe(x):
    z=x.astype('d')
    norm=np.linalg.norm(z,axis=1,keepdims=True)
    u=z/norm
    return dict(n=len(u),rms=round(float(np.sqrt(np.mean(z*z))),5),
                mean_pair_cos=round(float((u@u.T)[np.triu_indices(len(u),1)].mean()),5),
                median_peak_energy_pct=round(float(np.median((u*u).max(1)))*100,5))


def run():
    weights,pins=load() # page verification precedes private evaluation
    synth=np.random.default_rng(54001).standard_normal((96,5120),dtype='f')
    synth*=(np.repeat(np.array(t.RMS,dtype='f'),32)/np.sqrt(np.mean(synth*synth,axis=1)))[:,None]
    need(sha(synth)=='0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba')
    x,selected=anchors()
    result={'selected':selected,'forced':len(x),'anchors':describe(x),'synthetic_unit':describe(synth[32:64])}
    for b in (False,True):
        mode=result['bf16' if b else 'fp32']={}
        for kind,inputs in (('synthetic',synth),('forced',x)):
            arms={key:q.expert(w,inputs,10.,b) for key,w in weights.items()}
            need(all(np.array_equal(y,z) for y,z in zip(arms['F'],arms['F8'])))
            if not b and kind=='synthetic':
                # T142 used one GEMM; confirm the original benchmark before comparing TP4.
                for name,tag in (('F4','KN-stock'),('MSE','KN-mse')):
                    for j,r in enumerate(('.25','1','4')):
                        sel=slice(32*j,32*j+32)
                        f,y=[(arms[key][2]@weights[key]['down'].T)[sel] for key in ('F',name)]
                        need(abs(t.metrics(f,y)['rel_l2']-pins[tag]['rms'][r]['expert']['rel'])<1e-6)
            cuts=[('forced',slice(None))] if kind=='forced' else [(r,slice(32*j,32*j+32)) for j,r in enumerate(('.25','1','4'))]
            for key,sl in cuts:
                rec=mode[key]={}
                rec['clip_pct']={k:[round(100*float(np.mean(v[0][sl]>10)),5),round(100*float(np.mean(abs(v[1][sl])>10)),5)] for k,v in arms.items()}
                for base in ('F','I'):
                    scores=rec['vs_'+base]={}
                    ref=arms[base]
                    for name,val in arms.items():
                        if name==base: continue
                        metrics={'expert':stat(ref[3][sl],val[3][sl])}
                        if not b and key in ('forced','1'):
                            d=q.down_proj(weights[name]['down'],ref[2],b)
                            metrics['isolated_pct']=[stat(r[sl],v[sl])[0] for r,v in zip(ref,(*val[:3],d))]
                        scores[name]=metrics
    return result


if __name__=='__main__':
    try:
        np.seterr(over='raise',divide='raise',invalid='raise')
        result=run()
        # Fixed aggregate summaries only. No files, per-row data or identifiers.
        print({k:v for k,v in result.items() if k not in ('bf16','fp32')})
        for mode in ('fp32','bf16'):
            for key,stats in result[mode].items():
                print(mode,key,'clamp %',stats['clip_pct'])
                for base in ('vs_F','vs_I'):
                    for name,metrics in stats[base].items():
                        print(mode,key,base,name,*metrics['expert'],metrics.get('isolated_pct',''))
    except Exception:
        raise SystemExit('Rejected: private fixture or replay validation failed') from None
