"""Only T133 L0 E0, T152 repack; feed volatile data directly to checker."""
import hashlib
import sys
sys.path.insert(0, '/lab/probes/fp4_type39')
import witness as t
import numpy as np

pins = ['59a9ca9876fd4865059cc561b0a48ab7702dd8d474f8e0649b0571e1d7005601',
        '75363df501d717731ff9404cb2f5a958b7cb0bc088946c276a2bc3c1b7aaca9f',
        '6b25d4c2b309c37341b6fad77a7b8183db36aa3550196876608ef573c3a6f6f1']

def emit(a):
    t.need(a.flags.c_contiguous and sys.stdout.buffer.write(memoryview(a)) == a.nbytes, 'pipe')

weights = []
for role, pin in zip(('w1','w3','w2'), pins):
    b,e = t.source(role)
    p = t.pack(b,e)
    t.verify(p,role)
    t.need(hashlib.sha256(p).hexdigest() == pin, 'T152 packed pin')
    emit(p)
    # Independent official adjacent K decode; neither packed bytes nor native lookup.
    codes = np.stack((b%16,b//16),axis=-1).reshape(*e.shape,32)
    mag = np.array([0,.5,1,1.5,2,3,4,6],dtype='f')[codes%8]
    weights.append(np.ldexp(np.where(codes<8,mag,-mag),e[...,None].astype(int)-127).reshape(len(b),-1))
for w in weights: emit(w)
x = np.random.default_rng(54001).standard_normal((96,5120),dtype='f')
x *= (np.repeat(np.array([.25,1,4],'f'),32)/np.sqrt(np.mean(x*x,axis=1)))[:,None]
t.need(hashlib.sha256(x).hexdigest() == t.X_SHA, 'activation pin')
g,u = [x @ w.T for w in weights[:2]]
c = np.minimum(g,10)
h = c/(1+np.exp(-c))*np.clip(u,-10,10)
y = h @ weights[2].T
for a in (x,g,u,h,y):
    t.need(a.dtype==np.float32 and np.isfinite(a).all(), 'FP32')
    emit(a)
