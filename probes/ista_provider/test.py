"""T163 offline CPU only. No production binding. Private wire manifest, no weight files."""
import ctypes as c
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import stat
import struct
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/fp4_matched_check'))
import run as verified  # sets nice +10, single BLAS thread, disables core files
from run import matched, t096, t137, formats, require, np

OUT = ROOT/'.scratch/T163'
PIN = 'd65d9efb2c6c818f4d7959f5ed4ff96b2999d3d6860013281d75c9f7e634d39d'
VERSION = b'T163.v1:I-IQ1S-T054/F-E2M1-T137/MSE-T142-KN-no-gain;gate,up,down;5120x2304;clamp10;SiLU;FP32-K64-noFMA'


def digest(data):
    return hashlib.sha256(data).digest()


def wire(arm,ctx,keys,params):
    head = struct.pack('<i',arm)+ctx
    triples = b''
    for i,key in enumerate(keys):
        coords = struct.pack('<ii',*key)
        hashes = b''.join(digest(a) for a in params[3*i:3*i+3])
        triples += coords+digest(head+coords+hashes)
    return struct.pack('<i',arm)+digest(head+triples)+triples


def opt(f):
    # Conventional KN. Four-step version vs direct two-step reduction on these dyadics.
    out = np.empty_like(f)
    for first in range(0,len(f),256):
        sl = slice(first,first+256)
        v = f[sl].reshape(-1,16)
        peak = abs(v).max(1,keepdims=True)
        P = np.exp2((np.frexp(peak)[1]-1).astype('f'))
        require(np.all((peak>=P)&(peak<=1.5*P)))
        best = np.full_like(P,np.inf,dtype='d')
        y = np.empty_like(v)
        for step in (P/16,P/8,P/4,P/2):
            m = np.minimum(7,np.rint(abs(v)/step))
            cand = np.where((v<0)&(m!=0),-m,m)*step
            loss = np.square(cand-v,dtype='d').sum(1,keepdims=True)
            y = np.where(loss<best,cand,y)
            best = np.minimum(best,loss)
        u = v*8/P
        a = np.clip(np.rint(u),-7,7)
        b = np.rint(u/2)*2
        low = ((a-u)**2).sum(1)<=((b-u)**2).sum(1)
        require(np.array_equal(y,np.where(low[:,None],a,b)*P/8))
        out[sl] = y.reshape(f[sl].shape)
    return out


def load(keys):
    grid = formats.cpu_grid(ROOT/'.scratch/T003/basalt/include/basalt/ggml/ggml_common.h')
    ctx = VERSION+bytes.fromhex(formats.GRID_SHA256)+b''.join(bytes.fromhex(s) for s in verified.PINS)
    for file in ('ista_provider/reference.cpp','ista_override_engine/t158.hpp','ista_qb2/formats.py','iq_source/alignment.py'):
        ctx += digest((ROOT/'probes'/file).read_bytes())
    params = [[],[],[]]
    screens = []
    fd = os.open(t096.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_size==t096.SIZE)
        blobs = [os.pread(fd,size,off) for size,off in ((65536,0),(4570961,241044553728),(1229,115334971392))]
        base = t096.offsets(*blobs)
        ctx += struct.pack('<Q',st.st_size)+b''.join(map(digest,blobs))
        require(len(keys)==3 and keys==sorted(set(keys)) and all(l in base and 0<=e<384 for l,e in keys))
        for i,key in enumerate(keys):
            f = verified.official(i)
            raw = t096.read_slice(fd,base,*key)
            ctx += digest(raw)
            iq = formats.decode_iq(raw,grid).reshape(3,-1)
            require(np.isfinite(iq).all())
            for j in np.linspace(0,len(raw)//50-1,64,dtype=int):
                ref = formats.iq_scalar(raw[50*j:50*j+50],grid.astype('i4'))
                require(np.array_equal(iq.reshape(-1,256)[j],ref))
            q = {r:a.reshape(f[r][0].shape[::-1]).T.copy() for r,a in zip(t137.MAP,iq)}
            for r,(w,_) in f.items():
                alt = {'gate':'up','up':'gate'}.get(r)
                record = t137.screen(w,q[r],q.get(alt))
                require(record['passes'])
                screens.append(record)
                params[0].append(q[r]); params[1].append(w); params[2].append(opt(w))
            del raw,iq
        require(os.fstat(fd).st_mtime_ns==st.st_mtime_ns)
    finally:
        os.close(fd)
    evidence = json.loads(t137.checked(ROOT/'.scratch/T157/results.json',
                         'd8d54c68971f92d8e2f9e93f940bdc8c90f99c989bec040d238c37eafded27d8'))
    for k,(lo,hi) in evidence['screen_ranges'].items():
        values = [r[k] for r in screens]
        require(np.allclose([min(values),max(values)],[lo,hi],rtol=0,atol=1e-7))
    return digest(ctx),params


def anchors(keys):
    capture = matched.a.capture
    rows = capture.load(ROOT/'.scratch/T097/on/capture'/capture.NAME)
    visits = [(i,j,r) for i,key in enumerate(keys) for r in rows for j,e in enumerate(r.ids) if (r.layer,e)==key]
    require(len(visits)==len(set((r.window,r.layer) for i,j,r in visits))==25)
    require(set(i for i,j,r in visits)==set(range(3)) and all((r.gpu_mask>>j)&1 for i,j,r in visits))
    which = np.array([(i,j) for i,j,r in visits],'<i4')
    ids = np.array([r.ids for i,j,r in visits],'<i4')
    x = np.array([r.x for i,j,r in visits],'<f4')
    return visits,which,ids,x


def exercise(fn,arm,ctx,keys,record,weights,which,ids,x):
    coords = np.array(keys,'<i4')
    require(all(w.flags.c_contiguous and w.shape==((2304,5120) if i%3==2 else (5120,2304)) and w.dtype==np.float32 for i,w in enumerate(weights)))
    pointers = (c.c_void_p*9)(*(w.ctypes.data for w in weights))
    y = np.full_like(x,np.nan)
    def call():
        return fn(arm,record,ctx,coords.ctypes.data,pointers,len(x),which.ctypes.data,ids.ctypes.data,x.ctypes.data,y.ctypes.data)
    require(call()==1 and np.isfinite(y).all())
    # Modify actual resident candidate before provider construction, not the wire.
    w = weights[2].view('u4')
    w[0,0] ^= 1
    try:
        require(call()==0)
    finally:
        w[0,0] ^= 1
    # Independent T156-style GEMMs on contiguous NK matrices, grouped by expert.
    ref = np.empty_like(y)
    for i in range(3):
        sel = which[:,0]==i
        g,u,d = (a.T.copy() for a in weights[3*i:3*i+3])
        z = np.minimum(x[sel]@g.T,10.)
        h = z/(1+np.exp(-z))*np.clip(x[sel]@u.T,-10.,10.)
        ref[sel] = h@d.T
    err = np.linalg.norm(y.astype('d')-ref,axis=1)/np.linalg.norm(ref.astype('d'),axis=1)
    require(np.max(err)<1e-5)
    return y,float(np.max(err))


def pinned():
    path = OUT/'manifest.bin'
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==500 and
            st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o600)
    saved = t137.checked(path,PIN)
    for i in range(len(saved)):
        bad = bytearray(saved)
        bad[i] ^= 1
        require(digest(bad).hex()!=PIN)
    return saved


def main():
    require(sys.byteorder=='little' and __debug__)
    saved = pinned()
    if sys.argv[1:]==['--manifest-only']:
        print('verified pin; 500 one-bit corruptions detected')
        return
    require(len(sys.argv)==1)
    with contextlib.redirect_stdout(io.StringIO()):
        matched.main(False)
    keys = matched.keys()
    visits,which,ids,x = anchors(keys)
    fn = c.CDLL(str(OUT/'test.so')).exercise
    fn.argtypes = [c.c_int]+[c.c_void_p]*4+[c.c_int]+[c.c_void_p]*4
    fn.restype = c.c_int
    ctx,params = load(keys)
    manifest = ctx+b''.join(wire(a,ctx,keys,w) for a,w in enumerate(params,1))
    require(len(manifest)==500)
    require(saved==manifest)
    errors,outputs,sums = {},{},{}
    for a,tag in enumerate(('I','F','MSE')):
        record = saved[32+156*a:32+156*(a+1)]
        y,errors[tag] = exercise(fn,a+1,ctx,keys,record,params[a],which,ids,x)
        outputs[tag] = y
        total = np.zeros_like(y)
        for k in range(6):
            for i,(_,j,r) in enumerate(visits):
                total[i] += np.float32(r.weights[k])*(y[i] if j==k else np.asarray(r.y[k],dtype='f'))
        sums[tag] = total
    def metrics(bank):
        f = bank['F'].astype('d')
        return {tag:float(np.linalg.norm(bank[tag]-f)/np.linalg.norm(f)) for tag in ('I','MSE')}
    expert,routed = metrics(outputs),metrics(sums)
    require(abs(expert['MSE']-.10386)<1e-5 and abs(routed['MSE']-.05367)<1e-5)
    print(json.dumps(dict(pin=PIN,anchors=len(visits),max_row_rel=errors,expert_vs_F=expert,routed_vs_F=routed,
                          rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),indent=2))

if __name__=='__main__':
    try:
        main()
    except Exception as err:
        import traceback
        sys.exit('STOP: '+type(err).__name__+' lines '+str([f.lineno for f in traceback.extract_tb(err.__traceback__)]))
