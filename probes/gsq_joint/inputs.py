"""Verified T097/T197 inputs, T206 plane pins. Never export rows or IDs."""
import os, sys, stat, json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'probes'/d) for d in ('ista_capture','fp4_layer_stream')]
import decode, real
from real import need, sha


def load():
    source = ROOT/'.scratch/T097/on/capture'/decode.NAME
    raw = decode._read(source)
    need(sha(raw) == 'ab1fe1346300d89986eecbf4528df02d61733442f29cfaf5b701cdccfe1de141','capture changed')
    return [r for r in decode._parse(raw) if r.layer == 0]


def planes(ids):
    receipt = ROOT/'.scratch/T206/stream.json'
    for d in (real.SRC,receipt.parent):
        st=d.lstat(); need(d.resolve()==d and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,'directory')
    for f,size in ((receipt,347668),(real.RAW,7415462408)):
        st=f.lstat(); need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600 and st.st_size==size,'file')
    data=receipt.read_bytes(); need(sha(data)=='6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15','stream receipt')
    pins=json.loads(data); need(pins['shard_sha256']==real.SHA,'shard')
    with os.fdopen(os.open(real.RAW,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as fd:
        src=real.Discard(fd.fileno())
        for i in ids:
            mats=[]
            for j,role in enumerate(('w1','w3','w2')):
                p=pins['planes'][3*i+j]; need((p['id'],p['role'])==(i,role),'mapping')
                n,k=(5120,2304) if j==2 else (2304,5120)
                prefix=f'layers.0.ffn.experts.{i}.{role}.'
                w=src.read(prefix+'weight','I8',[n,k//2]); s=src.read(prefix+'scale','F8_E8M0',[n,k//32])
                need((sha(w),sha(s))==(p['weight'],p['scale']),'field')
                mats.append((w,s,n,k))
            yield mats


def fp4(plane,n,k):
    w,s,N,K=plane
    need(0<n<=N and 0<k<=K and k%32==0,'tile')
    a=np.frombuffer(w,'u1').reshape(N,K//2)[:n,:k//2]
    c=np.stack((a%16,a>>4),axis=-1).reshape(n,k//32,32)
    e=np.frombuffer(s,'u1').reshape(N,K//32)[:n,:k//32].astype('i2')
    mag=np.array([0,.5,1,1.5,2,3,4,6],dtype='f')
    v=np.ldexp(np.where(c>=8,-mag[c%8],mag[c%8]),e[:,:,None]-127)
    need(np.isfinite(v).all() and np.all(e<255),'float')
    # Invert the sign-magnitude nibble decode including negative zero.
    t=np.ldexp(np.abs(v),127-e[:,:,None]); idx=np.searchsorted(mag,t)
    need(np.all(idx<8) and np.array_equal(mag[idx],t) and np.array_equal(c,idx+8*np.signbit(v)),'inverse')
    return v.reshape(n,k)


def tiles():
    rows=load(); fit=sorted({i for r in rows[:8] for i in r.ids})
    ids=fit+sorted({i for r in rows[8:] for i in r.ids}-set(fit))
    x=np.stack([np.frombuffer(r.x,'<f4') for r in rows]); need(x.shape==(12,5120),'input')
    z=np.zeros((12,len(ids),32)); w=np.empty((len(ids),32,32))
    for j,(gate,up,down) in enumerate(planes(ids)):
        r=np.array([dict(zip(row.ids,row.weights))[ids[j]] if ids[j] in row.ids else 0 for row in rows])
        g=np.minimum(x@fp4(gate,32,5120).T,10.); u=np.clip(x@fp4(up,32,5120).T,-10.,10.)
        z[:,j,:]=r[:,None]*((g/(1+np.exp(-g)))*u)
        w[j]=fp4(down,32,32).T
    need(np.isfinite(z).all() and not z[:8,len(fit):].any() and (np.any(z,axis=-1).sum(1)==6).all(),'gating')
    return z,w,len(fit)
