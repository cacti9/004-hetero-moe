"""T198 tests: private T133 header + E0 only, virtual synthetic shard, discard sink."""
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
from unittest.mock import patch

P = Path(__file__).resolve().parent
sys.path[:0] = [str(P),str(P.parent/'fp4_type39')]
import witness as t152
import repack as r

need = r.need
rejects = 0


def reject(why,f):
    global rejects
    try:
        f()
    except ValueError as exc:
        need(str(exc)==why,'unexpected rejection: '+str(exc))
        rejects += 1
    else:
        raise AssertionError('accepted '+why)


def header():
    path = t152.SRC/'header'
    need(path.resolve()==path and path.stat().st_size==r.HEADER,'header path')
    raw = path.read_bytes()
    need(r.sha(raw)==r.HEADER_SHA,'header pin')
    return raw


def malformed(raw):
    key = r.PREFIX+'0.w1.weight'
    for name in ['384.w1.weight','00.w1.weight','0.w4.weight','0.w1.bias']:
        data = json.loads(raw)
        data[r.PREFIX+name] = data.pop(key)
        reject('expert keys',lambda:r._index(json.dumps(data).encode()))
    for field,value,why in [('shape',[2560,2304],'expert schema'),('dtype','F8_E8M0','expert schema'),
                            ('shape',[True,2560],'shape'),('shape',[2304,2559],'tensor size'),
                            ('data_offsets',[False,3],'offsets'),('data_offsets',[-1,4],'offsets')]:
        data = json.loads(raw)
        data[key][field] = value
        reject(why,lambda:r._index(json.dumps(data).encode()))
    data = json.loads(raw)
    data[key]['data_offsets'] = data[r.PREFIX+'1.w1.weight']['data_offsets']
    reject('gap or overlap',lambda:r._index(json.dumps(data).encode()))
    reject('duplicate key',lambda:r._index(b'{"a":1,"a":2}'))
    reject('header length',lambda:r._run(lambda o,n:bytes(n),None,None))
    reject('header digest',lambda:r._run(lambda o,n:bytes(n) if o else r.HEADER.to_bytes(8,'little'),None,None))
    reject('short read',lambda:r._run(lambda o,n:b'',None,None))
    with (t152.SRC/'header').open('rb') as f:
        reject('private shard',lambda:r.stream(f.fileno(),lambda *_:None))


def grounded():
    for role in r.ROLES:
        w,s = t152.source(role)
        expected = t152.pack(w,s)
        actual,low,high = r._plane(w.tobytes(),s.tobytes(),role)
        need(actual==expected.tobytes() and r.sha(actual)==r.E0[role],'E0 comparison')
        print('E0',role,low,high,r.sha(actual))
    for bad in [0,1,253,254,255]:
        reject('scale range',lambda:r._plane(w.tobytes(),bytes([bad])*s.size,role))
    for col,why in [(0,'scale roundtrip'),(1,'code roundtrip'),(16,'code roundtrip')]:
        p = expected.copy()
        p[-1,-1,col] ^= 128
        reject(why,lambda:r._verify_plane(p,w.tobytes(),s.tobytes(),role))


def fake_fields(key):
    # Unique 32-lane pattern for each (ID,projection), including both zero signs.
    i,role,_ = key.split('.')[-3:]
    number = int(i)*3+('w1','w3','w2').index(role)
    payload = number.to_bytes(2,'little')+bytes.fromhex('80 10 32 54 76 98 ba dc fe 03 79 e2 b1 60')
    scale = bytes([2+number%251])
    return payload,scale


def expected_plane(i,j):
    # Direct lane definition, not T152 slicing or the production inverse.
    block,scale = fake_fields(f'{i}.{("w1","w3","w2")[j]}.weight')
    codes = [x for b in block for x in (b%16,b//16)]
    return (scale+bytes(codes[l]+16*codes[l+16] for l in range(16)))*368640


def synthetic(raw):
    table = json.loads(raw)
    sizes = {v['data_offsets'][0]+259120:(k,v['data_offsets'][1]-v['data_offsets'][0]) for k,v in table.items()}
    header_length = len(raw).to_bytes(8,'little')
    count = 0
    def read(offset,n):
        if offset==0: return header_length
        if offset==8: return raw
        if offset in sizes:
            key,length = sizes[offset]
            if key.startswith('layers.0.ffn.experts.'):
                need(n==length,'synthetic size')
                w,s = fake_fields(key)
                return (w if key.endswith('.weight') else s)*368640
        return bytes(n)
    # Independent full-shard pass in physical offset order, including zeros for non-targets.
    h = hashlib.sha256(header_length+raw)
    for start,(name,n) in sorted(sizes.items()):
        h.update(read(start,n))
    e0 = {name:r.sha(expected_plane(0,j)) for j,name in enumerate(('w1','w3','w2'))}
    def sink(pos,blob):
        nonlocal count
        i,j = divmod(count,3)
        need(type(blob) is bytes and pos==18800640*i+6266880*j,'callback offset')
        need(blob==expected_plane(i,j),'callback data')
        count += 1
        return len(blob)
    def fake_pread(fd,n,offset):
        need(fd==borrowed,'FD replaced')
        return read(offset,n)
    # Empty sparse inode only: no materialized shard, no file sink.
    with tempfile.NamedTemporaryFile(dir=P.parents[1]/'.scratch/T198') as temp:
        fd = temp.fileno()
        os.ftruncate(fd,r.SIZE)
        os.fchmod(fd,0o600)
        reject('read-only FD',lambda:r.stream(fd,sink))
        borrowed = os.open(temp.name,os.O_RDONLY)
        try:
            with patch.object(r,'SHARD_SHA',h.hexdigest()),patch.object(r,'E0',e0),patch.object(os,'pread',fake_pread):
                result = r.stream(borrowed,sink)
            need(os.lseek(borrowed,0,os.SEEK_CUR)==0,'FD position')
        finally:
            os.close(borrowed)
    need(count==1152 and len(result['planes'])==count and result['size']==7219445760,'L0 size')
    for number,item in enumerate(result['planes']):
        need(item['id']==number//3 and item['role']==('w1','w3','w2')[number%3] and
             item['offset']==6266880*number,'manifest mapping')
    print('synthetic',count,result['size'],result['shard_sha256'],result['type39_sha256'])
    # Force early failure paths using the same virtual input. Never bypass
    # the production pin except inside this test's scoped synthetic mocks.
    bad_key = r.PREFIX+'0.w1.weight'
    bad_off = table[bad_key]['data_offsets'][0]+259120
    seen = False
    def edited(offset,n):
        nonlocal seen
        if offset==bad_off:
            if seen: return bytes(n)
            seen = True
        return read(offset,n)
    def forbidden(*args): raise AssertionError('premature write')
    reject('shard digest',lambda:r._run(read,lambda:None,forbidden))
    with patch.object(r,'SHARD_SHA',h.hexdigest()):
        reject('source changed',lambda:r._run(edited,lambda:None,forbidden))
        reject('E0 mismatch',lambda:r._run(read,lambda:None,forbidden))
        with patch.object(r,'E0',e0):
            reject('short write',lambda:r._run(read,lambda:None,lambda pos,buf:1))


if __name__=='__main__':
    raw = header()
    malformed(raw)
    grounded()
    synthetic(raw)
    print('rejected',rejects,'maxrss_KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
