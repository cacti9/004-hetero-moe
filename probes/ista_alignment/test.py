"""CPU-only smoke/negative tests. No private capture accepted here."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import zlib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as c
from check import capture as a
sys.path.insert(0, str(c.ROOT / 'probes/ista_qb2'))
from formats import cpu_grid, decode_iq

rng = np.random.default_rng(96001)
lib = c.library()


def quant(x, gpu):
    z = x.reshape(-1, 32 if gpu else 256)
    mx = np.take_along_axis(z, abs(z).argmax(axis=1)[:, None], 1)
    if gpu:
        d = np.minimum(abs(mx)/127, 65504.)
        f = z / np.where(d == 0, 1., d)
        q = np.sign(f) * (np.floor(abs(f)) + (abs(f) % 1 >= .5))
        return (np.clip(q, -127, 127) * d.astype('e').astype('f')).ravel()
    inv = -127 / np.where(mx == 0, 1., mx)
    return (np.rint(z*inv) * (1/inv)).ravel()


def quant_tests():
    x = np.zeros(256, dtype='f')
    x[:8] = [127, -127, .5, -.5, 1.5, -1.5, 2.5, -2.5]
    y = np.empty((2, 256), dtype='f')
    for v in [x, -x, x*0, x*1e6, x*1e-9, rng.standard_normal(256, dtype='f')]:
        assert lib.test_quant(v.ctypes.data, y.ctypes.data)
        for k in range(2):
            assert np.array_equal(y[k], quant(v, k))


def weights():
    samples = c.ROOT / '.scratch/T049'
    base = c.offsets(*[(samples / s).read_bytes() for s in ('header', 'meta', 'experts.layout')])
    old = json.loads((c.ROOT / '.scratch/T057/cal.json').read_text())
    trusted = {row['expert']: row['sha256'] for row in old}
    out = []
    with c.PACK.open('rb', buffering=0) as f:
        for l, e in zip(a.LAYERS, (0, 61, 122, 183, 244, 383)):
            w = c.read_slice(f.fileno(), base, l, e)
            assert hashlib.sha256(w).hexdigest() == trusted[f'{l}:{e}']
            out.append(w)
    return out


def grid_test():
    path = c.ROOT / '.scratch/T003/basalt/include/basalt/ggml/ggml_common.h'
    grid = cpu_grid(path)
    text = path.read_text().split('GGML_TABLE_BEGIN(uint32_t, iq1s_grid_gpu, NGRID_IQ1S)')[1].split('GGML_TABLE_END()')[0]
    words = [int(x, 16) for x in re.findall('0x[0-9a-fA-F]{8}', text)]
    assert len(words) == 2048
    for w, row in zip(words, grid):
        assert [((w >> (8*(i%4)+4*(i//4))) & 15)-1 for i in range(8)] == row.tolist()
    return grid


def crosscheck(blobs):
    grid = grid_test()
    err, separation, clamps = [], [], [0, 0]
    for w in blobs:
        g, u, d = decode_iq(w, grid).reshape(3, -1)
        for scale in (.25, 1., 32.):
            x = rng.standard_normal(a.N, dtype='f')*scale
            pred = c.replay(lib, w, x)
            row = []
            for k in range(2):
                q = quant(x, k)
                gate, up = (m.reshape(2304, -1) @ q for m in (g, u))
                clamps[k] += int(((gate > 10) | (abs(up) > 10)).sum())
                gate = np.minimum(gate, 10)
                with np.errstate(over='ignore'):
                    h = (gate/(1 + np.exp(-gate)))*np.clip(up, -10, 10)
                y = d.reshape(a.N, -1) @ quant(h, k)
                row.append(np.linalg.norm(pred[k]-y)/np.linalg.norm(y))
                separation.append(np.linalg.norm(pred[k]-pred[1-k])/np.linalg.norm(pred[k]))
            err.append(row)
    print('T054 decoded GEMV cross-check: max rel L2 (CPU,GPU)', np.max(err, 0).tolist(),
          'min opposite rel L2', float(min(separation)), 'clamped units', clamps, flush=True)
    assert np.max(err) < .003 and min(separation) > .006 and min(clamps) > 0


def alignment(blobs):
    # Synthetic IDs 0..5 map to the same six blobs at each layer ONLY in this test.
    rows = []
    for i in range(a.COUNT):
        ids = tuple(rng.permutation(a.K).tolist())
        rows.append(a.Anchor(i//6+1, a.LAYERS[i%6], 1+(i//6)%8, 21, ids, (.25,)*6,
                             rng.standard_normal(a.N, dtype='f'), ()))
    p = c.predict(rows, lambda l, e: blobs[e])
    for i, r in enumerate(rows):
        rows[i] = r._replace(y=tuple(p[6*i+j, (r.gpu_mask>>j)&1] for j in range(6)))
    body = bytearray()
    for r in rows:
        body.extend(a.META.pack(*r[:4], *r.ids, *r.weights))
        for v in (r.x, *r.y):
            body.extend(v.tobytes())
    with tempfile.TemporaryDirectory(dir=c.ROOT/'.scratch/T096') as tmp:
        path = Path(tmp)/a.NAME
        path.write_bytes(a.HEADER.pack(b'ISTA090\0', a.SIZE, a.COUNT, zlib.adler32(body), 0)+body+b'END090\r\n')
        path.chmod(0o600)
        rows = list(a.load(path))
        path.chmod(0o644)
        try:
            c.check(str(path))
        except ValueError as ex:
            assert str(ex) == 'unsafe file or length'
        else:
            raise AssertionError
    good = c.assess(rows, p)
    assert good['passed']
    print('Synthetic 72-anchor fixture:', json.dumps(good), flush=True)
    r = rows[0]
    def reject(new):
        result = c.assess([new, *rows[1:]], p)
        assert not result['passed']
        return result
    assert reject(r._replace(gpu_mask=20))['cpu']['opposite_owner_match'] == 1
    assert reject(r._replace(y=(r.y[1], r.y[0], *r.y[2:])))['reciprocal_swaps'] == 1
    assert reject(r._replace(y=(rows[6].y[0], *r.y[1:])))['gpu']['other_slot_match'] == 1
    assert reject(r._replace(y=(np.array(r.y[0])*1.01, *r.y[1:])))['gpu']['over_limit'] == 1
    # Change one ID, and independently replace x (recompute all six slots).
    for new in [r._replace(ids=(7, *r.ids[1:])), r._replace(x=rows[1].x)]:
        alt = c.predict([new], lambda l, e: blobs[e if e < 6 else r.ids[1]])
        assert not c.assess([new], alt)['passed']
    twin = p[:6].copy()
    twin[0, 0] = twin[0, 1]
    assert not c.assess([r], twin)['passed']
    assert not c.assess([r._replace(gpu_mask=0, y=tuple(p[:6, 0]))], p[:6])['passed']


if __name__ == '__main__':
    quant_tests()
    blobs = weights()
    crosscheck(blobs)
    alignment(blobs)
    print('PASS: quantization, six T057 slices, mixed alignment, mismatch/ambiguity/coverage/privacy negatives')
