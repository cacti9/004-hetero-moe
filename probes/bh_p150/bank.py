"""Build a private CPU-only BFP4 bank: python3 probes/bh_p150/bank.py {2,75} NEW_DIR.
Only a directory with manifest.json is complete. An interrupted build is not resumed.
"""
import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
S = ROOT / '.scratch'
B = S / 'T003/basalt'
Q = S / 'T368/bh-gsq-tp4/src'
PROFILE = B / 'data/profiles/deepseek41-40x384.prof'
PACK = S / 'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
STRIDE = 19906560
FIRST = 245


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(tmp):
    gg = B / 'src/kernels/cpu/ggml'
    flags = ['-O3', '-fPIC', '-ffp-contract=off', '-I'+str(B/'include')]
    obj, so = tmp/'ggml.o', tmp/'bank.so'
    subprocess.run(['gcc', *flags, '-c', gg/'ggml_quants.c', '-o', obj], check=True)
    subprocess.run(['g++', *flags, '-std=c++20', '-fopenmp', '-shared', '-I'+str(Q),
                    HERE/'bank.cpp', Q/'bh_gsq_quant.cpp', obj, '-o', so], check=True)
    lib = ct.CDLL(str(so))
    lib.bank_rank.argtypes = [ct.c_char_p, ct.POINTER(ct.c_int32)]
    lib.bank_convert.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_int, ct.c_int, ct.c_void_p, ct.c_size_t]
    sources = [HERE/'bank.cpp', HERE/'bank.py', gg/'ggml_quants.c', gg/'ggml_impl.h',
               B/'include/basalt/core/expert_cache.hpp', B/'include/basalt/ggml/ggml_common.h',
               B/'include/basalt/ggml/ggml.h', Q/'bh_gsq_quant.cpp', Q/'bh_gsq_quant.h', Q/'bh_gsq_abi.h']
    return lib, {str(f.relative_to(ROOT)): sha(f.read_bytes()) for f in sources}


def ranking(lib):
    data = PROFILE.read_bytes()
    check(sha(data) == '4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4', 'profile')
    check(struct.unpack_from('<5I', data) == (1, 40, 384, 15360, 15360), 'profile geometry')
    ranks = (ct.c_int32 * 15360)()
    check(lib.bank_rank(data[20:20+4*15360], ranks) == 0, 'rank table')
    rows = [ranks[i:i+384] for i in range(0, 15360, 384)]
    check(all(sorted(row) == list(range(384)) for row in rows), 'invalid rank permutation')
    return rows, sha(data)


def layout(fd):
    header = os.pread(fd, 65536, 0)
    check(sha(header) == '07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a', 'T049 header')
    sections = {}
    for i in range(struct.unpack_from('<I', header, 12)[0]):
        name, pos, length, digest = struct.unpack_from('<64sQQ32s', header, 64+128*i)
        sections[name.rstrip(b'\0')] = pos, length, digest
    base, size, _ = sections[b'experts']
    check(base + size <= os.fstat(fd).st_size, 'section bounds')
    pos, length, digest = sections[b'experts.layout']
    data = (S/'T049/experts.layout').read_bytes()
    check(data == os.pread(fd, length, pos) and sha(data) == digest.hex(), 'v5 layout')
    rows = []
    end = 0
    for line in data.splitlines()[1:]:
        layer, gu, dn, offset, blob = map(int, line.split())
        check(layer == len(rows) and offset == end and 0 < blob <= 9861120, 'layer geometry')
        end += 384*blob
        rows.append((gu, dn, base+offset, blob))
    check(len(rows) == 40 and end == size, 'layout coverage')
    return rows, sha(header), sha(data)


def stamp(fd):
    st = os.fstat(fd)
    check(stat.S_ISREG(st.st_mode) and st.st_size == 241049124689, 'T050 size/type')
    return dict(size=st.st_size, inode=st.st_ino, mtime_ns=st.st_mtime_ns, ctime_ns=st.st_ctime_ns)


def convert(fd, lib, out, n, sources):
    before = stamp(fd)
    layers, header_sha, layout_sha = layout(fd)
    ranks, profile_sha = ranking(lib)
    ids = b''.join(struct.pack('<i', e) for row in ranks for e in row[FIRST:FIRST+n])
    check(len(ids) == 40*n*4, 'ID size')
    with (out/'ids.bin').open('xb') as f:
        f.write(ids)
        f.flush()
        os.fsync(f.fileno())
    packed = ct.create_string_buffer(STRIDE)
    inputs, outputs = hashlib.sha256(), hashlib.sha256()
    with (out/'bank.bin').open('xb') as f:
        for l, (gu, dn, base, blob) in enumerate(layers):
            for e in ranks[l][FIRST:FIRST+n]:
                data = os.pread(fd, blob, base + e*blob)
                check(len(data) == blob, 'short expert read')
                inputs.update(data)
                check(lib.bank_convert(data, blob, gu, dn, packed, STRIDE) == 0, f'conversion layer {l}')
                outputs.update(packed)
                check(f.write(packed) == STRIDE, 'short bank write')
            print(f'{l+1}/40 layers', flush=True)
        f.flush()
        os.fsync(f.fileno())
        check(os.fstat(f.fileno()).st_size == 40*n*STRIDE, 'bank size')
    check(before == stamp(fd), 'source changed')
    manifest = dict(layers=40, first_rank=FIRST, per_layer=n, bytes_per_expert=STRIDE,
                    order='layer,rank; gate,up,down; full strips', format='BFP4 gsq_opt=true',
                    pack=str(PACK.relative_to(ROOT)), pack_stat=before, header_sha256=header_sha,
                    layout_sha256=layout_sha, profile_sha256=profile_sha, selected_iq_sha256=inputs.hexdigest(),
                    ids_sha256=sha(ids), bank_sha256=outputs.hexdigest(), source_sha256=sources)
    with (out/'manifest.tmp').open('x') as f:
        json.dump(manifest, f, indent=2)
    (out/'manifest.tmp').rename(out/'manifest.json')
    print('ids.bin', sha(ids), 'bank.bin', outputs.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n', type=int, choices=[2, 75])
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ.update(OMP_NUM_THREADS='8', OMP_THREAD_LIMIT='8')
    out = args.output
    out.mkdir(mode=0o700)
    fs = os.statvfs(out)
    check(fs.f_bavail*fs.f_frsize >= 40*args.n*STRIDE + (10 << 30), 'need bank size + 10 GiB free')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        lib, sources = build(Path(tmp))
    fd = os.open(PACK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        convert(fd, lib, out, args.n, sources)
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
