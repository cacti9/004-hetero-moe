#!/usr/bin/env python3
"""Aggregate-only T097 chronological route support and row-span diagnostics."""
import json, os, resource, sys
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
sys.path.insert(0, os.path.abspath('probes/ista_capture'))
import decode
import numpy as np


def matrix(rows, weighted):
    a = np.zeros((len(rows), 384), dtype=np.float64)
    for i, r in enumerate(rows):
        for e, w in zip(r.ids, r.weights):
            a[i, e] = w if weighted else 1.
    return a


def diagnostics(train, test, weighted):
    a, b = matrix(train, weighted), matrix(test, weighted)
    _, s, vh = np.linalg.svd(a, full_matrices=False)
    tol = max(a.shape) * np.finfo(float).eps * s[0]
    rank = int((s > tol).sum())
    residual = b - (b @ vh[:rank].T) @ vh[:rank]
    ratios = np.linalg.norm(residual, axis=1) / np.linalg.norm(b, axis=1)
    return {'train_rank': rank, 'stack_rank': int(np.linalg.matrix_rank(np.vstack((a,b)))),
            'test_row_relative_span_residual_min': float(ratios.min()),
            'test_row_relative_span_residual_mean': float(ratios.mean()),
            'test_row_relative_span_residual_max': float(ratios.max())}


def support(train, test):
    experts = {e for r in train for e in r.ids}
    edges = {tuple(sorted((a,b))) for r in train for i,a in enumerate(r.ids) for b in r.ids[i+1:]}
    n_unseen = n_old = n_novel_old = 0
    rows_unseen = rows_novel_old = 0
    for r in test:
        unseen = sum(e not in experts for e in r.ids)
        pairs = [tuple(sorted((a,b))) for i,a in enumerate(r.ids) for b in r.ids[i+1:]]
        old = [p for p in pairs if p[0] in experts and p[1] in experts]
        novel = sum(p not in edges for p in old)
        n_unseen += unseen; n_old += len(old); n_novel_old += novel
        rows_unseen += unseen > 0; rows_novel_old += novel > 0
    return {'test_slots': 24, 'unseen_expert_slots': n_unseen, 'test_rows_with_unseen': rows_unseen,
            'test_pairs': 60, 'pairs_both_experts_seen': n_old,
            'novel_pairs_both_experts_seen': n_novel_old, 'test_rows_with_novel_seen_pair': rows_novel_old}


def synthetic():
    # Same two-route training pattern; constants cancel, then a new edge breaks it.
    a = np.array([[1.,1.,0.],[2.,2.,0.]])
    c = np.array([1.,-1.,0.])
    b = np.array([[1.,0.,1.]])
    assert np.allclose(a @ c, 0) and np.allclose(b @ c, 1)
    # Identical route and weights: input-dependent errors fit x=0, fail at x=1.
    train_x, test_x = 0., 1.
    def residual(x): return np.array([1. + x, -1.])
    assert np.dot([1.,1.], residual(train_x)) == 0
    assert np.dot([1.,1.], residual(test_x)) == 1
    # Identical experts, novel pair, no unseen experts.
    class R:
        def __init__(self, ids): self.ids = ids
    d = support([R((0,1,2,3,4,5)), R((6,7,8,9,10,11))],
                [R((0,1,2,3,4,6))]*4)
    assert d['unseen_expert_slots'] == 0 and d['novel_pairs_both_experts_seen'] > 0


def main():
    synthetic()
    rows = decode.load(os.path.abspath('.scratch/T097/on/capture/ista-anchors-v1.bin'))
    result = {'definition': 'first 8 windows train; last 4 test, independently per sampled layer', 'layers': []}
    for layer in decode.LAYERS:
        r = [x for x in rows if x.layer == layer]
        assert [x.window for x in r] == list(range(1,13))
        tr, te = r[:8], r[8:]
        result['layers'].append({'layer': layer, 'support': support(tr, te),
                                 'binary': diagnostics(tr, te, False),
                                 'weighted': diagnostics(tr, te, True)})
    print(json.dumps(result, indent=2, allow_nan=False))

if __name__ == '__main__': main()
