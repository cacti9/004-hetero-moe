"""Offline IQ1_S 4+4 activation LUT; --real adds one T054 bounded read."""
import argparse
import json
import os
from pathlib import Path
import sys

for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'BLIS_NUM_THREADS'):
    os.environ[name] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'probes/ista_qb2'))
import run as ref


def selectors(compact):
    v = np.asarray(compact, np.int16).reshape(2048, 2, 4)
    ref.require(np.max(np.abs(v)) == 1, 'bad grid')
    return ((v + 1) @ np.array([1, 3, 9, 27])).astype(np.uint8)


def tables(x):
    # [M, K32 groups, 8 subvectors, 4 lanes] -> 81 entries
    x = x.reshape(len(x), -1, 8, 4)
    t = np.zeros((*x.shape[:-1], 81), dtype=x.dtype)
    # Start with zero at index 40. Fill disjoint intervals outward in place.
    for lane, width in enumerate((1, 3, 9, 27)):
        i = (81 - width) // 2
        mid = t[..., i:i+width]
        a = x[..., lane:lane+1]
        t[..., i-width:i] = mid - a
        t[..., i+width:i+2*width] = mid + a
    return t


def exhaust(grid, lut):
    v = np.arange(-3, 5, dtype=np.float64)
    x = np.vstack((np.eye(8), v, v[::-1]))
    tab = tables(np.tile(x, (1, 4)))
    dot = tab[:, 0, 0, lut[:, 0]] + tab[:, 0, 1, lut[:, 1]]
    np.testing.assert_array_equal(dot, x @ grid.astype(np.float64).T)
    # Every index at every position, crossing all metadata combinations.
    b = np.zeros((4096, 50), np.uint8)
    b[:, :2] = np.array([.25], '<f2').view(np.uint8)
    idx = (np.arange(4096)[:, None] + np.arange(4)) % 2048
    b[:, 2:34] = np.tile(idx % 256, (1, 8))
    high = (idx // 256) @ np.array([1, 8, 64, 512])
    h = high[:, None] + (np.arange(4096)[:, None] // 2048 * 8 + np.arange(8)) * 4096
    b[:, 34:] = h.astype('<u2').view(np.uint8)
    a = np.tile(x, (1, 32))
    expected = ref.decode_iq(b, grid).astype(np.float64)
    # Check each K32 before reduction (no hiding errors in adjacent groups).
    groups, _ = project(b, a, lut)
    np.testing.assert_array_equal(groups, np.einsum('mgk,ngk->mng', a.reshape(len(a), 8, 32),
                                                   expected.reshape(len(b), 8, 32)))
    return {'octets': len(grid), 'indices_by_header': len(b)*8, 'vectors': len(x),
            'distinct_codes': [len(np.unique(col)) for col in lut.T]}


def project(raw, x, lut):
    blocks = np.frombuffer(raw, np.uint8).reshape(-1, x.shape[1] // 256, 50)
    n = len(blocks)
    d = blocks[..., :2].copy().view('<f2').astype(x.dtype)
    h = blocks[..., 34:].copy().view('<u2')
    alpha = (d * ((h >> 12 & 7)*2 + 1)).reshape(n, -1)
    delta = np.where(h >> 15, -.125, .125).astype(x.dtype).reshape(n, -1)
    low = blocks[..., 2:34].reshape(n, -1, 4).astype(np.uint16)
    for j in range(4):
        low[..., j] += ((h.reshape(n, -1) >> (3*j)) % 8) * 256
    ids = lut[low].reshape(n, -1, 8)
    t = tables(x)
    offset = t[..., 80].sum(axis=-1)
    # Explicit gathers along eight independent tables. No dense weight decode.
    g = np.arange(ids.shape[1])
    p = t[:, g, 0, ids[..., 0]]
    for j in range(1, 8):
        p += t[:, g, j, ids[..., j]]
    p += delta * offset[:, None, :]
    p *= alpha
    return p, ids


def real(grid, lut):
    raw, (emb, ff, lim), source = ref.read_expert(ref.PACK, ROOT/'.scratch/T049')
    ref.require(source['sha256'] == 'f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9'
                and source['offset'] == 459276288, 'wrong expert')
    rng = np.random.default_rng(115)
    x = ref.bf16(rng.standard_normal((8, emb), dtype=np.float32))
    chunk = len(raw)//3
    stats, w, pred = {}, {}, {}
    for i, role in enumerate(ref.ROLES):
        n, k = (emb, ff) if role == 'down' else (ff, emb)
        buf = memoryview(raw)[i*chunk:(i+1)*chunk]
        w[role] = ref.decode_iq(buf, grid).reshape(n, k)
        a = rng.integers(-8, 9, (8, k)).astype(np.float64)
        groups, ids = project(buf, a, lut)
        np.testing.assert_array_equal(groups.sum(-1), a @ w[role].astype(np.float64).T)
        # Same K and subvector, across N32, not across unrelated tables.
        ordered = np.sort(ids.reshape(n//32, 32, -1), axis=1)
        distinct = (ordered[:, 1:] != ordered[:, :-1]).sum(axis=1) + 1
        stats[role] = {'exact_dots': n*8, 'mean_unique_n32': float(distinct.mean()),
                       'distinct_range': [int(distinct.min()), int(distinct.max())]}
        if role == 'down':
            g = np.minimum(pred['gate'], lim)
            e = np.exp(-np.abs(g))
            sig = np.where(g >= 0, 1/(1+e), e/(1+e))
            hidden = ref.bf16(g * sig * np.clip(pred['up'], -lim, lim))
        act = hidden if role == 'down' else x
        terms, _ = project(buf, act, lut)
        one, _ = project(buf, act[:1], lut)
        np.testing.assert_array_equal(one, terms[:1])
        pred[role] = np.cumsum(terms, axis=-1)[..., -1]
    gate, up, hidden_ref, _ = ref.expert(w, x, lim, True)
    # Full down reduction with no TP partial packs, on both paths.
    control = hidden_ref @ w['down'].T
    same_hidden = hidden @ w['down'].T
    stats['down']['changed_bf16_hidden'] = int(np.count_nonzero(hidden != hidden_ref))
    stats['down']['same_hidden_relative_l2'] = float(np.linalg.norm(pred['down'] - same_hidden)
                                                     / np.linalg.norm(same_hidden))
    ref.require(stats['down']['same_hidden_relative_l2'] < 1e-5, 'down projection error')
    for role, target in [('gate', gate), ('up', up), ('down', control)]:
        rel = float(np.linalg.norm(pred[role]-target) / np.linalg.norm(target))
        ref.require(rel < (1e-3 if role == 'down' else 1e-5), f'{role} error {rel}')
        stats[role]['fp32_relative_l2'] = rel
    return {'source': source, 'input_sha256': ref.sha(x), 'stats': stats}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--real', action='store_true')
    args = parser.parse_args()
    grid = ref.cpu_grid(ref.BASALT/'include/basalt/ggml/ggml_common.h')
    lut = selectors(ref.compact_grid(ref.BASALT/'tools/ggufq.py'))
    result = {'synthetic': exhaust(grid, lut)}
    if args.real:
        result['real'] = real(grid, lut)
    print(json.dumps(result, indent=2, allow_nan=False))
