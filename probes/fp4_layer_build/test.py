"""T207 metadata checks + memory-only mocks. Never calls build or publishes files."""
from hashlib import sha256
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build as b


def check(ok):
    if not ok: raise AssertionError('test invariant')


def reject(call):
    try: call()
    except (ValueError,OSError): return
    raise AssertionError('invalid input accepted')


def metadata(pin):
    parent,old,raw,layout=b.archive()
    receipt=b.read_stream(pin)
    table,text,updated,end=b.plan(old,raw,layout,receipt,pin)
    check(parent['size']==b.PARENT_SIZE and len(text)==1233)
    check([table[k][0] for k in b.pack.NAMES[7:]]==[459276288,119900471296,119902568448,
                                                        126064001024,236659408896,237632487424,245610053632])
    check(end==245614625131 and all(x>0 and x%4096==0 for run in b.CLONES for x in run))
    check(table['experts'][:2]==(459276288,119439360000))
    print('metadata-only plan',end,'meta bytes',len(updated),'sha256',b.hexdigest(updated))
    print('layout',b.hexdigest(text),'stream',pin,'cloned logical bytes',sum(r[1] for r in b.CLONES))
    reject(lambda:b.read_stream(''))
    encoded=b.pack.canonical(receipt)
    reject(lambda:b.parse_stream(encoded,'0'*64))
    reject(lambda:b.parse_stream(encoded+b'\n',b.hexdigest(encoded+b'\n')))
    for key,value in [('id',2),('id',False),('role','w2'),('offset',1),('scale_min',0),('type39','1'*64)]:
        bad=b.pack.canonical(dict(receipt,planes=[dict(receipt['planes'][0],**{key:value})]+receipt['planes'][1:]))
        reject(lambda:b.parse_stream(bad,b.hexdigest(bad)))
    reject(lambda:b.new_layout(layout.replace(b'0 19 19',b'0 16 19',1)))


def descriptors():
    import os
    ident=dict(uid=os.geteuid(),nlink=1,size=10,mode=0o100600)
    with patch.object(b.fcntl,'fcntl',return_value=os.O_RDONLY),patch.object(b,'identity',return_value=ident):
        check(b.source(42,10)==ident)
        reject(lambda:b.source(42,11))
        for bad in (dict(nlink=2),dict(uid=os.geteuid()+1),dict(mode=0o100640),dict(mode=0o040600)):
            with patch.object(b,'identity',return_value=dict(ident,**bad)):
                reject(lambda:b.source(42,10))
        for flags in (os.O_RDWR,os.O_WRONLY,os.O_PATH,os.O_DIRECT):
            with patch.object(b.fcntl,'fcntl',return_value=flags):
                reject(lambda:b.source(42,10))


def fiemap():
    def extents(rows):
        def ioctl(fd,op,buf):
            check(op==0xc020660b and fd==42)
            struct.pack_into('=I',buf,20,len(rows))
            for j,(pos,size,flags) in enumerate(rows):
                struct.pack_into('=Q8xQ16xI',buf,32+j*56,pos,size,flags)
        return patch.object(b.fcntl,'ioctl',ioctl)
    with extents([(0,8192,8192),(8192,4096,8192),(16384,8192,8193)]):
        check(b.coverage(42,4096,16384)==[(0,8192),(12288,16384)])
    for flags in (1,8195,8197,10241):
        with extents([(0,8192,flags)]): reject(lambda:b.coverage(42,0,8192))
    with patch.object(b,'coverage',side_effect=[[(0,1)],[(1,2)]]): reject(lambda:b.check_clones(1,2))


def hashes():
    # Small simulated parent and new plane stream. All data stays in RAM.
    original=bytes(range(111)); planes=[i.to_bytes(2,'little') for i in range(1152)]
    joined=b''.join(planes)
    receipt={'planes':[dict(type39=b.hexdigest(p)) for p in planes],'type39_sha256':b.hexdigest(joined)}
    def emit(fd,write):
        for i,data in enumerate(planes): check(write(2*i,data)==2)
        return receipt
    written=bytearray()
    def put(fd,off,data):
        check(off==b.START+len(written));written.extend(data)
    with patch.object(b.stream,'PLANE',2),patch.object(b.stream,'stream',emit),patch.object(b.pack,'put',put):
        experts=b.feed(1,2,receipt)
        check(written==joined)
        with patch.object(b.stream,'stream',lambda fd,w:w(2,b'xx')): reject(lambda:b.feed(1,2,receipt))
        with patch.object(b.stream,'stream',lambda fd,w:w(0,b'xx')): reject(lambda:b.feed(1,2,receipt))
        with patch.object(b.stream,'stream',lambda fd,w:receipt): reject(lambda:b.feed(1,2,receipt))
    table={}; calls=[]
    def rd(fd,pos,n):
        calls.append((pos,n));return original[pos:pos+n]
    with patch.multiple(b,START=8,OLD_L0=7,SUFFIX=13,PARENT_SIZE=len(original),PARENT_SHA=b.hexdigest(original)),patch.object(b.pack,'read',rd):
        b.bind_suffix(1,table,experts)
        check(calls==[(0,15),(15,13),(28,83)])
        check(table['experts'][2]==sha256(joined+original[15:28]).digest())
    table={}; data=bytearray(b.pack.HEAD)
    for key in b.pack.NAMES:
        v=joined+original[15:28] if key=='experts' else key.encode()
        data.extend(bytes(-len(data)%b.pack.ALIGN))
        table[key]=(len(data),len(v),sha256(v).digest());data.extend(v)
    data[:b.pack.HEAD]=b.pack.encode(table)
    calls=[]
    def fake_read(fd,off,n):
        calls.append((off,n));return bytes(data[off:off+n])
    expected=dict(receipt,planes=[dict(p,offset=2*i) for i,p in enumerate(receipt['planes'])])
    with patch.multiple(b,NEW_L0=len(joined),SUFFIX=13),patch.object(b.stream,'PLANE',2),patch.object(b.pack,'read',fake_read),patch.object(b.os,'fstat',return_value=SimpleNamespace(st_size=len(data))):
        check(b.verify_pack(42,table,expected)==b.hexdigest(data))
        end=0
        for pos,n in calls:
            check(pos==end);end+=n
        check(end==len(data))
        for pos in (8,65536,table['experts'][0],table['experts'][0]+len(joined),len(data)-1):
            data[pos]^=1
            reject(lambda:b.verify_pack(42,table,expected))
            data[pos]^=1


if __name__=='__main__':
    metadata(sys.argv[1]); descriptors(); fiemap(); hashes()
    print('PASS metadata / descriptor and FIEMAP mocks / ordered sink / single-pass hashes / corruption. No payload or publication.')
