"""T117: loss from native BFP2_B re-encoding vs decoded IQ1_S, no model I/O."""
import json
import os
from pathlib import Path
import resource
import sys

sys.dont_write_bytecode = True
os.nice(10)
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'BLIS_NUM_THREADS'):
    os.environ[key] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'probes'/p) for p in ('iq_factor_pack', 'ista_qb2')]
from pack import factors, reconstruct, require, sha
import run as qb

PIN = 'da6bdf9f05d973edf02990fe9377601b178a82b8d93d12c0d7fa4ae9a43f69fa'
RANKS = (8, 16, 18, 32, 64, 128, 192)
ROWS = 64


def load():
    path = ROOT/'.scratch/T106'
    raw = (path/'manifest.json').read_bytes()
    require(sha(raw) == PIN, 'untrusted fixture')
    m = json.loads(raw)
    expected = json.loads((ROOT/'probes/ista_qb2/results.json').read_bytes())['bytes']['hot']
    w, hot = {}, {}
    for role in qb.ROLES:
        info = m['roles'][role]
        names = [role + ext for ext in ('.bfp2', '.meta')]
        mat = reconstruct(*factors(*[(path/name).read_bytes() for name in names],
                          *info['shape_kn'], [m['files'][name]['sha256'] for name in names]))
        require(sha(mat) == info['fp32_kn_sha256'], 'decoded hash')
        w[role] = mat
        axis = int(role == 'down')
        shards = []
        for i, shard in enumerate(np.split(mat.T.copy(), 4, axis=axis)):
            q, desc = qb.pack_shard(shard, 'hot', {0, shard.shape[0]//32*16, shard.shape[0]-16})
            require(desc == expected['chip_shards'][i][role], 'T054 hot packing')
            shards.append(q)
        hot[role] = np.concatenate(shards, axis=axis).T.copy()
    return w, hot


def norm2(x):
    return float(np.einsum('ij,ij->', x, x, dtype='d'))


def fit(w, q):
    # SVD via the smaller Gram matrix. Put all singular values in the long factor.
    err = w.astype('d') - q
    a = err if len(err) > err.shape[1] else err.T
    vals, vec = np.linalg.eigh(a.T @ a)
    energy = norm2(err)
    require(abs(vals.sum()/energy-1) < 1e-10 and vals.min() >= 0, 'spectrum')
    curve = np.cumsum(vals[::-1])/energy
    v = vec[:, ::-1][:, :max(RANKS)]
    l, r = a @ v, v.T
    if a is not err:
        l, r = r.T, l.T
    l, r = (qb.bf16(np.ascontiguousarray(x, dtype='f')) for x in (l, r))
    weight = norm2(w)
    record = {'native_rel': (energy/weight)**.5, 'sse': energy,
              'half_energy_rank': int(np.searchsorted(curve, .5))+1, 'ranks': {}}
    for rank in RANKS:
        rem = norm2(err - l[:, :rank].astype('d') @ r[:rank].astype('d'))
        frac = 1-rem/energy
        require(0 <= curve[rank-1]-frac < .0001, 'SVD optimality / BF16 penalty')
        record['ranks'][rank] = {'optimal_fraction': float(curve[rank-1]),
                                 'bf16_fraction': frac, 'rel': (rem/weight)**.5}
    return (l, r), record, vals


def evaluate(x, q, lr, rank):
    def project(z, name):
        b = q[name]
        out = qb.down_proj(b.T, z) if name == 'down' else z @ b
        if rank:
            l, r = lr[name]
            out += (z @ l[:, :rank]) @ r[:rank]
        return out
    g, u = project(x, 'gate'), project(x, 'up')
    gc = np.minimum(g, 10)
    e = np.exp(-np.abs(gc))
    h = gc * np.where(gc >= 0, 1/(1+e), e/(1+e)) * np.clip(u, -10, 10)
    return g, u, h, project(h, 'down')


def main():
    w, hot = load()
    lr, weights, spectra = {}, {}, []
    for name in qb.ROLES:
        lr[name], weights[name], spectrum = fit(w[name], hot[name])
        spectra.append(spectrum)
    # All projections have the same K+N: optimal arbitrary allocation by global sort.
    pool = np.concatenate(spectra)
    order = np.argsort(pool)[::-1]
    budgets = {}
    for budget in (11888640, 34560*576):
        count = (budget-11059200)//(7424*2)
        chosen = order[:count]
        budgets[budget] = {'ideal_fraction': float(pool[chosen].sum()/pool.sum()),
                           'ranks': np.bincount(chosen//2304, minlength=3).tolist()}
    # No evaluation rows until factors have been frozen.
    rms = np.repeat(np.array([.25, 1., 4.], dtype='f'), ROWS)
    x = np.random.default_rng(117001).standard_normal((len(rms), 5120), dtype='f')
    x *= (rms/np.sqrt(np.mean(x*x, axis=1)))[:, None]
    decoded = {k: b.T for k, b in w.items()}
    ref = qb.expert(decoded, x, 10)
    for p, y in zip(evaluate(x, w, {}, 0), ref):
        np.testing.assert_array_equal(p, y)
    results = {'budget_bounds': budgets, 'manifest': PIN, 'numpy': np.__version__, 'weights': weights,
               'rows_per_rms': ROWS, 'input_sha256': sha(x), 'tests': {}}
    for rank in (0, *RANKS, 'bf16_weights'):
        if isinstance(rank, int):
            pred = evaluate(x, hot, lr, rank)
        else:
            pred = qb.expert({k: qb.bf16(b) for k, b in decoded.items()}, x, 10)
        tests = results['tests'][rank] = {}
        for i in range(3):
            sel = slice(i*ROWS, (i+1)*ROWS)
            tests[str(rms[i*ROWS])] = {k: qb.stats(a[sel], b[sel]) for k, a, b in
                                      zip(('gate','up','hidden','expert'), ref, pred)}
    results['peak_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
