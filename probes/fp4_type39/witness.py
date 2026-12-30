"""T152: CPU-only type 39 witness. Six private tensors in, aggregate JSON to stdout."""
import hashlib
import json
import os
from pathlib import Path
import stat

for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[var] = '1'
import numpy as np

SRC = Path(__file__).resolve().parents[2]/'.scratch/T133'
PINS = {
    'w1':(2304,'2705331f29b3390271162614bcb648752133d1fb1cf99006e083a5ae4244754d',
               '2a1819c47f8ac8838d25f05c213377d87eff97deb0655bd73d90e7031a4e2942'),
    'w3':(2304,'11ee277097b65e23ed159a906c09af0d9f0287aee44be6281d3b10522be74811',
               '7a70926424f963e799b6222818975cf7e5b12df5d180f40669ef4bca5846f852'),
    'w2':(5120,'4876a5ac180aad5d6a83057a378d26843512dae7c9e8e6741f3b977f459207ef',
               '494750f635f3556c92ca7db6e37219113f20875a74245b2635be25eccea3e0ce')}
X_SHA = '0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def private(st, mode):
    need(st.st_uid == os.geteuid() and stat.S_IMODE(st.st_mode) == mode, 'private mode')


def source(role):
    n, wh, sh = PINS[role]
    k = 2304 if role == 'w2' else 5120
    directory = os.open(SRC, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        private(os.fstat(directory), 0o700)
        def get(suffix, count, pin):
            fd = os.open(role+'.'+suffix, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, 'rb') as f:
                st = os.fstat(fd)
                private(st, 0o600)
                need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size == count, 'tensor file')
                raw = f.read(count+1)
                need(hashlib.sha256(raw).hexdigest() == pin, 'tensor SHA')
                return np.frombuffer(raw, 'u1')
        return get('weight', n*k//2, wh).reshape(n,k//32,16), get('scale', n*k//32, sh).reshape(n,k//32)
    finally:
        os.close(directory)


def pack(b, e):
    need(b.dtype == e.dtype == np.uint8 and b.shape == (*e.shape,16) and e.ndim == 2, 'source axes')
    need(e.max() < 255, 'NaN scale')
    p = np.empty((*e.shape,17), 'u1')
    p[...,0] = e
    lo, hi = b[...,:8], b[...,8:]
    p[...,1::2] = (lo & 15) | (hi << 4)
    p[...,2::2] = (lo >> 4) | (hi & 240)
    return p


def verify(p, role):
    n, wh, sh = PINS[role]
    need(p.shape == (n,72 if role=='w2' else 160,17) and p.dtype == np.uint8 and p.flags.c_contiguous, 'type39 axes')
    e = p[...,0].copy()
    need(e.max() < 255, 'NaN scale')
    need(hashlib.sha256(e).hexdigest() == sh, 'scale field')
    codes = np.concatenate((p[...,1:] & 15, p[...,1:] >> 4), axis=2)
    recovered = codes[...,::2] | (codes[...,1::2] << 4)
    need(hashlib.sha256(recovered).hexdigest() == wh, 'weight field')
    return codes, recovered


def check_faults(p, role, codes):
    def reject(bad, why):
        try:
            verify(bad, role)
        except ValueError as err:
            need(str(err) == why, 'unexpected rejection')
        else:
            raise RuntimeError('missed corruption')
    reject(p.transpose(1,0,2).copy(), 'type39 axes')
    reject(p[...,:16].copy(), 'type39 axes')
    reject(np.roll(p,1,axis=0), 'scale field')
    reject(np.roll(p,1,axis=1), 'scale field')
    bad = p.copy()
    bad[...,0] = np.roll(p[...,0],1,axis=1)
    reject(bad, 'scale field')
    bad[0,0,0] = 255
    reject(bad, 'NaN scale')
    bad = p.copy()
    bad[...,1:] = (p[...,1:] >> 4) | (p[...,1:] << 4)
    reject(bad, 'weight field')
    bad = p.copy()
    bad[0,0,1] ^= 1
    reject(bad, 'weight field')
    bad = p.copy()
    r, block, j = np.unravel_index(np.argmax(codes == 8), codes.shape)
    need(codes[r,block,j] == 8, 'negative zero absent')
    bad[r,block,1+j%16] ^= 8 << (4*(j//16))
    reject(bad, 'weight field')


def witness(role, result):
    raw, e = source(role)
    p = pack(raw,e)
    codes, recovered = verify(p,role)
    need(np.array_equal(raw,recovered), 'weight roundtrip')
    check_faults(p,role,codes)
    if role == 'w1':
        try:
            verify(p,'w3')
        except ValueError as err:
            need(str(err) == 'scale field', 'role')
        else:
            raise RuntimeError('gate/up swap')
    # Official byte order and real E2M1 magnitudes, independent of ggml.
    src = np.stack([raw & 15,raw >> 4],axis=-1).reshape(*e.shape,32)
    mag = np.array([0,.5,1,1.5,2,3,4,6],'f')[src & 7]
    f = np.ldexp(np.where(src < 8,mag,-mag),e[...,None].astype('i2')-127)
    # Type39: doubled integer table, half scale. Restore code-8 sign for storage witness.
    w = np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12],'i1')[codes]
    scale = np.exp2(p[...,0].astype('f')-128)
    decoded = w*scale[...,None]
    decoded[codes==8] = -0.0
    need(np.array_equal(e,p[...,0]) and np.array_equal(src,codes), 'code/scale mismatch')
    need(np.array_equal(f.view('u4'),decoded.view('u4')), 'float bits')
    result[role] = dict(type39_sha256=hashlib.sha256(p).hexdigest(), lanes=f.size, scales=e.size,
                        negative_zero=int((codes==8).sum()), positive_zero=int((codes==0).sum()),
                        scale_range=[int(e.min()),int(e.max())], bytes=p.nbytes)
    return f.reshape(len(f),-1), w, scale


def q8(a):
    z = a.reshape(len(a),-1,32)
    d = np.minimum(np.max(np.abs(z),axis=2)/127,65504.)
    # roundf: nearest with ties away from zero, not rint and not fp32 floor(x+.5).
    v = z/np.where(d==0,1,d)[...,None]
    whole = np.floor(np.abs(v))
    q = np.copysign(np.minimum(127,whole+(np.abs(v)-whole >= .5)),v).astype('i1')
    scale = d.astype('f2').astype('f')
    need(np.isfinite(scale).all(), 'q8 scale')
    return q, scale, (q*scale[...,None]).reshape(a.shape)


def dot(weight, act, contract=False):
    # 16 products per call, two calls per 32 inputs; FP32 exactly represents
    # all the integer sums (<= 16*12*127). Separate product and accumulation.
    f,w,s = weight
    q,d,x = act
    lanes = np.zeros((32,len(x),len(w)),'f')
    for b in range(w.shape[1]):
        sc = d[:,b,None]*s[None,:,b]
        for h in (0,1):
            j = 8*h
            def half(v):
                return np.concatenate([v[:,b,j:j+8], v[:,b,j+16:j+24]],axis=1,dtype='f')
            lane = lanes[(2*b+h)%32]
            sumi = half(q) @ half(w).T
            if contract:  # approximate FMA via doubled precision before fp32 store
                lane[:] = lane + sumi.astype('d')*sc
            else:
                lane += sumi*sc
    for step in (16,8,4,2,1):
        lanes[:step] += lanes[step:2*step]
    out = lanes[0].copy()
    oracle = x @ f.T
    need(np.linalg.norm(out-oracle) < 5e-6*np.linalg.norm(oracle), 'dot cross-check')
    return out


def hidden(g,u):
    g = np.minimum(g,10.)
    return (g/(1+np.exp(-g)))*np.clip(u,-10.,10.)


def metrics(ref,test):
    a,b = ref.astype('d').ravel(),test.astype('d').ravel()
    norm = np.linalg.norm
    return dict(rel=norm(b-a)/norm(a),cos=(a@b)/(norm(a)*norm(b)),ratio=norm(b)/norm(a))


def main():
    test = np.zeros((2,32),'f')
    test[0,:5] = [-127.,-.5,.5,1.5,np.nextafter(np.float32(.5),np.float32(0))]
    q,_,_ = q8(test)
    need(q[0,0,:5].tolist() == [-127,-1,1,2,0] and not q[1].any(), 'q8 control')
    res = dict(numpy=np.__version__,weights={},outputs={})
    gate,up,down = [witness(role,res['weights']) for role in ('w1','w3','w2')]
    rms = np.repeat(np.array([.25,1,4],'f'),32)
    x = np.random.default_rng(54001).standard_normal((96,5120),dtype='f')
    x *= (rms/np.sqrt(np.mean(x*x,axis=1)))[:,None]
    need(hashlib.sha256(x).hexdigest() == X_SHA, 'T138 input SHA')
    g,u = x @ gate[0].T,x @ up[0].T
    h = hidden(g,u)
    y = h @ down[0].T
    xq = q8(x)
    gq,uq = dot(gate,xq),dot(up,xq)
    hx = hidden(gq,uq)
    hq,hxq = q8(h),q8(hx)
    yi = hx @ down[0].T
    yh = dot(down,hq)
    yb = dot(down,hxq)
    contracted = hidden(dot(gate,xq,True),dot(up,xq,True))
    both_contracted = dot(down,q8(contracted),True)
    dense = hidden(xq[2] @ gate[0].T, xq[2] @ up[0].T)
    both_dense = q8(dense)[2] @ down[0].T
    cases = dict(input=(x,xq[2]), gate=(g,gq), up=(u,uq), hidden_after_input=(h,hx),
                 hidden_q8=(h,hq[2]), input_only=(y,yi), hidden_only=(y,yh), both=(y,yb),
                 extra_hidden_after_input=(yi,yb), both_dense=(y,both_dense),
                 both_contracted=(y,both_contracted), contracted_vs_tree=(yb,both_contracted),
                 tree_vs_dense=(both_dense,yb), down_tree_vs_dense=(hxq[2] @ down[0].T,yb))
    for i in range(3):
        sl = slice(i*32,(i+1)*32)
        out = {k:metrics(a[sl],b[sl]) for k,(a,b) in cases.items()}
        out['clamp_F_Q'] = [[int((a[sl]>10).sum()),int((np.abs(b[sl])>10).sum())] for a,b in [(g,u),(gq,uq)]]
        res['outputs'][str(rms[i*32])] = out
    print(json.dumps(res,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
