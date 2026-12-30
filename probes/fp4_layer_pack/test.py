"""CPU-only synthetic tests. All filesystem tests live below .scratch/T200."""
import ctypes as c
import errno
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import struct
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import layer_pack as lp

ROOT=Path(__file__).resolve().parents[2]/'.scratch/T200'


def check(ok):
    if not ok:
        raise AssertionError('fixture mismatch')


def reject(call,msg=None):
    try:
        call()
    except (ValueError,OSError) as e:
        if msg is not None: check(msg in str(e))
        return
    raise AssertionError('accepted invalid input')


def shared(fd,offset,n):
    # FIEMAP_FLAG_SYNC. Inspect only extent flags and logical coverage for our toy range.
    info=bytearray(32+32*56)
    struct.pack_into('=QQIIII',info,0,offset,n,1,0,32,0)
    fcntl.ioctl(fd,0xc020660b,info)
    count=struct.unpack_from('=I',info,20)[0]
    end=offset
    for i in range(count):
        start,span,flags=struct.unpack_from('=Q8xQ16xI',info,32+56*i)
        check(start<=end and flags&0x2000)
        end=start+span
    check(end>=offset+n)


def smoke(dfd):
    fs=(c.c_long*64)()
    check(lp.LIB.fstatfs(dfd,c.byref(fs))==0 and fs[0]&0xffffffff==0x9123683e and fs[1]==4096)
    s=lp.exclusive(dfd,'a')
    d=lp.exclusive(dfd,'b')
    try:
        raw=random.Random(200).randbytes(65536)
        lp.put(s,0,raw);os.fsync(s)
        lp.put(d,0,b'X'*65536);os.fsync(d)
        lp.clone(d,s,4096,8192,16384);os.fsync(d)
        shared(s,4096,8192);shared(d,16384,8192)
        check(lp.read(d,0,65536)==b'X'*16384+raw[4096:12288]+b'X'*40960)
        lp.put(d,16384,b'Y'*4096);os.fsync(d)
        check(lp.read(s,0,65536)==raw)
        lp.put(s,8192,b'Z'*4096);os.fsync(s)
        check(lp.read(d,16384,8192)==b'Y'*4096+raw[8192:12288])
        for start,n,to in [(1,4096,8192),(4096,0,8192),(4096,4,8192),(4096,4096,2)]:
            reject(lambda:lp.clone(d,s,start,n,to),'alignment')
    finally:
        os.close(d);os.close(s)
    print('Btrfs 4096: shifted FICLONERANGE, FIEMAP SHARED on both, independent writes PASS')


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def reference(sections):
    # Deliberately separate byte oracle: append sections, then patch fixed fields.
    data=bytearray(65536); data[:8]=b'BASALTMF'
    struct.pack_into('<II',data,8,2,14)
    for i,(key,payload) in enumerate(sections.items()):
        data.extend(bytes((-len(data))%2097152))
        at=64+i*128
        data[at:at+len(key)]=key.encode()
        struct.pack_into('<QQ',data,at+64,len(data),len(payload))
        data[at+80:at+112]=sha256(payload).digest()
        data.extend(payload)
    struct.pack_into('<Q',data,16,len(data))
    return data


def fixtures():
    rng=random.Random(200)
    sections={name:rng.randbytes(8193+i) for i,name in enumerate(lp.NAMES)}
    iq=bytes.fromhex('0014')+bytes(48)
    old=iq*(16*3*256)
    tail=(iq*512+(bytes.fromhex('0014')+bytes(64))*256)*16
    sections['experts']=old+tail
    sections['experts.layout']=b'# experts v5: layer gu_type d_type offset blob_bytes (n_expert 16, total 1294336)\n0 19 19 0 38400\n1 19 16 614400 42496\n'
    meta=dict(name='synthetic',version=2,format='basalt',geometry=lp.GEO,sources=['toy'],
              tensors={'probe':dict(section='gguf',offset=15,bytes=100)})
    sections['meta']=encode(meta)
    base=reference(sections); parent=sha256(base).digest()
    planes=[(bytes([119+i%4])+rng.randbytes(16))*2048 for i in range(48)]
    mx=b''.join(planes)
    receipt=dict(size=len(mx),type39_sha256=sha256(mx).hexdigest(),shard_sha256=sha256(b'toy source').hexdigest(),
                 planes=[sha256(p).hexdigest() for p in planes])
    derived=dict(meta,name='synthetic-L0',synthetic_overlay=dict(parent_sha256=parent.hex(),
                 source_sha256=receipt['shard_sha256'],receipt_sha256=sha256(encode(receipt)).hexdigest()))
    sections['experts']=mx+tail
    sections['experts.layout']=b'# experts v5: layer gu_type d_type offset blob_bytes (n_expert 16, total 2351104)\n0 39 39 0 104448\n1 19 16 1671168 42496\n'
    sections['meta']=encode(derived)
    expected=reference(sections)
    pins=(meta,derived,parent,sha256(expected).digest(),sha256(old).digest(),sha256(mx).digest())
    return base,expected,pins,mx,receipt


def exercise(root,dfd):
    base,expected,pins,mx,receipt=fixtures()
    path=root/lp.BASE;target=root/lp.TARGET
    with path.open('xb') as f: f.write(base);f.flush();os.fsync(f.fileno())
    def fill(writer):
        for i in reversed(range(48)):
            start=i*34816
            check(writer(start,mx[start:start+34816])==34816)
        return receipt
    def fail(f,msg=None):
        reject(lambda:lp.build(dfd,f,pins),msg)
        check(not target.exists() and not list(root.glob('.stage-*')))
    for off,data in [(-1,b'a'),(len(mx),b'a'),(True,b'a'),(0,b''),(0,'bad')]:
        fail(lambda w:w(off,data))
    fail(lambda w:(w(0,mx[:-1]),receipt)[1],'incomplete')
    fail(lambda w:(w(0,mx),w(2,b'a')),'overlap')
    fail(lambda w:(w(0,b'x'+mx[1:]),receipt)[1],'L0 hash')
    fail(lambda w:(w(0,mx),dict(receipt,planes=[]))[1],'receipt')
    def swallowed(w):
        w(0,mx)
        reject(lambda:w(0,b'1'))
        return receipt
    fail(swallowed,'incomplete')
    with patch.object(lp,'clone',side_effect=OSError(errno.EOPNOTSUPP,'clone unavailable')): fail(fill,'clone unavailable')
    with patch.object(lp.os,'fsync',side_effect=OSError(errno.EIO,'sync error')): fail(fill,'sync error')
    with patch.object(lp.os,'pwrite',return_value=0): fail(fill,'short write')
    with path.open('r+b') as f:
        for pos in (8,64+64,64+80,65536,16777216,len(base)-1):
            os.pwrite(f.fileno(),bytes([base[pos]^1]),pos)
            fail(fill)
            os.pwrite(f.fileno(),base[pos:pos+1],pos)
    os.link(path,root/'alias'); fail(fill,'synthetic file'); (root/'alias').unlink()
    # Occupy final name during the callback, after staging has begun.
    def race(w):
        target.write_bytes(b'must survive')
        return fill(w)
    reject(lambda:lp.build(dfd,race,pins),'File exists')
    check(target.read_bytes()==b'must survive' and not list(root.glob('.stage-*')));target.unlink()
    target.symlink_to(lp.BASE)
    reject(lambda:lp.build(dfd,fill,pins),'File exists');check(target.is_symlink());target.unlink()
    reject(lambda:lp.build(dfd,fill,pins[:2]+(bytes(32),)+pins[3:]),'synthetic pins only')
    # A directory flush after commit cannot safely roll publication back.
    real_sync=os.fsync
    def post_commit(fd):
        if fd==dfd and target.exists(): raise OSError(errno.EIO,'late flush')
        real_sync(fd)
    with patch.object(lp.os,'fsync',side_effect=post_commit):
        reject(lambda:lp.build(dfd,fill,pins),'durability unknown')
    check(target.read_bytes()==expected)
    target.unlink()  # test-owned quarantine only, never a builder action
    late=[]
    def retain(w):
        late.append(w)
        return fill(w)
    out=lp.build(dfd,retain,pins)
    reject(lambda:late[0](0,b'x'),'sink')
    check(target.read_bytes()==expected and out==sha256(expected).hexdigest())
    reject(lambda:lp.build(dfd,fill,pins),'File exists')
    check(path.read_bytes()==base and target.read_bytes()==expected and not list(root.glob('.stage-*')))
    check(target.stat().st_mode&0o777==0o600 and target.stat().st_ino!=path.stat().st_ino)
    print('synthetic base',len(base),pins[2].hex(),'overlay',len(expected),out)
    print('independent full-byte reference, callback, hash, corruption, sync, rollback and exclusive publish checks PASS')


def main():
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True,mode=0o700)
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        fd=os.open(d,os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            smoke(fd)
            exercise(Path(d),fd)
        finally:
            os.close(fd)


if __name__=='__main__': main()
