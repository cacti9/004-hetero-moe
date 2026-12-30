"""T207: fixed-shape L0 builder library. No CLI, discovery, input paths or self-authorization."""
import ctypes as c
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import types

ROOT=Path(__file__).resolve().parents[2]
PARENT_SIZE=241049124689
PARENT_SHA='8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'
RECEIPT_SHA='47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71'
HEADER_SHA='07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'
LAYOUT_SHA='e18997e6f42ecc8e5cb5eae72b2c9b1aaa7cf9ab0f46d0d7a2853d7d991a94cd'
REV='1589ebaad349c28fa53ee02584ff0b48c1728522'
START=459276288
OLD_L0=2654208000
NEW_L0=7219445760
SUFFIX=112219914240
META_START=245610053632
CLONES=((65536,START-65536,65536), (3113484288,SUFFIX,7678722048),
        (115337068544,241044553728-115337068544,119902568448))


def need(ok,why):
    if not ok: raise ValueError(why)


def hexdigest(data):
    return sha256(data).hexdigest()


def is_sha(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}',s) is not None


def pinned(name,pin):
    path=ROOT/'probes'/name
    raw=path.read_bytes()
    need(hexdigest(raw)==pin,'changed helper')
    mod=types.ModuleType(path.stem)
    exec(compile(raw,str(path),'exec'),mod.__dict__)
    return mod


pack=pinned('fp4_layer_pack/layer_pack.py','e1f032092046697b064e96a7c3c03a6bd77451168207107d8556346d81b7bc62')
stream=pinned('fp4_layer_stream/repack.py','f50fde165102e838dea7467854ce330164b224b2db47dcddba3a249ae4ea7b92')


def parse_stream(raw,pin):
    need(is_sha(pin) and hexdigest(raw)==pin,'external stream pin')
    receipt=json.loads(raw)
    need(pack.canonical(receipt)==raw and set(receipt)=={'header_sha256','shard_sha256','type39_sha256','size','planes'},'canonical stream')
    need(receipt['header_sha256']==stream.HEADER_SHA and receipt['shard_sha256']==stream.SHARD_SHA and
         is_sha(receipt['type39_sha256']) and type(receipt['size']) is int and receipt['size']==NEW_L0==stream.TOTAL,'stream identity')
    planes=receipt['planes']
    need(type(planes) is list and len(planes)==1152,'plane count')
    for j,p in enumerate(planes):
        need(set(p)=={'id','role','offset','weight','scale','scale_min','scale_max','type39'},'plane fields')
        need(all(type(p[k]) is int for k in ('offset','id','scale_min','scale_max')) and
             p['offset']==j*stream.PLANE and p['id']==j//3 and p['role']==stream.ROLES[j%3] and
             2<=p['scale_min']<=p['scale_max']<=252,'plane mapping')
        need(all(is_sha(p[k]) for k in ('weight','scale','type39')) and
             (j>=3 or stream.E0[p['role']]==p['type39']),'plane digest')
    return receipt


def read_stream(pin):
    need(is_sha(pin),'external pin required')
    directory=ROOT/'.scratch/T206'
    need(directory.resolve()==directory,'receipt directory path')
    dfd=os.open(directory,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        pack.private(dfd,True)
        fd=pack.open_input(dfd,'stream.json')
    finally:
        os.close(dfd)
    try:
        st=pack.private(fd)
        need(st.st_size<=2<<20,'stream size')
        raw=pack.read(fd,0,st.st_size)
        return parse_stream(raw,pin)
    finally:
        os.close(fd)


def archive():
    rec=(ROOT/'.scratch/T189/receipt.json').read_bytes()
    need(hexdigest(rec)==RECEIPT_SHA,'T189 archive')
    r=json.loads(rec)
    need(r['expected_sha256']==PARENT_SHA and r['bytes_read']==PARENT_SIZE and
         r['fd_after']==r['fd_before']==r['path_before']==r['path_after'],'T189 continuity')
    folder=ROOT/'.scratch/T049'
    head=(folder/'header').read_bytes()
    need(hexdigest(head)==HEADER_SHA,'T049 header')
    table={}
    for i,name in enumerate(pack.NAMES):
        _,start,n,h,_,_=pack.ENTRY.unpack_from(head,64+128*i)
        table[name]=start,n,h
    need(head==pack.encode(table) and sum(table['meta'][:2])==PARENT_SIZE,'v2 header')
    raw=(folder/'meta').read_bytes()
    layout=(folder/'experts.layout').read_bytes()
    for key,b in (('meta',raw),('experts.layout',layout)):
        need(table[key][1:]==(len(b),sha256(b).digest()),'sample digest')
    return r['fd_after'],table,raw,layout


def new_layout(old):
    lines=old.decode('ascii').splitlines()[1:]
    sizes={16:66,17:74,19:50,22:82,29:56}
    need(len(lines)==40,'layer count')
    src=dst=0
    rows=[]
    for i,line in enumerate(lines):
        layer,g,d,o,n=map(int,line.split())
        need(i==layer and o==src and n==46080*(2*sizes[g]+sizes[d]),'base geometry')
        src+=384*n
        if not layer:
            need((g,d)==(19,19) and src==OLD_L0,'base L0')
            g=d=39; n=stream.STRIDE
        rows.append(f'{i} {g} {d} {dst} {n}\n')
        dst+=384*n
    text=(f'# experts v5: layer gu_type d_type offset blob_bytes (n_expert 384, total {dst})\n'+''.join(rows)).encode()
    need(src==OLD_L0+SUFFIX and dst==NEW_L0+SUFFIX and hexdigest(text)==LAYOUT_SHA,'target geometry')
    return text


def plan(old,raw,layout,receipt,pin):
    need(hexdigest(pack.canonical(receipt))==pin,'receipt changed')
    table=old.copy()
    need(old['experts'][:2]==(START,OLD_L0+SUFFIX),'base range')
    table['experts']=(START,NEW_L0+SUFFIX,None)
    body=new_layout(layout)
    table['experts.layout']=(119900471296,len(body),sha256(body).digest())
    for key in ('gguf','engram','vision/mmproj','dspark/gguf'):
        start,n,h=old[key]
        table[key]=(start+4565499904,n,h)
    overlay=dict(layer=0,experts=384,gu_type=39,d_type=39,parent_sha256=PARENT_SHA,
                 official_revision=REV,shard_sha256=stream.SHARD_SHA,stream_sha256=pin,
                 type39_sha256=receipt['type39_sha256'],layout_sha256=LAYOUT_SHA)
    # Preserve original JSON tokens (including precision), except for top-level name.
    meta=json.loads(raw)
    name='ISTA-1214-L0-MXFP4-'+pin[:16]
    tag=b'"name":'+pack.canonical(meta['name'])
    need(raw.endswith(b'}') and raw.count(tag)==1 and 'l0_overlay' not in meta,'metadata name')
    updated=raw[:-1].replace(tag,b'"name":'+pack.canonical(name),1)+b',"l0_overlay":'+pack.canonical(overlay)+b'}'
    need(json.loads(updated)==dict(meta,name=name,l0_overlay=overlay),'metadata semantics')
    for t in meta['tensors'].values():
        s=t.get('section','gguf')
        need(s in ('gguf','engram') and 0<=t['offset']<t['offset']+t['bytes']<=table[s][1],'tensor bounds')
    table['meta']=(META_START,len(updated),sha256(updated).digest())
    end=pack.HEAD
    for start,n,_ in table.values():
        need(start==pack.align(end) and n>0,'section geometry')
        end=start+n
    need(CLONES[1]==(START+OLD_L0,SUFFIX,START+NEW_L0) and
         CLONES[2]==(old['gguf'][0],old['meta'][0]-old['gguf'][0],table['gguf'][0]) and
         table['gguf'][0]+CLONES[2][1]==META_START,'clone geometry')
    return table,body,updated,end


def identity(fd):
    s=os.fstat(fd)
    return {k:getattr(s,'st_'+k) for k in ('dev','ino','size','ctime_ns','mtime_ns','mode','nlink','uid','gid')}


def source(fd,size):
    flags=fcntl.fcntl(fd,fcntl.F_GETFL)
    need(flags&os.O_ACCMODE==os.O_RDONLY and not flags&(os.O_PATH|os.O_DIRECT),'source not readable read-only')
    i=identity(fd)
    need(i['uid']==os.geteuid() and i['size']==size and i['nlink']==1 and stat.S_ISREG(i['mode']) and
         stat.S_IMODE(i['mode']) in (0o400,0o600),'source stat')
    return i


def coverage(fd,start,n):
    """FIEMAP shared byte runs relative to the clone start; merge fragmentation, skip holes."""
    end=start+n
    at=start
    spans=[]
    while at<end:
        buf=bytearray(32+56*128)
        struct.pack_into('=QQIIII',buf,0,at,end-at,1,0,128,0)
        fcntl.ioctl(fd,0xc020660b,buf)
        count=struct.unpack_from('=I',buf,20)[0]
        if not count: break
        need(count<=128,'FIEMAP count')
        for j in range(count):
            pos,length,flags=struct.unpack_from('=Q8xQ16xI',buf,32+j*56)
            need(length and pos<end and pos+length>at and flags&0x2000 and not flags&0x806,'nonshared or unresolved extent')
            lo=max(at,pos)-start
            at=min(end,pos+length)
            if spans and spans[-1][1]==lo: spans[-1]=(spans[-1][0],at-start)
            else: spans.append((lo,at-start))
        if flags&1: break
    need(spans,'no shared extents')
    return spans


def check_clones(src,dst):
    runs=[]
    for pos,n,target in CLONES:
        expected=coverage(src,pos,n)
        need(coverage(dst,target,n)==expected,'FIEMAP mismatch')
        runs.append(dict(source=pos,size=n,destination=target,shared_bytes=sum(b-a for a,b in expected)))
    return runs


def consume(fd,start,n,*hashers):
    while n:
        chunk=pack.read(fd,start,min(n,8<<20))
        for h in hashers: h.update(chunk)
        start+=len(chunk); n-=len(chunk)


def verify_pack(fd,table,receipt=None):
    """One sequential pass over header, gaps and sections, no payload rereads."""
    head=pack.read(fd,0,pack.HEAD)
    need(head==pack.encode(table),'on-disk header')
    whole=sha256(head)
    end=pack.HEAD
    for name,(offset,n,digest) in table.items():
        need(offset==pack.align(end),'section overlap/gap')
        pad=pack.read(fd,end,offset-end)
        need(pad==bytes(len(pad)),'nonzero section padding')
        whole.update(pad)
        h=sha256()
        if receipt is not None and name=='experts':
            l0=sha256()
            for record in receipt['planes']:
                p=sha256()
                consume(fd,offset+record['offset'],stream.PLANE,whole,h,l0,p)
                need(p.hexdigest()==record['type39'],'stored plane')
            need(l0.hexdigest()==receipt['type39_sha256'],'stored L0')
            consume(fd,offset+NEW_L0,SUFFIX,whole,h)
        else:
            consume(fd,offset,n,whole,h)
        need(h.digest()==digest,'on-disk section '+name)
        end=offset+n
    need(os.fstat(fd).st_size==end,'exact EOF')
    return whole.hexdigest()


def feed(fd,shard_fd,receipt):
    experts=sha256()
    index=0
    def write(offset,data):
        nonlocal index
        need(index<1152 and type(offset) is int and offset==index*stream.PLANE and
             type(data) is bytes and len(data)==stream.PLANE,'stream order')
        need(hexdigest(data)==receipt['planes'][index]['type39'],'emitted plane')
        pack.put(fd,START+offset,data)
        experts.update(data)
        index+=1
        return len(data)
    fresh=stream.stream(shard_fd,write)
    need(index==1152 and pack.canonical(fresh)==pack.canonical(receipt) and
         experts.hexdigest()==receipt['type39_sha256'],'stream mismatch')
    return experts


def bind_suffix(parent_fd,table,experts):
    # Second parent pass: feed only the unchanged suffix into the live new-experts hash.
    h=sha256()
    end=START+OLD_L0
    consume(parent_fd,0,end,h)
    consume(parent_fd,end,SUFFIX,h,experts)
    end+=SUFFIX
    consume(parent_fd,end,PARENT_SIZE-end,h)
    need(h.hexdigest()==PARENT_SHA,'parent rehash')
    table['experts']=(START,NEW_L0+SUFFIX,experts.digest())


def build(parent_fd, shard_fd, out_dir_fd, expected_stream_sha256):
    """Borrow descriptors. Caller must hold locks and provide dedicated, private, trusted directory."""
    dfd=out_dir_fd
    need(all(type(x) is int and x>=0 for x in (parent_fd,shard_fd,dfd)) and
         len({parent_fd,shard_fd,dfd})==3,'descriptors')
    pin=expected_stream_sha256
    receipt=read_stream(pin)
    parent,old,raw,layout=archive()
    table,body,updated,size=plan(old,raw,layout,receipt,pin)
    folder=pack.private(dfd,True)
    fs=(c.c_long*64)()
    need(pack.LIB.fstatfs(dfd,c.byref(fs))==0 and fs[0]&0xffffffff==0x9123683e and fs[1]==4096,'Btrfs 4K')
    need(folder.st_dev==parent['dev'] and not os.listdir(dfd),'fresh same-device directory')
    os.fsync(dfd)
    shard=source(shard_fd,stream.SIZE)
    def stable():
        need(source(parent_fd,PARENT_SIZE)==parent and source(shard_fd,stream.SIZE)==shard,'source changed')
    stable()
    need(verify_pack(parent_fd,old)==PARENT_SHA,'parent SHA')
    stable()
    suffix=secrets.token_hex(16)
    name='ISTA-1214-L0-MXFP4-'+suffix+'.basalt'
    stage='.pending-'+suffix
    out=pack.exclusive(dfd,stage)
    ino=None
    committed=False
    try:
        try:
            ino=os.fstat(out).st_ino
            os.ftruncate(out,size)
            for start,n,target in CLONES: pack.clone(out,parent_fd,start,n,target)
            experts=feed(out,shard_fd,receipt)
            stable()
            bind_suffix(parent_fd,table,experts)
            stable()
            pack.put(out,table['experts.layout'][0],body)
            pack.put(out,META_START,updated)
            pack.put(out,0,pack.encode(table))
            os.fsync(out)
        finally:
            os.close(out)
        fd=pack.open_input(dfd,stage)
        try:
            before=source(fd,size)
            need(before['ino']==ino and before['dev']==folder.st_dev and stat.S_IMODE(before['mode'])==0o600,'staged identity')
            shared=check_clones(parent_fd,fd)
            digest=verify_pack(fd,table,receipt)
            need(identity(fd)==before,'staged mutation')
        finally:
            os.close(fd)
        result=dict(name=name,bytes=size,sha256=digest,layout_sha256=hexdigest(body),meta_sha256=hexdigest(updated),
                    experts_sha256=table['experts'][2].hex(),header_sha256=hexdigest(pack.encode(table)),
                    parent_sha256=PARENT_SHA,shard_sha256=stream.SHARD_SHA,stream_sha256=pin,
                    type39_sha256=receipt['type39_sha256'],clones=shared)
        os.fsync(dfd)
        stable()
        st=os.stat(stage,dir_fd=dfd,follow_symlinks=False)
        need(st.st_ino==ino and st.st_size==size and st.st_ctime_ns==before['ctime_ns'] and
             st.st_nlink==1 and stat.S_ISREG(st.st_mode),'stage swapped')
        if pack.LIB.renameat2(dfd,stage.encode(),dfd,name.encode(),1):
            err=c.get_errno()
            raise OSError(err,os.strerror(err))
        committed=True
        try:
            os.fsync(dfd)
            stable()
            st=os.stat(name,dir_fd=dfd,follow_symlinks=False)
            need(st.st_ino==ino and st.st_size==size and st.st_nlink==1 and st.st_mtime_ns==before['mtime_ns'] and
                 st.st_mode==before['mode'] and st.st_uid==before['uid'],'result changed')
        except BaseException as exc:
            raise RuntimeError('publication uncertain; quarantine '+name) from exc
        return result
    finally:
        if not committed:
            st=os.stat(stage,dir_fd=dfd,follow_symlinks=False)
            need(st.st_ino==ino,'quarantine unexpected stage')
            os.unlink(stage,dir_fd=dfd)
            os.fsync(dfd)
