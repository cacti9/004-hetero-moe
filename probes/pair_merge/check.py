"""Single-threaded synthetic pair visit. No TT runtime."""
import ctypes as ct
from pathlib import Path
import numpy as np

lib = ct.CDLL(str(Path(__file__).resolve().parents[2]/'.scratch/T122/test.so'))
lib.merge.argtypes = [ct.c_void_p]*4
lib.merge.restype = lib.arithmetic.restype = None
D, H = 5120, 2304
rng = np.random.default_rng(122)


def bf(x):
    assert x.dtype == np.float32 and np.isfinite(x).all()
    u = x.view('u4')
    return ((u+32767+((u>>16)&1))>>16).astype('u2')


def widen(x):
    return (x.astype('u4')<<16).view('f4')


def pack(x):
    return np.ascontiguousarray(x.reshape(8,-1,16).transpose(1,0,2))


def unpack(x):
    return x.transpose(1,0,2).reshape(8,-1)


def weights(k,n):
    # Construct native BFP8_B pages directly, with a normalized lane per block.
    page = np.empty((k//32,n//32,1088),'u1')
    page[:,:,:64] = rng.integers(119,123,page[:,:,:64].shape,'u1')
    m = page[:,:,64:].reshape(k//32,n//32,64,16)
    m[:] = rng.integers(0,256,m.shape,'u1')
    m[:,:,0:64,0] |= 64
    m[m==128] = 0
    exp = page[:,:,:64].astype('i4')-133
    val = np.ldexp((m&127).astype('f4')*np.where(m>=128,np.float32(-1),np.float32(1)),exp[...,None])
    dense = val.reshape(k//32,n//32,2,2,16,16).transpose(0,2,4,1,3,5).reshape(k,n)
    for i,j in [(0,0),(16,17),(31,33),(k-1,n-1)]:
        p = page[i//32,j//32]
        b = (i%32//16*2+j%32//16)*16+i%16
        c = int(p[64+16*b+j%16])
        assert dense[i,j] == (c&127)*(-1 if c>=128 else 1)*2.**(int(p[b])-133)
    return dense


def project(x,w):
    # FP32 ordered reduction across K, same expression regardless of M and N.
    return bf(np.einsum('ik,kj->ij',widen(x),w,optimize=False))


def hidden(g,u):
    x = np.minimum(widen(g),10)
    return bf(x/(1+np.exp(-x))*np.clip(widen(u),-10,10))


def schedule(x,W):
    y = {(e,'X'):x for e in range(2)}
    written = set()
    counts = []
    for stages,n in [('GU',72),('H',72),('D',160)]:
        jobs = [(e,s,j) for e in range(2) for s in stages for j in range(n)]
        for lo in range(0,len(jobs),110):
            wave = jobs[lo:lo+110]
            counts.append(len(wave))
            for e,s in dict.fromkeys(job[:2] for job in wave):
                cols = [j for a,b,j in wave if (e,s)==(a,b)]
                sl = slice(cols[0]*32,(cols[-1]+1)*32)
                assert cols == list(range(cols[0],cols[-1]+1))
                dst = y.setdefault((e,s),np.zeros((8,32*n),'u2'))
                if s=='H':
                    dst[:,sl] = hidden(y[e,'G'][:,sl],y[e,'U'][:,sl])
                else:
                    src = y[e,'H' if s=='D' else 'X']
                    dst[:,sl] = project(src,W[e,s][:,sl])
            assert written.isdisjoint(wave)
            written.update(wave)
    assert counts == [110,110,68,110,34,110,110,100] and len(written)==752
    return y


def validate(ids,weights,csr):
    T = len(ids)
    if not 1<=T<=8 or ids.shape!=(T,6) or ids.dtype!=np.int32 or weights.shape!=ids.shape or weights.dtype!=np.float32:
        raise ValueError
    if (ids<0).any() or (ids>=128).any() or any(len(set(row))<6 for row in ids):
        raise ValueError
    if not (np.isfinite(weights)&(weights>=2.**-24)&(weights<=1)).all():
        raise ValueError
    args = np.zeros((80,22),'u4')
    args[:,3] = np.arange(80)
    if len(csr)!=2:
        raise ValueError
    for e,slots in enumerate(csr):
        if not slots or any(type(r)!=int for r in slots) or sorted(slots)!=np.flatnonzero(ids==e).tolist():
            raise ValueError
        for r in slots:
            t = r//6
            args[:,4+e] |= 1<<t
            args[:,6+8*e+t] = weights.view('u4').flat[r]
    return args


def routes(T,A,B):
    ids = np.tile(np.arange(2,8,dtype='i4'),(T,1))
    for e,rows in enumerate((A,B)):
        for t in rows:
            ids[t,(5*t+3*e)%6] = e
    w = rng.uniform(.01,.13,(T,6)).astype('f4')
    csr = [np.flatnonzero(ids==e).tolist()[::-1] for e in range(2)]
    return ids,w,csr


def negatives():
    for i in range(12):
        ids,w,c = routes(8,[0,2],[1,2])
        if i==0: ids[0,1]=0
        if i==1: c[1].append(c[1][0])
        if i==2: c[0].pop()
        if i==3: c[0][0]=c[1][0]
        if i==4: c[0][0]=-1
        if i==5: c[1][0]=48
        if i==6: ids[0,1]=128
        if i==7: c[0]=[]
        if i>=8: w[0,0]=[np.nan,np.inf,-.1,0][i-8]
        try: validate(ids,w,c)
        except ValueError: continue
        raise AssertionError(i)


def run(T,A,B):
    ids,w,csr = routes(T,A,B)
    args = validate(ids,w,csr)
    union = sorted(set(A+B))
    x = np.zeros((320,8,16),'u2')
    x[:,union] = bf(X[union]).reshape(len(union),320,16).transpose(1,0,2)
    y = schedule(unpack(x),W)
    scatter = np.full((T,6,D),np.nan,'f4')
    for e in range(2):
        # Dense private gather in CSR order, then scatter unweighted BF16 down.
        rows = [r//6 for r in csr[e]]
        dense = bf(X[rows])
        g,u = [project(dense,W[e,s]) for s in 'GU']
        h = hidden(g,u)
        d = project(h,W[e,'D'])
        for s,ref in zip('GUHD',(g,u,h,d)):
            assert np.array_equal(y[e,s][rows],ref)
            assert not (y[e,s][list(set(range(8))-set(union))]&32767).any()
        scatter.reshape(-1,D)[csr[e]] = widen(d)
    serial = np.zeros((8,D),'f4')
    for t,k in np.ndindex(ids.shape):
        if ids[t,k]<2:
            serial[t] += w[t,k]*scatter[t,k]
        else:
            assert np.isnan(scatter[t,k]).all()
    a,b = [pack(y[e,'D']) for e in range(2)]
    z = np.empty(a.shape,'f4')
    for poison in [False,True]:
        if poison:
            a[:,list(set(range(8))-set(A))]=0x7fc0
            b[:,list(set(range(8))-set(B))]=0x7fc0
        z.fill(np.nan)
        lib.merge(*(v.ctypes.data for v in (a,b,z,args)))
        assert np.isfinite(z).all() and unpack(z).tobytes()==serial.tobytes()
    print('T',T,'A',A,'B',B,'exact pair words',serial.size,'nonzero',np.count_nonzero(z))
    a[0,A[0],0] = 0x7f80
    lib.merge(*(v.ctypes.data for v in (a,b,z,args)))
    assert not np.isfinite(z[0,A[0],0])  # reject entire visit before commit


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    ties = np.array([0x3f808000,0x3f818000,0xbf808001,0xbf817fff],'u4')
    assert bf(ties.view('f4')).tolist()==[0x3f80,0x3f82,0xbf81,0xbf81]
    lib.arithmetic()
    negatives()
    print('1M binary32 triples (two products and sum); 12 invalid routes refused')
    X = rng.normal(0,2,(8,D)).astype('f4')
    W = {(e,s):weights(H,D) if s=='D' else weights(D,H) for e in range(2) for s in 'GUD'}
    for case in [(1,[0],[0]),(8,list(range(8)),list(range(8))),(8,[0,2,7],[1,4,7]),(7,[0,5],[1,3,6])]:
        run(*case)
