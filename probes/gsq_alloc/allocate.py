"""Exact hard allocation over already-evaluated expert residuals; no I/O.

Inputs are 12 ordered rows, each containing six unique expert keys and the
weighted output residual for each slot under each of two formats. Teacher and
format evaluation are intentionally outside this module. Identifiers and
residuals must remain private and must not be serialized.
"""
from itertools import combinations
from math import comb
import numpy as np


def allocate(keys, low, high, budget=3, train=8, weights=None):
    keys = np.asarray(keys)
    low = np.asarray(low, dtype=np.float64)
    high = np.asarray(high, dtype=np.float64)
    if (keys.ndim != 2 or keys.shape != (12, 6) or low.ndim != 3 or
        low.shape[:2] != keys.shape or high.shape != low.shape or
        low.shape[2] == 0 or not np.isfinite(low).all() or
        not np.isfinite(high).all() or train != 8 or budget != 3 or
        any(len(set(row.tolist())) != 6 for row in keys)):
        raise ValueError('invalid residuals or study design')
    if weights is not None:
        weights = np.asarray(weights, dtype=np.float64)
        if weights.shape != keys.shape or not np.isfinite(weights).all():
            raise ValueError('invalid weights')
    universe = sorted(set(keys[:train].ravel().tolist()))
    if len(universe) < budget:
        raise ValueError('insufficient train experts')
    index = {key: i for i, key in enumerate(universe)}
    # Accumulate by expert before summation; unseen test experts remain low.
    base = low.sum(axis=1)
    delta = np.zeros((len(universe), 12, low.shape[2]), dtype=np.float64)
    diag_base = np.square(low).sum(axis=(1, 2))
    diag_delta = np.zeros((len(universe), 12), dtype=np.float64)
    freq = np.zeros(len(universe), dtype=np.int64)
    for r in range(12):
        for s in range(6):
            j = index.get(keys[r, s])
            if j is not None:
                delta[j, r] += high[r, s] - low[r, s]
                diag_delta[j, r] += np.dot(high[r, s], high[r, s]) - np.dot(low[r, s], low[r, s])
                if r < train:
                    freq[j] += 1
    choices = list(combinations(range(len(universe)), budget))
    assert len(choices) == comb(len(universe), budget)
    def joint(c, sl):
        v = base[sl] + delta[list(c), sl].sum(axis=0)
        return float(np.einsum('ij,ij->', v, v))
    def diagonal(c, sl):
        return float(diag_base[sl].sum() + diag_delta[list(c), sl].sum())
    # Combinations are lexicographically ordered; min breaks exact ties by key.
    j = min(choices, key=lambda c: joint(c, slice(0, train)))
    d = min(choices, key=lambda c: diagonal(c, slice(0, train)))
    f = tuple(sorted(sorted(range(len(universe)), key=lambda i: (-freq[i], i))[:budget]))
    result = {'train_experts': len(universe), 'feasible_choices': len(choices),
              'budget': budget, 'rows': [train, 12-train], 'policies': {}}
    for name, c in [('joint', j), ('diagonal', d), ('frequency', f)]:
        selected = {universe[i] for i in c}
        mask = np.array([[key in selected for key in row] for row in keys])
        result['policies'][name] = {
            'train_weight_covered': float(weights[:train][mask[:train]].sum()) if weights is not None else None,
            'test_weight_covered': float(weights[train:][mask[train:]].sum()) if weights is not None else None,
            'joint_sse_train': joint(c, slice(0, train)),
            'joint_sse_test': joint(c, slice(train, 12)),
            'diagonal_sse_train': diagonal(c, slice(0, train)),
            'diagonal_sse_test': diagonal(c, slice(train, 12)),
            'train_slots_covered': int(sum(keys[r, s] in {universe[i] for i in c} for r in range(train) for s in range(6))),
            'test_slots_covered': int(sum(keys[r, s] in {universe[i] for i in c} for r in range(train, 12) for s in range(6))),
        }
    for name, sl in [('train', slice(0, train)), ('test', slice(train, 12))]:
        result[name + '_low_joint_sse'] = float(np.square(base[sl]).sum())
        result[name + '_low_diagonal_sse'] = float(diag_base[sl].sum())
    return result
