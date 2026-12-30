"""T205: fixed-coordinate L0 screening. No checkpoint code, transformed outputs or parameter fitting."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import sys

os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE, (0,0))
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var] = '1'
import numpy as np

S = Path(__file__).resolve().parents[2]/'.scratch'
PACK = S/'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
SHARD = S/'T197/model-00003-of-00048.safetensors'
F_SHA = 'd21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab'
I_SHA = '8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'
BASE, BLOB, COUNT = 459276288, 6912000, 384
ROLES = [('gate','w1',2304,5120), ('up','w3',2304,5120), ('down','w2',5120,2304)]
SAMPLE = (128,256)
FLAGS = os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK


def check(ok):
    if not ok:
        raise ValueError('screen input error')


def pinned(data, pin):
    check(hashlib.sha256(data).hexdigest()==pin)
    return data


def stamp(st):
    check(stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600 and st.st_uid==os.getuid() and st.st_nlink==1)
    return {k:getattr(st,'st_'+k) for k in ('dev','ino','size','ctime_ns','mtime_ns','mode','uid','gid','nlink')}


def read(fd, offset, length):
    data = os.pread(fd,length,offset)
    check(len(data)==length)
    return data


def coords(n,k):
    # Fixed pre-data design: stratify over both axes, adjacent even/odd pairs.
    rng = np.random.Generator(np.random.PCG64(205))
    def strata(size):
        check(size%128==0)
        stride = size//128
        return stride*np.arange(128) + rng.integers(stride,size=128)
    rows = strata(n)
    even = 2*strata(k//2)
    cols = (even[:,None]+np.arange(2)).reshape(-1)
    return rows[:,None],cols[None,:]


def official():
    samples = np.empty((3,COUNT,*SAMPLE),'f4')
    codes = np.empty_like(samples,dtype='u1')
    scale_hist = np.zeros((3,256),'i8')
    wanted = {}
    for j,(_,proj,n,k) in enumerate(ROLES):
        for e in range(COUNT):
            for suffix,dtype,width in [('weight','I8',k//2),('scale','F8_E8M0',k//32)]:
                wanted[f'layers.0.ffn.experts.{e}.{proj}.{suffix}'] = j,e,suffix,dtype,n,width
    fd = os.open(SHARD,FLAGS)
    digest = hashlib.sha256()
    def take(offset, length):
        data = read(fd,offset,length)
        digest.update(data)
        return data
    try:
        before = stamp(os.fstat(fd))
        check(before == stamp(SHARD.lstat()) and before['size']==7415462408)
        h, = struct.unpack('<Q',take(0,8))
        check(h==259112)
        tensors = json.loads(pinned(take(8,h),'e5a97e1f5b744cbe4fa4f640947e22dafe2ffcfc21a2de6e8792f6503cddf3f4'))
        tensors.pop('__metadata__',None)
        check(len(tensors)==2342 and set(wanted)=={name for name in tensors if name.startswith('layers.0.ffn.experts.')})
        end = 0
        for name,t in sorted(tensors.items(), key=lambda item:item[1]['data_offsets']):
            a,b = t['data_offsets']
            check(a==end and a<b<=before['size']-8-h)
            end = b
            if name not in wanted:
                for p in range(a,b,1<<20):
                    take(8+h+p,min(b-p,1<<20))  # only for whole-shard SHA
                continue
            j,e,suffix,dtype,n,width = wanted.pop(name)
            check(t['dtype']==dtype and t['shape']==[n,width] and b-a==n*width)
            x = np.frombuffer(take(8+h+a,b-a),'u1').reshape(n,width)
            r,c = coords(n,ROLES[j][3])
            if suffix=='scale':
                # Full scale scan; conservative normal-range gate for every possible E2M1 value.
                check(x.min()>=2 and x.max()<=252)
                scale_hist[j] += np.bincount(x.ravel(),minlength=256)
                samples[j,e] = np.ldexp(np.float32(1),x[r,c//32].astype('i2')-127)
            else:
                codes[j,e] = (x[r,c//2] >> ((c%2)*4))&15
        check(not wanted and 8+h+end==before['size'] and digest.hexdigest()==F_SHA)
        check(stamp(os.fstat(fd))==stamp(SHARD.lstat())==before)
    finally:
        os.close(fd)
    table = np.array([0,.5,1,1.5,2,3,4,6],'f4')
    for j in range(3):
        check(scale_hist[j].sum()==COUNT*368640)
        for e in range(COUNT):
            code = codes[j,e]
            mag = table[code&7]
            samples[j,e] *= np.where(code<8,mag,-mag)
            # Independent E2M1 significand definition, including sign of zero.
            exp = (code>>1)&3
            m = ((code&1)+2*(exp>0)).astype('f4')
            ref = np.ldexp(np.where(code>=8,-m,m),np.maximum(exp.astype('i2'),1)-2)
            check(np.array_equal(ref.view('u4'),np.where(code<8,mag,-mag).view('u4')))
    return samples,scale_hist


def iq_grid():
    text = (S/'T003/basalt/include/basalt/ggml/ggml_common.h').read_text()
    body = text.split('GGML_TABLE_BEGIN(uint64_t, iq1s_grid, NGRID_IQ1S)',1)[1].split('GGML_TABLE_END()',1)[0]
    grid = np.array([int(s,16) for s in re.findall(r'0x[0-9a-fA-F]{16}',body)],'<u8').view('i1').reshape(2048,8)
    return pinned(grid,'07540ffc1aeaf6ad4d97e96b0fcc765aae39671d4ae4a27bbd0e796fde167c6a')


def iq_at(blocks, offset, grid):
    # IQ1_S half d + 32 lo indexes + 8 high/scale/bias words per 256 weights.
    block = offset//256
    group = (offset%256)//32
    h = blocks[:,34:].view('<u2')[block,group]
    page = (offset%32)//8
    index = blocks[block,2+group*4+page] + 256*((h.astype('i4')>>(3*page))&7)
    d = blocks[:,:2].view('<f2')[block,0].astype('f4')
    scale = d*(1+2*((h>>12)&7))
    return scale*(grid[index,offset%8]+np.where(h&32768,np.float32(-.125),np.float32(.125)))


def dot(x,y):
    return np.sum(x*y,dtype='f8')


def cosine(x,y):
    return dot(x,y)/np.sqrt(dot(x,x)*dot(y,y))


def archive():
    receipt = json.loads(pinned((S/'T189/receipt.json').read_bytes(),'47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71'))
    stats = receipt['fd_before']
    check(receipt['status']=='pass' and receipt['sha256']==I_SHA and receipt['bytes_read']==stats['size']==241049124689)
    check(all(receipt[name]==stats for name in ['fd_after','path_before','path_after']))
    h = pinned((S/'T049/header').read_bytes(),'07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a')
    sections = {}
    for i in range(struct.unpack_from('<I',h,12)[0]):
        name,off,n,d = struct.unpack_from('<64sQQ32s',h,64+128*i)
        sections[name.rstrip(b'\0')] = off,n,d.hex()
    layout = pinned((S/'T049/experts.layout').read_bytes(),sections[b'experts.layout'][2])
    check(sections[b'experts'][0]==BASE and tuple(map(int,layout.splitlines()[1].split()))==(0,19,19,0,BLOB))
    check(int(layout.splitlines()[2].split()[3])==BLOB*COUNT and BLOB*COUNT<=sections[b'experts'][1])
    return stats


def native(f):
    stats,grid = archive(),iq_grid()
    samples = np.empty_like(f)
    transposed = np.empty((3,COUNT),'f8')
    offsets = []
    for _,_,n,k in ROLES:
        r,c = coords(n,k)
        offsets.append((r*k+c,c*n+r))
    with (PACK.parent/'download.lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        fd = os.open(PACK,FLAGS)
        try:
            check(stamp(os.fstat(fd))==stamp(PACK.lstat())==stats)
            for e in range(COUNT):
                data = read(fd,BASE+e*BLOB,BLOB)
                planes = np.frombuffer(data,'u1').reshape(3,-1,50)
                check(np.isfinite(planes[:,:,:2].view('<f2')).all())
                for j,(same,wrong) in enumerate(offsets):
                    samples[j,e] = iq_at(planes[j],same,grid)
                    transposed[j,e] = cosine(f[j,e],iq_at(planes[j],wrong,grid))
            check(stamp(os.fstat(fd))==stamp(PACK.lstat())==stats)
        finally:
            os.close(fd)
    return samples,transposed


def summary(x):
    check(np.isfinite(x).all())
    return dict(zip(('min','median','max'),map(float,np.percentile(x,[0,50,100]))))


def screen(f,q,wrong,swap,hist):
    # All-pairs same-role cross-check. No ID reassignment.
    def unit(x):
        a = x.reshape(COUNT,-1)
        return a/np.sqrt(np.einsum('ij,ij->i',a,a,dtype='f8'))[:,None].astype('f4')
    cross = unit(f)@unit(q).T
    same = cross.diagonal().copy()
    np.fill_diagonal(cross,0.)
    off = np.abs(cross).max(axis=1)
    controls = {'off_id':off, 'wrong_storage':np.abs(wrong)}
    measures = {k:[] for k in ('cosine','norm_ratio','relative_L2','p05_N','p05_K')}
    local = dict(nibble=[],rotate_N=[],rotate_K=[])
    if swap is not None:
        local['gate_up']=[]
    for i,(x,y) in enumerate(zip(f,q)):
        measures['cosine'].append(cosine(x,y))
        measures['norm_ratio'].append(np.sqrt(dot(y,y)/dot(x,x)))
        measures['relative_L2'].append(np.sqrt(dot(x-y,x-y)/dot(x,x)))
        for axis,name in [(1,'p05_N'),(0,'p05_K')]:
            def pool(a,b): return (a*b).sum(axis=axis,dtype='f8')
            c = pool(x,y)/np.sqrt(pool(x,x)*pool(y,y))
            measures[name].append(np.percentile(c,5))
        local['nibble'].append(cosine(x[:,np.arange(256)^1],y))
        local['rotate_N'].append(cosine(x,np.roll(y,1,axis=0)))
        local['rotate_K'].append(cosine(x,np.roll(y,2,axis=1)))
        if swap is not None:
            local['gate_up'].append(cosine(x,swap[i]))
    controls.update({k:np.abs(v) for k,v in local.items()})
    metrics = {k:np.asarray(v) for k,v in measures.items()}
    check(np.allclose(same,metrics['cosine'],atol=2e-5,rtol=0))
    screens = dict(cosine=metrics['cosine']>.60,ratio=(.60<metrics['norm_ratio'])&(metrics['norm_ratio']<1.40),
                   N=metrics['p05_N']>.40,K=metrics['p05_K']>.40,**{k:v<.20 for k,v in controls.items()})
    passed = np.logical_and.reduce(list(screens.values()))
    return dict(metrics={k:summary(v) for k,v in metrics.items()},absolute_controls={k:summary(v) for k,v in controls.items()},
                passed=int(passed.sum()),failures={k:int((~v).sum()) for k,v in screens.items()},
                min_off_id_margin=float(np.min(metrics['cosine']-off)),
                scales=[int(np.flatnonzero(hist).min()),int(np.flatnonzero(hist).max())])


def main():
    check(sys.argv[1:]==['--screen'] and os.nice(0)>=10 and 0<resource.getrlimit(resource.RLIMIT_AS)[0]<2_000_000_000)
    np.seterr(all='raise')
    f,hist = official()
    q,wrong = native(f)
    result = {name:screen(f[j],q[j],wrong[j],q[1-j] if j<2 else None,hist[j]) for j,(name,*_) in enumerate(ROLES)}
    ok = all(v['passed']==COUNT for v in result.values())
    print(json.dumps(dict(roles=result,all_passed=ok,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),indent=2,allow_nan=False))
    if not ok: sys.exit(1)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        import traceback
        sys.exit('STOP '+type(e).__name__+' lines '+str([f.lineno for f in traceback.extract_tb(e.__traceback__)]))
