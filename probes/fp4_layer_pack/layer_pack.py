"""T200: synthetic-only v2/v5 reflink writer. No path CLI or real-model mode."""
import ctypes as c
import fcntl
from hashlib import sha256
import json
import os
import secrets
import stat
import struct

HEADER = struct.Struct('<8sIIQBB6s32s')
ENTRY = struct.Struct('<64sQQ32sB15s')
PAGE, HEAD, ALIGN = 4096, 65536, 2 << 20
NAMES = ('tokenizer/chat_template.jinja', 'tokenizer/merges.txt', 'tokenizer/token_type.json',
         'tokenizer/tokenizer.json', 'tokenizer/vocab.json', 'dense', 'dense.index', 'experts',
         'experts.layout', 'gguf', 'engram', 'vision/mmproj', 'dspark/gguf', 'meta')
BASE, TARGET = 'toy-base.v2', 'toy-L0.v2'
COUNT = 16
GEO = dict(block_count=2, expert_count=COUNT, embedding_length=256, expert_feed_forward_length=256)
OLD = 3 * 256 * 50
NEW = 3 * 2048 * 17
TAIL = 256 * (2*50 + 66)
LENGTH = COUNT * NEW
BASE_LENGTH = COUNT * OLD
SUFFIX = COUNT * TAIL
# Synthetic-only fixtures are smaller than 32 MiB and intentionally not loadable.
MAX = 32 << 20
TOY_BASE = bytes.fromhex('5dc1aab00de8afc4c1eb00608c38b5f625d0e07d19e50700a6e92107270716e6')
TOY_RESULT = bytes.fromhex('40a2bde92dffdfc9e27364b7327363efd7f031c665e0b0491cb0410dab12b2b5')
LIB = c.CDLL(None, use_errno=True)
LIB.renameat2.argtypes = [c.c_int,c.c_char_p,c.c_int,c.c_char_p,c.c_uint]
LIB.renameat2.restype = c.c_int


def need(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def layout(mx):
    kind, size = (39,NEW) if mx else (19,OLD)
    return (f'# experts v5: layer gu_type d_type offset blob_bytes (n_expert {COUNT}, total {COUNT*size+SUFFIX})\n'
            f'0 {kind} {kind} 0 {size}\n1 19 16 {COUNT*size} {TAIL}\n').encode()


def align(n):
    return (n+ALIGN-1)//ALIGN*ALIGN


def encode(table):
    need(tuple(table)==NAMES, 'section order')
    raw = bytearray(HEAD)
    last, length, _ = table['meta']
    HEADER.pack_into(raw,0,b'BASALTMF',2,len(table),last+length,0,0,bytes(6),bytes(32))
    for i,(name,(start,n,h)) in enumerate(table.items()):
        ENTRY.pack_into(raw,64+i*128,name.encode(),start,n,h,0,bytes(15))
    return raw


def put(fd, offset, data):
    view = memoryview(data).cast('B')
    while view:
        n = os.pwrite(fd, view, offset)
        need(n>0, 'short write')
        view, offset = view[n:],offset+n


def read(fd, offset, n):
    b = os.pread(fd,n,offset)
    need(len(b)==n, 'short read')
    return b


def digest(fd, offset, n):
    h = sha256()
    while n:
        size = min(n, 1 << 20)
        h.update(read(fd,offset,size))
        offset, n = offset+size, n-size
    return h.digest()


def private(fd, directory=False):
    st = os.fstat(fd)
    need(st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==(0o700 if directory else 0o600), 'mode')
    if directory:
        need(stat.S_ISDIR(st.st_mode), 'directory')
    else:
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and HEAD<st.st_size<=MAX, 'synthetic file only')
    return st


def verify(fd, mx, expected_hash, expected_meta, expected_l0):
    """Parse from disk, checking canonical single-part layout, digests, metadata and padding."""
    size = private(fd).st_size
    head = read(fd,0,HEAD)
    need(HEADER.unpack_from(head)==(b'BASALTMF',2,14,size,0,0,bytes(6),bytes(32)), 'header')
    need(not any(head[64+14*128:]), 'reserved header')
    end, table = HEAD, {}
    for i,name in enumerate(NAMES):
        key,start,n,h,part,pad = ENTRY.unpack_from(head,64+i*128)
        need(key==name.encode().ljust(64,b'\0') and part==0 and not any(pad), 'section identity')
        need(start==align(end) and 0<n<=size-start,'section bounds')
        need(read(fd,end,start-end)==bytes(start-end),'padding')
        need(digest(fd,start,n)==h,'section hash: '+name)
        table[name] = start,n,h
        end = start+n
    need(end==size,'trailing bytes')
    need(read(fd,*table['experts.layout'][:2])==layout(mx),'v5 geometry')
    start,n,_ = table['experts']
    first = LENGTH if mx else BASE_LENGTH
    need(n==first+SUFFIX and digest(fd,start,first)==expected_l0,'L0 payload')
    payload = read(fd,*table['meta'][:2])
    need(payload==canonical(expected_meta) and json.loads(payload)['geometry']==GEO,'metadata')
    whole = digest(fd,0,size)
    need(whole==expected_hash,'pack digest')
    return table


def clone(dst,src,start,n,target):
    need(n>0 and not (start%PAGE or target%PAGE or n%PAGE), 'clone alignment')
    need(os.fstat(dst).st_dev==os.fstat(src).st_dev and os.fstat(src).st_ino!=os.fstat(dst).st_ino,'clone identity')
    # No zero-length (to EOF) or byte-copy fallback.
    fcntl.ioctl(dst,fcntl.FICLONERANGE,struct.pack('=qQQQ',src,start,n,target))


def fill_layer(fd, offset, fill, expected, provenance):
    """Synchronous callback; accepts out-of-order, disjoint L0-relative fragments."""
    spans = []
    active = True
    broken = False
    def writer(at, data):
        nonlocal broken
        try:
            need(active and not broken and type(at) is int and isinstance(data,(bytes,bytearray,memoryview)), 'sink')
            view = memoryview(data).cast('B')
            end = at+len(view)
            need(0<=at<end<=LENGTH and len(spans)<65536, 'L0 bounds')
            need(all(end<=a or at>=b for a,b in spans), 'overlap')
            put(fd,offset+at,view)
            spans.append((at,end))
        except BaseException:
            broken=True
            raise
        return len(view)
    try:
        receipt=fill(writer)
    finally:
        active=False
    need(isinstance(receipt,dict) and receipt.get('size')==LENGTH and
         receipt.get('type39_sha256')==expected.hex() and receipt.get('shard_sha256')==provenance['source_sha256'] and
         sha256(canonical(receipt)).hexdigest()==provenance['receipt_sha256'],'stream receipt')
    need(not broken and sum(b-a for a,b in spans)==LENGTH,'incomplete L0')
    need(digest(fd,offset,LENGTH)==expected,'L0 hash')


def exclusive(dfd,name):
    return os.open(name, os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_RDWR, 0o600, dir_fd=dfd)


def open_input(dfd,name):
    return os.open(name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK, dir_fd=dfd)


def publish(dfd,stage):
    # Linux RENAME_NOREPLACE. Never unlink or replace an existing destination.
    if LIB.renameat2(dfd,stage.encode(),dfd,TARGET.encode(),1):
        err = c.get_errno()
        raise OSError(err,os.strerror(err))


def build(dfd, fill, pins):
    """Toy geometry only; caller holds an exclusive, trusted private directory."""
    need(pins[2:4]==(TOY_BASE,TOY_RESULT), 'synthetic pins only')
    private(dfd,True)
    src = open_input(dfd,BASE)
    stage = '.stage-'+secrets.token_hex(12)
    pending=False
    try:
        base_meta, overlay_meta, base_sha, expected_sha, old_l0, new_l0 = pins
        old=verify(src,False,base_sha,base_meta,old_l0)
        base_stat=private(src)
        out=exclusive(dfd,stage)
        pending=True
        try:
            identity=os.fstat(out).st_ino
            start=old['experts'][0]
            end=start+LENGTH+SUFFIX
            layout_start=align(end)
            text=layout(True)
            after=align(layout_start+len(text))
            delta=after-old['gguf'][0]
            meta_start=old['meta'][0]+delta
            meta=canonical(overlay_meta)
            need(meta_start+len(meta)<=MAX,'size limit')
            os.ftruncate(out,meta_start+len(meta))
            clone(out,src,HEAD,start-HEAD,HEAD)
            provenance=overlay_meta['synthetic_overlay']
            need(provenance['parent_sha256']==base_sha.hex() and overlay_meta['name']!=base_meta['name'] and
                 set(overlay_meta)==set(base_meta)|{'synthetic_overlay'} and
                 all(overlay_meta[k]==v for k,v in base_meta.items() if k!='name'),'identity')
            fill_layer(out,start,fill,new_l0,provenance)
            clone(out,src,start+BASE_LENGTH,SUFFIX,start+LENGTH)
            put(out,layout_start,text)
            clone(out,src,old['gguf'][0],old['meta'][0]-old['gguf'][0],after)
            put(out,meta_start,meta)
            table=old.copy()
            for name in ('gguf','engram','vision/mmproj','dspark/gguf'):
                off,n,h=old[name]
                table[name]=off+delta,n,h
            table['experts']=start,end-start,digest(out,start,end-start)
            table['experts.layout']=layout_start,len(text),sha256(text).digest()
            table['meta']=meta_start,len(meta),sha256(meta).digest()
            put(out,0,encode(table))
            os.fsync(out)
        finally:
            os.close(out)
        fd=open_input(dfd,stage)
        try:
            need(private(fd).st_ino==identity,'staged inode changed')
            checked=verify(fd,True,expected_sha,overlay_meta,new_l0)
            for key in NAMES:
                if key not in ('experts','experts.layout','meta'):
                    need(checked[key][1:]==old[key][1:],'unchanged payload')
            need(digest(fd,start+LENGTH,SUFFIX)==digest(src,start+BASE_LENGTH,SUFFIX),'suffix')
        finally:
            os.close(fd)
        need(os.stat(BASE,dir_fd=dfd,follow_symlinks=False).st_ino==base_stat.st_ino and
             private(src).st_size==base_stat.st_size and digest(src,0,base_stat.st_size)==base_sha,'parent changed')
        os.fsync(dfd)
        publish(dfd,stage)
        pending=False
        try:
            os.fsync(dfd)
        except OSError as e:
            raise OSError(e.errno, 'published; durability unknown, quarantine target') from e
        return expected_sha.hex()
    finally:
        try:
            if pending:
                os.unlink(stage,dir_fd=dfd)
                os.fsync(dfd)
        finally:
            os.close(src)
