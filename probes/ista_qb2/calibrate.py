"""T057. Offline scalar correction; T054 codec and TP4 reference, no device."""
import json
import numpy as np
import run as q

SAMPLES = q.ROOT / '.scratch/T049'
CASES = [(0, 0), (4, 61), (14, 122), (21, 183), (31, 244), (36, 383)]


def weights(grid):
    first, (emb, ff, lim), info = q.read_expert(q.PACK, SAMPLES)
    assert q.sha(first) == 'f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
    lines = (SAMPLES / 'experts.layout').read_text().splitlines()
    limits = json.loads((SAMPLES / 'meta').read_text())['geometry']['swiglu_clamp_exp']
    with q.PACK.open('rb') as f:
        for layer, idx in CASES:
            l, gu, d, off, size = map(int, lines[layer+1].split())
            assert (l, gu, d, size, limits[l]) == (layer, 19, 19, len(first), lim)
            pos = info['offset'] + off + idx*size
            assert 0 <= idx < 384 and pos+size <= info['offset']+114874122240
            f.seek(pos)
            data = first if not (layer or idx) else f.read(size)
            assert len(data) == size
            w = q.decode_iq(data, grid).reshape(3, -1)
            yield f'{layer}:{idx}', q.sha(data), lim, {r: a.reshape((emb, ff) if r == 'down' else (ff, emb)) for r, a in zip(q.ROLES, w)}


def gain(y, pred):
    a = y.astype('d').ravel()
    b = pred.astype('d').ravel()
    return float(a @ b / (b @ b))


def main():
    grid = q.cpu_grid(q.BASALT / 'include/basalt/ggml/ggml_common.h')
    rng = np.random.default_rng(57001)
    x = rng.standard_normal((128, 5120), dtype=np.float32)
    x /= np.sqrt(np.mean(x*x, axis=1, keepdims=True))
    x *= np.repeat(np.array([1, .25, 1, 4], dtype='f'), 32)[:, None]
    out = []
    fixed = {}
    for name, digest, lim, w in weights(grid):
        ref = q.expert(w, x, lim)[3]
        for kind in ('hot', 'cold'):
            recon = {r: np.concatenate([q.pack_shard(a, kind, set())[0] for a in np.split(w[r], 4, axis=int(r=='down'))], axis=int(r=='down')) for r in q.ROLES}
            pred = q.expert(recon, x, lim)[3]
            scale = float(q.bf16(np.array([gain(ref[:32], pred[:32])], dtype='f'))[0])
            fixed.setdefault(kind, scale)
            for i, rms in enumerate([.25, 1, 4], 1):
                sl = slice(32*i, 32*(i+1))
                y, p = ref[sl], pred[sl]
                gains = {'base': 1., 'transfer': fixed[kind], 'local': scale, 'oracle': gain(y, p)}
                scores = {k: q.stats(y, p*v) for k,v in gains.items()}
                assert all(v > 0 for v in gains.values())
                assert max(abs(m['cosine'] - scores['base']['cosine']) for m in scores.values()) < 1e-6
                assert scores['oracle']['rel_l2'] <= min(m['rel_l2'] for m in scores.values()) + 1e-6
                out.append(dict(expert=name, sha256=digest, kind=kind, rms=rms, gains=gains, scores=scores))
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
