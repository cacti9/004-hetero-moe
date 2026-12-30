"""T198. Fixed official 1214 shard 3 -> L0-relative type39 stream, no file writer."""
import fcntl
import hashlib
import json
import math
import os
import stat

import numpy as np

SIZE = 7_415_462_408
HEADER = 259_112
BASE = 8 + HEADER
HEADER_SHA = 'e5a97e1f5b744cbe4fa4f640947e22dafe2ffcfc21a2de6e8792f6503cddf3f4'
SHARD_SHA = 'd21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab'
PREFIX = 'layers.0.ffn.experts.'
ROLES = ('w1','w3','w2')
PLANE = 6_266_880
STRIDE = 3 * PLANE
TOTAL = 384 * STRIDE
# T152 pack on independently hash-checked T133 E0 files.
E0 = {'w1':'59a9ca9876fd4865059cc561b0a48ab7702dd8d474f8e0649b0571e1d7005601',
      'w3':'75363df501d717731ff9404cb2f5a958b7cb0bc088946c276a2bc3c1b7aaca9f',
      'w2':'6b25d4c2b309c37341b6fad77a7b8183db36aa3550196876608ef573c3a6f6f1'}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def _unique(pairs):
    out = {}
    for key,value in pairs:
        need(key not in out,'duplicate key')
        out[key] = value
    return out


def _dimensions(role):
    need(role in ROLES,'role')
    return (5120,72) if role=='w2' else (2304,160)


def _index(raw):
    table = json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
    need(type(table) is dict and len(table)==2342,'entry count')
    widths = {'F32':4,'BF16':2,'I8':1,'F8_E8M0':1,'F8_E4M3':1}
    spans = {}
    for key,v in table.items():
        need(type(v) is dict and set(v)=={'dtype','shape','data_offsets'},'fields')
        dtype,dims,offsets = v['dtype'],v['shape'],v['data_offsets']
        need(type(dtype) is str and dtype in widths,'dtype')
        need(type(dims) is list and len(dims) in (1,2) and
             all(type(i) is int and 0<i<=SIZE for i in dims),'shape')
        need(type(offsets) is list and len(offsets)==2 and
             all(type(i) is int and 0<=i<=SIZE-BASE for i in offsets),'offsets')
        start,end = offsets
        need(end-start==math.prod(dims)*widths[dtype],'tensor size')
        spans[key] = (BASE+start,end-start)
    pos = BASE
    for start,length in sorted(spans.values()):
        need(start==pos,'gap or overlap')
        pos += length
    need(pos==SIZE,'EOF')
    expected = {PREFIX+f'{i}.{role}.{field}' for i in range(384) for role in ROLES
                for field in ('weight','scale')}
    need(expected=={k for k in table if k.startswith(PREFIX)},'expert keys')
    for key in expected:
        role,field = key.rsplit('.',2)[1:]
        n,b = _dimensions(role)
        dtype,dims = ('I8',[n,16*b]) if field=='weight' else ('F8_E8M0',[n,b])
        need(table[key]['dtype']==dtype and table[key]['shape']==dims,'expert schema')
    return spans


def _verify_plane(p,weight,scale,role):
    # Independent inverse: reconstruct adjacent K pairs from the two half-vectors.
    n,b = _dimensions(role)
    need(p.shape==(n,b,17) and p.dtype==np.uint8 and p.flags.c_contiguous,'packed shape')
    need(p[...,0].tobytes()==scale,'scale roundtrip')
    hi = p[...,2::2]
    lo = p[...,1::2]
    recovered = np.empty((n,b,16),'u1')
    recovered[...,:8] = (lo & 15) | (hi << 4)
    recovered[...,8:] = (lo >> 4) | (hi & 240)
    need(recovered.tobytes()==weight,'code roundtrip')


def _plane(weight,scale,role):
    n,b = _dimensions(role)
    need(len(weight)==n*b*16 and len(scale)==n*b,'source length')
    w = np.frombuffer(weight,'u1').reshape(n,b,16)
    e = np.frombuffer(scale,'u1').reshape(n,b)
    low,high = int(e.min()),int(e.max())
    # Both the half-scale and max 6x scale must stay normal finite FP32.
    need(2<=low and high<=252,'scale range')
    # T152 pack: the signed I8 storage is a raw pair of E2M1 nibbles.
    p = np.empty((n,b,17),'u1')
    p[...,0] = e
    p[...,1::2] = (w[...,:8] & 15) | (w[...,8:] << 4)
    p[...,2::2] = (w[...,:8] >> 4) | (w[...,8:] & 240)
    _verify_plane(p,weight,scale,role)
    return p.tobytes(),low,high


def _run(read,stable,write):
    def exact(offset,length):
        v = read(offset,length)
        need(type(v) is bytes and len(v)==length,'short read')
        return v

    length = exact(0,8)
    need(int.from_bytes(length,'little')==HEADER,'header length')
    raw = exact(8,HEADER)
    need(sha(raw)==HEADER_SHA,'header digest')
    spans = _index(raw)
    # Pass one authenticates the entire pinned shard before any writer calls.
    # Save per-field hashes from those same bytes to guard re-reads in pass two.
    whole = hashlib.sha256(length+raw)
    pins = {}
    for key,(start,count) in sorted(spans.items(),key=lambda item:item[1]):
        digest = hashlib.sha256()
        for off in range(0,count,8<<20):
            part = exact(start+off,min(count-off,8<<20))
            whole.update(part)
            digest.update(part)
        if key.startswith(PREFIX):
            pins[key] = digest.hexdigest()
    need(whole.hexdigest()==SHARD_SHA,'shard digest')
    stable()

    def load(key):
        data = exact(*spans[key])
        need(sha(data)==pins[key],'source changed')
        return data

    records = []
    out = hashlib.sha256()
    pos = 0
    for i in range(384):
        for j,role in enumerate(ROLES):
            prefix = PREFIX+f'{i}.{role}.'
            w,s = prefix+'weight',prefix+'scale'
            buf,low,high = _plane(load(w),load(s),role)
            digest = sha(buf)
            need(i or digest==E0[role],'E0 mismatch')
            need(pos==i*STRIDE+j*PLANE and len(buf)==PLANE,'plane extent')
            written = write(pos,buf)
            need(written is None or (type(written) is int and written==PLANE),'short write')
            out.update(buf)
            records.append(dict(id=i,role=role,offset=pos,weight=pins[w],scale=pins[s],
                                scale_min=low,scale_max=high,type39=digest))
            pos += PLANE
            del buf
    stable()
    need(pos==TOTAL,'L0 extent')
    return dict(shard_sha256=whole.hexdigest(),header_sha256=sha(raw),size=pos,
                type39_sha256=out.hexdigest(),planes=records)


def stream(fd,write):
    """Borrow caller's verified read-only private shard FD. No path or publication API.

    write(L0_offset, bytes) must synchronously consume all bytes, returning None
    or an exact count. Any exception invalidates the entire destination. Caller
    must separately re-read/hash the result; returned SHA covers emitted bytes.
    """
    need(type(fd) is int and fd>=0 and callable(write),'arguments')
    def identity():
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_size==SIZE and st.st_nlink==1 and
             st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode) in (0o400,0o600),'private shard')
        need(fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE==os.O_RDONLY,'read-only FD')
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    original = identity()
    def stable():
        need(identity()==original,'shard changed')
    return _run(lambda offset,n:os.pread(fd,n,offset),stable,write)
