"""T137: fixed-coordinate, offline comparison gate; no basis fitting."""
from pathlib import Path
import sys, json, math
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'probes/iq_factor_pack'))
from pack import factors, reconstruct, sha, require

F=ROOT/'.scratch/T133'
I=ROOT/'.scratch/T106'
MAP={'gate':'w1','up':'w3','down':'w2'}


def checked(path, digest):
    raw=path.read_bytes()
    require(sha(raw)==digest, 'digest: '+path.name)
    return raw


def scalar(c, e):
    # E2M1 subnormal vs normal; preserve both zero signs.
    require(0<=c<16 and 0<=e<255,'invalid field')
    a=(c>>1)&3
    significand=(c&1)+(2 if a else 0)
    return math.ldexp((-1.0 if c&8 else 1.0)*significand,max(1,a)-2+e-127)


def decode(b, s):
    require(not (s==255).any(),'NaN scale')
    c=np.stack((b&15,b>>4),axis=-1).reshape(len(b),-1,32)
    mag=np.array([0,.5,1,1.5,2,3,4,6],dtype=np.float32)[c&7]
    v=np.ldexp(np.where(c<8,mag,-mag),s.astype('i2')[:,:,None]-127)
    return v.reshape(len(b),-1)


def matrices(role):
    receipts=checked(F/'ranges.jsonl','2951973f9fee149c5d7db2499535383fa12fd535f2254dfaabec20be43453efd')
    dig={t['done']:t['sha256'] for t in map(json.loads,receipts.splitlines()) if 'done' in t}
    meta=json.loads(checked(I/'manifest.json','da6bdf9f05d973edf02990fe9377601b178a82b8d93d12c0d7fa4ae9a43f69fa'))['roles'][role]
    k,n=meta['shape_kn']
    iq=reconstruct(*factors((I/(role+'.bfp2')).read_bytes(),(I/(role+'.meta')).read_bytes(),k,n))
    require(sha(iq.tobytes())==meta['fp32_kn_sha256'],'IQ reconstruction')
    def get(suffix):
        name=MAP[role]+'.'+suffix
        return np.frombuffer(checked(F/name,dig[name]),'u1').reshape(n,-1)
    b,s=get('weight'),get('scale')
    require(b.shape==(n,k//2) and s.shape==(n,k//32),'FP4 shape')
    w=decode(b,s)
    # Independent scalar definition for all byte values and observed exponents.
    for e in np.unique(s):
        raw=np.arange(256,dtype='u1')[None,:]
        a=decode(raw,np.full((1,16),e,'u1'))
        ref=np.array([scalar(c,int(e)) for x in range(256) for c in (x%16,x//16)],'f4')
        require(a.tobytes()==ref.tobytes(),'scalar disagreement')
    for j in (0,1,30,31,32,33,k-2,k-1):
        ref=np.array([scalar((int(x)>>(4*(j%2)))&15,int(e)) for x,e in zip(b[:,j//2],s[:,j//32])],'f4')
        require(w[:,j].tobytes()==ref.tobytes(),'boundary disagreement')
    return w.T.copy(),iq


def dot(a,b,axis=None):
    return np.sum(a*b,axis=axis,dtype='f8')


def cosine(a,b,axis=None):
    return dot(a,b,axis)/np.sqrt(dot(a,a,axis)*dot(b,b,axis))


def screen(w,q,swap):
    rng=np.random.default_rng(137)
    x=rng.standard_normal((64,len(w)),dtype=np.float32)
    score={'cos':cosine(w,q),'norm_ratio':np.sqrt(dot(q,q)/dot(w,w)),
           'l2':np.sqrt(dot(w-q,w-q)/dot(w,w)), 'projected':cosine(x@w,x@q),
           'impulses':cosine(w[::31],q[::31])}
    for axis,name in enumerate(('output','input')):
        score[name+'_p05']=np.quantile(cosine(w,q,axis),.05)
    negatives={'shuffle_K':cosine(w,q[rng.permutation(len(q))]),
               'shuffle_N':cosine(w,q[:,rng.permutation(q.shape[1])]),
               'nibble_flip':cosine(w,q[np.arange(len(q))^1])}
    if swap is not None: negatives['gate_up_swap']=cosine(w,swap)
    ok=(min(score['cos'],score['projected'],score['impulses'])>.60 and
        min(score['input_p05'],score['output_p05'])>.40 and .60<score['norm_ratio']<1.4 and
        max(map(abs,negatives.values()))<.20)
    return dict(**score,controls=negatives,passes=bool(ok))


if __name__=='__main__':
    pairs={r:matrices(r) for r in MAP}
    other={'up':'gate','gate':'up'}
    result={r:screen(*pairs[r],pairs[other[r]][1] if r in other else None) for r in MAP}
    print(json.dumps(result,indent=2,allow_nan=False))
    if not all(t['passes'] for t in result.values()): sys.exit('STOP: coordinate evidence insufficient')
