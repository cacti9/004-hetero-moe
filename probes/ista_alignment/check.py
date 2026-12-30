"""Offline, aggregate-only T090 alignment gate. Run via offline.sh."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'probes/ista_capture'))
import decode as capture

PACK = ROOT / '.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
SIZE, SLICE = 241049124689, 6912000
N, K = capture.N, capture.K
TOL = np.array([1e-5, .003])


def require(ok):
    if not ok:
        raise ValueError('validation failed')


def offsets(header, meta, layout):
    # T054 recipe pinned to the exact T049 header, not just the dimensions.
    require(hashlib.sha256(header).hexdigest() == '07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a')
    sections = {}
    for i in range(struct.unpack_from('<I', header, 12)[0]):
        name, pos, length, digest = struct.unpack_from('<64sQQ32s', header, 64+128*i)
        sections[name.rstrip(b'\0')] = pos, length, digest
    for key, data in [(b'meta', meta), (b'experts.layout', layout)]:
        require(sections[key][1:] == (len(data), hashlib.sha256(data).digest()))
    base, size, _ = sections[b'experts']
    g = json.loads(meta)['geometry']
    require((g['embedding_length'], g['expert_feed_forward_length'], g['expert_count']) == (N, 2304, 384))
    lines = layout.splitlines()
    result = {}
    for layer in capture.LAYERS:
        l, gu, down, off, blob = map(int, lines[1+layer].split())
        require((l, gu, down, blob, g['swiglu_clamp_exp'][l]) == (layer, 19, 19, SLICE, 10))
        require(0 <= off <= size - 384*blob and base+size <= SIZE)
        result[layer] = base + off
    return result


def read_slice(fd, base, layer, expert):
    require(0 <= expert < 384)
    data = os.pread(fd, SLICE, base[layer] + expert*SLICE)
    require(len(data) == SLICE)
    return data


def library():
    lib = ct.CDLL(str(ROOT / '.scratch/T096/replay.so'))
    lib.replay.argtypes = [ct.c_char_p, ct.c_void_p, ct.c_void_p]
    lib.test_quant.argtypes = [ct.c_void_p, ct.c_void_p]
    return lib


def replay(lib, w, x):
    require(isinstance(w, bytes) and len(w) == SLICE)
    x = np.require(x, dtype='f', requirements=['C', 'A'])
    require(x.shape == (N,) and np.isfinite(x).all())
    y = np.empty((2, N), dtype='f')
    require(lib.replay(w, x.ctypes.data, y.ctypes.data) and np.isfinite(y).all())
    return y


def predict(rows, get_slice):
    # One bounded pread per distinct expert. Keep the predictions, not the blobs.
    jobs = {}
    for i, a in enumerate(rows):
        for j, e in enumerate(a.ids):
            jobs.setdefault((a.layer, e), []).append((i, j))
    lib = library()
    out = np.empty((len(rows)*K, 2, N), dtype='f')
    for key, items in sorted(jobs.items()):
        w = get_slice(*key)
        for i, j in items:
            out[i*K+j] = replay(lib, w, rows[i].x)
        del w
    return out


def assess(rows, pred):
    # Flatten in capture order. Compare every y with BOTH owner predictions
    # for every captured slot, including other windows and other layers.
    owner = np.array([(a.gpu_mask >> j) & 1 for a in rows for j in range(K)])
    y = np.array([v for a in rows for v in a.y], dtype='d')
    i = np.arange(len(owner))
    require(pred.shape == (len(i), 2, N))
    p = pred.astype('d').reshape(-1, N)
    yn = np.einsum('ij,ij->i', y, y)
    pn = np.einsum('ij,ij->i', p, p)
    require((yn > 0).all() and (pn > 0).all())
    dist = np.sqrt(np.maximum(yn[:, None] + pn - 2*(y @ p.T), 0) / yn[:, None])
    require(np.isfinite(dist).all())
    declared = 2*i + owner
    def direct(idx):
        return np.linalg.norm(y-p[idx], axis=1) / np.sqrt(yn)
    err, alt = direct(declared), direct(declared ^ 1)
    dist[i, declared] = dist[i, declared ^ 1] = np.inf
    nearest = dist.argmin(axis=1)
    other = dist[i, nearest]
    slot = nearest // 2
    outside = err > TOL[owner]
    ambiguous = np.minimum(alt, other) <= np.maximum(2*err, 1e-7)
    wrong_owner = (alt < err) & (alt < other) & (alt <= TOL[1-owner])
    displaced = (other < np.minimum(err, alt)) & (other <= TOL[nearest % 2])
    reciprocal = displaced & displaced[slot] & (slot[slot] == i)
    def summary(mask):
        return dict(rows=int(mask.sum()), over_limit=int(outside[mask].sum()),
                    margin_fail=int(ambiguous[mask].sum()), opposite_owner_match=int(wrong_owner[mask].sum()),
                    other_slot_match=int(displaced[mask].sum()),
                    same_anchor_displaced=int((displaced & (slot//K == i//K))[mask].sum()),
                    max_rel_l2=float(err[mask].max()) if mask.any() else None,
                    median_rel_l2=float(np.median(err[mask])) if mask.any() else None,
                    min_opposite_rel_l2=float(alt[mask].min()) if mask.any() else None)
    ok = bool(owner.any() and (1-owner).any() and not (outside | ambiguous).any())
    return dict(passed=ok, anchors=len(rows), reciprocal_swaps=int(reciprocal.sum()//2),
                cpu=summary(owner == 0), gpu=summary(owner == 1))


def check(path):
    rows = capture.load(path)  # Entire strict private-file check before opening any pack.
    fd = os.open(PACK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_size == SIZE)
        base = offsets(os.pread(fd, 65536, 0), os.pread(fd, 4570961, 241044553728),
                       os.pread(fd, 1229, 115334971392))
        pred = predict(rows, lambda l, e: read_slice(fd, base, l, e))
        require(os.fstat(fd).st_mtime_ns == st.st_mtime_ns)
    finally:
        os.close(fd)
    return assess(rows, pred)


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 2)
        np.seterr(all='raise')
        result = check(sys.argv[1])
        print(json.dumps(result, allow_nan=False))
    except Exception:
        raise SystemExit('Rejected: capture, pack or replay validation failed') from None
    sys.exit(0 if result['passed'] else 1)
