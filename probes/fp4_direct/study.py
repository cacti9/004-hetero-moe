"""T138. Private T133 and T106 fixtures only; no array or tensor export."""
import ctypes as ct
import json
import os
from pathlib import Path
import stat
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'probes'/p) for p in ('iq_source','ista_qb2','full_expert')]
import alignment as al
import run as q
import oracle as t030

WIDTHS = (2,4,8)
RMS = (.25,1.,4.)
fn = ct.CDLL(str(ROOT/'.scratch/T138/host.so')).quant
fn.argtypes = [ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_void_p,ct.c_void_p]
fn.restype = None


def need(x):
    if not x: raise ValueError('validation failed')


def private():
    for directory,names in [(al.F,['ranges.jsonl']+[r+s for r in al.MAP.values() for s in ('.weight','.scale')]),
                            (al.I,['manifest.json']+[r+s for r in al.MAP for s in ('.bfp2','.meta')])]:
        ds = directory.lstat()
        need(stat.S_ISDIR(ds.st_mode) and ds.st_uid==os.geteuid() and stat.S_IMODE(ds.st_mode)==0o700)
        for name in names:
            st = (directory/name).lstat()
            need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600)


def source(role):
    f,i = al.matrices(role) # pinned receipts and reconstruction digest; T137 scalar boundary checks
    k,n = f.shape
    need(i.shape==f.shape==((2304,5120) if role=='down' else (5120,2304)))
    # All lanes, independent signed integer half-units instead of the lookup table.
    ledger = al.checked(al.F/'ranges.jsonl','2951973f9fee149c5d7db2499535383fa12fd535f2254dfaabec20be43453efd')
    hashes = {r['done']:r['sha256'] for r in map(json.loads,ledger.splitlines()) if 'done' in r}
    def raw(s):
        name = al.MAP[role]+s
        return np.frombuffer(al.checked(al.F/name,hashes[name]),'u1').reshape(n,-1)
    packed = raw('.weight')
    scales = raw('.scale').T.copy().astype('i2')-127
    need(scales.min()>=-8 and scales.max()<=-4)
    for j in range(2):
        c = (packed>>(4*j))&15
        e = (c>>1)&3
        m = ((c&1)+2*(e!=0))<<np.maximum(e.astype('i2')-1,0)
        v = np.ldexp(np.where(c<8,m.astype('f'),-m.astype('f')).reshape(n,-1,16),scales.T[:,:,None]-1)
        need(np.array_equal(v.reshape(n,-1).T.view('u4'),f[j::2].view('u4')))
    return f,i,scales


def faces(a):
    k,n=a.shape
    return a.reshape(k//32,2,16,n//32,2,16).transpose(0,3,1,4,2,5).reshape(-1,64,16)


def check_pages(x,y,width,pg):
    # Independent alignment-aware real-scale model, batched in K slabs.
    n=x.shape[1]
    for first in range(0,len(x),256):
        sl=slice(first,first+256)
        v=faces(x[sl]).astype('d')
        peak=abs(v).max(-1,keepdims=True)
        exponent=np.frexp(peak)[1]-1
        exp=np.where(peak==0,0,exponent+127).astype('u1')
        unit=np.exp2(exponent)
        aligned=np.floor(abs(v)/unit*(1<<23))/(1<<23)
        mag=np.minimum(np.rint(aligned*(1<<(width-2))),(1<<(width-1))-1)
        codes=mag.astype('u1') | (((v<0)&(mag>0)).astype('u1')<<(width-1))
        grouped=codes.reshape(len(v),64,-1,8//width)
        payload=np.sum(grouped<<(np.arange(8//width,dtype='u1')*width),axis=-1,dtype='u1')
        start=first*n//1024
        actual=pg[start:start+len(v)]
        need(np.array_equal(actual[:,:64],exp[:,:,0]))
        need(np.array_equal(actual[:,64:],payload.reshape(len(v),-1)))
        ref=(np.where(v<0,-mag,mag)*unit/(1<<(width-2))).astype('f')
        ref[ref==0]=0
        need(np.array_equal(faces(y[sl]).view('u4'),ref.view('u4')))
        if width==2:
            need(np.array_equal(t030.unpack(actual,len(x[sl]),n),y[sl]))
            need(np.array_equal(t030.pack(y[sl]),actual))


def quant(x,width):
    k,n=x.shape
    need(width in WIDTHS and k%32==n%32==0 and x.dtype==np.float32 and np.isfinite(x).all())
    x=np.ascontiguousarray(x)
    y=np.empty_like(x)
    pages=np.empty((k*n//1024,64+128*width),'u1')
    fn(x.ctypes.data,k,n,width,pages.ctypes.data,y.ctypes.data)
    check_pages(x,y,width,pages)
    return y


def represent(f,y,s,width):
    # Exact grid test before any rounding. m = abs(E2M1)*2, e = E8M0-127.
    n=f.shape[1]
    mismatch=(f!=y).reshape(-1,n//16,16)
    out={}
    for start in range(0,len(f),256):
        v=abs(f[start:start+256]).reshape(-1,n//16,16)
        e=np.repeat(s[start//32:start//32+8],32,axis=0).reshape(v.shape)
        spread=e.max(2)-e.min(2)
        E=np.frexp(v.max(2,keepdims=True))[1]-1
        m=np.ldexp(v,1-e)
        need(np.isin(m,[0,1,2,3,4,6,8,12]).all())
        scaled=np.ldexp(m,e-E+width-3)
        bad=(scaled!=np.floor(scaled)) | (scaled>(1<<(width-1))-1)
        need(np.array_equal(bad,mismatch[start:start+len(v)]))
        if width==8:
            need(np.array_equal(bad,((E-e)==6)&((m==1)|(m==3))))
        for t in np.unique(spread):
            mask=spread==t
            group=out.setdefault(int(t),dict(groups=0,changed_groups=0,changed_lanes=0))
            group['groups']+=int(mask.sum())
            group['changed_groups']+=int((mask&bad.any(2)).sum())
            group['changed_lanes']+=int(bad[mask].sum())
    need(not np.signbit(y[y==0]).any())
    return dict(scale_spread=out,raw_bit_changes=int((f.view('u4')!=y.view('u4')).sum()),
                negative_zero=int(((f==0)&np.signbit(f)).sum()),numeric_changes=int(mismatch.sum()),
                new_zeros=int(((f!=0)&(y==0)).sum()))


def metrics(a,b):
    # Work in bounded batches for matrices, FP64 reductions throughout.
    aa=ab=bb=dd=0.
    for j in range(0,len(a),256):
        x,y=(t[j:j+256].astype('d') for t in (a,b))
        aa+=float(np.sum(x*x)); ab+=float(np.sum(x*y)); bb+=float(np.sum(y*y)); dd+=float(np.sum((x-y)**2))
    return dict(rel_l2=(dd/aa)**.5,cosine=ab/(aa*bb)**.5,norm_ratio=(bb/aa)**.5)


def pairs():
    yield 'F','F'
    yield 'F','I'
    for w in WIDTHS:
        yield 'F',f'F{w}'
        yield 'F',f'I{w}'
        yield 'I',f'I{w}'


def hidden(g,u,boundary):
    gc=np.minimum(g,10.)
    e=np.exp(-abs(gc))
    h=gc*np.where(gc>=0,1/(1+e),e/(1+e))*np.clip(u,-10.,10.)
    return q.bf16(h) if boundary else h


def matrix_arms(f,i):
    yield 'F',f
    yield 'I',i
    for width in WIDTHS:
        yield f'F{width}',quant(f,width)
        yield f'I{width}',quant(i,width)


def run():
    private()
    rms=np.repeat(np.array(RMS,dtype='f'),32)
    x=np.random.default_rng(54001).standard_normal((len(rms),5120),dtype='f')
    x*=(rms/np.sqrt(np.mean(x*x,axis=1)))[:,None]
    digest=q.sha(x.tobytes())
    need(digest=='0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba')
    res=dict(input_sha256=digest,weights={},representability={},outputs={})
    acts={mode:{} for mode in ('fp32','bf16')}
    for role in ('gate','up','down'):
        f,i,s=source(role)
        res['weights'][role]={}
        res['representability'][role]={}
        for name,v in matrix_arms(f,i):
            if name.startswith('F') and len(name)==2:
                res['representability'][role][name]=represent(f,v,s,int(name[1]))
            for base,target in pairs():
                if name==target:
                    res['weights'][role][name+'_vs_'+base]=metrics(f if base=='F' else i,v)
            w=v.T.copy() # T054 row-contiguous [N,K]
            for mode,store in acts.items():
                b=mode=='bf16'
                val=store.setdefault(name,{})
                if role!='down':
                    val[role]=(q.bf16(x) if b else x)@w.T
                    if role=='up': val['hidden']=hidden(val['gate'],val['up'],b)
                else:
                    val['expert']=q.down_proj(w,val['hidden'],b)
                    val['down_F_hidden']=q.down_proj(w,store['F']['hidden'],b)
                    if name.startswith('I'):
                        val['down_I_hidden']=q.down_proj(w,store['I']['hidden'],b)
                    if name=='F': need(np.array_equal(val['expert'],val['down_F_hidden']))
            del w,v
        del f,i,s
    for mode,store in acts.items():
        by_rms=res['outputs'][mode]={}
        for j,r in enumerate(RMS):
            sl=slice(j*32,j*32+32)
            runs=by_rms[str(r)]={}
            for ref,name in pairs():
                a,b=store[ref],store[name]
                item={k:metrics(a[k][sl],b[k][sl]) for k in a}
                item.update(gate_clipped=int((b['gate'][sl]>10).sum()),up_clipped=int((abs(b['up'][sl])>10).sum()),
                            lanes=32*2304)
                runs[name+'_vs_'+ref]=item
    return res


def test():
    rng=np.random.default_rng(138)
    s=rng.integers(-8,-3,size=(2,96),dtype='i2')
    x=np.ldexp(rng.choice(np.array([0.,.5,1.,1.5,2.,3.,4.,6.],'f'),size=(64,96)),np.repeat(s,32,axis=0))
    x[:,1::2]*=-1
    s[0,0:4]=[-4,-8,-8,-8]
    x[:32,:4]=[.25,-.5/256,1.5/256,-1/256]
    for width in WIDTHS:
        y=quant(x,width)
        represent(x,y,s,width)
        need(not np.array_equal(y,quant(x.T,width).T))
        if width==8: need(y[0,1]==0 and y[0,2]==2/256 and y[0,3]==-1/256)


if __name__=='__main__':
    test()
    if sys.argv[1:]==['test']:
        print('PASS: three host encoders, byte and value oracles, scale spread, transpose and BFP8 ties')
    elif sys.argv[1:]==['real']:
        try:
            np.seterr(invalid='raise',divide='raise',over='raise')
            print(json.dumps(run(),indent=2,allow_nan=False))
        except Exception:
            raise SystemExit('Rejected: verification or computation failed') from None
    else:
        raise SystemExit('usage: offline.sh test | real')
