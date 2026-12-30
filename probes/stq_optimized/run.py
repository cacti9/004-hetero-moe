#!/usr/bin/env python3
"""CPU-only group-SSE BFP2 optimization, validated with T016 mock packer."""
import sys, json, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'probes/stq_mix'))
import run as base
OUT = ROOT / '.scratch/T021'

def optimize(w):
    # Face rows are contiguous groups of 16 columns in each matrix row.
    assert w.shape[0] % 32 == w.shape[1] % 32 == 0
    x = w.reshape(-1, 16).astype(np.float64)
    a = np.abs(x)
    nonzero = a[a > 0]
    assert np.isfinite(x).all() and nonzero.size
    # Any power below min(abs(x))/2 is dominated by a larger one; any power
    # above 2*max(abs(x)) maps all values to zero and is covered by zero.
    lo = max(-126, int(np.floor(np.log2(nonzero.min()))) - 1)
    hi = min(127, int(np.ceil(np.log2(nonzero.max()))) + 1)
    best = np.sum(x*x, axis=1)
    level = np.zeros(x.shape[0], dtype=np.float64)
    for e in range(lo, hi + 1):
        p = 2.0 ** e
        # Difference from all-zero SSE; values at exactly half choose zero.
        delta = np.minimum(p*p - 2*p*a, 0).sum(axis=1)
        sse = np.sum(x*x, axis=1) + delta
        take = sse < best
        best[take] = sse[take]
        level[take] = p
    q = np.where(a > level[:, None] / 2, np.sign(x)*level[:, None], 0)
    return q.reshape(w.shape).astype(np.float32), [lo, hi]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='metal-', dir=OUT) as t:
        scratch = Path(t)
        weights, storage, identity, oracle = base.load_weights(scratch)
        optimized, ranges, errors, byte_counts = {}, {}, {}, {}
        for p in base.PROJECTIONS:
            q, ranges[p] = optimize(weights[p][0])
            r, size = base.pack_unpack(q, p+'-optimized', 2, scratch)
            assert np.array_equal(q, r), p
            assert size == storage[p][2]
            optimized[p] = r
            errors[p] = {'original_bfp2': base.compare(weights[p][0], weights[p][2]),
                         'optimized_bfp2': base.compare(weights[p][0], r),
                         'original_bfp4': base.compare(weights[p][0], weights[p][4])}
            original_group_sse = np.square(weights[p][0].astype(np.float64) - weights[p][2]).reshape(-1, 16).sum(axis=1)
            optimized_group_sse = np.square(weights[p][0].astype(np.float64) - r).reshape(-1, 16).sum(axis=1)
            assert np.all(optimized_group_sse <= original_group_sse + 1e-18)
            byte_counts[p] = {'bfp2': size, 'bfp4': storage[p][4]}
    runs = {}
    limit = identity['swiglu_clamp_exp']
    def hidden(g,u):
        g = np.minimum(g, limit); u = np.clip(u, -limit, limit)
        return g / (1 + np.exp(-np.clip(g, -80, 80))) * u
    for name, (seed, rows) in base.SEEDS.items():
        x = np.random.default_rng(seed).standard_normal((rows, identity['embedding']), dtype=np.float32)
        runs[name] = {'seed': seed, 'rows': rows, 'input_sha256': base.sha(x.astype('<f4').tobytes()), 'cases': {}}
        for case, scale in base.SCALES.items():
            xx = x * scale
            ref = hidden(xx @ weights['gate'][0], xx @ weights['up'][0]) @ weights['down'][0]
            result = {}
            for fmt in ('222','224'):
                for variant in ('original','optimized'):
                    mats = [weights[p][int(b)] if variant == 'original' or b == '4' else optimized[p] for p,b in zip(base.PROJECTIONS,fmt)]
                    y = hidden(xx @ mats[0], xx @ mats[1]) @ mats[2]
                    result[fmt+'_'+variant] = base.compare(ref, y)
            runs[name]['cases'][case] = result
    previous = json.loads((ROOT / '.scratch/T018/results.json').read_text())
    for cohort, run in runs.items():
        for case, values in run['cases'].items():
            for fmt in ('222', '224'):
                for metric, expected in previous['runs'][cohort]['cases'][case]['formats'][fmt].items():
                    assert abs(values[fmt+'_original'][metric] - expected) < 1e-6
    result = {'identity': identity, 'numpy_version': np.__version__, 'candidate_exponent_ranges': ranges,
              'projection_packed_bytes': byte_counts, 'weight_errors': errors, 'runs': runs,
              'checks': ['all optimized unpacked values equal optimizer output', 'each group SSE no worse than original within 1e-18', 'BFP2 payload bytes unchanged', 'T014 and T016 identity hashes', 'T018 222 and 224 baselines match within 1e-6']}
    (OUT / 'results.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
if __name__ == '__main__': main()
