"""T206: read only T197, discard type39 bytes after an independent full inverse."""
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import stat
import struct
import sys

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[name] = '1'
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT/'.scratch/T197'
OUT = ROOT/'.scratch/T206'
RAW = SRC/'model-00003-of-00048.safetensors'
SHA = 'd21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab'
HEADER = 'e5a97e1f5b744cbe4fa4f640947e22dafe2ffcfc21a2de6e8792f6503cddf3f4'


def need(ok,why):
    if not ok:
        raise ValueError(why)


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def scalar(weight,scale,packed,blocks):
    # Two K blocks on each of three rows. Compare FP32 bits including -0.
    mags = (0.,.5,1.,1.5,2.,3.,4.,6.)
    rows = len(scale)//blocks
    for row in (0,rows//2,rows-1):
        for b in (row*blocks,(row+1)*blocks-1):
            for lane in range(32):
                code = (weight[b*16+lane//2]>>(4*(lane%2)))&15
                value = math.ldexp((-1. if code>=8 else 1.)*mags[code%8],scale[b]-127)
                q = (packed[b*17+1+lane%16]>>(4*(lane//16)))&15
                doubled = (0,1,2,3,4,6,8,12)[q%8]
                got = math.ldexp((-1. if q>=8 else 1.)*doubled,packed[b*17]-128)
                need(struct.pack('<f',got)==struct.pack('<f',value),'scalar mismatch')


class Discard:
    def __init__(self,fd):
        self.fd = fd
        need(os.pread(fd,8,0)==struct.pack('<Q',259112),'header extent')
        raw = os.pread(fd,259112,8)
        need(sha(raw)==HEADER,'header pin')
        self.index = json.loads(raw)
        self.records = []
        self.digest = hashlib.sha256()
        self.end = 0
        self.seen = set()

    def read(self,key,dtype,shape):
        need(key not in self.seen,'duplicate field')
        self.seen.add(key)
        meta = self.index[key]
        a,b = meta['data_offsets']
        need(meta['dtype']==dtype and meta['shape']==shape and b-a==math.prod(shape),'field schema')
        raw = os.pread(self.fd,b-a,259120+a)
        need(len(raw)==b-a,'short field')
        return raw

    def __call__(self,pos,data):
        i,slot = divmod(len(self.records),3)
        name = ('w1','w3','w2')[slot]
        need(i<384 and pos==self.end==i*18800640+slot*6266880,'callback order')
        need(type(data) is bytes and len(data)==6266880,'callback size')
        rows,k = (5120,2304) if slot==2 else (2304,5120)
        key = f'layers.0.ffn.experts.{i}.{name}.'
        w = self.read(key+'weight','I8',[rows,k//2])
        s = self.read(key+'scale','F8_E8M0',[rows,k//32])
        # Independent of T198's strided half-vector inverse. Extract each code
        # in logical K order, then combine consecutive lanes in source order.
        p = np.frombuffer(data,'u1').reshape(rows,k//32,17)
        codes = np.concatenate([p[:,:,1:]%16,p[:,:,1:]>>4],axis=2)
        adjacent = codes[:,:,::2]+16*codes[:,:,1::2]
        need(adjacent.tobytes()==w and p[:,:,0].tobytes()==s,'all-byte inverse')
        scalar(w,s,data,k//32)
        self.records.append(dict(id=i,role=name,offset=pos,weight=sha(w),scale=sha(s),
                                 type39=sha(data),scale_min=int(p[:,:,0].min()),scale_max=int(p[:,:,0].max())))
        self.end += len(data)
        self.digest.update(data)
        return len(data)

    def verify(self,result):
        need(self.end==7219445760 and len(self.records)==1152,'coverage')
        need(self.seen=={key for key in self.index if key.startswith('layers.0.ffn.experts.')},'field coverage')
        need(result==dict(shard_sha256=SHA,header_sha256=HEADER,size=self.end,
                          type39_sha256=self.digest.hexdigest(),planes=self.records),'receipt mismatch')


def main():
    need(len(os.sched_getaffinity(0))==1 and os.nice(0)>=10,'CPU policy')
    for d in (SRC,OUT):
        st = d.lstat()
        need(d.resolve()==d and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and
             stat.S_IMODE(st.st_mode)==0o700,'directory')
    dest = OUT/'stream.json'
    need(not dest.exists() and not dest.is_symlink(),'existing receipt')
    need(sha((HERE/'repack.py').read_bytes())=='f50fde165102e838dea7467854ce330164b224b2db47dcddba3a249ae4ea7b92','T198 source')
    sys.path.insert(0,str(HERE))
    import repack
    fd = os.open(RAW,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        sink = Discard(fd)
        result = repack.stream(fd,sink)
        sink.verify(result)
    finally:
        os.close(fd)
    raw = json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    with dest.open('xb') as f:
        need(f.write(raw)==len(raw),'short receipt')
        f.flush()
        os.fsync(f.fileno())
    need(dest.read_bytes()==raw,'receipt readback')
    print('receipt',len(raw),sha(raw))
    print('type39',sink.end,result['type39_sha256'])
    print('planes',len(sink.records),'scalar lanes',len(sink.records)*192)
    for role in ('w1','w3','w2'):
        planes = [p for p in sink.records if p['role']==role]
        print(role,len(planes),min(p['scale_min'] for p in planes),max(p['scale_max'] for p in planes))
    print('maxrss_KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__=='__main__':
    main()
