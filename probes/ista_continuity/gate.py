"""T187: bounded CPU continuity check. No captures, engine or weight export."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import sys

os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
LIMIT = 2 << 30
for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'BLIS_NUM_THREADS'):
    os.environ[name] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
S = ROOT / '.scratch'
PACK = S / 'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
SIZE, BLOB = 241049124689, 6912000
EXPERTS = (459276288, 114874122240)
META = ((0, 65536), (241044553728, 4570961), (115334971392, 1229))
HEADER = '07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'
PIN = 'd65d9efb2c6c818f4d7959f5ed4ff96b2999d3d6860013281d75c9f7e634d39d'
LEDGERS = ('4a87092d5a22d8de5fb64ac92d3afd56b7e8c92ecfafcb7407fd32a09d04d287',
           '123ea9135df471f4fdd3b6d3fdf65c320f1fceaeefbc1ca220603709ab58e235',
           '1727e1b7e35e028023699359bfcd19ce2ad3e272dd5deadb5345dee542cf4b23')
SOURCES = (('ista_provider/reference.cpp', 'ffbee3a9004c50c6b6222259b55b642f06f32e33bb2c75bcfb2a543262a5b1cf'),
           ('ista_override_engine/t158.hpp', '1290c61bc28338415656cda3a25026bb31ecc20ffe49a4838689b18775fc1c69'),
           ('ista_qb2/formats.py', 'de6281fc0f5b9cd24ce40780cc002704e1d2fb48b6b923aa15820e08c19a29ff'),
           ('iq_source/alignment.py', '807c7949db5d0430a182ef3cc85c419a9559626373f27631e67c2df48ead33d6'))
GRID = '07540ffc1aeaf6ad4d97e96b0fcc765aae39671d4ae4a27bbd0e796fde167c6a'
VERSION = b'T163.v1:I-IQ1S-T054/F-E2M1-T137/MSE-T142-KN-no-gain;gate,up,down;5120x2304;clamp10;SiLU;FP32-K64-noFMA'
ROLES = (('w1', 2304, 5120), ('w3', 2304, 5120), ('w2', 5120, 2304))
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


class Reject(ValueError):
    pass


def need(ok):
    if not ok:
        raise Reject('continuity failure')


def sha(x):
    return hashlib.sha256(x).digest()


def checked(raw, expected):
    need(sha(raw).hex() == expected)
    return raw


def fingerprint(fd):
    st = os.fstat(fd)
    need(stat.S_ISREG(st.st_mode) and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY)
    return (st.st_size, st.st_dev, st.st_ino, st.st_mtime_ns, st.st_ctime_ns)


class Once:
    """Exact ordered read plan; charge before pread; no retries even on short read."""
    def __init__(self, fd, size, spans):
        self.fd = fd
        self.stamp = fingerprint(fd)
        need(self.stamp[0] == size)
        spans = tuple(spans)
        end = 0
        for offset, length in sorted(spans):
            need(end <= offset and 0 < length <= size-offset)
            end = offset + length
        self.spans = list(spans)
        self.used = 0

    def read(self, offset, length):
        need(self.spans and self.spans[0] == (offset, length))
        self.spans.pop(0)
        self.used += length
        raw = os.pread(self.fd, length, offset)
        need(len(raw) == length)
        return raw

    def finish(self):
        need(not self.spans and self.stamp == fingerprint(self.fd))
        return self.used


def private_file(path, maximum, pin, exact=None):
    fd = os.open(path, FLAGS)
    try:
        st = os.fstat(fd)
        n = st.st_size
        need(0 < n <= maximum and (exact is None or n == exact))
        need(st.st_uid == os.geteuid() and st.st_nlink == 1 and not st.st_mode & 0o077)
        reader = Once(fd, n, [(0, n)])
        raw = checked(reader.read(0, n), pin)
        reader.finish()
        return raw
    finally:
        os.close(fd)


def parse(wire):
    checked(wire, PIN)
    need(len(wire) == 500)
    context = wire[:32]
    records = tuple(wire[j:j+156] for j in range(32, 500, 156))
    keys = []
    for arm, r in enumerate(records, 1):
        need(r[:4] == struct.pack('<i', arm) and sha(r[:4]+context+r[36:]) == r[4:36])
        keys.append(tuple(struct.unpack_from('<ii', r, i) for i in (36, 76, 116)))
    need(keys == [keys[0]]*3 and tuple(sorted(set(keys[0]))) == keys[0])
    need(all(0 <= l < 40 and 0 <= e < 384 for l,e in keys[0]))
    return context, records, keys[0]


def plan(keys, header, meta, layout):
    checked(header, HEADER)
    sections = {}
    for j in range(struct.unpack_from('<I', header, 12)[0]):
        name, off, n, digest = struct.unpack_from('<64sQQ32s', header, 64+128*j)
        sections[name.rstrip(b'\0')] = off, n, digest
    need(sections[b'experts'][:2] == EXPERTS)
    for name, raw, span in zip((b'meta', b'experts.layout'), (meta, layout), META[1:]):
        need(len(raw) == span[1] and sections[name] == (*span, sha(raw)))
    g = json.loads(meta)['geometry']
    need((g['embedding_length'],g['expert_feed_forward_length'],g['expert_count']) == (5120,2304,384))
    rows = layout.splitlines()[1:]
    need(len(rows) == 40 and len(keys) == 3 and tuple(sorted(set(keys))) == keys)
    spans = []
    for l, e in keys:
        need(0 <= l < 40 and 0 <= e < 384)
        layer, gu, down, rel, length = map(int, rows[l].split())
        need((layer, gu, down, length, g['swiglu_clamp_exp'][l]) == (l,19,19,BLOB,10))
        need(0 <= rel <= EXPERTS[1]-384*BLOB)
        spans.append((EXPERTS[0]+rel+e*BLOB, BLOB))
    return spans


def official_plan(i, key):
    root = S / 'T155' / str(i)
    raw = private_file(root/'ranges.jsonl', 16384, LEDGERS[i])
    log = [json.loads(line) for line in raw.splitlines()]
    need(len(log) == 16)
    def receipt(slot, name, start, n):
        req, done = log[slot*2:slot*2+2]
        need((req['name'], req['start'], req['size'], done['done']) == (name,start,n,name))
        need(req['revision'] == '1589ebaad349c28fa53ee02584ff0b48c1728522' and req['lfs'] == log[0]['lfs'])
        return done['sha256']
    h = int.from_bytes(private_file(root/'length', 8, receipt(0,'length',0,8),8), 'little')
    header = json.loads(private_file(root/'header', 1<<20, receipt(1,'header',8,h),h))
    entries = []
    for role, n, k in ROLES:
        for suffix, dtype, width in [('weight','I8',k//2), ('scale','F8_E8M0',k//32)]:
            name = role+'.'+suffix
            t = header[('layers.%d.ffn.experts.%d.' % key)+name]
            a,b = t['data_offsets']
            need(t['shape'] == [n,width] and t['dtype'] == dtype and b-a == n*width)
            pin = receipt(2+len(entries), name, 8+h+a, n*width)
            entries.append((root/name, n*width, pin))
    return entries


def metadata():
    context, records, keys = parse(private_file(S/'T163/manifest.bin', 500, PIN, 500))
    official = [official_plan(i, key) for i, key in enumerate(keys)]
    need(sum(n for group in official for _, n, _ in group) == 56401920)
    text = (S/'T003/basalt/include/basalt/ggml/ggml_common.h').read_text()
    grid_body = text.split('GGML_TABLE_BEGIN(uint64_t, iq1s_grid, NGRID_IQ1S)',1)[1].split('GGML_TABLE_END()',1)[0]
    grid = np.array([int(s,16) for s in re.findall(r'0x[0-9a-fA-F]{16}',grid_body)],'<u8').view('i1').reshape(2048,8)
    checked(grid, GRID)
    prefix = VERSION + bytes.fromhex(GRID) + b''.join(map(bytes.fromhex, LEDGERS))
    for name, pin in SOURCES:
        prefix += sha(checked((ROOT/'probes'/name).read_bytes(), pin))
    return context, records, keys, official, grid, prefix


def iq(raw, grid, n, k):
    blocks = np.frombuffer(raw, 'u1').reshape(-1,50)
    d = blocks[:,:2].copy().view('<f2').astype('f4')
    h = blocks[:,34:].copy().view('<u2')
    scale = d*(1+2*((h>>12)&7))
    bias = np.where(h & 32768, np.float32(-0.125), np.float32(0.125))
    values = np.empty((len(blocks),8,4,8), 'f4')
    for j in range(4):
        index = blocks[:,2+j:34:4] | (((h>>(3*j))&7)<<8)
        values[:,:,j,:] = scale[:,:,None]*(grid[index]+bias[:,:,None])
    return values.reshape(n,k).T.copy()


def fp4(raw, scales, n, k):
    b = np.frombuffer(raw,'u1').reshape(n,k//2)
    s = np.frombuffer(scales,'u1').reshape(n,k//32)
    need(not (s == 255).any())
    out = np.empty((n,k),'f4')
    table = np.array([0,.5,1,1.5,2,3,4,6],'f4')
    for lane in range(2):
        c = ((b >> (4*lane)) & 15).reshape(n,-1,16)
        mag = table[c&7]
        out[:,lane::2] = np.ldexp(np.where(c<8,mag,-mag),s.astype('i2')[:,:,None]-127).reshape(n,-1)
    return out.T.copy()


def mse(f):
    # Direct KN, four ascending steps per 16 outputs, ties favor the first.
    result = np.empty_like(f)
    for i in range(0,len(f),128):
        v = f[i:i+128].reshape(-1,16)
        peak = np.abs(v).max(axis=1,keepdims=True)
        p = np.exp2((np.frexp(peak)[1]-1).astype('f4'))
        need(np.all((p<=peak)&(peak<=1.5*p)))
        best = np.full_like(p,np.inf,dtype='f8')
        y = np.zeros_like(v)
        for step in (p/16,p/8,p/4,p/2):
            q = np.minimum(7,np.rint(np.abs(v)/step))
            candidate = np.where((v<0)&(q!=0),-q,q)*step
            loss = np.square(candidate-v,dtype='f8').sum(axis=1,keepdims=True)
            y = np.where(loss<best,candidate,y)
            best = np.minimum(best,loss)
        result[i:i+128] = y.reshape(-1,f.shape[1])
    return result


def matrix_digest(w, shape):
    need(w.shape == shape and w.dtype == np.dtype('<f4') and w.flags.c_contiguous and np.isfinite(w).all())
    return sha(w)


def verify_triple(record, context, slot, key, hashes):
    entry = record[36+40*slot:76+40*slot]
    need(len(hashes) == 3 and all(len(d) == 32 for d in hashes))
    need(entry[:8] == struct.pack('<ii',*key))
    need(entry[8:] == sha(record[:4]+context+entry[:8]+b''.join(hashes)))


def verify_fd(fd, inputs):
    # Borrow the actual read-only descriptor. Never use its path to reopen it.
    context, records, keys, official, grid, prefix = inputs
    metadata_reads = Once(fd, SIZE, META)
    blobs = [metadata_reads.read(*span) for span in META]
    body = Once(fd, SIZE, plan(keys,*blobs))
    need(body.stamp == metadata_reads.stamp)
    raw_i = [body.read(*span) for span in tuple(body.spans)]
    live = sha(prefix+struct.pack('<Q',SIZE)+b''.join(map(sha, blobs+raw_i)))
    need(live == context)
    total_f = 0
    for i, key in enumerate(keys):
        hashes = [[],[],[]]
        for j, (_,n,k) in enumerate(ROLES):
            stride = BLOB//3
            data = memoryview(raw_i[i])[j*stride:(j+1)*stride]
            hashes[0].append(matrix_digest(iq(data,grid,n,k),(k,n)))
            pair = []
            for path, length, pin in official[i][2*j:2*j+2]:
                pair.append(private_file(path,length,pin,length))
                total_f += length
            f = fp4(*pair,n,k)
            hashes[1].append(matrix_digest(f,(k,n)))
            hashes[2].append(matrix_digest(mse(f),(k,n)))
            del f, pair
        for record, digests in zip(records, hashes):
            verify_triple(record, live, i, key, digests)
    total_i = metadata_reads.finish()+body.finish()
    need(total_i == 25373726 and total_f == 56401920)
    return dict(pack_bytes=total_i, official_tensor_bytes=total_f, context=True, arms=3,
                verified_triples=9, decoded_matrices=27, manifest_pin=PIN,
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def once():
    need(sys.argv[1:] == ['--authorized-t187'] and sys.byteorder == 'little')
    need(os.nice(0) >= 10 and 0 < resource.getrlimit(resource.RLIMIT_AS)[0] <= LIMIT)
    inputs = metadata()
    # Irrevocably consume this run before opening any payload. Never retry.
    with (S/'T187/consumed').open('xb') as marker:
        marker.write(b'T187\n')
        marker.flush()
        os.fsync(marker.fileno())
    fd = os.open(PACK, FLAGS)
    try:
        result = verify_fd(fd, inputs)
    finally:
        os.close(fd)
    print(json.dumps(result,sort_keys=True))


if __name__ == '__main__':
    try:
        once()
    except Exception as e:
        import traceback
        sys.exit('STOP '+type(e).__name__+' lines '+str([f.lineno for f in traceback.extract_tb(e.__traceback__)]))
