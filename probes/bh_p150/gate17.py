"""T429 pre-specified held-out full-row output error. Never modifies serving assets."""
from pathlib import Path
import hashlib,json,os,sys,time
import numpy as np
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import bank14 as b, hessian17 as g, stripe16 as disk
from bank14 import need,stamp,sha,DEST,mx
stage=b.S/'T429';capture=stage/'capture.json';bank=DEST/'mxfp4_hot'
CAPTURE='e606da66de8b50d9ee159d1a88a9678bc2b98d29a194a6e3fde3dd080e97b7b3'
MATH='d589c5b30f268972876940bec049af4f7a7308256fc22941f186df4331dd6438'
LAYERS=(0,10,19,20,30,39);RANKS=(17,54,91);DAMP=.01
CASES=('S0','C13','R23','I43','L33','L8');K=5120;F=2304
levels=np.array([0,.5,1,1.5,2,3,4,6,-0.,-.5,-1,-1.5,-2,-3,-4,-6],np.float32)

def unpack(raw,k):
    z=np.frombuffer(raw,np.uint8).reshape(-1,17)
    need(len(z)==K*F//32 and z[:,0].max()<255,'MX blocks')
    code=np.concatenate([z[:,1:]&15,z[:,1:]>>4],axis=1)
    w=np.ldexp(levels[code],z[:,:1].astype(np.int32)-127).reshape(-1,k)
    need(w.dtype==np.float32 and np.isfinite(w).all(),'weights');return w

def bf16(x):
    need(x.dtype==np.float32 and np.isfinite(x).all(),'activation values')
    v=x.view(np.uint32);return ((v+0x7fff+((v>>16)&1))&np.uint32(0xffff0000)).view(np.float32)

def hidden(x,a,b):
    gate=np.minimum(x@a.T,10);up=np.clip(x@b.T,-10,10)
    return bf16((gate/(1+np.exp(-gate)))*up)

def sample(w,packed):
    # Eight equally spaced 16-row groups including the first and last.
    nr,k=w.shape;ids=np.linspace(0,nr//16-1,8,dtype=int);stride=k*9
    ref=b''.join(packed[i*stride:(i+1)*stride] for i in ids)
    return w.reshape(-1,16,k)[ids].reshape(-1,k),ref

def one(w,packed,u,test):
    w,ref=sample(w,packed);q0,p0=g.quantize(w);need(p0==ref,'installed BFP4 mismatch')
    q1,p1=g.quantize(w,u);need(len(p1)==len(ref) and np.isfinite(q1).all(),'candidate format')
    def errors(x):
        def sse(e):return float(np.sum((x@e.T).astype(np.float64)**2))
        e=[sse(q-w) for q in (q0,q1)];need(min(e)>0 and np.isfinite(e).all(),'invalid error');return e
    return dict(base=hashlib.sha256(ref).hexdigest(),candidate=hashlib.sha256(p1).hexdigest(),sse={n:errors(x) for n,x in test.items()})

def data(meta,l,name):
    xs=[]
    for n,r in sorted(meta['files'].items()):
        if r['layer']==l and r['case']==name:
            p=stage/'rows'/n;before=stamp(p);need(sha(p)==r['sha'],'row hash')
            xs.append(np.fromfile(p,dtype='<f4').reshape(r['rows'],K));need(stamp(p)==before,'row drift')
    need(xs,'capture missing');return bf16(np.concatenate(xs))

def totals(rows):
    def group(records,names=CASES):
        a,c=np.sum([r['sse'][n] for r in records for n in names],axis=0);return dict(base=float(a),candidate=float(c),gain=float(1-c/a))
    result=dict(overall=group(rows),layers={l:group([r for r in rows if r['layer']==l]) for l in LAYERS},matrices={m:group([r for r in rows if r['matrix']==m]) for m in ('gate','up','down')},prompts={n:group(rows,[n]) for n in CASES})
    # Stability gate: no aggregate loss in either half of the network or matrix family.
    result['halves']=[group([r for r in rows if (r['layer']>=20)==which]) for which in (False,True)]
    result['proceed']=result['overall']['gain']>=.10 and min(v['gain'] for v in list(result['matrices'].values())+result['halves'])>=0
    return result

def main():
    need(CAPTURE and sha(capture)==CAPTURE and sha(here/'hessian17.py')==MATH,'capture or math pin')
    need(os.environ.get('OPENBLAS_NUM_THREADS') in ('2','4','6'),'bounded CPU')
    meta=json.loads(capture.read_bytes());need(meta['train']==['L16'] and meta['heldout']==list(CASES) and sha(stage/'audit/complete.json')==meta['audit'],'split')
    offset,profile,ids,guard,_=b.inputs();need((bank/'ids.bin').read_bytes()==ids,'bank IDs')
    seal=b.S/'T418/bank.json';need(sha(seal)=='231a1c5c56decbad57e40a917ec3c2dbe9f478f275049cd535833ab2a88062f0','bank seal')
    before=stamp(bank/'bank.bin');need(before==json.loads(seal.read_bytes())['files']['bank.bin'],'bank stamp')
    def verify():
        guard();disk.health();need(before==stamp(bank/'bank.bin'),'bank drift')
    start=time.monotonic();scores=[]
    with mx.PARTS[0].open('rb') as f,(bank/'bank.bin').open('rb') as h:
        for l in LAYERS:
            verify();train=data(meta,l,'L16');test={k:data(meta,l,k) for k in CASES};u=g.hessian(train,DAMP)
            for rank in RANKS:
                verify();e=profile[l][rank];raw=os.pread(f.fileno(),b.SRC,offset+(l*384+e)*b.SRC)
                packed=os.pread(h.fileno(),b.DST,(l*75+rank-17)*b.DST);need(len(packed)==b.DST and len(raw)==b.SRC,'record bytes')
                w=[unpack(raw[j*b.SRC//3:(j+1)*b.SRC//3],k) for j,k in enumerate((K,K,F))]
                for j,m in enumerate(('gate','up','down')):
                    if j==2:
                        z=hidden(train,*w[:2]);v=g.hessian(z,DAMP);del z
                        inputs={k:hidden(x,*w[:2]) for k,x in test.items()}
                    else:v,inputs=u,test
                    result=one(w[j],packed[j*b.DST//3:(j+1)*b.DST//3],v,inputs)
                    scores.append(dict(layer=l,rank=rank,expert=e,matrix=m,**result))
                    del v,inputs
                print('checked',l,rank,e,round(time.monotonic()-start,2),flush=True)
            del u,train,test
    verify();need(len(scores)==54,'incomplete');summary=totals(scores)
    result=dict(meta=CAPTURE,source=mx.RECEIPT,bank=sha(seal),damp=DAMP,math=MATH,code=sha(Path(__file__)),summary=summary,scores=scores,seconds=time.monotonic()-start)
    out=stage/'gate.json'
    with out.open('x') as f:json.dump(result,f,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
    print('PASS gate receipt',sha(out),summary)

if __name__=='__main__':
    os.umask(0o077);np.seterr(over='raise',invalid='raise',divide='raise')
    if sys.argv[1:]==['--check']:
        w=np.ones((256,32),np.float32);x=bf16(w[:16]);need(np.array_equal(x,w[:16]),'bf16')
        z=sample(w,g.quantize(w)[1]);need(g.quantize(z[0])[1]==z[1],'strip order')
        fake=[dict(layer=l,matrix=m,sse={n:[100,95] for n in CASES}) for l in LAYERS for m in ('gate','up','down')]
        need(not totals(fake)['proceed'],'threshold');print('PASS synthetic gate')
    elif sys.argv[1:]==['gate']:main()
    else:raise ValueError('--check|gate')
