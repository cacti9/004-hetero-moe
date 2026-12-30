"""T279: bounded lossless CPU-cache experiment. No engine, no serialized payloads."""
from compression import zstd
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import numpy as np

LAB=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(LAB/'scripts'))
from fp4_serial_pair import leases,g
SIZE={16:66,17:74,19:50,22:82,29:56}
BLOCKS=5120*2304//256
COORDS=(0,383)
ARMS={f'{name}{level}':(name=='shuffle',level) for name in ('raw','shuffle') for level in (1,6)}


def check(ok,why):
    if not ok:raise ValueError(why)


def widths(gu,down):return SIZE[gu],SIZE[gu],SIZE[down]


def shuffle(raw,steps,inverse=False,count=BLOCKS):
    check(len(raw)==sum(steps)*count,'geometry')
    result=[];off=0
    for width in steps:
        a=np.frombuffer(raw,dtype=np.uint8,count=count*width,offset=off)
        result.append(a.reshape((width,count) if inverse else (count,width)).T.tobytes())
        off+=count*width
    return b''.join(result)


def test():
    raw=bytes(range(18));s=shuffle(raw,(2,2,2),count=3)
    check(s==bytes([0,2,4,1,3,5,6,8,10,7,9,11,12,14,16,13,15,17]),'permutation')
    check(shuffle(s,(2,2,2),True,3)==raw,'inverse')
    for gu in SIZE:
        for down in SIZE:
            w=widths(gu,down);b=np.random.default_rng(gu+down).bytes(31*sum(w))
            check(shuffle(zstd.decompress(zstd.compress(shuffle(b,w,count=31))),w,True,31)==b,'round trip')
    try:shuffle(b[:-1],w,count=31)
    except ValueError:return
    raise ValueError('accepted short')


def authenticated(f):
    def verified(buf,pin):
        check(hashlib.sha256(buf).hexdigest()==pin,'sample identity')
        return buf
    g.pack_id()
    verified((LAB/'.scratch/T189/receipt.json').read_bytes(),'47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71')
    h=verified(os.pread(f,65536,0),'07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a')
    n=struct.unpack_from('<I',h,12)[0]
    dirs=[struct.unpack_from('<64sQQ',h,64+128*i) for i in range(n)]
    (base,total),=[(off,size) for key,off,size in dirs if key.rstrip(b'\0')==b'experts']
    (off,size),=[(off,size) for key,off,size in dirs if key.rstrip(b'\0')==b'experts.layout']
    check(total==114874122240 and base+total<=off and off==115334971392 and size<4096,'section')
    layout=verified(os.pread(f,size,off),'3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b')
    rows=[];pos=0
    for line in layout.decode('ascii').splitlines()[1:]:
        layer,gu,down,start,blob=map(int,line.split())
        check(layer==len(rows) and start==pos and blob==sum(widths(gu,down))*BLOCKS,'layout')
        rows.append((layer,gu,down,base+start,blob));pos+=384*blob
    check(pos==total and len(rows)==40,'coverage')
    return rows


def run():
    out=[];pack=g.config.PACK
    with ExitStack() as stack:
        for task,mode in [('T042',fcntl.LOCK_EX),('T050',fcntl.LOCK_SH)]:
            lock=stack.enter_context((LAB/'.scratch'/task/'download.lock').open('rb'))
            fcntl.flock(lock,mode|fcntl.LOCK_NB)
        held=stack.enter_context(leases((pack,)))
        fh=stack.enter_context(pack.open('rb'));fd=fh.fileno()
        check(os.path.samestat(os.fstat(fd),pack.lstat()),'pack binding')
        rows=authenticated(fd)
        for layer,gu,down,base,length in rows:
            for expert in COORDS:
                held();g.pack_id()
                raw=os.pread(fd,length,base+length*expert)
                check(len(raw)==length,'short read')
                w=widths(gu,down);t=shuffle(raw,w)
                record=dict(layer=layer,expert=expert,types=f'{gu}/{down}',length=length)
                for arm,(trans,level) in ARMS.items():
                    compressed=zstd.compress(t if trans else raw,level=level)
                    decoded=zstd.decompress(compressed)
                    check((shuffle(decoded,w,True) if trans else decoded)==raw,'mismatch')
                    record[arm]=len(compressed)
                out.append(record)
        check(rows==authenticated(fd),'continuity');held()
    return out


def summary(out):
    n=sum(r['length'] for r in out)
    check(len(out)==80 and n==598302720,'sample')
    for arm in ARMS:
        def cost(r):return ((min(r[arm],r['length'])+4095)//4096)*4096+64
        net=n-sum(map(cost,out))
        print(arm,'frame bytes',sum(r[arm] for r in out),'bypassed',sum(r[arm]>=r['length'] for r in out),
              'saved net %',round(100*net/n,5),'GiB at 217,220',*[round(net*h/(2*2**30),5) for h in (217,220)],
              'qualifies',all(net*h/(2*2**30)>=4.068 for h in (217,220)))
        for typ in sorted({r['types'] for r in out}):
            group=[r for r in out if r['types']==typ]
            print(typ,len(group),round(100*(1-sum(map(cost,group))/sum(r['length'] for r in group)),4))


if __name__=='__main__':
    test()
    if sys.argv[1:]==['--test']:print('synthetic checks passed')
    elif sys.argv[1:]==['--screen']:
        target=LAB/'.scratch/T279/sizes.json'
        check(not target.exists() and not target.is_symlink(),'fresh output')
        out=run();summary(out)
        with target.open('x') as f:json.dump(dict(zstd=zstd.zstd_version_info,sizes=out),f,sort_keys=True)
    else:raise SystemExit('choose --test or --screen')
