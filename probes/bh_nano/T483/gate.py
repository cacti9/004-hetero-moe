import numpy as np, ctypes as ct, os, struct, hashlib, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
source=Path('/home/thebe/ResourceVol/basalt-daily/models/Mistral-5-Nano-Preview-MXFP4.basalt')
fd=os.open(source,os.O_RDONLY)
magic,v,count,size=struct.unpack('<8sIIQ',os.pread(fd,24,0))
assert (magic,v,count,size)==(b'BASALTMF',2,8,59214119810) and os.fstat(fd).st_size==size
entries={}
for i in range(count):
    name,off,n,h=struct.unpack('<64sQQ32s16x',os.pread(fd,128,64+128*i))
    assert off+n<=size
    entries[name.rstrip(b'\0').decode()]=(off,n,h.hex())
def section(name):
    off,n,h=entries[name]; data=os.pread(fd,n,off)
    assert hashlib.sha256(data).hexdigest()==h
    return data
layout=section('experts.layout').decode(); print(layout.splitlines()[0])
assert [list(map(int,r.split())) for r in layout.splitlines()[1:]]==[[i,39,39,i*512*3342336,3342336] for i in range(29)]
assert entries['experts'][1]==29*512*3342336
meta=json.loads(section('meta')); kv=meta['gguf_kv']; print(meta['name'],entries['experts'])
assert [kv['mistral5.expert_'+k] for k in ('count','used_count','latent_length','feed_forward_length','layer_count')]==[512,10,768,4096,28]
def tensor(key):
    t=meta['tensors']['blk.5.moe_'+key]; base,n,_=entries['gguf']; assert t['offset']+t['bytes']<=n
    raw=os.pread(fd,t['bytes'],base+t['offset'])
    if t['type']=='BF16': a=(np.frombuffer(raw,'<u2').astype('<u4')<<16).view('<f4')
    else:
        assert t['type']=='F32'; a=np.frombuffer(raw,'<f4')
    return a.reshape(t['shape'][::-1])
convert=ct.CDLL('./codec.so').convert; convert.argtypes=[ct.c_void_p]*4; convert.restype=None

def pack(e,mx=None,b=None):
    src=os.pread(fd,3342336,entries['experts'][0]+3342336*e); assert len(src)==3342336
    slot=np.empty(8*442368,np.uint8)
    convert(src,slot.ctypes.data,None if mx is None else mx.ctypes.data,None if b is None else b.ctypes.data)
    return slot

def act(x):return np.maximum(0,16*np.tanh(x/16))**2
def bf(x):
    u=x.view('u4'); return ((u+32767+((u>>16)&1))&0xffff0000).view('f4')

def gate():
    N=64; rng=np.random.default_rng(483001)
    a=rng.standard_normal((N,3072),dtype='f4'); a[32:48]=np.sign(a[32:48]); a[48:]=rng.standard_t(4,(16,3072)).astype('f4')
    a=a/np.sqrt((a*a).mean(1,keepdims=True)+1e-6)*tensor('norm')
    logits=a@tensor('router').T; scores=1/(1+np.exp(-logits)); rank=scores+tensor('router_bias')
    ids=np.argsort(-rank,axis=1,kind='stable')[:,:10]; w=np.take_along_axis(scores,ids,1); w=w/w.sum(1,keepdims=True)*np.float32(kv['mistral5.expert_weights_scale'])
    x=a@tensor('lat_down').T
    print('scale',w.sum(1).mean(),'latent RMS',np.sqrt(np.mean(x*x)),'unique',np.unique(ids).size)
    edges=np.zeros((4,768),'f4'); edges[1,0]=1; edges[2,-1]=-1; edges[3,::2]=128; edges[3,1::2]=-128
    x=np.vstack((x,edges)); ids=np.vstack((ids,np.tile([0,1,2,3,4,507,508,509,510,511],(4,1)))); w=np.vstack((w,np.full((4,10),kv['mistral5.expert_weights_scale']/10,'f4')))
    assert np.array_equal(act(np.array([-1e5,-1,0,1e5],'f4')),[0,0,0,256])
    out=np.empty((3,len(x),10,768),'f4'); out.fill(np.nan)
    def run(e):
        i,j=np.where(ids==e); mx=np.empty((2,768*4096),'f4'); b=np.empty_like(mx); pack(int(e),mx,b)
        for method,m in enumerate([mx,b,b]):
            u=x[i]; u=bf(u) if method==2 else u
            z=u@m[0].reshape(4096,768).T; assert np.isfinite(z).all(); h=act(z)
            if method==2: h=bf(h)
            out[method,i,j]=h@m[1].reshape(768,4096).T
    with ThreadPoolExecutor(5) as pool: list(pool.map(run,np.unique(ids)))
    y=(out*w[None,:,:,None]).sum(2); assert np.isfinite(y).all() and not y[:,N].any()
    print('edge output norms (MX/BFP/BFP+BF16)',np.linalg.norm(y[:,N:],axis=2))
    ref=y[0,:N].astype('f8'); norm=lambda m:np.linalg.norm(m,axis=1)
    passed=False
    for method,name in [(1,'gsq'),(2,'gsq_bf16')]:
        pred=y[method,:N].astype('f8'); rel=norm(pred-ref)/norm(ref); cos=(pred*ref).sum(1)/(norm(pred)*norm(ref)); assert np.isfinite(rel+cos).all()
        np.savetxt(name+'.csv',np.c_[rel,cos,ids[:N]],delimiter=',',fmt=['%.10g']*2+['%d']*10,header='relL2,cosine,top10 ids')
        print(name,'min/median/p95/max relL2',np.percentile(rel,[0,50,95,100]),'cos',np.percentile(cos,[0,50,95,100]),'joint passing rows',np.sum((rel<=.1)&(cos>=.99)))
        if method==1:passed=np.median(rel)<=.1 and np.median(cos)>=.99
    print('PASS' if passed else 'FAIL'); return passed
if __name__=='__main__': raise SystemExit(0 if gate() else 1)
